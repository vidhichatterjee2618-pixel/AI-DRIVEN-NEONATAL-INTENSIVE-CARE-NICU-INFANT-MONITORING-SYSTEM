"""Pose tracking with MediaPipe PoseLandmarker and keypoint stabilisation.

What this module guarantees
---------------------------
* **Import-safe.** MediaPipe, OpenCV and NumPy are imported lazily. A machine
  without them gets ``backend == "unavailable"`` and every call returns a clean
  "not detected" result instead of an exception.
* **No silent crashes at runtime.** Detector errors, short/invalid frames,
  non-monotonic timestamps and NaN keypoints are handled; the last good pose is
  held for ``max_hold_s`` and then reported as not detected.
* **Stable keypoints.** Each landmark passes a One-Euro filter (low jitter when
  still, low lag when moving). Whole frames that jump more than
  ``max_speed_torso`` torso lengths are rejected as glitches.
* **One schema.** :meth:`PoseResult.to_telemetry` writes exactly the pose block
  used by the telemetry JSONL and the dashboard; :meth:`PoseResult.to_contract`
  writes the pose/vitals/meta block in ``contract_sample.json``. Both are JSON
  safe (finite floats, plain lists, no NumPy types).

Usage (inside the pipeline)::

    tracker = PoseTracker(cfg.pose, model_path=cfg.pose.model_path)
    result = tracker.update(frame_rgb, timestamp_s, frame_index=n)
    rec["pose"] = result.to_telemetry()
    rec["contract"] = result.to_contract(anomaly)

The caller owns the frame format: ``update`` takes an RGB ``H x W x 3`` array.
:meth:`PoseTracker.update_bgr` converts a BGR frame when OpenCV is installed.

Limits (state these in the report)
----------------------------------
* MediaPipe Pose is trained on adults. Infant accuracy is not established. Its
  output is smoothed and gated here, but it is still an adult model.
* Posture labels are geometric heuristics with a confidence score. They are not
  a clinical assessment. ``prone`` means "face landmarks are hidden", not "the
  airway is obstructed".
* No medical alarm logic lives here. A clinical flag is a prompt to look at the
  infant, not a diagnosis.
"""

from __future__ import annotations

import math
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping, Sequence

from .posture import UNKNOWN, PostureAnomaly, PostureConfig, classify_posture

__all__ = [
    "LANDMARK_NAMES",
    "FACE_LANDMARK_NAMES",
    "OneEuroFilter",
    "PoseConfig",
    "PoseResult",
    "PoseTracker",
]

#: The 19 landmarks written to telemetry (the dashboard only needs these).
LANDMARK_NAMES: tuple[str, ...] = (
    "nose",
    "left_eye",
    "right_eye",
    "left_ear",
    "right_ear",
    "mouth_left",
    "mouth_right",
    "left_shoulder",
    "right_shoulder",
    "left_elbow",
    "right_elbow",
    "left_wrist",
    "right_wrist",
    "left_hip",
    "right_hip",
    "left_knee",
    "right_knee",
    "left_ankle",
    "right_ankle",
)

FACE_LANDMARK_NAMES: tuple[str, ...] = (
    "nose",
    "left_eye",
    "right_eye",
    "left_ear",
    "right_ear",
    "mouth_left",
    "mouth_right",
)

#: MediaPipe indexes for the landmarks above (same order).
_MEDIAPIPE_INDEX: dict[str, int] = dict(zip(LANDMARK_NAMES, (0, 2, 5, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 23, 24, 25, 26, 27, 28)))

_REQUIRED = ("left_shoulder", "right_shoulder", "left_hip", "right_hip")

# Default model location, relative to the repository root (vision/..).
DEFAULT_MODEL = Path(__file__).resolve().parent.parent / "models" / "pose_landmarker_lite.task"

Point = tuple[float, float, float]


def _clip(value: float, lo: float, hi: float) -> float:
    return lo if value < lo else hi if value > hi else value


def _num(value: Any, default: float = 0.0) -> float:
    """Float or ``default``. Rejects None, NaN, inf and non-numbers."""
    if value is None:
        return default
    try:
        out = float(value)
    except (TypeError, ValueError):
        return default
    return out if math.isfinite(out) else default


def _dist(a: Point, b: Point) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _mean(values: Sequence[float]) -> float:
    return sum(values) / len(values) if values else 0.0


class OneEuroFilter:
    """1-Euro filter for one scalar signal.

    ``min_cutoff`` sets the smoothing at rest; ``beta`` sets how fast it opens up
    when the signal moves. This is the standard trade-off control for noisy
    landmarks: heavy smoothing of jitter without the lag of a fixed EMA.
    """

    def __init__(self, min_cutoff: float = 1.2, beta: float = 0.35, d_cutoff: float = 1.0) -> None:
        self.min_cutoff = max(1e-3, float(min_cutoff))
        self.beta = max(0.0, float(beta))
        self.d_cutoff = max(1e-3, float(d_cutoff))
        self._y: float | None = None
        self._dy: float | None = None
        self._t: float | None = None

    @staticmethod
    def _alpha(cutoff: float, dt: float) -> float:
        tau = 1.0 / (2.0 * math.pi * cutoff)
        return 1.0 / (1.0 + tau / max(1e-6, dt))

    @property
    def value(self) -> float | None:
        return self._y

    def filter(self, x: float, t: float) -> float:
        x = _num(x)
        t = _num(t, self._t if self._t is not None else 0.0)
        dt = 1.0 / 30.0 if self._t is None else t - self._t
        if not math.isfinite(dt) or dt <= 0.0:
            dt = 1.0 / 30.0
        if self._y is None:
            self._y = x
            self._dy = 0.0
            self._t = t
            return x

        dx = (x - self._y) / dt
        a_d = self._alpha(self.d_cutoff, dt)
        self._dy = dx if self._dy is None else a_d * dx + (1.0 - a_d) * self._dy
        cutoff = self.min_cutoff + self.beta * abs(self._dy)
        a = self._alpha(cutoff, dt)
        self._y = a * x + (1.0 - a) * self._y
        self._t = t
        return self._y


@dataclass
class PoseConfig:
    """Pose tracker settings. Every value has a safe default."""

    model_path: str | None = None
    frame_stride: int = 3
    min_detection_confidence: float = 0.4
    min_tracking_confidence: float = 0.4
    min_presence: float = 0.3
    min_visibility: float = 0.35
    smooth_min_cutoff: float = 1.2
    smooth_beta: float = 0.35
    smooth_d_cutoff: float = 1.0
    max_hold_s: float = 1.0
    max_speed_torso: float = 0.35
    min_torso_len: float = 0.02
    max_torso_len: float = 0.95
    posture: PostureConfig = field(default_factory=PostureConfig)


@dataclass
class PoseResult:
    """One frame of pose output. All floats are finite, all dicts are plain."""

    detected: bool = False
    stale: bool = False
    backend: str = "unavailable"
    error: str | None = None
    frame_index: int = 0
    timestamp: float = 0.0
    landmarks: dict[str, list[float]] = field(default_factory=dict)
    mean_visibility: float = 0.0
    face_visibility: float = 0.0
    posture: str = UNKNOWN
    posture_score: float = 0.0
    torso_angle_deg: float | None = None
    shoulder_width_norm: float | None = None
    shoulder_tilt_deg: float | None = None
    shoulder_position: list[float] | None = None
    hip_position: list[float] | None = None
    jitter: float = 0.0
    stability: float = 0.0
    rejected_frames: int = 0

    # -- serialisation ---------------------------------------------------
    def to_telemetry(self) -> dict:
        """Pose block of the telemetry record (extra keys are additive)."""
        if not self.detected:
            return {
                "detected": False,
                "mean_visibility": 0.0,
                "landmarks": {},
                "posture": UNKNOWN,
                "posture_score": 0.0,
                "torso_angle_deg": None,
                "shoulder_width_norm": None,
                "jitter": 0.0,
                "stability": 0.0,
                "stale": bool(self.stale),
            }
        return {
            "detected": True,
            "mean_visibility": round(_clip(self.mean_visibility, 0.0, 1.0), 4),
            "landmarks": {k: [round(c, 4) for c in v] for k, v in self.landmarks.items()},
            "posture": self.posture,
            "posture_score": round(_clip(self.posture_score, 0.0, 1.0), 4),
            "torso_angle_deg": None if self.torso_angle_deg is None else round(self.torso_angle_deg, 2),
            "shoulder_width_norm": None if self.shoulder_width_norm is None else round(self.shoulder_width_norm, 4),
            "jitter": round(max(0.0, self.jitter), 5),
            "stability": round(_clip(self.stability, 0.0, 1.0), 4),
            "stale": bool(self.stale),
        }

    def to_contract(self, anomaly: PostureAnomaly | None = None) -> dict:
        """``pose`` / ``vitals`` / ``meta`` block, as in ``contract_sample.json``."""
        detected = bool(self.detected)
        irregular = bool(anomaly.irregular) if anomaly is not None else False
        movement = anomaly.movement_status if anomaly is not None else "normal"
        return {
            "pose": {
                "shoulder_position": list(self.shoulder_position) if detected and self.shoulder_position else None,
                "hip_position": list(self.hip_position) if detected and self.hip_position else None,
                "orientation": self.posture if detected and self.posture != UNKNOWN else None,
            },
            "vitals": {
                "posture": None if not detected else ("irregular" if irregular else "normal"),
                "movement_status": movement,
            },
            "meta": {
                "detected": 1.0 if detected else 0.0,
                "posture_score": round(_clip(self.posture_score, 0.0, 1.0), 4),
                "torso_angle_deg": None if self.torso_angle_deg is None else round(self.torso_angle_deg, 2),
                "mean_visibility": round(_clip(self.mean_visibility, 0.0, 1.0), 4),
                "jitter": round(max(0.0, self.jitter), 5),
                "frame_index": float(self.frame_index),
            },
        }


def _build_mediapipe_landmarker(cfg: PoseConfig, model_path: str) -> Any:
    """Create a PoseLandmarker. Kept separate so tests can stub it."""
    from mediapipe.tasks import python as mp_python
    from mediapipe.tasks.python import vision as mp_vision

    options = mp_vision.PoseLandmarkerOptions(
        base_options=mp_python.BaseOptions(model_asset_path=model_path),
        running_mode=mp_vision.RunningMode.VIDEO,
        num_poses=1,
        min_pose_detection_confidence=float(cfg.min_detection_confidence),
        min_pose_presence_confidence=float(cfg.min_presence),
        min_tracking_confidence=float(cfg.min_tracking_confidence),
    )
    return mp_vision.PoseLandmarker.create_from_options(options)


class PoseTracker:
    """Throttled MediaPipe pose with stabilisation, gating and posture output.

    ``update`` is safe to call every frame. The detector runs once per
    ``frame_stride`` frames; other calls reuse the latest stabilised pose.
    """

    def __init__(self, config: PoseConfig | Mapping[str, Any] | None = None, **overrides: Any) -> None:
        self.cfg = self._coerce_config(config, overrides)
        self._filters: dict[tuple[str, int], OneEuroFilter] = {}
        self._stable: dict[str, Point] = {}
        self._vis: dict[str, float] = {}
        self._prev_stable: dict[str, Point] | None = None
        self._last_good_t: float | None = None
        self._last_attempt_failed = True
        self._tick = 0
        self._ts_ms = 0
        self._frame_index = -1
        self._jitter_ema: float | None = None
        self._rejected = 0
        self._landmarker: Any = None
        self._backend = "unavailable"
        self._error: str | None = None
        self._tried_init = False

    # -- setup -----------------------------------------------------------
    @staticmethod
    def _coerce_config(config: PoseConfig | Mapping[str, Any] | None, overrides: Mapping[str, Any]) -> PoseConfig:
        if isinstance(config, Mapping):
            base: dict[str, Any] = dict(config)
        elif isinstance(config, PoseConfig):
            base = dict(config.__dict__)
        elif config is None:
            base = {}
        else:  # plain config namespace, e.g. cfg.pose
            base = {k: getattr(config, k) for k in PoseConfig.__dataclass_fields__ if hasattr(config, k)}

        posture = base.get("posture")
        if isinstance(posture, Mapping):
            known_posture = set(PostureConfig.__dataclass_fields__)
            base["posture"] = PostureConfig(**{k: v for k, v in posture.items() if k in known_posture})
        elif not isinstance(posture, PostureConfig):
            base["posture"] = PostureConfig()

        known = set(PoseConfig.__dataclass_fields__)
        base = {k: v for k, v in base.items() if k in known}
        base.update({k: v for k, v in overrides.items() if k in known})
        return PoseConfig(**base)

    @property
    def backend(self) -> str:
        self._ensure_landmarker()
        return self._backend

    @property
    def error(self) -> str | None:
        self._ensure_landmarker()
        return self._error

    def _model_path(self) -> str | None:
        """Explicit path wins. Never fall back to the default silently."""
        explicit = self.cfg.model_path or os.environ.get("NICU_POSE_MODEL")
        if explicit:
            return explicit if Path(explicit).is_file() else None
        return str(DEFAULT_MODEL) if DEFAULT_MODEL.is_file() else None

    def _ensure_landmarker(self) -> None:
        if self._tried_init:
            return
        self._tried_init = True
        path = self._model_path()
        if path is None:
            self._backend = "unavailable"
            explicit = self.cfg.model_path or os.environ.get("NICU_POSE_MODEL")
            self._error = (
                f"pose model not found: {explicit}" if explicit
                else "pose model not found (set pose.model_path or NICU_POSE_MODEL)"
            )
            return
        try:
            self._landmarker = _build_mediapipe_landmarker(self.cfg, path)
            self._backend = "mediapipe"
            self._error = None
        except Exception as exc:  # ImportError, OSError, missing native libs, bad model
            self._landmarker = None
            self._backend = "unavailable"
            self._error = f"{type(exc).__name__}: {exc}"

    def close(self) -> None:
        marker, self._landmarker = self._landmarker, None
        self._backend = "unavailable"
        self._tried_init = False
        close = getattr(marker, "close", None)
        if callable(close):
            try:
                close()
            except Exception:
                pass

    def reset(self) -> None:
        """Clear all temporal state (new video / subject)."""
        self._filters.clear()
        self._stable.clear()
        self._vis.clear()
        self._prev_stable = None
        self._last_good_t = None
        self._last_attempt_failed = True
        self._tick = 0
        # _ts_ms is intentionally NOT reset: MediaPipe VIDEO mode requires a
        # strictly increasing timestamp for the lifetime of the landmarker.
        self._frame_index = -1
        self._jitter_ema = None
        self._rejected = 0

    # -- detection -------------------------------------------------------
    def _make_image(self, arr: Any) -> Any:
        """Wrap an RGB array for the landmarker. Override to inject a stub."""
        import mediapipe as mp

        return mp.Image(image_format=mp.ImageFormat.SRGB, data=arr)

    def _detect(self, frame_rgb: Any, t: float) -> dict[str, tuple[Point, float]] | None:
        """Run MediaPipe once. Returns name -> ((x, y, z), visibility) or None."""
        if self._landmarker is None:
            return None

        import numpy as np

        arr = np.asarray(frame_rgb)
        if arr.ndim != 3 or arr.shape[0] < 8 or arr.shape[1] < 8 or arr.shape[2] < 3:
            self._error = f"bad frame shape {getattr(arr, 'shape', None)}"
            return None
        if arr.shape[2] > 3:
            arr = arr[:, :, :3]  # drop alpha
        if arr.dtype != np.uint8:
            arr = np.clip(arr, 0, 255).astype(np.uint8)
        if not arr.flags["C_CONTIGUOUS"]:
            arr = np.ascontiguousarray(arr)

        ts_ms = max(self._ts_ms + 1, int(round(t * 1000.0)))
        self._ts_ms = ts_ms
        image = self._make_image(arr)
        try:
            result = self._landmarker.detect_for_video(image, ts_ms)
        except Exception as exc:
            self._error = f"detect failed: {type(exc).__name__}: {exc}"
            return None

        self._error = None
        poses = getattr(result, "pose_landmarks", None) or []
        if not poses:
            return None
        landmarks = poses[0]

        out: dict[str, tuple[Point, float]] = {}
        for name, index in _MEDIAPIPE_INDEX.items():
            if index >= len(landmarks):
                continue
            lm = landmarks[index]
            x, y, z = _num(getattr(lm, "x", None)), _num(getattr(lm, "y", None)), _num(getattr(lm, "z", None))
            vis = _clip(_num(getattr(lm, "visibility", 1.0), 1.0), 0.0, 1.0)
            presence = _clip(_num(getattr(lm, "presence", 1.0), 1.0), 0.0, 1.0)
            if not (-0.5 <= x <= 1.5 and -0.5 <= y <= 1.5):
                continue
            out[name] = ((x, y, z), vis * presence)
        return out

    @staticmethod
    def _midpoint(a: Point, b: Point) -> Point:
        return ((a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0, (a[2] + b[2]) / 2.0)

    def _torso(self, points: Mapping[str, Point]) -> tuple[Point, Point, float]:
        shoulders = self._midpoint(points["left_shoulder"], points["right_shoulder"])
        hips = self._midpoint(points["left_hip"], points["right_hip"])
        return shoulders, hips, _dist(shoulders, hips)

    def _accept(self, raw: Mapping[str, tuple[Point, float]]) -> bool:
        """Reject degenerate or physically impossible frames (glitches)."""
        points = {k: v[0] for k, v in raw.items()}
        if any(k not in points for k in _REQUIRED):
            return False
        shoulders, hips, torso = self._torso(points)
        if not (self.cfg.min_torso_len <= torso <= self.cfg.max_torso_len):
            return False
        if self._stable:
            try:
                prev_sh, prev_hip, prev_torso = self._torso(self._stable)
            except KeyError:
                return True
            scale = prev_torso if prev_torso > 1e-6 else torso
            jump = max(_dist(shoulders, prev_sh), _dist(hips, prev_hip))
            if jump > self.cfg.max_speed_torso * scale:
                return False
        return True

    def _smooth(self, raw: Mapping[str, tuple[Point, float]], t: float) -> dict[str, Point]:
        # Update the filters for every landmark seen; keep last value otherwise.
        for name, (point, vis) in raw.items():
            if vis < self.cfg.min_visibility:
                continue  # do not let a low-confidence point drag the filter
            for axis, value in enumerate(point):
                key = (name, axis)
                f = self._filters.get(key)
                if f is None:
                    f = OneEuroFilter(self.cfg.smooth_min_cutoff, self.cfg.smooth_beta, self.cfg.smooth_d_cutoff)
                    self._filters[key] = f
                f.filter(value, t)
            self._vis[name] = vis
        # Include names seen for the first time on this frame (union with the
        # previous state), but only where all three axes have a value.
        names = set(self._stable) | set(raw)
        out: dict[str, Point] = {}
        for name in names:
            fx, fy, fz = self._filters.get((name, 0)), self._filters.get((name, 1)), self._filters.get((name, 2))
            if fx is None or fy is None or fz is None:
                continue
            out[name] = (
                _num(fx.value, 0.0),
                _num(fy.value, 0.0),
                _num(fz.value, 0.0),
            )
        return out

    def _update_jitter(self, stable: Mapping[str, Point]) -> None:
        if self._prev_stable is None:
            return
        common = [k for k in stable if k in self._prev_stable]
        if not common:
            return
        try:
            _, _, torso = self._torso(stable)
        except KeyError:
            return
        scale = torso if torso > 1e-6 else 1.0
        deltas = [_dist(stable[k], self._prev_stable[k]) / scale for k in common]  # type: ignore[index]
        # median is robust to a single landmark glitch
        deltas.sort()
        sample = deltas[len(deltas) // 2]
        a = 0.25
        self._jitter_ema = sample if self._jitter_ema is None else a * sample + (1 - a) * self._jitter_ema

    # -- main ------------------------------------------------------------
    def _next_frame(self, timestamp_s: float, frame_index: int | None) -> tuple[float, int]:
        t = max(0.0, _num(timestamp_s, 0.0))
        if frame_index is None:
            self._frame_index += 1
        else:
            self._frame_index = int(_num(frame_index, self._frame_index + 1))
        return t, self._frame_index

    def update(self, frame_rgb: Any, timestamp_s: float, frame_index: int | None = None) -> PoseResult:
        """Analyse one RGB frame. Never raises for bad input."""
        t, idx = self._next_frame(timestamp_s, frame_index)

        self._ensure_landmarker()
        run_detect = self._landmarker is not None and (self._tick % max(1, int(self.cfg.frame_stride)) == 0)
        self._tick += 1

        stale = False
        if run_detect:
            try:
                raw = self._detect(frame_rgb, t)
            except Exception as exc:  # missing native libs, decoder error, ...
                self._error = f"detect failed: {type(exc).__name__}: {exc}"
                raw = None
            if raw is None:
                self._last_attempt_failed = True
                stale = True
            elif not self._accept(raw):
                self._rejected += 1
                self._last_attempt_failed = True
                stale = True
            else:
                self._stable = self._smooth(raw, t)
                self._update_jitter(self._stable)
                self._prev_stable = dict(self._stable)
                self._last_good_t = t
                self._last_attempt_failed = False
        else:
            # Throttled or unavailable backend: reuse the last good pose.
            stale = self._last_attempt_failed or self._last_good_t is None

        return self._build_result(t, idx, stale=stale)

    def update_bgr(self, frame_bgr: Any, timestamp_s: float, frame_index: int | None = None) -> PoseResult:
        """Convenience wrapper: convert a BGR OpenCV frame to RGB first."""
        try:
            import cv2

            frame_rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        except Exception:
            frame_rgb = frame_bgr
        return self.update(frame_rgb, timestamp_s, frame_index)

    def update_landmarks(
        self,
        landmarks: Mapping[str, Sequence[float]],
        timestamp_s: float,
        frame_index: int | None = None,
        visibility: Mapping[str, float] | float | None = None,
    ) -> PoseResult:
        """Stabilise and classify recorded landmarks (no MediaPipe needed).

        Accepts the ``pose.landmarks`` dict from telemetry or ``mock_pose.jsonl``,
        so the stability + posture chain can be exercised offline.
        """
        t, idx = self._next_frame(timestamp_s, frame_index)

        raw: dict[str, tuple[Point, float]] = {}
        for name in LANDMARK_NAMES:
            value = landmarks.get(name) if hasattr(landmarks, "get") else None
            if not value:
                continue
            try:
                x, y = float(value[0]), float(value[1])
                z = float(value[2]) if len(value) > 2 else 0.0
            except (TypeError, ValueError, KeyError, IndexError):
                continue  # malformed landmark value: drop it, keep the frame
            if not (math.isfinite(x) and math.isfinite(y) and math.isfinite(z)):
                continue  # a NaN landmark must not become (0, 0, 0)
            if visibility is None:
                vis = 1.0
            elif isinstance(visibility, Mapping):
                vis = _clip(_num(visibility.get(name, 1.0), 1.0), 0.0, 1.0)
            else:
                vis = _clip(_num(visibility, 1.0), 0.0, 1.0)
            raw[name] = ((x, y, z), vis)

        if not raw:
            self._last_attempt_failed = True
            return PoseResult(
                detected=False,
                stale=True,
                backend="landmarks",
                error="no landmarks",
                frame_index=idx,
                timestamp=t,
                rejected_frames=self._rejected,
            )
        if not self._accept(raw):
            self._rejected += 1
            self._last_attempt_failed = True
            return self._build_result(t, idx, stale=True, backend="landmarks")

        self._backend = "landmarks"
        self._stable = self._smooth(raw, t)
        self._update_jitter(self._stable)
        self._prev_stable = dict(self._stable)
        self._last_good_t = t
        self._last_attempt_failed = False
        return self._build_result(t, idx, stale=False, backend="landmarks")

    # -- result ----------------------------------------------------------
    def _build_result(self, t: float, idx: int, *, stale: bool, backend: str | None = None) -> PoseResult:
        backend = backend or self._backend
        age = None if self._last_good_t is None else max(0.0, t - self._last_good_t)
        held = bool(self._stable) and age is not None and age <= max(0.0, self.cfg.max_hold_s)

        if not held:
            if age is not None and age > self.cfg.max_hold_s:
                self._prev_stable = None
                self._jitter_ema = None
            return PoseResult(
                detected=False,
                stale=True,
                backend=backend,
                error=self._error,
                frame_index=idx,
                timestamp=t,
                rejected_frames=self._rejected,
            )

        mean_vis = _mean([self._vis.get(k, 0.0) for k in _REQUIRED + FACE_LANDMARK_NAMES])
        face_vis = _mean([self._vis.get(k, 0.0) for k in FACE_LANDMARK_NAMES])
        try:
            shoulders, hips, _ = self._torso(self._stable)
        except KeyError:
            return PoseResult(
                detected=False,
                stale=True,
                backend=backend,
                error=self._error or "torso landmarks missing",
                frame_index=idx,
                timestamp=t,
                rejected_frames=self._rejected,
            )

        angle = math.degrees(math.atan2(abs(hips[0] - shoulders[0]), max(1e-6, abs(hips[1] - shoulders[1]))))
        tilt: float | None = None
        shoulder_width: float | None = None
        side_hint: str | None = None
        if "left_shoulder" in self._stable and "right_shoulder" in self._stable:
            ls, rs = self._stable["left_shoulder"], self._stable["right_shoulder"]
            tilt = math.degrees(math.atan2(abs(rs[1] - ls[1]), max(1e-6, abs(rs[0] - ls[0]))))
            shoulder_width = _dist(ls, rs)
            dz = ls[2] - rs[2]
            if dz < -self.cfg.posture.depth_side_margin:
                side_hint = "left"
            elif dz > self.cfg.posture.depth_side_margin:
                side_hint = "right"

        decision = classify_posture(
            detected=True,
            mean_visibility=mean_vis,
            face_visibility=face_vis,
            shoulder_tilt_deg=tilt,
            torso_angle_deg=angle,
            depth_side_hint=side_hint,
            cfg=self.cfg.posture,
        )

        jitter = _num(self._jitter_ema, 0.0)
        jitter_term = math.exp(-max(0.0, jitter) / 0.02)
        vis_term = _clip(mean_vis, 0.0, 1.0)
        stability = _clip((0.65 * jitter_term + 0.35 * vis_term) * (1.0 - 0.25 * bool(stale)), 0.0, 1.0)

        return PoseResult(
            detected=True,
            stale=bool(stale),
            backend=backend,
            error=self._error,
            frame_index=idx,
            timestamp=t,
            landmarks={k: [v[0], v[1], v[2]] for k, v in self._stable.items()},
            mean_visibility=mean_vis,
            face_visibility=face_vis,
            posture=decision.posture,
            posture_score=decision.score,
            torso_angle_deg=angle,
            shoulder_width_norm=shoulder_width,
            shoulder_tilt_deg=tilt,
            shoulder_position=[shoulders[0], shoulders[1]],
            hip_position=[hips[0], hips[1]],
            jitter=max(0.0, jitter),
            stability=stability,
            rejected_frames=self._rejected,
        )
