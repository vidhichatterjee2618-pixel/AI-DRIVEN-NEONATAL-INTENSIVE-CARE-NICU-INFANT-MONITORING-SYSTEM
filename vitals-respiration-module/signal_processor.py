"""
Signal processing for respiration signals using Butterworth bandpass filtering.

This module cleans the raw chest motion signal by removing frequencies outside
the typical respiration band before rate estimation. It provides plotting
capabilities for visualization and robust error handling.
"""

from __future__ import annotations

import math
import os
from typing import Any, Dict, Optional, Tuple

import matplotlib.pyplot as plt
import numpy as np
from scipy import signal as scipy_signal


# ---------------------------------------------------------------------------
# Configuration (imported from config.py in the pipeline; these are the defaults)
# ---------------------------------------------------------------------------

# Default low cutoff frequency in Hz (typical respiration: 0.1 - 0.5 Hz)
DEFAULT_LOW_CUT_HZ = 0.1

# Default high cutoff frequency in Hz
DEFAULT_HIGH_CUT_HZ = 1.0

# Default Butterworth filter order
DEFAULT_ORDER = 4


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------
def _as_finite_float(value: Any) -> Optional[float]:
    """Convert a value to a finite float, or return None."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    return number


def _validate_cutoff_frequencies(
    lowcut: float,
    highcut: float,
    fs: float,
) -> Tuple[bool, Optional[str]]:
    """
    Validate Butterworth bandpass cutoff frequencies.

    Parameters
    ----------
    lowcut : float
        Low cutoff frequency in Hz.
    highcut : float
        High cutoff frequency in Hz.
    fs : float
        Sampling frequency in Hz.

    Returns
    -------
    Tuple[bool, Optional[str]]
        (is_valid, error_message). If invalid, error_message explains why.
    """
    if lowcut is None or highcut is None or fs is None:
        return False, "Lowcut, highcut, and sampling frequency must be provided."

    lowcut = _as_finite_float(lowcut)
    highcut = _as_finite_float(highcut)
    fs = _as_finite_float(fs)

    if lowcut is None:
        return False, f"Lowcut frequency is not a valid finite number."
    if highcut is None:
        return False, f"Highcut frequency is not a valid finite number."
    if fs is None or fs <= 0:
        return False, f"Sampling frequency must be a positive number, got {fs}."

    if lowcut <= 0:
        return False, f"Lowcut frequency must be positive, got {lowcut}."
    if highcut <= 0:
        return False, f"Highcut frequency must be positive, got {highcut}."
    if lowcut >= highcut:
        return False, f"Lowcut ({lowcut}) must be less than highcut ({highcut})."

    nyquist = 0.5 * fs
    if highcut >= nyquist:
        return False, (
            f"Highcut frequency ({highcut}) must be less than the Nyquist frequency "
            f"({nyquist:.2f}) derived from sampling rate ({fs})."
        )

    return True, None


# ---------------------------------------------------------------------------
# Butterworth filter design
# ---------------------------------------------------------------------------
def butterworth_bandpass(
    lowcut: float,
    highcut: float,
    fs: float,
    order: int = DEFAULT_ORDER,
) -> Tuple[Optional[np.ndarray], Optional[np.ndarray], Optional[str]]:
    """
    Design a Butterworth bandpass filter.

    Parameters
    ----------
    lowcut : float
        Low cutoff frequency in Hz.
    highcut : float
        High cutoff frequency in Hz.
    fs : float
        Sampling frequency in Hz.
    order : int
        Filter order (default: 4 from config).

    Returns
    -------
    Tuple[Optional[np.ndarray], Optional[np.ndarray], Optional[str]]
        (b, a, error) where b, a are filter coefficients.
        On success error is None. On failure b/a are None and error explains why.
    """
    valid, error = _validate_cutoff_frequencies(lowcut, highcut, fs)
    if not valid:
        return None, None, error

    nyquist = 0.5 * fs
    low = lowcut / nyquist
    high = highcut / nyquist
    try:
        b, a = scipy_signal.butter(order, [low, high], btype="band")
        return b, a, None
    except Exception as exc:  # noqa: BLE001 - report any scipy-specific failure
        return None, None, f"Failed to design Butterworth filter: {exc}"


# ---------------------------------------------------------------------------
# Signal filtering
# ---------------------------------------------------------------------------
def bandpass_filter(
    data: np.ndarray,
    lowcut: float,
    highcut: float,
    fs: float,
    order: int = DEFAULT_ORDER,
) -> Tuple[Optional[np.ndarray], Optional[str]]:
    """
    Apply a Butterworth bandpass filter to a 1-D signal.

    Uses zero-phase filtering (filtfilt) so the signal is not shifted in time.

    Parameters
    ----------
    data : np.ndarray
        Input signal (1-D array).
    lowcut : float
        Low cutoff frequency in Hz.
    highcut : float
        High cutoff frequency in Hz.
    fs : float
        Sampling frequency in Hz.
    order : int
        Filter order (default: 4 from config).

    Returns
    -------
    Tuple[Optional[np.ndarray], Optional[str]]
        (filtered_signal, error). filtered_signal is None if filtering cannot
        be performed. error is None on success, or a string describing the problem.
    """
    if data is None or len(data) == 0:
        return None, "Input data is None or empty."

    # filtfilt needs at least 3 * order samples for a stable result.
    if len(data) < order * 3:
        return None, (
            f"Insufficient signal length ({len(data)} samples). "
            f"filtfilt requires at least {order * 3} samples for order {order}."
        )

    # Validate cutoffs against sampling rate.
    valid, error = _validate_cutoff_frequencies(lowcut, highcut, fs)
    if not valid:
        return None, error

    b, a, filter_error = butterworth_bandpass(lowcut, highcut, fs, order=order)
    if filter_error is not None:
        return None, filter_error

    try:
        filtered = scipy_signal.filtfilt(b, a, data)
        return filtered, None
    except Exception as exc:  # noqa: BLE001 - report any runtime failure
        return None, f"Failed to apply filter: {exc}"


# ---------------------------------------------------------------------------
# Plotting
# ---------------------------------------------------------------------------
def plot_signal(
    data: np.ndarray,
    title: str,
    filename: str,
    fs: Optional[float] = None,
    show_annotations: bool = False,
) -> Optional[str]:
    """
    Plot a 1-D signal and save it to disk.

    Parameters
    ----------
    data : np.ndarray
        1-D signal array.
    title : str
        Plot title.
    filename : str
        Output file path (will be created in outputs/ if relative).
    fs : Optional[float]
        Sampling frequency in Hz. If provided, x-axis is time in seconds.
        If None, x-axis is sample index.
    show_annotations : bool
        If True, add annotations for key metrics (mean, std).

    Returns
    -------
    Optional[str]
        Saved file path, or None if plotting fails.
    """
    if data is None or len(data) == 0:
        return None

    os.makedirs(os.path.dirname(os.path.abspath(filename)), exist_ok=True)

    try:
        plt.figure(figsize=(10, 4))
        x = np.linspace(0, len(data) / fs if fs else None, len(data))
        plt.plot(x, data, linewidth=1.5)
        plt.title(title, fontsize=14)
        plt.xlabel("Time (seconds)" if fs else "Frame index")
        plt.ylabel("Amplitude")
        plt.grid(alpha=0.3)

        if show_annotations and fs:
            mean_val = float(np.mean(data))
            std_val = float(np.std(data))
            plt.axhline(mean_val, color="r", linestyle="--", alpha=0.5, label=f"mean={mean_val:.2f}")
            plt.legend(fontsize=10)

        plt.tight_layout()
        plt.savefig(filename, dpi=150, bbox_inches="tight")
        plt.close()
        return filename
    except Exception as exc:  # noqa: BLE001 - report any matplotlib failure
        return None


# ---------------------------------------------------------------------------
# Full pipeline: filter + plot
# ---------------------------------------------------------------------------
def filter_and_plot(
    signal_data: np.ndarray,
    output_dir: str = "outputs",
    lowcut: float = DEFAULT_LOW_CUT_HZ,
    highcut: float = DEFAULT_HIGH_CUT_HZ,
    fs: Optional[float] = None,
    order: int = DEFAULT_ORDER,
) -> Dict[str, Any]:
    """
    Apply Butterworth bandpass filtering and save raw/ filtered plots.

    Parameters
    ----------
    signal_data : np.ndarray
        1-D raw motion signal.
    output_dir : str
        Directory to save plots.
    lowcut : float
        Low cutoff frequency in Hz (default: from config).
    highcut : float
        High cutoff frequency in Hz (default: from config).
    fs : Optional[float]
        Sampling frequency in Hz. If None, time axis is sample indices.
    order : int
        Filter order (default: from config).

    Returns
    -------
    Dict[str, Any]
        Result dictionary with:

        ``success`` : bool
            True if filtering and plotting completed.
        ``error`` : Optional[str]
            Error message if success is False.
        ``filtered_signal`` : Optional[np.ndarray]
            The bandpass-filtered signal, or None if filtering failed.
        ``raw_plot`` : Optional[str]
            File path of the raw signal plot, or None.
        ``filtered_plot`` : Optional[str]
            File path of the filtered signal plot, or None.
        ``fs`` : Optional[float]
            Sampling frequency used.
        ``lowcut`` : float
            Low cutoff frequency used.
        ``highcut`` : float
            High cutoff frequency used.
        ``order`` : int
            Filter order used.
    """
    result: Dict[str, Any] = {
        "success": False,
        "error": None,
        "filtered_signal": None,
        "raw_plot": None,
        "filtered_plot": None,
        "fs": fs,
        "lowcut": lowcut,
        "highcut": highcut,
        "order": order,
    }

    if signal_data is None or len(signal_data) == 0:
        result["error"] = "Input signal data is None or empty."
        return result

    # Apply filtering.
    filtered, filter_error = bandpass_filter(
        signal_data, lowcut=lowcut, highcut=highcut, fs=fs, order=order
    )
    if filter_error:
        result["error"] = filter_error
        # Still plot the raw signal even if filtering fails, so the user
        # can see what input we had.
        raw_plot = plot_signal(
            signal_data,
            title="Raw Motion Signal (unfiltered)",
            filename=os.path.join(output_dir, "raw_signal.png"),
            fs=fs,
        )
        result["raw_plot"] = raw_plot
        return result

    result["filtered_signal"] = filtered

    # Save raw signal plot.
    raw_plot = plot_signal(
        signal_data,
        title="Raw Motion Signal (unfiltered)",
        filename=os.path.join(output_dir, "raw_signal.png"),
        fs=fs,
    )
    result["raw_plot"] = raw_plot

    # Save filtered signal plot.
    filtered_plot = plot_signal(
        filtered,
        title="Butterworth Bandpass-Filtered Motion Signal",
        filename=os.path.join(output_dir, "filtered_signal.png"),
        fs=fs,
    )
    result["filtered_plot"] = filtered_plot

    result["success"] = True
    return result