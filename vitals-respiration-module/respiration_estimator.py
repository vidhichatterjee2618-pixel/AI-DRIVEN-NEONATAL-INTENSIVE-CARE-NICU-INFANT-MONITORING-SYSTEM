"""
Respiration rate estimation in breaths per minute (bpm).

This module estimates the respiration rate from a filtered chest motion signal
using FFT-based dominant frequency detection. No measurements are fabricated;
None is returned when the signal is insufficient to produce a reliable estimate.
All configurable limits come from ``config.py``.
"""

from __future__ import annotations

import math
from typing import Optional

import numpy as np

from config import HIGH_CUT_HZ, LOW_CUT_HZ, MIN_SAMPLES_FOR_RATE


def _ominant_frequency_index(
    spectrum: np.ndarray,
    low_idx: int,
    high_idx: int,
) -> Optional[int]:
    """
    Find the index of the dominant (peak) frequency in a specified range,
    excluding the DC component (index 0).

    Parameters
    ----------
    spectrum : np.ndarray
        Power spectrum (magnitudes or powers).
    low_idx : int
        Lower bound index (inclusive) to search for the peak.
    high_idx : int
        Upper bound index (exclusive) to search for the peak.

    Returns
    -------
    Optional[int]
        Index of the dominant frequency, or None if the range is invalid
        or all values are equal (flat spectrum).
    """
    if high_idx <= low_idx or high_idx > len(spectrum):
        return None
    segment = spectrum[low_idx:high_idx]
    if len(segment) == 0:
        return None
    if not np.all(np.isfinite(segment)):
        return None
    max_val = float(segment.max())
    min_val = float(segment.min())
    # A flat spectrum carries no reliable peak information.
    if max_val - min_val < 1e-12 * max(abs(max_val), 1.0):
        return None
    return low_idx + int(np.argmax(segment))


def _as_finite_float(value: object) -> Optional[float]:
    """Convert a value to a finite float, or return None."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    return number


def estimate_respiration_rate(
    filtered_signal: np.ndarray,
    fs: float,
    min_samples: int = MIN_SAMPLES_FOR_RATE,
    lowcut_hz: float = LOW_CUT_HZ,
    highcut_hz: float = HIGH_CUT_HZ,
) -> Optional[float]:
    """
    Estimate respiration rate in breaths per minute (bpm).

    Uses a Fast Fourier Transform (FFT) to find the dominant frequency in the
    signal. The search band is taken from ``config.LOW_CUT_HZ`` and
    ``config.HIGH_CUT_HZ``; the minimum usable signal length comes from
    ``config.MIN_SAMPLES_FOR_RATE``.

    Parameters
    ----------
    filtered_signal : np.ndarray
        Band-pass filtered chest motion signal (1-D array).
    fs : float
        Sampling frequency in Hz (frames per second of the input video).
    min_samples : int
        Minimum number of samples required (default: config.MIN_SAMPLES_FOR_RATE).
    lowcut_hz : float
        Lower band edge in Hz (default: config.LOW_CUT_HZ).
    highcut_hz : float
        Upper band edge in Hz (default: config.HIGH_CUT_HZ).

    Returns
    -------
    Optional[float]
        Estimated respiration rate in bpm, or None when the signal is empty,
        too short, non-finite, constant, or the band/parameters are invalid.
    """
    # --- Validate the sampling frequency. ---
    sampling_rate = _as_finite_float(fs)
    if sampling_rate is None or sampling_rate <= 0:
        return None

    # --- Validate the band and sample limit. ---
    low = _as_finite_float(lowcut_hz)
    high = _as_finite_float(highcut_hz)
    if low is None or high is None or low <= 0 or high <= low:
        return None
    if high >= 0.5 * sampling_rate:
        return None  # above Nyquist
    if min_samples is None or int(min_samples) < 2:
        return None

    # --- Validate the signal. ---
    if not isinstance(filtered_signal, np.ndarray):
        return None
    if filtered_signal.ndim != 1 or filtered_signal.size == 0:
        return None
    if len(filtered_signal) < int(min_samples):
        return None
    values = filtered_signal.astype(np.float64, copy=False)
    if not np.all(np.isfinite(values)):
        return None  # NaN or infinity: no reliable spectrum
    if float(np.ptp(values)) <= 1e-12:
        return None  # constant signal: no periodic content

    # --- FFT dominant frequency (unchanged method). ---
    N = len(values)
    window = np.hanning(N)
    segment = values * window
    spectrum = np.abs(np.fft.rfft(segment)) ** 2

    df = sampling_rate / N
    low_idx = max(1, int(math.ceil(low / df)))
    high_idx = min(len(spectrum), int(math.floor(high / df)) + 1)

    peak_idx = _ominant_frequency_index(spectrum, low_idx, high_idx)
    if peak_idx is None:
        return None

    peak_freq = peak_idx * df
    if peak_freq <= 0:
        return None

    return float(peak_freq * 60.0)


# ---------------------------------------------------------------------------
# Basic testable unit (can be imported and tested without a video)
# ---------------------------------------------------------------------------
def _synthetic_test() -> None:
    """Lightweight smoke tests for respiration rate estimation."""
    fs = 30.0
    n = int(fs * 20)
    t = np.arange(n) / fs

    clean = np.sin(2 * math.pi * 0.25 * t)
    signal = clean + 0.1 * np.random.randn(n)
    rate = estimate_respiration_rate(signal, fs=fs)
    print(f"Synthetic 0.25 Hz signal: rate={rate} bpm (expected ~15)")
    if rate is not None and 15 <= rate <= 40:
        print("  PASS: rate within expected range.")
    else:
        print("  FAIL: rate outside expected range.")

    cases = {
        "NaN input": np.full(n, np.nan),
        "infinity input": np.full(n, np.inf),
        "constant input": np.ones(n),
        "short input": np.ones(5),
    }
    for name, bad in cases.items():
        result = estimate_respiration_rate(bad, fs=fs)
        print(f"  {name:16s} -> {result} (expected None)")


if __name__ == "__main__":
    _synthetic_test()
