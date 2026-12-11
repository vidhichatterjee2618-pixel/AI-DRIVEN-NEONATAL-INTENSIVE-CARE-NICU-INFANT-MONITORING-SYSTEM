from __future__ import annotations

import argparse
import signal
import socket
import subprocess
import sys
import threading
import time
import webbrowser
from functools import partial
import os
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parent
DEFAULT_VIDEO = ROOT / "data" / "synthetic_test.mp4"
DEFAULT_FIXTURE_SECONDS = 104
# The full 3D visualization module (GLB avatar) lives beside this folder and is
# served at /viz/ from the same origin as the dashboard.
VIZ_DIR = Path(os.environ.get("NICU_VIZ_DIR", ROOT.parent / "3d-visualization")).resolve()


def lan_ip() -> str:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.settimeout(0.4)
        s.connect(("8.8.8.8", 80))
        return s.getsockname()[0]
    except Exception:
        return "127.0.0.1"
    finally:
        s.close()


def ensure_fixture(video: Path, seconds: float) -> bool:
    truth = video.with_suffix(".truth.json")
    if video.is_file() and truth.is_file():
        return False
    print(f"[setup] no demo fixture found -> generating {video.name} ({seconds:.0f}s)")
    cmd = [
        sys.executable, "-m", "vision.tools.make_synthetic_video",
        "--out", str(video), "--duration", str(int(seconds)),
    ]
    try:
        subprocess.run(cmd, cwd=str(ROOT), check=True)
    except (subprocess.CalledProcessError, OSError) as exc:
        print(f"[setup] could not generate the fixture ({exc}).")
        print("[setup] this checkout ships data/synthetic_test.mp4; restore it or pass --video <path>.")
        raise SystemExit(1)
    return True


class UIHandler(SimpleHTTPRequestHandler):
    """Static UIs: /web, /threejs from nicu_cv; /viz from the 3D module. Never /data."""

    def translate_path(self, path: str) -> str:  # noqa: D401
        rel = unquote(urlsplit(path).path)
        if rel == "/viz":
            rel = "/viz/"
        if rel.startswith("/viz/"):
            target = (VIZ_DIR / rel[len("/viz/"):]).resolve()
            if VIZ_DIR in target.parents or target == VIZ_DIR:
                return str(target)
            return str(VIZ_DIR / "__forbidden__")
        return super().translate_path(path)

    def send_head(self):  # noqa: D401
        # Footage, annotations and the history DB are not served to the network.
        rel = unquote(urlsplit(self.path).path)
        if rel.startswith("/data/") and not rel.endswith(".jsonl"):
            self.send_error(404, "not served")
            return None
        return super().send_head()

    def end_headers(self) -> None:
        self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def log_message(self, *_a):  # noqa: N802
        pass


def start_http(port: int) -> ThreadingHTTPServer:
    handler = partial(UIHandler, directory=str(ROOT))
    httpd = ThreadingHTTPServer(("0.0.0.0", port), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


def port_free(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.3)
        return s.connect_ex((host, port)) != 0


def main() -> None:
    ap = argparse.ArgumentParser(
        prog="nicu",
        description="Launch the NICU monitoring prototype (bridge + web UIs) on laptop and phone.",
    )
    ap.add_argument("--video", default=str(DEFAULT_VIDEO))
    ap.add_argument("--camera", type=int, default=None, help="use webcam index instead of a file")
    ap.add_argument("--port", type=int, default=8765, help="websocket port")
    ap.add_argument("--http-port", type=int, default=8123, help="static UI port")
    ap.add_argument("--motion", choices=["flow", "diff", "pyflow"], default="flow")
    ap.add_argument("--no-browser", action="store_true")
    ap.add_argument("--fixture-seconds", type=float, default=DEFAULT_FIXTURE_SECONDS)
    ap.add_argument("--speed", type=float, default=1.0, help="replay speed (1.0 = real time)")
    ap.add_argument("--loop", action="store_true", help="start a new session after each completed replay")
    ap.add_argument("--inject-pause", default=None, metavar="START:DUR",
                    help="alert demo: TEST breathing pause at the motion input (tracking stays valid)")
    ap.add_argument("--db", default=None, help="SQLite history file (default data/runtime/nicu_history.sqlite3)")
    ap.add_argument("--media-dir", default=None, help="folder of clips the UIs may start by name")
    ap.add_argument("--record", default=None, help="write every published telemetry record to this JSONL")
    args = ap.parse_args()

    video = Path(args.video)
    if not video.is_absolute():
        video = (Path.cwd() / video) if (Path.cwd() / video).exists() else ROOT / video

    if args.camera is None:
        if video.resolve() == DEFAULT_VIDEO.resolve():
            ensure_fixture(video, args.fixture_seconds)
        elif not video.is_file():
            print(f"[error] input video not found: {video}")
            print("[error] pass an existing file with --video <path> (nothing was started).")
            raise SystemExit(2)

    for port in (args.port, args.http_port):
        if not port_free("127.0.0.1", port):
            print(f"[error] port {port} is already in use. Close the other instance or pass --port/--http-port.")
            raise SystemExit(1)

    httpd = start_http(args.http_port)

    cmd = [
        sys.executable, "-m", "bridge.server",
        "--port", str(args.port),
        "--http-port", str(args.http_port),
        "--motion", args.motion,
        "--speed", str(args.speed),
    ]
    if args.loop:
        cmd += ["--loop"]
    if args.inject_pause:
        cmd += ["--inject-pause", args.inject_pause]
    for flag, value in (("--db", args.db), ("--media-dir", args.media_dir), ("--record", args.record)):
        if value:
            cmd += [flag, value]
    if args.camera is not None:
        cmd += ["--camera", str(args.camera)]
    else:
        cmd += ["--video", str(video)]

    ip = lan_ip()
    ui_local = f"http://127.0.0.1:{args.http_port}/web/index.html"
    ui_phone = f"http://{ip}:{args.http_port}/web/index.html"
    viz_phone = f"http://{ip}:{args.http_port}/threejs/index.html"

    print("=" * 68)
    print("  NICU Infant Monitor - academic prototype, NOT a medical device")
    print("=" * 68)
    print(f"  Laptop  dashboard : {ui_local}")
    print(f"           3D view  : http://127.0.0.1:{args.http_port}/threejs/index.html")
    print(f"  3D avatar module  : http://127.0.0.1:{args.http_port}/viz/index.html?live=1")
    print(f"  Phone   dashboard : {ui_phone}")
    print(f"           3D view  : {viz_phone}")
    print(f"  Flutter (emulator): flutter run --dart-define=NICU_WS_URL=ws://10.0.2.2:{args.port}")
    print(f"  Flutter (phone)   : flutter run --dart-define=NICU_WS_URL=ws://{ip}:{args.port}")
    print("  Phone: open the dashboard URL, then 'Add to Home Screen' to install.")
    print("  Both devices must be on the same Wi-Fi. Stop with Ctrl+C.")
    print("=" * 68)

    proc = subprocess.Popen(cmd, cwd=str(ROOT))

    def _terminate(_signum, _frame):  # stop the bridge too, never leave it orphaned
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, _terminate)
    try:
        if not args.no_browser:
            def _open():
                time.sleep(2.0)
                try:
                    webbrowser.open(ui_local)
                except Exception:
                    pass

            threading.Thread(target=_open, daemon=True).start()
        proc.wait()
    except KeyboardInterrupt:
        print("\n[stopping]")
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except Exception:
                proc.kill()
        httpd.shutdown()


if __name__ == "__main__":
    main()