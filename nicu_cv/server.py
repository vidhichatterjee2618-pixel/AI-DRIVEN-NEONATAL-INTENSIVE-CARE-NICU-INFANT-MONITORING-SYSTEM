from __future__ import annotations

import argparse
import asyncio
import json
import socket
import time
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import websockets

from vision.config import Config
from vision.contract import build_contract_frame
from vision.pipeline import Pipeline, VideoSource


@dataclass
class HistoryStore:
    maxlen: int = 6000
    _rows: deque[dict] = field(default_factory=deque)

    def __post_init__(self) -> None:
        self._rows = deque(maxlen=self.maxlen)

    def add(self, rec: dict) -> None:
        self._rows.append(rec)

    def recent(self, n: int = 600) -> list[dict]:
        if n >= len(self._rows):
            return list(self._rows)
        return list(self._rows)[-n:]

    def alerts(self, n: int = 200) -> list[dict]:
        out: list[dict] = []
        for rec in reversed(self._rows):
            out.extend(rec.get("alerts", []))
            if len(out) >= n:
                break
        return out[:n]

    def latest(self) -> dict | None:
        return self._rows[-1] if self._rows else None

    def stats(self) -> dict:
        if not self._rows:
            return {"count": 0}
        rates = [
            r["respiration"]["rate_bpm"]
            for r in self._rows
            if r["respiration"]["rate_bpm"] is not None
        ]
        stresses = [r["stress"]["score"] for r in self._rows]
        return {
            "count": len(self._rows),
            "first_monotonic": self._rows[0]["monotonic"],
            "last_monotonic": self._rows[-1]["monotonic"],
            "rr_mean": (sum(rates) / len(rates)) if rates else None,
            "rr_min": min(rates) if rates else None,
            "rr_max": max(rates) if rates else None,
            "stress_mean": sum(stresses) / len(stresses) if stresses else None,
            "stress_max": max(stresses) if stresses else None,
        }


class Bridge:
    def __init__(self, config: Config, history: HistoryStore | None = None):
        self.config = config
        self.history = history or HistoryStore()
        self.clients: set[websockets.WebSocketServerProtocol] = set()
        self._latest: dict | None = None
        self._seq = 0
        self.started_at = time.time()

    def register(self, ws: Any) -> None:
        self.clients.add(ws)

    def unregister(self, ws: Any) -> None:
        self.clients.discard(ws)

    def broadcast(self, message: dict) -> None:
        if not self.clients:
            return
        payload = json.dumps(message, separators=(",", ":"))
        for ws in list(self.clients):
            try:
                asyncio.create_task(ws.send(payload))
            except Exception:
                self.clients.discard(ws)

    def publish_telemetry(self, rec: dict) -> None:
        self._seq += 1
        rec = dict(rec)
        rec["seq"] = self._seq
        self.history.add(rec)
        self._latest = rec
        self.broadcast({"type": "telemetry", "data": rec})

    def publish_alerts(self, rec: dict) -> None:
        for alert in rec.get("alerts", []):
            self.broadcast({"type": "alert", "data": {**alert, "source": rec.get("source")}})

    def snapshot(self) -> dict:
        return {
            "type": "snapshot",
            "data": {
                "latest": self._latest,
                "history": self.history.recent(600),
                "alerts": self.history.alerts(200),
                "stats": self.history.stats(),
                "server_time": time.time(),
                "schema_version": 1,
                "disclaimer": "Academic prototype. Not a medical device.",
            },
        }


async def handle_client(
    ws: Any, bridge: Bridge, cfg: Config, args: argparse.Namespace
) -> None:
    bridge.register(ws)
    try:
        await ws.send(json.dumps(bridge.snapshot(), separators=(",", ":")))
        async for raw in ws:
            try:
                msg = json.loads(raw)
            except (json.JSONDecodeError, TypeError):
                continue
            kind = str(msg.get("type", "")).lower()
            if kind == "ping":
                await ws.send(json.dumps({"type": "pong", "t": time.time()}))
            elif kind == "request_history":
                n = int(msg.get("n", 300))
                await ws.send(
                    json.dumps(
                        {"type": "history", "data": bridge.history.recent(n)},
                        separators=(",", ":"),
                    )
                )
            elif kind == "request_snapshot":
                await ws.send(json.dumps(bridge.snapshot(), separators=(",", ":")))
    except Exception:
        pass
    finally:
        bridge.unregister(ws)


async def pump(args: argparse.Namespace, bridge: Bridge) -> None:
    cfg = bridge.config
    pipe = Pipeline(cfg)
    if args.camera is not None:
        source = VideoSource(args.camera, args.label, is_camera=True, loop=True)
    else:
        source = VideoSource(args.video, args.label, loop=args.loop)

    every = max(1, int(cfg.stream.emit_every_n_frames))
    loop = asyncio.get_running_loop()

    def run() -> None:
        n = 0
        for tf in pipe.run(source):
            n += 1
            if n % every != 0:
                continue
            rec = tf.to_dict()
            rec["contract"] = build_contract_frame(tf, motion_history=pipe.motion_history)
            loop.call_soon_threadsafe(bridge.publish_telemetry, rec)
            if rec.get("alerts"):
                loop.call_soon_threadsafe(bridge.publish_alerts, rec)

    await loop.run_in_executor(None, run)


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
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            if not ip.startswith("127.") and ip not in out:
                out.append(ip)
    except Exception:
        pass
    return out


async def serve(args: argparse.Namespace) -> None:
    cfg = Config()
    if getattr(args, "config", None):
        cfg = Config(**json.loads(Path(args.config).read_text(encoding="utf-8")))
    if getattr(args, "motion", None):
        cfg.motion.method = args.motion

    bridge = Bridge(cfg)
    stop = asyncio.Event()

    async def handler(ws: Any) -> None:
        await handle_client(ws, bridge, cfg, args)

    server = await websockets.serve(handler, args.host, args.port, max_size=4 * 1024 * 1024)

    lan = _lan_addresses()
    print("=" * 66)
    print("  NICU Monitor bridge (academic prototype - not a medical device)")
    print("=" * 66)
    print(f"  source : {'camera ' + str(args.camera) if args.camera else args.video}")
    print(f"  bind   : {args.host}:{args.port}")
    print(f"  laptop : ws://127.0.0.1:{args.port}")
    for ip in lan:
        print(f"  phone  : ws://{ip}:{args.port}   (same Wi-Fi)")
    print(f"  ui     : http://{lan[0] if lan else '127.0.0.1'}:{args.http_port}/web/index.html")
    print("=" * 66, flush=True)

    pump_task = asyncio.create_task(pump(args, bridge))

    def _pump_done(task: Any) -> None:
        if task.cancelled():
            return
        exc = task.exception()
        if exc is not None:
            import traceback

            print("[bridge] pump task failed:", exc, flush=True)
            traceback.print_exc()

    pump_task.add_done_callback(_pump_done)

    try:
        await stop.wait()
    finally:
        pump_task.cancel()
        server.close()
        await server.wait_closed()


def main() -> None:
    ap = argparse.ArgumentParser(description="WebSocket bridge between the CV pipeline and UIs.")
    ap.add_argument("--video", default="data/synthetic_test.mp4")
    ap.add_argument("--camera", type=int, default=None)
    ap.add_argument("--label", default="bridge")
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--http-port", type=int, default=8123)
    ap.add_argument("--motion", choices=["flow", "diff", "pyflow"], default=None)
    ap.add_argument("--config", default=None)
    ap.add_argument("--loop", action="store_true", default=True)
    args = ap.parse_args()
    try:
        asyncio.run(serve(args))
    except KeyboardInterrupt:
        print("stopped")


if __name__ == "__main__":
    main()