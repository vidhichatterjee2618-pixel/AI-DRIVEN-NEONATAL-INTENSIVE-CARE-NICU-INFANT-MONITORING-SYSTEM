"""End-to-end frame pipeline: pose -> ROI -> motion -> respiration -> stress."""

from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass, field
from typing import Iterator

import cv2

from .anomaly import AnomalyDetector, StressState
from .config import Config
from .motion import MotionExtractor
from .pose import PoseResult, PoseTracker
from .respiration import RespirationEstimator, RespirationState
from .roi import ROI, ROIEstimator
from .schema import SCHEMA_VERSION

__all__ = ["FrameResult", "Pipeline", "VideoSource"]


@dataclass
class FrameResult:
    timestamp: float
    monotonic: float
    frame_index: int
    source: str
    fps: float
    roi: ROI
    roi_mode: str
    respiration: RespirationState
    pose_result: PoseResult
    stress: StressState
    alerts: list[dict] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "schema_version": SCHEMA_VERSION,
            "timestamp": round(self.timestamp, 3),
            "monotonic": round(self.monotonic, 3),
            "frame_index": int(self.frame_index),
            "source": self.source,
            "fps": round(float(self.fps), 2),
            "roi": self.roi.as_dict(),
            "roi_mode": self.roi_mode,
            "respiration": self.respiration.to_dict(),
            "pose": self.pose_result.to_telemetry(),
            "stress": self.stress.to_dict(),
            "alerts": list(self.alerts),
        }


class VideoSource:
    """A file or camera as a frame iterator. Loops a file when asked."""

    def __init__(
        self,
        path: str | int,
        label: str = "bridge",
        is_camera: bool = False,
        loop: bool = False,
        fps: float | None = None,
    ) -> None:
        self.path = path
        self.label = label
        self.is_camera = is_camera
        self.loop = loop
        self._fps = fps

    @property
    def fps(self) -> float:
        return self._fps or 30.0

    def _open(self) -> cv2.VideoCapture:
        cap = cv2.VideoCapture(int(self.path) if self.is_camera else str(self.path))
        if not cap.isOpened():
            raise SystemExit(f"cannot open video source: {self.path}")
        if self._fps is None:
            reported = cap.get(cv2.CAP_PROP_FPS)
            self._fps = reported if reported and reported > 1 else 30.0
        return cap

    def frames(self) -> Iterator[tuple[object, float, int]]:
        cap = self._open()
        total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        start = time.monotonic()
        index = 0
        try:
            while True:
                ok, frame = cap.read()
                if not ok:
                    if self.loop and not self.is_camera and index > 0 and total > 0:
                        cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                        continue
                    break
                t = (time.monotonic() - start) if self.is_camera else index / self.fps
                yield frame, t, index
                index += 1
        finally:
            cap.release()


class Pipeline:
    def __init__(self, cfg: Config | None = None) -> None:
        self.cfg = cfg or Config()
        self.pose = PoseTracker(self.cfg.pose)
        self.roi = ROIEstimator(self.cfg.roi)
        self.motion = MotionExtractor(self.cfg.motion)
        self.respiration = RespirationEstimator(self.cfg.respiration)
        self.anomaly = AnomalyDetector(self.cfg.anomaly, self.cfg.pose.posture)
        self.motion_history: deque[float] = deque(maxlen=6000)

    def reset(self) -> None:
        self.pose.reset()
        self.roi.reset()
        self.motion.reset()
        self.respiration.reset()
        self.anomaly = AnomalyDetector(self.cfg.anomaly, self.cfg.pose.posture)
        self.motion_history.clear()

    def close(self) -> None:
        self.pose.close()

    def process(self, frame_bgr: object, timestamp_s: float, frame_index: int, source: str = "bridge", fps: float = 30.0) -> FrameResult:
        pose_result = self.pose.update_bgr(frame_bgr, timestamp_s, frame_index)
        roi, roi_mode = self.roi.update(pose_result, frame_bgr.shape)  # type: ignore[attr-defined]
        motion = self.motion.update(frame_bgr, roi)  # type: ignore[arg-type]
        self.motion_history.append(motion)
        respiration = self.respiration.update(timestamp_s, motion)
        stress, alerts = self.anomaly.update(timestamp_s, respiration, pose_result, motion)
        return FrameResult(
            timestamp=time.time(),
            monotonic=timestamp_s,
            frame_index=frame_index,
            source=source,
            fps=fps,
            roi=roi,
            roi_mode=roi_mode,
            respiration=respiration,
            pose_result=pose_result,
            stress=stress,
            alerts=alerts,
        )

    def run(self, source: VideoSource) -> Iterator[FrameResult]:
        for frame, t, index in source.frames():
            yield self.process(frame, t, index, source.label, source.fps)
