"""Deterministic TEST fixtures applied at the motion-signal input.

``MotionPause`` simulates a breathing pause *while tracking stays valid*: for
the configured source-time window the chest-motion sample is replaced by a
small deterministic noise floor (not by a missing value). Everything
downstream - respiration, breath-gap anomaly, alerts - is the real code.

Sessions that use a fixture are marked ``test=True`` and every alert they
produce is labelled ``TEST``.
"""

from __future__ import annotations

from dataclasses import dataclass

__all__ = ["MotionPause", "parse_pause"]


@dataclass(frozen=True)
class MotionPause:
    start_s: float
    duration_s: float
    floor: float = 1e-6

    @property
    def end_s(self) -> float:
        return self.start_s + self.duration_s

    def active(self, t: float) -> bool:
        return self.start_s <= t < self.end_s

    def apply(self, t: float, motion: float) -> float:
        if not self.active(t):
            return motion
        # Deterministic, tiny, non-zero "quiet chest" floor.
        k = int(round(t * 1000.0))
        return self.floor * (1.0 + 0.1 * ((k * 2654435761) % 7) / 7.0)

    def describe(self) -> str:
        return f"TEST motion pause {self.start_s:g}s-{self.end_s:g}s (tracking valid)"


def parse_pause(spec: str | None) -> MotionPause | None:
    """``"40:30"`` -> pause starting at 40 s source time for 30 s."""
    if not spec:
        return None
    try:
        start, dur = (float(x) for x in str(spec).split(":", 1))
    except ValueError as exc:
        raise ValueError(f"--inject-pause expects START:DURATION seconds, got {spec!r}") from exc
    if start < 0 or dur <= 0:
        raise ValueError(f"--inject-pause needs START>=0 and DURATION>0, got {spec!r}")
    return MotionPause(start, dur)
