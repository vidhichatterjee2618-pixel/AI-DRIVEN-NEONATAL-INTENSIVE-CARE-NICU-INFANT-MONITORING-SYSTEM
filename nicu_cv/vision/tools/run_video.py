"""Run the pipeline on a video or camera and write telemetry JSONL."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from vision.config import Config
from vision.pipeline import Pipeline, VideoSource


def main() -> None:
    ap = argparse.ArgumentParser(description="Run the NICU vision pipeline and emit telemetry JSONL.")
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--video", type=str, help="video file")
    src.add_argument("--camera", type=int, help="camera index")
    ap.add_argument("--out", type=Path, default=None, help="output JSONL (default: stdout)")
    ap.add_argument("--motion", choices=["flow", "diff", "pyflow"], default=None)
    ap.add_argument("--config", type=Path, default=None)
    ap.add_argument("--max-frames", type=int, default=0, help="stop after N frames (0 = all)")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()

    cfg = Config(**json.loads(args.config.read_text(encoding="utf-8"))) if args.config else Config()
    if args.motion:
        cfg.motion.method = args.motion

    source = VideoSource(args.camera, "camera", is_camera=True, loop=False) if args.camera is not None else VideoSource(args.video, "video")
    pipe = Pipeline(cfg)
    out = args.out.open("w", encoding="utf-8") if args.out else None
    count = 0
    try:
        for tf in pipe.run(source):
            line = json.dumps(tf.to_dict(), separators=(",", ":"))
            if out is not None:
                out.write(line + "\n")
            elif not args.quiet:
                print(line, flush=True)
            count += 1
            if 0 < args.max_frames <= count:
                break
    except KeyboardInterrupt:
        pass
    finally:
        if out is not None:
            out.close()
        pipe.close()
    print(f"[run_video] {count} frames -> {args.out or 'stdout'} (pose backend: {pipe.pose.backend})")


if __name__ == "__main__":
    main()
