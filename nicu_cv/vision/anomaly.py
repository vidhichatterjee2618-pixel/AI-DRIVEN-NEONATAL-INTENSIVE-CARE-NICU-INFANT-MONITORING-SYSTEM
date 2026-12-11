"""Rule-based anomaly scoring: apnea, respiration variability, posture."""

from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass, field

from .config import AnomalyConfig
from .posture import PostureAnomaly, PostureAnomalyDetector
from .respiration import RespirationState

__all__ = ["AnomalyDetector", "StressState"]


def _finite(value: object, default: float = 0.0) -> float:
    try:
        out = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default
    return out if math.isfinite(out) else default


@dataclass
class StressState:
    score: float = 0.0
    band: str = "normal"
    apnea: bool = False
    apnea_seconds: float = 0.0
    motion_silence: bool = False
    rr_out_of_range: bool = False
    posture_irregular: bool = False
    contributors: list[str] = field(default_factory=list)
    detail: dict[str, float] = field(default_factory=dict)
    posture_anomaly: PostureAnomaly | None = field(default=None, repr=False)

    def to_dict(self) -> dict:
        return {
            "score": round(self.score, 4),
            "band": self.band,
            "apnea": bool(self.apnea),
            "apnea_seconds": round(self.apnea_seconds, 2),
            "motion_silence": bool(self.motion_silence),
            "rr_out_of_range": bool(self.rr_out_of_range),
            "posture_irregular": bool(self.posture_irregular),
            "contributors": list(self.contributors),
            "detail": {k: round(v, 4) for k, v in self.detail.items()},
        }


class AnomalyDetector:
    def __init__(self, cfg: AnomalyConfig | None = None, posture_cfg=None) -> None:
        self.cfg = cfg or AnomalyConfig()
        self.posture = PostureAnomalyDetector(posture_cfg)
        self._rates: deque[tuple[float, float]] = deque()
        self._motion: deque[tuple[float, float]] = deque()
        self._t = 0.0
        self._apnea = False
        self._last_alert: dict[str, float] = {}
        self._rr_out_since: float | None = None
        self._silence_since: float | None = None

    def _clock(self, t: float) -> float:
        t = _finite(t)
        if t < self._t:
            t = self._t
        self._t = t
        return t

    def update(
        self,
        timestamp_s: float,
        respiration: RespirationState,
        pose: object,
        motion: float,
    ) -> tuple[StressState, list[dict]]:
        c = self.cfg
        t = self._clock(timestamp_s)
        alerts: list[dict] = []

        gap = respiration.seconds_since_breath
        apnea = gap is not None and gap >= c.apnea_s
        if apnea and not self._apnea:
            alert = self._alert("apnea", "critical", f"No breath detected for {gap:.0f} s", t, c.alert_cooldown_s)
            if alert:
                alerts.append(alert)
        self._apnea = apnea
        state_apnea_sec = max(0.0, gap - c.apnea_s) if apnea and gap is not None else 0.0

        # Motion silence: flat chest motion, relative to the local baseline.
        # A missing motion sample (NaN) is skipped, never recorded as zero motion.
        motion_ok = isinstance(motion, (int, float)) and math.isfinite(float(motion))
        if motion_ok:
            self._motion.append((t, float(motion)))
        while self._motion and self._motion[0][0] < t - 60.0:
            self._motion.popleft()
        values = sorted(v for _, v in self._motion)
        baseline = values[len(values) // 2] if values else 0.0
        quiet = motion_ok and len(values) > 30 and baseline > 1e-9 and motion < baseline * c.motion_silence_ratio
        if quiet:
            self._silence_since = self._silence_since or t
        else:
            self._silence_since = None
        motion_silence = self._silence_since is not None and (t - self._silence_since) >= c.motion_silence_s

        # Respiration rate variability.
        rate = respiration.rate_bpm
        gap_now = respiration.seconds_since_breath
        if rate is not None and (gap_now is None or gap_now < 8.0):
            self._rates.append((t, _finite(rate)))
        while self._rates and self._rates[0][0] < t - c.variability_window_s:
            self._rates.popleft()
        recent = [r for _, r in self._rates]
        if len(recent) >= 5:
            mean = sum(recent) / len(recent)
            var = sum((r - mean) ** 2 for r in recent) / len(recent)
            rr_std = math.sqrt(var)
        else:
            rr_std = 0.0
        variability = min(0.8, rr_std / c.variability_norm) if c.variability_norm > 0 else 0.0

        out_of_range = rate is not None and (rate < c.rr_low or rate > c.rr_high)
        if out_of_range:
            self._rr_out_since = self._rr_out_since or t
        else:
            self._rr_out_since = None
        rr_out = out_of_range and self._rr_out_since is not None and (t - self._rr_out_since) >= 10.0

        posture_state = self.posture.update(
            t,
            posture=getattr(pose, "posture", "unknown"),
            score=getattr(pose, "posture_score", 0.0),
            stability=getattr(pose, "stability", 0.0),
            face_visibility=getattr(pose, "face_visibility", 0.0),
            detected=getattr(pose, "detected", False),
            jitter=getattr(pose, "jitter", 0.0),
            stale=getattr(pose, "stale", False),
        )
        if posture_state.onset:
            reason = posture_state.reasons[0] if posture_state.reasons else "posture changed"
            alert = self._alert(f"posture:{reason}", posture_state.severity, reason, t, c.alert_cooldown_s)
            if alert:
                alerts.append(alert)

        breath_component = 1.0 if apnea else min(0.35, ((gap or 0.0) / c.apnea_s) ** 2 * 0.35)
        if rr_out:
            variability = min(1.0, variability + 0.25)
        score = min(1.0, c.w_breath * breath_component + c.w_variability * variability + c.w_posture * posture_state.component)

        contributors: list[str] = []
        if breath_component > 0.06 or apnea:
            contributors.append("breath_gap")
        if variability > 0.15:
            contributors.append("rr_variability")
        if posture_state.component > 0:
            contributors.append("posture")
        if rr_out:
            contributors.append("rr_out_of_range")
        if motion_silence:
            contributors.append("motion_silence")

        if score >= c.band_critical:
            band = "critical"
        elif score >= c.band_elevated:
            band = "elevated"
        else:
            band = "normal"

        state = StressState(
            score=score,
            band=band,
            apnea=apnea,
            apnea_seconds=state_apnea_sec,
            motion_silence=bool(motion_silence),
            rr_out_of_range=bool(rr_out),
            posture_irregular=bool(posture_state.irregular),
            contributors=contributors,
            detail={
                "breath_component": breath_component,
                "variability_component": variability,
                "posture_component": posture_state.component,
                "rr_variability_bpm": rr_std,
            },
            posture_anomaly=posture_state,
        )
        return state, alerts

    def _alert(self, kind: str, severity: str, message: str, t: float, cooldown_s: float) -> dict:
        last = self._last_alert.get(kind)
        if last is not None and (t - last) < cooldown_s:
            return {}
        self._last_alert[kind] = t
        return {
            "kind": kind,
            "severity": severity,
            "message": message,
            "started_at": round(t, 2),
        }
