"""Chest region of interest from pose keypoints, with a fixed fallback box."""

from __future__ import annotations

from dataclasses import dataclass

from .config import ROIConfig

__all__ = ["ROI", "ROIEstimator"]


@dataclass(frozen=True)
class ROI:
    x: int
    y: int
    w: int
    h: int

    def as_dict(self) -> dict[str, int]:
        return {"x": self.x, "y": self.y, "w": self.w, "h": self.h}

    @property
    def area(self) -> int:
        return self.w * self.h


class ROIEstimator:
    """Smooth chest box. Falls back to a central box when pose is not usable."""

    def __init__(self, cfg: ROIConfig | None = None) -> None:
        self.cfg = cfg or ROIConfig()
        self._ema: tuple[float, float, float, float] | None = None
        self._last: ROI | None = None

    def reset(self) -> None:
        self._ema = None
        self._last = None

    def update(self, pose: object, frame_shape: tuple[int, int, int] | tuple[int, int]) -> tuple[ROI, str]:
        height, width = int(frame_shape[0]), int(frame_shape[1])
        box = self._from_pose(pose, width, height)
        if box is None:
            box = self._fallback(width, height)
            mode = "fallback"
            self._ema = None  # do not blend a stale pose box with the fallback
        else:
            mode = "pose"
        x, y, w, h = box
        if self.cfg.ema > 0 and self._ema is not None:
            a = self.cfg.ema
            x, y, w, h = (a * v + (1 - a) * p for v, p in zip(box, self._ema))
        self._ema = (x, y, w, h)
        roi = ROI(*(int(round(v)) for v in (x, y, w, h)))
        self._last = roi
        return roi, mode

    def _fallback(self, width: int, height: int) -> tuple[float, float, float, float]:
        c = self.cfg
        return (c.x * width, c.y * height, c.w * width, c.h * height)

    def _from_pose(self, pose: object, width: int, height: int) -> tuple[float, float, float, float] | None:
        if not getattr(pose, "detected", False):
            return None
        shoulders = getattr(pose, "shoulder_position", None)
        hips = getattr(pose, "hip_position", None)
        shoulder_width = getattr(pose, "shoulder_width_norm", None)
        if not shoulders or not hips or not shoulder_width or shoulder_width <= 0.01:
            return None
        c = self.cfg
        sx, sy = float(shoulders[0]), float(shoulders[1])
        hx, hy = float(hips[0]), float(hips[1])
        cx = (sx + hx) / 2.0
        cy = sy + c.chest_offset * (hy - sy)
        w = c.width_scale * float(shoulder_width)
        h = c.height_scale * float(shoulder_width)
        if w <= 0 or h <= 0:
            return None
        x = (cx - w / 2.0) * width
        y = (cy - h / 2.0) * height
        ww, hh = w * width, h * height
        if ww < c.min_px or hh < c.min_px:
            return None
        if ww > 0.8 * width or hh > 0.8 * height:
            return None
        # Clamp inside the frame; keep the size, move the box.
        x = min(max(0.0, x), width - ww)
        y = min(max(0.0, y), height - hh)
        return (x, y, ww, hh)
