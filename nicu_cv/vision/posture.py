"""Posture classification and rule-based posture anomalies.

Design notes
------------
The classifier is a *rule-based heuristic* on 2-D pose geometry. It is not a
clinical assessment and it does not try to be one:

* ``supine``  - face landmarks visible, shoulders roughly level.
* ``prone``   - face landmarks occluded while the torso is still in frame.
* ``*_lateral`` - shoulder line rolled beyond ``lateral_roll_deg``.
* ``unknown`` - pose missing, or the shoulders/hips are not usable.

Every decision carries a ``score`` in 0..1 so downstream code can ignore
low-confidence labels instead of acting on noise.

The anomaly detector is separate from the classifier on purpose. It adds time:
durations, hysteresis (enter/exit) and a cooldown, so a single noisy frame can
never raise or clear a flag. Clinical flags (``component``) are kept apart from
tracking-quality flags (``quality_component``); a lost pose must not look like
an infant in distress.

No third-party imports. No global state. Safe to call with out-of-order or
duplicate timestamps.
"""

from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass, field
from typing import Deque

__all__ = [
    "PostureConfig",
    "PostureDecision",
    "PostureAnomaly",
    "PostureAnomalyDetector",
    "classify_posture",
]

SUPINE = "supine"
PRONE = "prone"
LATERAL = "lateral"
LEFT_LATERAL = "left_lateral"
RIGHT_LATERAL = "right_lateral"
UNKNOWN = "unknown"
KNOWN_POSTURES = (SUPINE, PRONE, LEFT_LATERAL, RIGHT_LATERAL)


def _clamp(value: float, lo: float, hi: float) -> float:
    return lo if value < lo else hi if value > hi else value


def _finite(value: object, default: float = 0.0) -> float:
    """Return ``value`` as a finite float, else ``default`` (NaN/inf/None safe)."""
    try:
        out = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default
    return out if math.isfinite(out) else default


@dataclass(frozen=True)
class PostureConfig:
    """Thresholds. Defaults are tuned on synthetic landmarks, not on infants."""

    # Confidence gates
    lateral_roll_deg: float = 40.0
    face_occluded: float = 0.35
    face_visible: float = 0.55
    depth_side_margin: float = 0.02
    min_confident_score: float = 0.50

    # prone + face occluded (clinical flag)
    prone_occluded_enter_s: float = 8.0
    prone_occluded_exit_s: float = 3.0
    prone_occluded_cooldown_s: float = 30.0

    # repeated posture changes (clinical flag, restlessness)
    unrest_window_s: float = 60.0
    unrest_changes: int = 4
    unrest_exit_s: float = 20.0
    unrest_cooldown_s: float = 60.0

    # tracking quality (never a clinical flag)
    unstable_stability: float = 0.35
    unstable_enter_s: float = 5.0
    unstable_exit_s: float = 2.0
    pose_lost_enter_s: float = 10.0
    pose_lost_exit_s: float = 1.0

    # movement status
    movement_window_s: float = 20.0
    movement_changes: int = 2
    movement_elevated_jitter: float = 0.02


@dataclass(frozen=True)
class PostureDecision:
    posture: str
    score: float


def classify_posture(
    *,
    detected: bool,
    mean_visibility: float,
    face_visibility: float,
    shoulder_tilt_deg: float | None,
    torso_angle_deg: float | None,
    depth_side_hint: str | None = None,
    cfg: PostureConfig | None = None,
) -> PostureDecision:
    """Classify a posture from geometry. Pure function, no state.

    ``shoulder_tilt_deg`` is the angle of the shoulder line from horizontal
    (0 = level). ``depth_side_hint`` is ``"left"``/``"right"`` from the smaller
    MediaPipe z value (the side nearer the camera), or ``None`` if unclear.
    """
    cfg = cfg or PostureConfig()
    if not detected or shoulder_tilt_deg is None or torso_angle_deg is None:
        return PostureDecision(UNKNOWN, 0.0)

    roll = abs(_finite(shoulder_tilt_deg))
    vis = _clamp(_finite(mean_visibility), 0.0, 1.0)
    face = _clamp(_finite(face_visibility), 0.0, 1.0)

    if roll >= cfg.lateral_roll_deg:
        if depth_side_hint == "left":
            posture = LEFT_LATERAL
        elif depth_side_hint == "right":
            posture = RIGHT_LATERAL
        else:
            posture = LATERAL
        roll_conf = _clamp((roll - cfg.lateral_roll_deg) / 30.0, 0.0, 1.0)
        score = (0.5 + 0.35 * roll_conf) * (0.6 + 0.4 * vis)
        return PostureDecision(posture, _clamp(score, 0.0, 1.0))

    if face < cfg.face_occluded:
        # Face hidden while the body is still in view: best available cue for prone.
        score = 0.5 + 0.3 * _clamp((cfg.face_occluded - face) / cfg.face_occluded, 0.0, 1.0)
        score *= 0.6 + 0.4 * vis
        return PostureDecision(PRONE, _clamp(score, 0.0, 1.0))

    face_conf = _clamp((face - cfg.face_visible) / 0.35, 0.0, 1.0)
    score = (0.5 + 0.4 * face_conf) * (0.6 + 0.4 * vis)
    return PostureDecision(SUPINE, _clamp(score, 0.0, 1.0))


@dataclass
class PostureAnomaly:
    """Result of one anomaly update.

    ``component`` is the clinical posture contribution to the stress score.
    ``quality_component`` covers tracking problems and must not be presented as
    a clinical finding. ``onset`` is True only on the update where a clinical
    flag newly enters its latched state (use it to emit one alert).
    """

    component: float = 0.0
    quality_component: float = 0.0
    irregular: bool = False
    onset: bool = False
    flags: dict[str, bool] = field(default_factory=dict)
    reasons: list[str] = field(default_factory=list)
    severity: str = "info"
    movement_status: str = "normal"
    detail: dict[str, float | int] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "component": round(self.component, 4),
            "quality_component": round(self.quality_component, 4),
            "irregular": self.irregular,
            "onset": self.onset,
            "flags": dict(self.flags),
            "reasons": list(self.reasons),
            "severity": self.severity,
            "movement_status": self.movement_status,
            "detail": dict(self.detail),
        }


class _Latch:
    """Debounced boolean: ``enter_s`` on, ``exit_s`` off, ``cooldown_s`` alerts."""

    def __init__(self, enter_s: float, exit_s: float, cooldown_s: float = 0.0) -> None:
        self.enter_s = max(0.0, float(enter_s))
        self.exit_s = max(0.0, float(exit_s))
        self.cooldown_s = max(0.0, float(cooldown_s))
        self.on = False
        self._on_since: float | None = None
        self._off_since: float | None = None
        self._last_onset: float | None = None

    def update(self, t: float, condition: bool) -> tuple[bool, bool]:
        """Return ``(is_on, just_entered)``."""
        if condition:
            self._off_since = None  # a re-entry must not inherit an old exit timer
            if self._on_since is None:
                self._on_since = t
            if not self.on and (t - self._on_since) >= self.enter_s:
                self.on = True
                cool = self._last_onset is None or (t - self._last_onset) >= self.cooldown_s
                self._last_onset = t
                return True, cool
            return self.on, False

        self._on_since = None
        if not self.on:
            return False, False
        if self._off_since is None:
            self._off_since = t
        if (t - self._off_since) >= self.exit_s:
            self.on = False
            self._off_since = None
        return self.on, False


class PostureAnomalyDetector:
    """Stateful, time-based posture anomaly rules.

    Feed it once per analysed frame, in time order. Timestamps are seconds and
    may repeat; time never runs backwards inside the detector.
    """

    def __init__(self, cfg: PostureConfig | None = None) -> None:
        self.cfg = cfg or PostureConfig()
        c = self.cfg
        self._prone = _Latch(c.prone_occluded_enter_s, c.prone_occluded_exit_s, c.prone_occluded_cooldown_s)
        self._unrest = _Latch(0.0, c.unrest_exit_s, c.unrest_cooldown_s)
        self._unstable = _Latch(c.unstable_enter_s, c.unstable_exit_s)
        self._lost = _Latch(c.pose_lost_enter_s, c.pose_lost_exit_s)
        self._changes: Deque[float] = deque()
        self._t = 0.0
        self._last_posture: str | None = None

    # -- helpers ---------------------------------------------------------
    def _clock(self, t: float) -> float:
        t = _finite(t, self._t)
        if t < self._t:
            t = self._t
        self._t = t
        return t

    def _count(self, window_s: float) -> int:
        # Prune only to the widest window: a short window must not erase history
        # that a long window still needs.
        keep_s = max(self.cfg.unrest_window_s, self.cfg.movement_window_s)
        while self._changes and self._changes[0] < self._t - keep_s:
            self._changes.popleft()
        cutoff = self._t - window_s
        return sum(1 for t in self._changes if t >= cutoff)

    # -- main ------------------------------------------------------------
    def update(
        self,
        timestamp_s: float,
        *,
        posture: str,
        score: float,
        stability: float,
        face_visibility: float,
        detected: bool,
        jitter: float = 0.0,
        stale: bool = False,
    ) -> PostureAnomaly:
        c = self.cfg
        t = self._clock(timestamp_s)
        posture = posture if posture in KNOWN_POSTURES else UNKNOWN
        confident = (
            detected
            and not stale
            and posture != UNKNOWN
            and _finite(score) >= c.min_confident_score
        )

        if confident:
            new_change = self._last_posture is not None and posture != self._last_posture
            if new_change and (not self._changes or self._changes[-1] != t):
                self._changes.append(t)  # at most one change per timestamp
            self._last_posture = posture
        elif not detected:
            # A lost pose breaks the change chain; keep old timestamps for the window.
            self._last_posture = None

        face = _clamp(_finite(face_visibility), 0.0, 1.0)
        roll = _clamp(_finite(stability), 0.0, 1.0)

        prone_on, prone_onset = self._prone.update(t, bool(confident and posture == PRONE and face < c.face_occluded))
        unrest_cond = self._count(max(1.0, c.unrest_window_s)) >= c.unrest_changes
        unrest_on, unrest_onset = self._unrest.update(t, unrest_cond)
        unstable_on, _ = self._unstable.update(t, bool(detected and not stale and roll < c.unstable_stability))
        lost_on, _ = self._lost.update(t, not detected)

        component = max(1.0 if prone_on else 0.0, 0.45 if unrest_on else 0.0)
        quality = max(0.25 if unstable_on else 0.0, 0.30 if lost_on else 0.0)

        reasons: list[str] = []
        if prone_on:
            reasons.append("prone with face occluded")
        if unrest_on:
            reasons.append("frequent posture changes")
        if unstable_on:
            reasons.append("keypoints unstable")
        if lost_on:
            reasons.append("pose lost")

        changes_recent = self._count(max(1.0, c.movement_window_s))
        movement = "elevated" if (changes_recent >= c.movement_changes or _finite(jitter) >= c.movement_elevated_jitter) and detected else "normal"

        severity = "critical" if prone_on else "warning" if unrest_on else "info"
        irregular = bool(prone_on or unrest_on)

        return PostureAnomaly(
            component=component,
            quality_component=quality,
            irregular=irregular,
            onset=bool(prone_onset or unrest_onset),
            flags={
                "prone_face_occluded": prone_on,
                "posture_restless": unrest_on,
                "tracking_unstable": unstable_on,
                "pose_lost": lost_on,
            },
            reasons=reasons,
            severity=severity,
            movement_status=movement,
            detail={
                "posture_changes_in_window": changes_recent,
                "face_visibility": round(face, 4),
                "stability": round(roll, 4),
            },
        )
