"""
Apnea-like anomaly detection based on sustained absence of periodic
respiration motion.

This module flags periods where periodic chest motion is absent for a
sustained duration. No arbitrary clinical thresholds are introduced here;
all thresholds are configurable in ``config.py`` and are generic signal-quality
parameters, not clinical limits.
"""

from __future__ import annotations

import math
from typing import Any, Optional, Tuple

import numpy as np

from config import (
    CONSECUTIVE_WINDOWS_REQUIRED,
    LOW_AMPLITUDE_REFERENCE,
    MIN_DURATION_SECONDS_FOR_ANOMALY,
    PERIODICITY_MIN_CORRELATION,
    RATIO_TO_BASELINE,
    WINDOW_SECONDS,
)


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------
def _lag1_autocorrelation(window: np.ndarray) -> float:
    """
    Return the lag-1 autocorrelation of a 1-D window.

    Returns 0.0 when the window is too short or the correlation is not finite
    (which happens for constant-valued windows).
    """
    if window is None or len(window) < 3:
        return 0.0
    try:
        value = float(np.corrcoef(window[:-1], window[1:])[0, 1])
    except Exception:  # noqa: BLE001 - degenerate windows
        return 0.0
    return value if math.isfinite(value) else 0.0


def _validate_signal(
    motion_signal: Any,
    fs: float,
) -> Tuple[Optional[np.ndarray], Optional[str]]:
    """
    Validate and clean a 1-D motion signal.

    Non-finite samples are replaced by the mean of finite samples when they
    are sparse; signals with too many non-finite values are rejected.
    """
    if motion_signal is None:
        return None, "Motion signal is None."
    if not isinstance(motion_signal, np.ndarray):
        return None, f"Motion signal must be a numpy array, got {type(motion_signal).__name__}."
    if motion_signal.size == 0 or motion_signal.ndim != 1:
        return None, f"Motion signal must be a non-empty 1-D array, got shape {motion_signal.shape}."

    cleaned = motion_signal.astype(np.float64, copy=True)
    finite_mask = np.isfinite(cleaned)
    n_bad = int(np.count_nonzero(~finite_mask))
    if n_bad > len(cleaned) * 0.2:
        return None, f"Motion signal has too many non-finite values ({n_bad} of {len(cleaned)})."
    if n_bad > 0:
        mean_value = float(np.mean(cleaned[finite_mask]))
        cleaned[~finite_mask] = mean_value
    return cleaned, None


# ---------------------------------------------------------------------------
# Anomaly detection logic
# ---------------------------------------------------------------------------
def detect_apnea_like_anomaly(
    motion_signal: np.ndarray,
    fs: float,
    min_duration_seconds: float = MIN_DURATION_SECONDS_FOR_ANOMALY,
    ratio_to_baseline: float = RATIO_TO_BASELINE,
    consecutive_windows_required: int = CONSECUTIVE_WINDOWS_REQUIRED,
    window_seconds: float = WINDOW_SECONDS,
    periodicity_min_correlation: float = PERIODICITY_MIN_CORRELATION,
    low_amplitude_reference: float = LOW_AMPLITUDE_REFERENCE,
) -> Optional[bool]:
    """
    Detect an apnea-like anomaly from a motion signal.

    A window is considered anomalous when **both** conditions hold:

    1. Sustained low motion: rolling RMS falls below a configurable absolute
       reference, or rolling energy falls below a configurable fraction of the
       baseline energy.
    2. Loss of periodicity: lag-1 autocorrelation of the window is below the
       configurable minimum, i.e. the regular breathing pattern is absent.

    A flag is raised only after the condition holds for the configured number
    of consecutive windows. Invalid or too-short signals return None.

    Parameters
    ----------
    motion_signal : np.ndarray
        1-D chest motion signal (already band-pass filtered).
    fs : float
        Sampling frequency in Hz.
    min_duration_seconds, ratio_to_baseline, consecutive_windows_required,
    window_seconds, periodicity_min_correlation, low_amplitude_reference
        Generic, configurable signal-quality parameters from ``config.py``.

    Returns
    -------
    Optional[bool]
        True (anomaly detected), False (no anomaly), or None (undetermined).

    Notes
    -----
    No clinical validity is claimed. Thresholds are generic and must be tuned
    by the project team; they are not clinical limits.
    """
    try:
        sampling_rate = float(fs)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(sampling_rate) or sampling_rate <= 0:
        return None

    if (not math.isfinite(min_duration_seconds) or min_duration_seconds <= 0
            or not math.isfinite(ratio_to_baseline) or not 0 < ratio_to_baseline <= 1
            or not math.isfinite(window_seconds) or window_seconds <= 0
            or not math.isfinite(periodicity_min_correlation)
            or not 0 <= periodicity_min_correlation <= 1
            or not math.isfinite(low_amplitude_reference)
            or low_amplitude_reference < 0
            or int(consecutive_windows_required) < 1):
        return None

    cleaned, error = _validate_signal(motion_signal, sampling_rate)
    if cleaned is None:
        return None

    n_samples = len(cleaned)
    window_samples = max(1, int(round(window_seconds * sampling_rate)))
    if n_samples < 2 * window_samples:
        return None

    # A truly constant signal has no motion at all.
    if float(np.ptp(cleaned)) <= 1e-12:
        return True if n_samples / sampling_rate >= min_duration_seconds else None

    baseline_window = min(window_samples, n_samples // 2)
    baseline_energy = float(np.mean(cleaned[:baseline_window] ** 2))
    if baseline_energy <= 0:
        return None

    step = max(1, window_samples // 2)
    n_windows = (n_samples - window_samples) // step + 1
    if n_windows < int(consecutive_windows_required):
        return None

    low_streak = 0
    for i in range(n_windows):
        start = i * step
        end = start + window_samples
        if end > n_samples:
            break
        window = cleaned[start:end]
        rms = float(np.sqrt(np.mean(window ** 2)))
        rolling_energy = float(np.mean(window ** 2))
        energy_ratio = rolling_energy / baseline_energy

        low_motion = (
            energy_ratio < ratio_to_baseline
            or rms < low_amplitude_reference
        )
        periodicity_ok = (
            _lag1_autocorrelation(window) >= periodicity_min_correlation
        )

        if low_motion and not periodicity_ok:
            low_streak += 1
            if low_streak >= int(consecutive_windows_required):
                return True
        else:
            low_streak = 0

    return False


# ---------------------------------------------------------------------------
# Synthetic tests
# ---------------------------------------------------------------------------
def _synthetic_test() -> None:
    """Lightweight smoke tests for the anomaly detector."""
    fs = 30.0
    n = int(fs * 30)
    t = np.arange(n) / fs

    normal = np.sin(2 * math.pi * 0.25 * t) + 0.1 * np.random.randn(n)
    low_amplitude = 0.001 * np.random.randn(n)
    zeros = np.zeros(n)
    short = np.zeros(5)

    cases = {
        "normal periodic": normal,
        "sustained low amplitude": low_amplitude,
        "zero motion": zeros,
        "constant offset": np.ones(n) * 5.0,
        "short signal": short,
        "empty signal": np.array([]),
    }
    for name, signal in cases.items():
        result = detect_apnea_like_anomaly(signal, fs)
        print(f"  {name:24s} -> {result}")


if __name__ == "__main__":
    _synthetic_test()
