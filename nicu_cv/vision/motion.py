"""Chest motion extraction: dense optical flow, frame difference or PyFlow.

The ROI is downscaled, converted to gray and compared with the previous frame.
A soft central ellipse mask weights the average, because the chest edge moves
more than the centre and because a rectified flow field doubles the breathing
rate at the 2nd harmonic.
"""

from __future__ import annotations

import math

import cv2
import numpy as np

from .config import MotionConfig
from .roi import ROI

__all__ = ["MotionExtractor"]


class MotionExtractor:
    def __init__(self, cfg: MotionConfig | None = None) -> None:
        self.cfg = cfg or MotionConfig()
        self._prev: np.ndarray | None = None
        self._prev_roi: ROI | None = None
        self._mask: np.ndarray | None = None
        self._mask_key: tuple[int, int] | None = None
        self.last_valid = False

    def reset(self) -> None:
        self._prev = None
        self._prev_roi = None
        #: False when the last sample was not a real measurement (no crop, first
        #: frame after a reset, ROI jump, non-finite value). Read by the pipeline
        #: so a missing sample is never treated as "no chest motion".
        self.last_valid = False

    def update(self, frame_bgr: np.ndarray, roi: ROI) -> float:
        crop = self._crop(frame_bgr, roi)
        if crop is None:
            self.reset()
            self.last_valid = False
            return 0.0
        small = self._resize(crop)
        gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY) if small.ndim == 3 else small

        prev_roi = self._prev_roi
        jump = 0.0
        if prev_roi is not None:
            cx, cy = roi.x + roi.w / 2, roi.y + roi.h / 2
            px, py = prev_roi.x + prev_roi.w / 2, prev_roi.y + prev_roi.h / 2
            jump = max(abs(cx - px) / max(1.0, roi.w), abs(cy - py) / max(1.0, roi.h))

        value = 0.0
        measured = False
        if self._prev is not None and prev_roi is not None and self._prev.shape == gray.shape and jump <= self.cfg.reset_jump:
            value = self._motion(self._prev, gray)
            measured = True

        self._prev = gray
        self._prev_roi = roi
        self.last_valid = measured and math.isfinite(value)
        return value if math.isfinite(value) else 0.0

    @staticmethod
    def _crop(frame: np.ndarray, roi: ROI) -> np.ndarray | None:
        if frame is None or getattr(frame, "ndim", 0) < 2:
            return None
        h, w = frame.shape[:2]
        x0, y0 = max(0, roi.x), max(0, roi.y)
        x1, y1 = min(w, roi.x + roi.w), min(h, roi.y + roi.h)
        if x1 - x0 < 8 or y1 - y0 < 8:
            return None
        return frame[y0:y1, x0:x1]

    def _resize(self, crop: np.ndarray) -> np.ndarray:
        target_w = max(32, int(self.cfg.width))
        scale = target_w / crop.shape[1]
        target_h = max(24, int(round(crop.shape[0] * scale)))
        return cv2.resize(crop, (target_w, target_h), interpolation=cv2.INTER_AREA)

    def _weights(self, shape: tuple[int, int]) -> np.ndarray:
        key = (shape[1], shape[0])
        if self._mask is not None and self._mask_key == key:
            return self._mask
        h, w = shape
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        nx = (xx - (w - 1) / 2.0) / max(1e-3, w / 2.0)
        ny = (yy - (h - 1) / 2.0) / max(1e-3, h / 2.0)
        r2 = nx * nx + ny * ny
        weights = np.clip(1.0 - r2, 0.0, 1.0) ** float(self.cfg.mask_power)
        total = float(weights.sum())
        weights = weights / total if total > 0 else np.full_like(weights, 1.0 / weights.size)
        self._mask = weights
        self._mask_key = key
        return weights

    def _motion(self, prev: np.ndarray, cur: np.ndarray) -> float:
        method = (self.cfg.method or "flow").lower()
        if method == "pyflow":
            raise RuntimeError("pyflow backend is not bundled in this checkout; use --motion flow or diff")
        if method == "diff":
            diff = cv2.absdiff(prev, cur).astype(np.float32) / 255.0
            weights = self._weights(diff.shape) if self.cfg.core_mask else None
            return float(diff.mean() if weights is None else float((diff * weights).sum()))
        if method != "flow":
            raise ValueError(f"unknown motion method: {self.cfg.method}")

        flow = cv2.calcOpticalFlowFarneback(
            prev, cur, None,
            pyr_scale=0.5, levels=3, winsize=15,
            iterations=3, poly_n=5, poly_sigma=1.2, flags=0,
        )
        mag = cv2.magnitude(flow[..., 0], flow[..., 1])
        # Normalise by the ROI width so the value does not depend on camera scale.
        scale = 1.0 / max(1, cur.shape[1])
        if self.cfg.core_mask:
            weights = self._weights(mag.shape)
            return float((mag * weights).sum()) * scale
        return float(mag.mean()) * scale
