from __future__ import annotations

import argparse
import socket
import subprocess
import sys
import threading
import time
import webbrowser
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DEFAULT_VIDEO = ROOT / "data" / "synthetic_test.mp4"
DEFAULT_FIXTURE_SECONDS = 104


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


def start_http(port: int) -> ThreadingHTTPServer:
    handler = partial(SimpleHTTPRequestHandler, directory=str(ROOT))
    httpd = ThreadingHTTPServer(("0.0.0.0", port), handler)

    class Quiet(SimpleHTTPRequestHandler):
        def log_message(self, *_a):  # noqa: N802
            pass

    httpd.RequestHandlerClass = Quiet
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
    args = ap.parse_args()

    video = Path(args.video)
    if not video.is_absolute():
        video = ROOT / video

    if args.camera is None:
        ensure_fixture(video, args.fixture_seconds)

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
    ]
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
    print(f"  Phone   dashboard : {ui_phone}")
    print(f"           3D view  : {viz_phone}")
    print("  Phone: open the dashboard URL, then 'Add to Home Screen' to install.")
    print("  Both devices must be on the same Wi-Fi. Stop with Ctrl+C.")
    print("=" * 68)

    proc = subprocess.Popen(cmd, cwd=str(ROOT))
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