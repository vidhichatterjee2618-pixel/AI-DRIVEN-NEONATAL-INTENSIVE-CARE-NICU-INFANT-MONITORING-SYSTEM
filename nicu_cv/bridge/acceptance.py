"""Acceptance run: clean launch -> replay -> alert -> reconnect -> second session -> restart -> bad input.

    python -m bridge.acceptance --video data/synthetic_test.mp4 --speed 4 --out acceptance.json

Starts the normal launcher (``run.py``) with a fresh history database, connects
two independent WebSocket clients (standing in for the Flutter app and the 3D
viewer), and records what each one observed. Every check is computed from
observed messages; nothing is assumed. Exit code 0 only if all checks pass.
Academic replay prototype, not a medical device.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

import websockets

ROOT = Path(__file__).resolve().parent.parent


class Probe:
    """One WebSocket client that records everything it sees."""

    def __init__(self, name: str, url: str) -> None:
        self.name = name
        self.url = url
        self.ws = None
        self.sessions_started: list[str] = []
        self.session_ends: list[dict] = []
        self.current: str | None = None
        self.seqs: dict[str, list[int]] = {}
        self.statuses: dict[str, set] = {}
        self.events: dict[str, dict] = {}
        self.alert_messages = 0
        self.snapshot_alert_ids: list[list[str]] = []
        self.stale_seen = 0
        self.samples: list[dict] = []
        self.no_rate_spans: dict[str, list[float]] = {}
        self.tracking: dict[str, set] = {}
        self.zero_rates = 0
        self.task = None
        self.errors: list[str] = []

    async def connect(self) -> None:
        for _ in range(60):
            try:
                self.ws = await websockets.connect(self.url, max_size=8 * 1024 * 1024)
                break
            except OSError:
                await asyncio.sleep(0.25)
        if self.ws is None:
            raise RuntimeError(f"{self.name}: cannot connect {self.url}")
        self.task = asyncio.create_task(self._read())

    async def _read(self) -> None:
        try:
            async for raw in self.ws:
                self._on(json.loads(raw))
        except Exception:
            pass

    def _on(self, msg: dict) -> None:
        t, d = msg.get("type"), msg.get("data")
        if t == "snapshot":
            s = (d or {}).get("session")
            self.current = s["session_id"] if s else None
            self.snapshot_alert_ids.append([a["event_id"] for a in (d or {}).get("alerts", [])])
            for a in (d or {}).get("alerts", []):
                self.events.setdefault(a["event_id"], a)
        elif t == "session_start":
            self.current = d["session_id"]
            self.sessions_started.append(d["session_id"])
        elif t == "session_end":
            self.session_ends.append(d)
        elif t == "telemetry":
            sid = d["session_id"]
            if self.current and sid != self.current:
                self.stale_seen += 1
                return
            self.seqs.setdefault(sid, []).append(d["seq"])
            self.statuses.setdefault(sid, set()).add(d["status"])
            self.tracking.setdefault(sid, set()).add(d["tracking"]["state"])
            rate = d["respiration"]["rate_bpm"]
            if rate == 0:
                self.zero_rates += 1
            if rate is None:
                self.no_rate_spans.setdefault(sid, []).append(d["source_ts_s"])
            if d["seq"] % 50 == 1 and len(self.samples) < 400:
                c = d["contract"]
                self.samples.append({
                    "session_id": sid, "seq": d["seq"], "source_ts_s": d["source_ts_s"], "status": d["status"],
                    "respiration_rate": c["vitals"]["respiration_rate"], "stress_score": c["vitals"]["stress_score"],
                    "orientation": c["pose"]["orientation"], "tracking": d["tracking"]["state"],
                    "landmark_count": len(c["pose"].get("landmarks") or {}),
                })
        elif t == "alert":
            self.alert_messages += 1
            self.events.setdefault(d["event_id"], d)

    async def send(self, msg: dict) -> None:
        await self.ws.send(json.dumps(msg))

    async def request(self, msg: dict, reply_type: str, timeout: float = 10.0) -> dict:
        """Send on a separate short-lived socket and wait for one reply type."""
        async with websockets.connect(self.url, max_size=8 * 1024 * 1024) as ws:
            await ws.recv()  # snapshot
            await ws.send(json.dumps(msg))
            end = time.time() + timeout
            while time.time() < end:
                m = json.loads(await asyncio.wait_for(ws.recv(), timeout=timeout))
                if m.get("type") == reply_type:
                    return m
        raise TimeoutError(reply_type)

    async def drop(self) -> None:
        await self.ws.close()
        if self.task:
            await asyncio.wait([self.task], timeout=5)

    def spans(self, sid: str, fps_dt: float = 0.2) -> list[list[float]]:
        ts = sorted(self.no_rate_spans.get(sid, []))
        out: list[list[float]] = []
        for t in ts:
            if out and t - out[-1][1] <= fps_dt:
                out[-1][1] = t
            else:
                out.append([t, t])
        return [[round(a, 2), round(b, 2)] for a, b in out]


def http_status(url: str) -> int:
    try:
        with urllib.request.urlopen(url, timeout=5) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code
    except Exception:
        return -1


def launch(args, db: Path, extra: list[str] | None = None, log: Path | None = None) -> subprocess.Popen:
    cmd = [sys.executable, str(ROOT / "run.py"), "--no-browser", "--video", str(args.video),
           "--speed", str(args.speed), "--db", str(db), "--port", str(args.port), "--http-port", str(args.http_port)]
    if args.media_dir:
        cmd += ["--media-dir", args.media_dir]
    cmd += extra or []
    env = {**os.environ, "PYTHONUNBUFFERED": "1"}
    fh = open(log, "a") if log else subprocess.DEVNULL
    return subprocess.Popen(cmd, cwd=str(ROOT), stdout=fh, stderr=subprocess.STDOUT, env=env)


def stop(proc: subprocess.Popen) -> None:
    proc.terminate()
    try:
        proc.wait(timeout=15)
    except subprocess.TimeoutExpired:
        proc.kill()


async def wait_until(cond, timeout: float, what: str) -> None:
    end = time.time() + timeout
    while not cond():
        if time.time() > end:
            raise TimeoutError(what)
        await asyncio.sleep(0.2)


async def scenario(args) -> dict:
    work = Path(tempfile.mkdtemp(prefix="nicu_accept_"))
    db = work / "history.sqlite3"
    log = work / "launcher.log"
    url = f"ws://127.0.0.1:{args.port}"
    http = f"http://127.0.0.1:{args.http_port}"
    checks: dict[str, dict] = {}

    def check(name: str, ok: bool, evidence) -> None:
        checks[name] = {"result": "PASS" if ok else "FAIL", "evidence": evidence}

    proc = launch(args, db, log=log)
    try:
        app, viewer = Probe("flutter-stand-in", url), Probe("viewer-stand-in", url)
        await app.connect()
        await viewer.connect()
        check("clean_launch_ui_routes", all(http_status(f"{http}{p}") == 200 for p in
              ("/web/index.html", "/threejs/index.html", "/viz/index.html", "/viz/src/bridgeService.js")),
              {p: http_status(f"{http}{p}") for p in ("/web/index.html", "/threejs/index.html", "/viz/index.html")})
        footage = f"/data/{Path(args.video).name}"
        check("footage_not_served_over_http", http_status(f"{http}{footage}") == 404, {footage: http_status(f"{http}{footage}")})

        await wait_until(lambda: app.current is not None, 30, "first session")
        first = app.current
        # Reconnect test mid-run (after ~25 % of the replay).
        await wait_until(lambda: len(app.seqs.get(first, [])) > 50, 120, "telemetry")
        if args.expect_alerts:
            # Drop the connection after the alert so reconnect dedupe is exercised.
            await wait_until(lambda: len(app.events) >= 1, args.timeout, "first alert")
        await asyncio.sleep(args.reconnect_after)
        events_before = set(app.events)
        await app.drop()
        await asyncio.sleep(1.0)
        app2 = Probe("flutter-stand-in-reconnected", url)
        await app2.connect()
        await wait_until(lambda: app2.snapshot_alert_ids, 10, "snapshot after reconnect")
        await wait_until(lambda: any(e["session_id"] == first and e["end_reason"] for e in viewer.session_ends), args.timeout, "replay end")
        await asyncio.sleep(1.0)
        end = next(e for e in viewer.session_ends if e["session_id"] == first)
        check("replay_reaches_completion", end["end_reason"] == "completed", {"session_end": end})
        check("both_clients_same_session", app.current == viewer.current == app2.current == first,
              {"flutter": app2.current, "viewer": viewer.current})
        vseq = viewer.seqs.get(first, [])
        check("live_updates_monotonic_seq", vseq == sorted(vseq) and len(set(vseq)) == len(vseq) and len(vseq) > 100,
              {"records_seen_by_viewer": len(vseq), "first": vseq[:3], "last": vseq[-3:]})
        check("no_zero_respiration", viewer.zero_rates == 0 and app2.zero_rates == 0, {"zero_rate_records": viewer.zero_rates})
        evs = [e for e in viewer.events.values() if e["session_id"] == first]
        expect_alert = args.expect_alerts
        if expect_alert is not None:
            check("one_logical_alert_per_event", len(evs) == expect_alert and viewer.alert_messages == expect_alert,
                  {"events": [{k: e.get(k) for k in ("event_id", "label", "message", "started_at")} for e in evs],
                   "alert_messages": viewer.alert_messages})
            check("simulated_alerts_labelled_TEST", all(e.get("label") == "TEST" for e in evs) if args.test_session else True,
                  {"labels": [e.get("label") for e in evs]})
        ids_after = set(app2.events)
        check("reconnect_no_duplicate_history", ids_after >= events_before and len(app2.snapshot_alert_ids[0]) == len(set(app2.snapshot_alert_ids[0])),
              {"events_before_drop": sorted(events_before), "snapshot_event_ids_after_reconnect": app2.snapshot_alert_ids[0]})
        hist = await app2.request({"type": "request_history", "session_id": first}, "history")
        snaps = hist["snapshots"]
        check("backend_history_for_session", len(snaps) > 0 and all(s["session_id"] == first for s in snaps),
              {"persisted_snapshots": len(snaps), "unique_seq": len({s['seq'] for s in snaps}) == len(snaps)})
        stored = await app2.request({"type": "request_events", "session_id": first}, "events")
        check("backend_events_match_clients", {e["event_id"] for e in stored["data"]} == {e["event_id"] for e in evs},
              {"stored": [e["event_id"] for e in stored["data"]]})

        # Second session through the normal control message.
        await app2.send({"type": "start_session"})
        await wait_until(lambda: len(viewer.sessions_started) >= 1 and viewer.current != first, 20, "second session")
        second = viewer.current
        await wait_until(lambda: len(viewer.seqs.get(second, [])) > 20, 60, "second session telemetry")
        sseq = viewer.seqs[second]
        check("second_session_without_stale_state", second != first and sseq[0] == 1 and viewer.stale_seen == 0,
              {"first": first, "second": second, "second_first_seq": sseq[0], "stale_records_seen": viewer.stale_seen})

        # Dropped connection is visible and recovers (bridge side).
        await viewer.drop()
        reconnect_ok = False
        v2 = Probe("viewer-reconnect", url)
        await v2.connect()
        await wait_until(lambda: v2.current is not None and len(v2.seqs.get(second, [])) > 5, 20, "viewer recovery")
        reconnect_ok = v2.current == second
        check("dropped_connection_recovers", reconnect_ok, {"session_after_reconnect": v2.current})
        await app2.drop()
        await v2.drop()
    finally:
        stop(proc)

    # Restart with the same DB: history survives.
    proc = launch(args, db, log=log)
    try:
        p = Probe("after-restart", url)
        await p.connect()
        sessions = (await p.request({"type": "request_sessions"}, "sessions"))["data"]
        old = (await p.request({"type": "request_events", "session_id": first}, "events"))["data"]
        check("history_survives_restart", any(s["session_id"] == first for s in sessions) and len(old) == len(evs),
              {"sessions_in_db": [s["session_id"] for s in sessions], "events_of_first_session": [e["event_id"] for e in old]})
        # Unknown clip is refused visibly; the bridge stays up.
        err = await p.request({"type": "start_session", "clip": "does_not_exist.mp4"}, "error")
        check("unknown_clip_refused_visibly", "unknown clip" in err["data"]["message"], err["data"])
        await p.drop()
    finally:
        stop(proc)

    # Missing input file: launcher refuses visibly and starts nothing.
    missing = subprocess.run([sys.executable, str(ROOT / "run.py"), "--no-browser", "--video", str(work / "missing.mp4"),
                              "--port", str(args.port), "--http-port", str(args.http_port)],
                             cwd=str(ROOT), capture_output=True, text=True, timeout=30)
    check("missing_input_fails_safely", missing.returncode == 2 and "not found" in missing.stdout,
          {"exit_code": missing.returncode, "stdout": missing.stdout.strip().splitlines()[-2:]})

    # Unreadable input file: the session ends with a visible error, bridge keeps serving.
    bad = work / "corrupt.mp4"
    bad.write_bytes(b"not a video")
    cmd = [sys.executable, "-m", "bridge.server", "--video", str(bad), "--db", str(db), "--port", str(args.port), "--exit-on-end"]
    bproc = subprocess.Popen(cmd, cwd=str(ROOT), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        out, _ = bproc.communicate(timeout=60)
    except subprocess.TimeoutExpired:
        bproc.kill()
        out = ""
    line = next((l for l in out.splitlines() if "session_end" in l), "")
    check("unreadable_input_fails_visibly", "reason=error" in line and "cannot open" in line, {"bridge_log": line})

    viewer_samples = viewer.samples
    result = {
        "video": str(args.video),
        "speed": args.speed,
        "session_ids": {"first": first, "second": second},
        "statuses_seen_first_session": sorted(viewer.statuses.get(first, [])),
        "tracking_states_first_session": sorted(viewer.tracking.get(first, [])),
        "no_estimate_spans_s": viewer.spans(first),
        "telemetry_sample": viewer_samples[:12],
        "checks": checks,
        "all_pass": all(c["result"] == "PASS" for c in checks.values()),
        "launcher_log": str(log),
    }
    if not args.keep:
        shutil.rmtree(work, ignore_errors=True)
    return result


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--video", default=str(ROOT / "data" / "synthetic_test.mp4"))
    ap.add_argument("--speed", type=float, default=4.0)
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--http-port", type=int, default=8123)
    ap.add_argument("--media-dir", default=None)
    ap.add_argument("--expect-alerts", type=int, default=None, help="exact number of alert events expected")
    ap.add_argument("--test-session", action="store_true", help="alerts must be labelled TEST")
    ap.add_argument("--reconnect-after", type=float, default=2.0)
    ap.add_argument("--timeout", type=float, default=600.0)
    ap.add_argument("--out", default=None)
    ap.add_argument("--keep", action="store_true")
    args = ap.parse_args()
    args.video = str(Path(args.video).resolve())
    result = asyncio.run(scenario(args))
    text = json.dumps(result, indent=2, default=list)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
    for name, c in result["checks"].items():
        print(f"{c['result']:5} {name}")
    print("ALL PASS" if result["all_pass"] else "SOME CHECKS FAILED")
    raise SystemExit(0 if result["all_pass"] else 1)


if __name__ == "__main__":
    main()
