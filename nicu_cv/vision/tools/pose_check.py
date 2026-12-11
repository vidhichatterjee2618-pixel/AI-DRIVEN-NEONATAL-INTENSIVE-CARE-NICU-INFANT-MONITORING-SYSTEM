"""Command-line check for the pose + posture chain.

Two modes, same output shape:

  # 1. Replay recorded landmarks (no MediaPipe needed, runs anywhere)
  python -m vision.tools.pose_check --jsonl mock_pose.jsonl

  # 2. Run MediaPipe on a video (needs mediapipe, opencv, the model file)
  python -m vision.tools.pose_check --video air400_demo.mp4 --out pose_run.jsonl

The summary reports detection rate, keypoint stability, posture mix and every
posture flag that fired, so the pose track can be checked without the UIs.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Iterable, Iterator

from vision.pose import PoseConfig, PoseTracker
from vision.posture import PostureAnomalyDetector, PostureConfig


def _rows_from_jsonl(path: Path) -> Iterator[tuple[float, int, dict, dict | None]]:
    with path.open(encoding="utf-8") as fh:
        for i, line in enumerate(fh):
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)
            pose = rec.get("pose") or {}
            landmarks = pose.get("landmarks") or {}
            if not landmarks:
                continue
            yield float(rec.get("monotonic", rec.get("timestamp", i / 30.0))), int(rec.get("frame_index", i)), landmarks, pose


def _rows_from_video(path: Path, stride: int) -> Iterator[tuple[float, int, dict, dict | None]]:
    try:
        import cv2  # lazy: optional
    except ImportError as exc:
        raise SystemExit(
            "OpenCV is not usable on this machine "
            f"({exc}). Install opencv-python and the system libs (libGL, libxcb), "
            "or use --jsonl replay instead."
        ) from exc

    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        raise SystemExit(f"cannot open video: {path}")
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    tracker = PoseTracker(PoseConfig(frame_stride=1))
    index = 0
    try:
        while True:
            ok, frame_bgr = cap.read()
            if not ok:
                break
            if index % stride == 0:
                result = tracker.update_bgr(frame_bgr, index / fps, index)
                pose = result.to_telemetry()
                if pose.get("detected"):
                    yield index / fps, index, pose["landmarks"], pose
            index += 1
    finally:
        cap.release()
        tracker.close()


def main(argv: Iterable[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Check pose tracking, keypoint stability and posture flags.")
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--jsonl", type=Path, help="telemetry JSONL with pose.landmarks")
    src.add_argument("--video", type=Path, help="video file for MediaPipe")
    ap.add_argument("--out", type=Path, default=None, help="write pose telemetry JSONL here")
    ap.add_argument("--stride", type=int, default=1, help="video: analyse every Nth frame (default 1)")
    ap.add_argument("--frame-stride", type=int, default=1, help="tracker: MediaPipe every Nth analysed frame")
    args = ap.parse_args(list(argv) if argv is not None else None)

    tracker = PoseTracker(PoseConfig(frame_stride=args.frame_stride))
    detector = PostureAnomalyDetector(PostureConfig())

    rows = _rows_from_jsonl(args.jsonl) if args.jsonl else _rows_from_video(args.video, max(1, args.stride))

    seen = detected = 0
    postures: Counter[str] = Counter()
    flags: Counter[str] = Counter()
    onsets = 0
    jitters: list[float] = []
    stabilities: list[float] = []
    last = None
    out = args.out.open("w", encoding="utf-8") if args.out else None
    try:
        for t, index, landmarks, _recorded in rows:
            seen += 1
            result = tracker.update_landmarks(landmarks, t, index)
            anomaly = detector.update(
                t,
                posture=result.posture,
                score=result.posture_score,
                stability=result.stability,
                face_visibility=result.face_visibility,
                detected=result.detected,
                jitter=result.jitter,
                stale=result.stale,
            )
            if result.detected:
                detected += 1
                postures[result.posture] += 1
                jitters.append(result.jitter)
                stabilities.append(result.stability)
            for name, on in anomaly.flags.items():
                if on:
                    flags[name] += 1
            if anomaly.onset:
                onsets += 1
            last = (result, anomaly)
            if out is not None:
                rec = {
                    "timestamp": round(t, 3),
                    "frame_index": index,
                    "pose": result.to_telemetry(),
                    "contract": result.to_contract(anomaly),
                }
                out.write(json.dumps(rec, separators=(",", ":")) + "\n")
    finally:
        if out is not None:
            out.close()
        tracker.close()

    def mean(values: list[float]) -> float:
        return sum(values) / len(values) if values else 0.0

    print(f"frames          : {seen} ({detected} with pose = {100.0 * detected / max(1, seen):.1f}%)")
    backend = last[0].backend if last is not None else tracker.backend
    print(f"backend         : {backend}" + (f" ({tracker.error})" if tracker.error else ""))
    print(f"jitter (median) : {sorted(jitters)[len(jitters) // 2] if jitters else 0.0:.5f} torso lengths/frame")
    print(f"stability mean  : {mean(stabilities):.3f}  min {min(stabilities) if stabilities else 0.0:.3f}")
    print("postures        : " + (", ".join(f"{k}={v}" for k, v in postures.most_common()) or "none"))
    active = [f"{k}={v}" for k, v in flags.items() if v]
    print("flags fired     : " + (", ".join(active) or "none"))
    print(f"clinical onsets : {onsets}")
    if last is not None:
        result, anomaly = last
        print(f"last posture    : {result.posture} (score {result.posture_score:.2f})")
        print(f"last stress part: {anomaly.component:.2f}, movement {anomaly.movement_status}")
    if not seen:
        print("no landmarks found in input", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
