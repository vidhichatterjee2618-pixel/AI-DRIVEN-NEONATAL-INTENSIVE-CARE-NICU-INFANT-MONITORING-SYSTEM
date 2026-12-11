"""Pipeline configuration.

Every stage has its own small dataclass. ``Config`` accepts plain dicts too, so
``Config(**json.loads(path))`` works from the bridge.
"""

from __future__ import annotations

from dataclasses import dataclass, field, fields
from typing import Any

from .pose import PoseConfig
from .posture import PostureConfig

__all__ = [
    "Config",
    "MotionConfig",
    "ROIConfig",
    "RespirationConfig",
    "AnomalyConfig",
    "StreamConfig",
]


def _coerce(cls: type, value: Any) -> Any:
    """Build ``cls`` from a dict/instance; fall back to defaults."""
    if isinstance(value, cls):
        return value
    if isinstance(value, dict):
        known = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in value.items() if k in known})
    return cls()


@dataclass
class ROIConfig:
    # Fallback chest box, as fractions of frame width/height.
    x: float = 0.385
    y: float = 0.33
    w: float = 0.23
    h: float = 0.22
    # Pose-derived box, relative to the shoulder width and torso.
    width_scale: float = 1.30
    height_scale: float = 1.10
    chest_offset: float = 0.30  # 0 = shoulders, 1 = hips
    ema: float = 0.25
    min_px: int = 24


@dataclass
class MotionConfig:
    method: str = "flow"  # flow | diff | pyflow
    width: int = 192  # ROI is resized to this width before analysis
    core_mask: bool = True
    mask_power: float = 1.5
    reset_jump: float = 0.5  # ROI centre jump (fraction of size) resets flow


@dataclass
class RespirationConfig:
    window_s: float = 8.0
    min_window_s: float = 4.0
    baseline_s: float = 45.0
    band_low_hz: float = 0.30
    band_high_hz: float = 1.50
    order: int = 2
    detrend_s: float = 1.5
    peak_distance_s: float = 0.35
    gate_ratio: float = 0.55  # × held breathing amplitude (p90 of |filtered|)
    rr_min: float = 18.0
    rr_max: float = 90.0
    min_confidence: float = 0.05
    no_rate_after_gap_s: float = 4.0  # no rate estimate while the chest is quiet


@dataclass
class AnomalyConfig:
    apnea_s: float = 20.0
    motion_silence_s: float = 5.0
    motion_silence_ratio: float = 0.25
    rr_low: float = 20.0
    rr_high: float = 80.0
    variability_window_s: float = 15.0
    variability_norm: float = 15.0
    w_breath: float = 0.45
    w_variability: float = 0.25
    w_posture: float = 0.30
    band_elevated: float = 0.12
    band_critical: float = 0.45
    alert_cooldown_s: float = 30.0


@dataclass
class StreamConfig:
    emit_every_n_frames: int = 1


@dataclass
class Config:
    pose: PoseConfig = field(default_factory=PoseConfig)
    roi: ROIConfig = field(default_factory=ROIConfig)
    motion: MotionConfig = field(default_factory=MotionConfig)
    respiration: RespirationConfig = field(default_factory=RespirationConfig)
    anomaly: AnomalyConfig = field(default_factory=AnomalyConfig)
    stream: StreamConfig = field(default_factory=StreamConfig)

    def __post_init__(self) -> None:
        self.pose = _coerce(PoseConfig, self.pose)
        if not isinstance(self.pose.posture, PostureConfig):
            self.pose.posture = _coerce(PostureConfig, self.pose.posture)
        self.roi = _coerce(ROIConfig, self.roi)
        self.motion = _coerce(MotionConfig, self.motion)
        self.respiration = _coerce(RespirationConfig, self.respiration)
        self.anomaly = _coerce(AnomalyConfig, self.anomaly)
        self.stream = _coerce(StreamConfig, self.stream)
