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

__all__ = ["FrameResult", "Pipeline", "SourceError", "VideoSource"]


class SourceError(RuntimeError):
    """The input video/camera is missing, unreadable or yields no frames."""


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
    # Integration fields (contract v2). Defaults keep old callers working.
    tracking_state: str = "fallback_roi"
    motion_valid: bool = True
    signal_age_s: float = 0.0
    warmup_s: float = 8.0
    test_fixture_active: bool = False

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
        if not self.is_camera:
            from pathlib import Path

            p = Path(str(self.path))
            if not p.is_file():
                raise SourceError(f"input video not found: {self.path}")
        cap = cv2.VideoCapture(int(self.path) if self.is_camera else str(self.path))
        if not cap.isOpened():
            raise SourceError(f"cannot open video source: {self.path}")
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
                if not ok and index == 0 and not self.is_camera:
                    raise SourceError(f"video has no readable frames: {self.path}")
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
    #: Signal gaps longer than this restart respiration warm-up, so a gap is
    #: never counted as "seconds since last breath" (no false pause alert).
    SIGNAL_LOSS_RESET_S = 1.0

    def __init__(self, cfg: Config | None = None, motion_fixture: object | None = None) -> None:
        self.cfg = cfg or Config()
        self.motion_fixture = motion_fixture
        self.pose = PoseTracker(self.cfg.pose)
        self.roi = ROIEstimator(self.cfg.roi)
        self.motion = MotionExtractor(self.cfg.motion)
        self.respiration = RespirationEstimator(self.cfg.respiration)
        self.anomaly = AnomalyDetector(self.cfg.anomaly, self.cfg.pose.posture)
        self.motion_history: deque[float] = deque(maxlen=6000)
        self._init_signal_state()

    def _init_signal_state(self) -> None:
        self._ever_pose = False
        self._invalid_since: float | None = None
        self._signal_start: float | None = None
        self._last_resp = RespirationState()

    def reset(self) -> None:
        self.pose.reset()
        self.roi.reset()
        self.motion.reset()
        self.respiration.reset()
        self.anomaly = AnomalyDetector(self.cfg.anomaly, self.cfg.pose.posture)
        self.motion_history.clear()
        self._init_signal_state()

    def close(self) -> None:
        self.pose.close()

    def process(self, frame_bgr: object, timestamp_s: float, frame_index: int, source: str = "bridge", fps: float = 30.0) -> FrameResult:
        pose_result = self.pose.update_bgr(frame_bgr, timestamp_s, frame_index)
        roi, roi_mode = self.roi.update(pose_result, frame_bgr.shape)  # type: ignore[attr-defined]
        motion = self.motion.update(frame_bgr, roi)  # type: ignore[arg-type]
        motion_valid = bool(getattr(self.motion, "last_valid", True))

        # Tracking state: a fixed fallback ROI is a valid (documented) mode when
        # pose never locked on; once pose has been seen, losing it means the ROI
        # is no longer on the infant, so the motion signal is not trusted.
        if roi_mode == "pose":
            self._ever_pose = True
            tracking = "pose"
        elif self._ever_pose:
            tracking = "lost"
        else:
            tracking = "fallback_roi"

        fixture_active = False
        if self.motion_fixture is not None and motion_valid:
            fixture_active = bool(self.motion_fixture.active(timestamp_s))  # type: ignore[attr-defined]
            motion = float(self.motion_fixture.apply(timestamp_s, motion))  # type: ignore[attr-defined]

        signal_ok = motion_valid and tracking != "lost"
        if signal_ok:
            if self._invalid_since is not None and (timestamp_s - self._invalid_since) > self.SIGNAL_LOSS_RESET_S:
                # Long gap: restart the estimator so the gap is not a "pause".
                self.respiration.reset()
                self._signal_start = None
            self._invalid_since = None
            if self._signal_start is None:
                self._signal_start = timestamp_s
            self.motion_history.append(motion)
            respiration = self.respiration.update(timestamp_s, motion)
            self._last_resp = respiration
        else:
            if self._invalid_since is None:
                self._invalid_since = timestamp_s
            gap = timestamp_s - self._invalid_since
            if gap <= self.SIGNAL_LOSS_RESET_S and motion_valid is False and tracking != "lost":
                # One missing sample (first frame, ROI re-centre): hold the last
                # estimate instead of inventing a zero-motion sample.
                respiration = RespirationState(**{**self._last_resp.__dict__})
            else:
                respiration = RespirationState(motion_raw=0.0)  # rate None, gap None
        signal_age = 0.0 if self._signal_start is None else max(0.0, timestamp_s - self._signal_start)

        stress, alerts = self.anomaly.update(timestamp_s, respiration, pose_result, motion if signal_ok else float("nan"))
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
            tracking_state=tracking,
            motion_valid=motion_valid,
            signal_age_s=signal_age,
            warmup_s=self.cfg.respiration.window_s,
            test_fixture_active=fixture_active,
        )

    def run(self, source: VideoSource) -> Iterator[FrameResult]:
        for frame, t, index in source.frames():
            yield self.process(frame, t, index, source.label, source.fps)
