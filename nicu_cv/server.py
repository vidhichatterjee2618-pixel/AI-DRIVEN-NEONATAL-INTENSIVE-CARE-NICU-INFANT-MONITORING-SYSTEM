"""WebSocket telemetry bridge: replay sessions -> CV pipeline -> dashboard, Flutter app, 3D viewers.

Academic replay/evaluation prototype. Not a medical device.

Protocol (JSON text frames, see README "WebSocket bridge"):

server -> client
  snapshot        on connect / request_snapshot: current session, recent rows, events, sessions
  session_start   a new replay session began; clients must drop all state of older sessions
  telemetry       one contract-v2 record (``session_id``, ``seq``, ``source_ts_s``, ``status`` ...)
  alert           one new event (``event_id`` is unique; ``label`` == "TEST" for simulated cases)
  session_end     replay finished (``reason``: completed | error | stopped) with ``error`` text
  history / sessions / events / pong / error

client -> server
  ping, request_snapshot, request_history {session_id?, n}, request_sessions,
  request_events {session_id?}, start_session {clip?, inject_pause?, speed?}
"""

from __future__ import annotations

import argparse
import asyncio
import json
import socket
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import websockets

from bridge.sessions import SessionInfo, SessionStore, event_id_for, new_session_id
from vision.config import Config
from vision.contract import build_contract_frame
from vision.fixtures import MotionPause, parse_pause
from vision.pipeline import Pipeline, SourceError, VideoSource
from vision.telemetry import CONTRACT_VERSION, STATUS_ENDED, build_record

ROOT = Path(__file__).resolve().parent
DEFAULT_DB = ROOT / "data" / "runtime" / "nicu_history.sqlite3"
DISCLAIMER = "Academic replay prototype. Not a medical device. Not a clinical diagnosis."


@dataclass
class HistoryStore:
    """In-memory ring of the current session's records (cleared per session)."""

    maxlen: int = 6000
    _rows: deque[dict] = field(default_factory=deque)

    def __post_init__(self) -> None:
        self._rows = deque(maxlen=self.maxlen)

    def clear(self) -> None:
        self._rows.clear()

    def add(self, rec: dict) -> None:
        self._rows.append(rec)

    def recent(self, n: int = 600) -> list[dict]:
        if n >= len(self._rows):
            return list(self._rows)
        return list(self._rows)[-n:]

    def latest(self) -> dict | None:
        return self._rows[-1] if self._rows else None

    def stats(self) -> dict:
        if not self._rows:
            return {"count": 0}
        rates = [r["respiration"]["rate_bpm"] for r in self._rows if r["respiration"]["rate_bpm"] is not None]
        stresses = [r["stress"]["score"] for r in self._rows]
        statuses: dict[str, int] = {}
        for r in self._rows:
            statuses[r.get("status", "?")] = statuses.get(r.get("status", "?"), 0) + 1
        return {
            "count": len(self._rows),
            "first_source_ts_s": self._rows[0].get("source_ts_s"),
            "last_source_ts_s": self._rows[-1].get("source_ts_s"),
            "rr_mean": (sum(rates) / len(rates)) if rates else None,
            "rr_min": min(rates) if rates else None,
            "rr_max": max(rates) if rates else None,
            "stress_mean": sum(stresses) / len(stresses) if stresses else None,
            "stress_max": max(stresses) if stresses else None,
            "status_counts": statuses,
        }


def _dumps(msg: dict) -> str:
    return json.dumps(msg, separators=(",", ":"))


class Bridge:
    """Owns the current session, the clients and persistence. Runs on the event loop."""

    def __init__(self, config: Config, store: SessionStore, history: HistoryStore | None = None):
        self.config = config
        self.store = store
        self.history = history or HistoryStore()
        self.clients: set[Any] = set()
        self.current: SessionInfo | None = None
        self.stale_dropped = 0
        self.duplicate_events = 0
        self.record_fh = None

    # -- clients ---------------------------------------------------------
    def register(self, ws: Any) -> None:
        self.clients.add(ws)

    def unregister(self, ws: Any) -> None:
        self.clients.discard(ws)

    def broadcast(self, message: dict) -> None:
        if not self.clients:
            return
        payload = _dumps(message)
        for ws in list(self.clients):
            try:
                asyncio.create_task(ws.send(payload))
            except Exception:
                self.clients.discard(ws)

    # -- sessions --------------------------------------------------------
    def begin_session(self, info: SessionInfo) -> None:
        self.current = info
        self.history.clear()
        self.store.upsert_session(info)
        self.broadcast({"type": "session_start", "data": info.to_dict()})
        print(f"[bridge] session_start {info.session_id} clip={info.clip_id} test={info.test}", flush=True)

    def end_session(self, session_id: str, reason: str, error: str | None, frames: int) -> None:
        if self.current is None or self.current.session_id != session_id:
            return
        info = self.current
        info.ended_wall = time.time()
        info.end_reason = reason
        info.error = error
        info.frames = frames
        info.status = STATUS_ENDED if reason == "completed" else reason
        self.store.upsert_session(info)
        self.broadcast({"type": "session_end", "data": info.to_dict()})
        print(f"[bridge] session_end {session_id} reason={reason} frames={frames} error={error}", flush=True)

    def ingest(self, rec: dict, events: list[dict]) -> None:
        """Accept one record from the pump. Records of any other session are dropped."""
        if self.current is None or rec.get("session_id") != self.current.session_id:
            self.stale_dropped += 1
            return
        self.current.frames = max(self.current.frames, int(rec.get("frame_index", 0)) + 1)
        self.history.add(rec)
        if self.record_fh is not None:
            self.record_fh.write(_dumps(rec) + "\n")
            self.record_fh.flush()
        # Flag the records that became history rows, so every client shows the
        # same rows as the database (no client-side cadence, no duplicates).
        rec["history_snapshot"] = self.store.maybe_snapshot(rec, force=bool(events))
        self.broadcast({"type": "telemetry", "data": rec})
        for ev in events:
            if self.store.add_event(ev):
                self.broadcast({"type": "alert", "data": ev})
            else:
                self.duplicate_events += 1

    def snapshot(self) -> dict:
        sid = self.current.session_id if self.current else None
        return {
            "type": "snapshot",
            "data": {
                "session": self.current.to_dict() if self.current else None,
                "latest": self.history.latest(),
                "history": self.history.recent(600),
                "alerts": self.store.events(sid) if sid else [],
                "sessions": self.store.sessions(20),
                "stats": self.history.stats(),
                "server_time": time.time(),
                "schema_version": 1,
                "contract_version": CONTRACT_VERSION,
                "stale_dropped": self.stale_dropped,
                "disclaimer": DISCLAIMER,
            },
        }


class SessionRunner:
    """Runs one replay through the real pipeline in a worker thread."""

    def __init__(self, bridge: Bridge, loop: asyncio.AbstractEventLoop, args: argparse.Namespace,
                 video: str | None, camera: int | None, fixture: MotionPause | None, speed: float) -> None:
        self.bridge = bridge
        self.loop = loop
        self.args = args
        self.video = video
        self.camera = camera
        self.fixture = fixture
        self.speed = speed
        self.stop = threading.Event()
        clip = f"camera{camera}" if camera is not None else Path(str(video)).stem
        synthetic = clip.startswith("synthetic")
        self.info = SessionInfo(
            session_id=new_session_id(),
            source=args.label,
            clip_id=clip,
            video=f"camera:{camera}" if camera is not None else str(video),
            test=bool(fixture) or synthetic,
            fixture=fixture.describe() if fixture else ("synthetic fixture (annotated apnea 34-64 s)" if synthetic else None),
        )

    def run(self) -> None:
        info = self.info
        frames = 0
        reason, error = "completed", None
        pipe = Pipeline(self.bridge.config, motion_fixture=self.fixture)
        source = (
            VideoSource(self.camera, self.args.label, is_camera=True)
            if self.camera is not None
            else VideoSource(self.video, self.args.label)
        )
        session = {"session_id": info.session_id, "test": info.test}
        active: dict[str, dict] = {}
        realtime = not self.args.no_realtime and self.camera is None
        t0 = time.monotonic()
        try:
            for tf in pipe.run(source):
                if self.stop.is_set():
                    reason = "stopped"
                    break
                if info.fps is None:
                    info.fps = float(source.fps)
                frames += 1
                if realtime and self.speed > 0:
                    ahead = (tf.monotonic / self.speed) - (time.monotonic() - t0)
                    if ahead > 0:
                        time.sleep(min(ahead, 1.0))
                events = []
                for a in tf.alerts:
                    if not a:
                        continue
                    ev = {
                        **a,
                        "event_id": event_id_for(info.session_id, a["kind"], a["started_at"]),
                        "session_id": info.session_id,
                        "wall_ts": time.time(),
                        "test": info.test,
                        "label": "TEST" if info.test else None,
                        "clip_id": info.clip_id,
                    }
                    if info.test:
                        ev["message"] = f"TEST: {a.get('message', a['kind'])}"
                    events.append(ev)
                    active[a["kind"]] = ev
                # An event stays active while its condition holds (one logical alert).
                if not tf.stress.apnea:
                    active.pop("apnea", None)
                if not tf.stress.posture_irregular:
                    for k in [k for k in active if k.startswith("posture:")]:
                        active.pop(k, None)
                current = next((e for e in active.values() if e.get("severity") == "critical"), None) or next(iter(active.values()), None)
                rec = build_record(
                    tf,
                    session=session,
                    seq=frames,
                    infant_id=self.args.infant_id,
                    active_alert=current,
                    contract_frame=build_contract_frame(tf, motion_history=pipe.motion_history),
                )
                rec["alerts"] = events
                self.loop.call_soon_threadsafe(self.bridge.ingest, rec, events)
        except SourceError as exc:
            reason, error = "error", str(exc)
        except Exception as exc:  # keep the bridge alive; report the failure visibly
            reason, error = "error", f"{type(exc).__name__}: {exc}"
        finally:
            pipe.close()
            self.loop.call_soon_threadsafe(self.bridge.end_session, info.session_id, reason, error, frames)


class Controller:
    """Starts/stops sessions; at most one runs at a time."""

    def __init__(self, bridge: Bridge, args: argparse.Namespace) -> None:
        self.bridge = bridge
        self.args = args
        self.runner: SessionRunner | None = None
        self.task: asyncio.Future | None = None
        self.finished = asyncio.Event()
        self.sessions_started = 0

    def resolve_clip(self, clip: str | None) -> str:
        default = self.args.video
        if not clip:
            return default
        name = Path(str(clip)).name
        candidates = [Path(default)] if default else []
        if self.args.media_dir:
            candidates += sorted(Path(self.args.media_dir).glob("*"))
        for p in candidates:
            if p.name == name or p.stem == name:
                return str(p)
        raise ValueError(f"unknown clip {clip!r}; known: {[p.name for p in candidates]}")

    async def start(self, clip: str | None = None, inject_pause: str | None = None, speed: float | None = None) -> SessionInfo:
        await self.stop_current()
        loop = asyncio.get_running_loop()
        fixture = parse_pause(inject_pause if inject_pause is not None else self.args.inject_pause)
        video = None if self.args.camera is not None else self.resolve_clip(clip)
        runner = SessionRunner(self.bridge, loop, self.args, video, self.args.camera, fixture,
                               self.args.speed if speed is None else float(speed))
        self.runner = runner
        self.bridge.begin_session(runner.info)
        self.sessions_started += 1
        self.task = loop.run_in_executor(None, runner.run)
        self.task.add_done_callback(lambda _f: loop.call_soon_threadsafe(self._on_done, runner))
        return runner.info

    def _on_done(self, runner: SessionRunner) -> None:
        if runner is not self.runner:
            return
        if self.args.loop and runner.info.end_reason == "completed" and not runner.stop.is_set():
            asyncio.ensure_future(self.start())
        elif self.args.exit_on_end:
            self.finished.set()

    async def stop_current(self) -> None:
        if self.runner is not None and self.task is not None and not self.task.done():
            self.runner.stop.set()
            try:
                await asyncio.wait_for(asyncio.shield(self.task), timeout=10)
            except Exception:
                pass


async def handle_client(ws: Any, bridge: Bridge, ctl: Controller) -> None:
    bridge.register(ws)
    try:
        await ws.send(_dumps(bridge.snapshot()))
        async for raw in ws:
            try:
                msg = json.loads(raw)
            except (json.JSONDecodeError, TypeError):
                await ws.send(_dumps({"type": "error", "data": {"message": "invalid JSON"}}))
                continue
            if not isinstance(msg, dict):
                continue
            kind = str(msg.get("type", "")).lower()
            if kind == "ping":
                await ws.send(_dumps({"type": "pong", "t": time.time()}))
            elif kind == "request_history":
                n = int(msg.get("n", 300))
                sid = msg.get("session_id") or (bridge.current.session_id if bridge.current else None)
                if bridge.current and sid == bridge.current.session_id:
                    rows = [r["contract"] for r in bridge.history.recent(n)]
                    persisted = bridge.store.snapshots(sid, 500)
                else:
                    rows, persisted = [], bridge.store.snapshots(sid, 500) if sid else []
                await ws.send(_dumps({"type": "history", "session_id": sid, "data": rows, "snapshots": persisted}))
            elif kind == "request_sessions":
                await ws.send(_dumps({"type": "sessions", "data": bridge.store.sessions(int(msg.get("n", 20)))}))
            elif kind == "request_events":
                sid = msg.get("session_id")
                await ws.send(_dumps({"type": "events", "session_id": sid, "data": bridge.store.events(sid)}))
            elif kind == "request_snapshot":
                await ws.send(_dumps(bridge.snapshot()))
            elif kind == "start_session":
                try:
                    info = await ctl.start(msg.get("clip"), msg.get("inject_pause"), msg.get("speed"))
                    await ws.send(_dumps({"type": "start_ack", "data": info.to_dict()}))
                except ValueError as exc:
                    await ws.send(_dumps({"type": "error", "data": {"message": str(exc)}}))
    except Exception:
        pass
    finally:
        bridge.unregister(ws)


def _lan_addresses() -> list[str]:
    out: list[str] = []
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(0.4)
        s.connect(("8.8.8.8", 80))
        out.append(s.getsockname()[0])
        s.close()
    except Exception:
        pass
    return out


async def serve(args: argparse.Namespace) -> None:
    cfg = Config()
    if getattr(args, "config", None):
        cfg = Config(**json.loads(Path(args.config).read_text(encoding="utf-8")))
    if getattr(args, "motion", None):
        cfg.motion.method = args.motion
    parse_pause(args.inject_pause)  # fail fast on a bad spec

    store = SessionStore(args.db)
    bridge = Bridge(cfg, store)
    if args.record:
        Path(args.record).parent.mkdir(parents=True, exist_ok=True)
        bridge.record_fh = open(args.record, "w", encoding="utf-8")
    ctl = Controller(bridge, args)

    async def handler(ws: Any) -> None:
        await handle_client(ws, bridge, ctl)

    server = await websockets.serve(handler, args.host, args.port, max_size=4 * 1024 * 1024)

    lan = _lan_addresses()
    print("=" * 66)
    print("  NICU Monitor bridge (academic replay prototype - not a medical device)")
    print("=" * 66)
    print(f"  source : {'camera ' + str(args.camera) if args.camera is not None else args.video}")
    print(f"  bind   : {args.host}:{args.port}   db: {args.db}")
    print(f"  laptop : ws://127.0.0.1:{args.port}")
    print(f"  android emulator : ws://10.0.2.2:{args.port}")
    for ip in lan:
        print(f"  phone  : ws://{ip}:{args.port}   (same Wi-Fi)")
    print("=" * 66, flush=True)

    stop_evt = asyncio.Event()
    try:  # graceful stop on SIGTERM (the launcher sends it); not available on Windows
        import signal

        asyncio.get_running_loop().add_signal_handler(signal.SIGTERM, stop_evt.set)
    except (NotImplementedError, RuntimeError, ValueError):
        pass

    await ctl.start()
    try:
        waiters = [asyncio.ensure_future(stop_evt.wait())]
        if args.exit_on_end:
            waiters.append(asyncio.ensure_future(ctl.finished.wait()))
        await asyncio.wait(waiters, return_when=asyncio.FIRST_COMPLETED)
        for w in waiters:
            w.cancel()
        await asyncio.sleep(0.5)  # let the final broadcasts flush
    finally:
        await ctl.stop_current()
        server.close()
        await server.wait_closed()
        if bridge.record_fh:
            bridge.record_fh.close()
        print(f"[bridge] stopped; stale_dropped={bridge.stale_dropped} duplicate_events={bridge.duplicate_events} db={store.counts()}", flush=True)
        store.close()


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="WebSocket bridge between the CV pipeline and UIs (replay sessions).")
    ap.add_argument("--video", default=str(ROOT / "data" / "synthetic_test.mp4"))
    ap.add_argument("--camera", type=int, default=None)
    ap.add_argument("--label", default="replay")
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--http-port", type=int, default=8123)
    ap.add_argument("--motion", choices=["flow", "diff", "pyflow"], default=None)
    ap.add_argument("--config", default=None)
    ap.add_argument("--loop", action="store_true", default=False, help="start a new session when a replay completes")
    ap.add_argument("--speed", type=float, default=1.0, help="replay speed vs source time (1.0 = real time)")
    ap.add_argument("--no-realtime", action="store_true", help="process as fast as possible (no pacing)")
    ap.add_argument("--inject-pause", default=None, metavar="START:DUR",
                    help="TEST fixture: simulated breathing pause at the motion input, tracking valid")
    ap.add_argument("--infant-id", default="NICU_001")
    ap.add_argument("--db", default=str(DEFAULT_DB), help="SQLite history file (sessions, events, snapshots)")
    ap.add_argument("--media-dir", default=None, help="folder of clips selectable by start_session")
    ap.add_argument("--record", default=None, help="also write every published record to this JSONL")
    ap.add_argument("--exit-on-end", action="store_true", help="exit when the first session ends")
    return ap


def main() -> None:
    args = build_parser().parse_args()
    try:
        asyncio.run(serve(args))
    except KeyboardInterrupt:
        print("stopped")
    except ValueError as exc:
        print(f"[error] {exc}")
        raise SystemExit(2)


if __name__ == "__main__":
    main()
