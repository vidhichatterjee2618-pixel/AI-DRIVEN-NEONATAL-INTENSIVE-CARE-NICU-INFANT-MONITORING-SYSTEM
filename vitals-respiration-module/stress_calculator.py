"""
Composite stress/anomaly score calculation.

This module computes a documented composite stress score (0--100) from
normalized motion-signal features. All parameters are configurable via
``config.py`` and have no clinical meaning by themselves. The score is
intended only as a visualization/relative indicator for an academic
prototype, not as a clinical measurement.
"""

from __future__ import annotations

import math
from typing import Any, Dict, Optional

import numpy as np


# ---------------------------------------------------------------------------
# Defaults (imported from ``config.py`` in the pipeline)
# ---------------------------------------------------------------------------
STRESS_SCORE_MIN = 0.0
STRESS_SCORE_MAX = 100.0
STRESS_WEIGHT_RESPIRATION = 0.5
STRESS_WEIGHT_ANOMALY = 0.5
STRESS_WEIGHT_MOTION_VARIABILITY = 0.4
STRESS_WEIGHT_MOTION_AMPLITUDE = 0.3
STRESS_WEIGHT_MOTION_IRREGULARITY = 0.3
STRESS_MIN_SAMPLES = 20
STRESS_REFERENCE_AMPLITUDE = 1.0
STRESS_REFERENCE_VARIABILITY = 1.0


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------
def _clamp(value: float, low: float, high: float) -> float:
    """Clamp a value into [low, high]."""
    return max(low, min(high, value))


def _validate_signal(motion_signal: Any) -> Optional[np.ndarray]:
    """
    Validate and clean a motion signal, or return None if it is unusable.

    NaN/Inf values are replaced with the signal mean when they are sparse;
    signals with too many non-finite values are rejected.
    """
    if motion_signal is None:
        return None
    if not isinstance(motion_signal, np.ndarray):
        return None
    if getattr(motion_signal, "size", 0) == 0 or motion_signal.ndim != 1:
        return None

    cleaned = motion_signal.astype(np.float64, copy=False)
    finite_mask = np.isfinite(cleaned)
    n_bad = int(np.count_nonzero(~finite_mask))
    if n_bad > 0:
        if n_bad > len(cleaned) * 0.2:
            return None
        mean_val = float(np.mean(cleaned[finite_mask])) if np.any(finite_mask) else 0.0
        cleaned[~finite_mask] = mean_val
    return cleaned


# ---------------------------------------------------------------------------
# Motion-signal feature extraction
# ---------------------------------------------------------------------------
def compute_motion_features(
    motion_signal: np.ndarray,
    min_samples: int = STRESS_MIN_SAMPLES,
    reference_amplitude: float = STRESS_REFERENCE_AMPLITUDE,
    reference_variability: float = STRESS_REFERENCE_VARIABILITY,
) -> Dict[str, Any]:
    """
    Compute normalized features from a motion signal.

    The features are:

    * ``amplitude`` - normalized root-mean-square of the signal, divided by a
      configurable reference amplitude and clamped to [0, 1].
    * ``variability`` - normalized coefficient of variation (std / mean),
      divided by a configurable reference and clamped to [0, 1].
    * ``irregularity`` - normalized mean absolute difference between
      consecutive samples, divided by the reference amplitude and clamped.

    Parameters
    ----------
    motion_signal : np.ndarray
        1-D chest motion signal (raw or filtered).
    min_samples : int
        Minimum number of finite samples required.
    reference_amplitude : float
        Generic scaling constant for amplitude/irregularity normalization.
    reference_variability : float
        Generic scaling constant for variability normalization.

    Returns
    -------
    Dict[str, Any]
        ``success``, ``error``, and the normalized features (or None values).
    """
    result: Dict[str, Any] = {
        "success": False,
        "error": None,
        "amplitude": None,
        "variability": None,
        "irregularity": None,
    }

    cleaned = _validate_signal(motion_signal)
    if cleaned is None:
        result["error"] = "Motion signal is invalid, empty, or has too many non-finite values."
        return result

    if len(cleaned) < min_samples:
        result["error"] = (
            f"Insufficient samples ({len(cleaned)}); at least {min_samples} are required."
        )
        return result

    if reference_amplitude <= 0 or reference_variability <= 0:
        result["error"] = "Normalization references must be positive."
        return result

    rms = float(np.sqrt(np.mean(cleaned ** 2)))
    mean_val = float(np.mean(np.abs(cleaned)))
    std_val = float(np.std(cleaned))

    amplitude = _clamp(rms / reference_amplitude, 0.0, 1.0)

    if mean_val > 0:
        coefficient_of_variation = std_val / mean_val
        variability = _clamp(coefficient_of_variation / reference_variability, 0.0, 1.0)
    else:
        variability = 0.0

    if len(cleaned) > 1:
        mean_abs_diff = float(np.mean(np.abs(np.diff(cleaned))))
        irregularity = _clamp(mean_abs_diff / reference_amplitude, 0.0, 1.0)
    else:
        irregularity = 0.0

    result.update(
        {
            "success": True,
            "amplitude": amplitude,
            "variability": variability,
            "irregularity": irregularity,
        }
    )
    return result


# ---------------------------------------------------------------------------
# Composite score from normalized features
# ---------------------------------------------------------------------------
def calculate_stress_score_from_features(
    features: Dict[str, Any],
    anomaly_detected: Optional[bool] = None,
    score_min: float = STRESS_SCORE_MIN,
    score_max: float = STRESS_SCORE_MAX,
    weight_variability: float = STRESS_WEIGHT_MOTION_VARIABILITY,
    weight_amplitude: float = STRESS_WEIGHT_MOTION_AMPLITUDE,
    weight_irregularity: float = STRESS_WEIGHT_MOTION_IRREGULARITY,
    weight_anomaly: float = STRESS_WEIGHT_ANOMALY,
) -> Optional[float]:
    """
    Combine normalized motion features into a composite score (0--100).

    The score is a weighted sum of normalized feature values, scaled linearly
    from [0, 1] to [score_min, score_max]. If an anomaly was detected, an
    additional configurable weight is added. Weights are normalized so the
    result always stays within [score_min, score_max].

    Parameters
    ----------
    features : Dict[str, Any]
        Result of ``compute_motion_features`` with keys ``amplitude``,
        ``variability``, and ``irregularity``.
    anomaly_detected : Optional[bool]
        Anomaly flag from ``anomaly_detector`` (may be None).
    score_min, score_max : float
        Output score range (generic, not clinical thresholds).
    weight_variability, weight_amplitude, weight_irregularity : float
        Weights for the three normalized motion features.
    weight_anomaly : float
        Additional weight applied when an anomaly is detected.

    Returns
    -------
    Optional[float]
        Composite score in [score_min, score_max], or None if features are
        unavailable or invalid.
    """
    if not features or not features.get("success"):
        return None

    amplitude = features.get("amplitude")
    variability = features.get("variability")
    irregularity = features.get("irregularity")
    if amplitude is None or variability is None or irregularity is None:
        return None

    if not all(_as_finite_float(v) is not None for v in (amplitude, variability, irregularity)):
        return None

    weights = [weight_variability, weight_amplitude, weight_irregularity]
    if any(w < 0 for w in weights) or weight_anomaly < 0:
        return None

    anomaly_component = weight_anomaly if anomaly_detected is True else 0.0
    total_weight = sum(weights) + anomaly_component
    if total_weight <= 0:
        return None

    weighted_sum = (
        weight_variability * float(variability)
        + weight_amplitude * float(amplitude)
        + weight_irregularity * float(irregularity)
        + anomaly_component
    )
    normalized = _clamp(weighted_sum / total_weight, 0.0, 1.0)

    score = score_min + normalized * (score_max - score_min)
    return float(score)


def _as_finite_float(value: Any) -> Optional[float]:
    """Convert a value to a finite float, or return None."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    return number


# ---------------------------------------------------------------------------
# Convenience: full pipeline from motion signal
# ---------------------------------------------------------------------------
def calculate_stress_score_from_signal(
    motion_signal: np.ndarray,
    anomaly_detected: Optional[bool] = None,
    min_samples: int = STRESS_MIN_SAMPLES,
    reference_amplitude: float = STRESS_REFERENCE_AMPLITUDE,
    reference_variability: float = STRESS_REFERENCE_VARIABILITY,
    score_min: float = STRESS_SCORE_MIN,
    score_max: float = STRESS_SCORE_MAX,
    weight_variability: float = STRESS_WEIGHT_MOTION_VARIABILITY,
    weight_amplitude: float = STRESS_WEIGHT_MOTION_AMPLITUDE,
    weight_irregularity: float = STRESS_WEIGHT_MOTION_IRREGULARITY,
    weight_anomaly: float = STRESS_WEIGHT_ANOMALY,
) -> Optional[float]:
    """
    Compute the composite stress score directly from a motion signal.

    Combines ``compute_motion_features`` and ``calculate_stress_score_from_features``.
    Returns None when the signal is invalid or insufficient.
    """
    features = compute_motion_features(
        motion_signal,
        min_samples=min_samples,
        reference_amplitude=reference_amplitude,
        reference_variability=reference_variability,
    )
    return calculate_stress_score_from_features(
        features,
        anomaly_detected=anomaly_detected,
        score_min=score_min,
        score_max=score_max,
        weight_variability=weight_variability,
        weight_amplitude=weight_amplitude,
        weight_irregularity=weight_irregularity,
        weight_anomaly=weight_anomaly,
    )


# ---------------------------------------------------------------------------
# Backward-compatible wrapper (respiration/anomaly inputs)
# ---------------------------------------------------------------------------
def calculate_stress_score(
    respiration_rate: Optional[float] = None,
    anomaly_detected: Optional[bool] = None,
    weight_respiration: float = STRESS_WEIGHT_RESPIRATION,
    weight_anomaly: float = STRESS_WEIGHT_ANOMALY,
    score_min: float = STRESS_SCORE_MIN,
    score_max: float = STRESS_SCORE_MAX,
) -> Optional[float]:
    """
    Calculate a composite stress score from respiration rate and anomaly flag.

    This is a backward-compatible wrapper for the older pipeline interface.
    It maps respiration rate into a 0--1 component using generic, configurable
    reference values (not clinical thresholds), then scales to [score_min,
    score_max]. It returns None only when both inputs are None.

    Parameters
    ----------
    respiration_rate : Optional[float]
        Estimated respiration rate in bpm (may be None).
    anomaly_detected : Optional[bool]
        Whether an anomaly was detected (may be None).
    weight_respiration : float
        Weight for the respiration component.
    weight_anomaly : float
        Weight for the anomaly component.
    score_min, score_max : float
        Output score range.

    Returns
    -------
    Optional[float]
        Composite score in [score_min, score_max], or None if both inputs None.
    """
    if respiration_rate is None and anomaly_detected is None:
        return None

    # Generic normalization: treat respiration rate as a fraction of a
    # configurable reference (not a clinical range).
    reference_rate = 60.0
    rate_component = 0.0
    if respiration_rate is not None:
        rate_value = _as_finite_float(respiration_rate)
        if rate_value is not None and reference_rate > 0:
            rate_component = _clamp(rate_value / reference_rate, 0.0, 1.0)

    anomaly_component = weight_anomaly if anomaly_detected is True else 0.0
    total_weight = weight_respiration + anomaly_component
    if total_weight <= 0:
        return None

    weighted = weight_respiration * rate_component + anomaly_component
    normalized = _clamp(weighted / total_weight, 0.0, 1.0)
    return float(score_min + normalized * (score_max - score_min))


# ---------------------------------------------------------------------------
# Synthetic tests
# ---------------------------------------------------------------------------
def _synthetic_test() -> None:
    """Lightweight smoke tests for the stress calculator."""
    fs = 30.0
    n = int(fs * 20)

    # 1. Normal oscillatory signal
    t = np.arange(n) / fs
    normal = np.sin(2 * np.pi * 0.25 * t) + 0.05 * np.random.randn(n)
    score1 = calculate_stress_score_from_signal(normal, anomaly_detected=False)
    print(f"Normal motion: score={score1:.2f} (expected 0-100)")

    # 2. Noisy / high-variability signal
    noisy = np.random.randn(n)
    score2 = calculate_stress_score_from_signal(noisy, anomaly_detected=True)
    print(f"Noisy+anomaly: score={score2:.2f} (expected higher than normal)")

    # 3. Invalid signal
    score3 = calculate_stress_score_from_signal(np.array([]))
    print(f"Empty signal: score={score3} (expected None)")

    # 4. Short signal
    score4 = calculate_stress_score_from_signal(np.ones(5))
    print(f"Short signal: score={score4} (expected None)")

    # 5. Backward-compatible wrapper
    score5 = calculate_stress_score(respiration_rate=30.0, anomaly_detected=False)
    print(f"Wrapper (30 bpm): score={score5:.2f} (expected 0-100)")

    score6 = calculate_stress_score(respiration_rate=None, anomaly_detected=None)
    print(f"Wrapper (both None): score={score6} (expected None)")

    print("Synthetic tests completed.")


if __name__ == "__main__":
    _synthetic_test()
