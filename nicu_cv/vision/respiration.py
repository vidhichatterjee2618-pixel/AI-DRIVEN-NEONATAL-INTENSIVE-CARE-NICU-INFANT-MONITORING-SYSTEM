"""Respiration rate from the chest motion signal.

Chain: 8 s sliding window -> Savitzky-Golay detrend -> Butterworth bandpass
(0.30-1.50 Hz = 18-90 breaths/min) -> Hann-window FFT with parabolic peak
interpolation. Breath events are peaks in the filtered signal, gated against a
long-horizon amplitude baseline so that a quiet signal yields *no* breath
instead of spurious ones (this is what makes apnea detection work).
"""

from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass

import numpy as np
from scipy.signal import butter, find_peaks, savgol_filter, sosfiltfilt

from .config import RespirationConfig

__all__ = ["RespirationEstimator", "RespirationState"]


@dataclass
class RespirationState:
    rate_bpm: float | None = None
    confidence: float = 0.0
    spectral_peak_hz: float | None = None
    motion_raw: float = 0.0
    motion_filtered: float = 0.0
    breath_interval_s: float | None = None
    seconds_since_breath: float | None = None
    breaths_detected: int = 0
    window_samples: int = 0

    def to_dict(self) -> dict:
        return {
            "rate_bpm": None if self.rate_bpm is None else round(self.rate_bpm, 2),
            "confidence": round(self.confidence, 4),
            "spectral_peak_hz": None if self.spectral_peak_hz is None else round(self.spectral_peak_hz, 4),
            "motion_raw": round(self.motion_raw, 6),
            "motion_filtered": round(self.motion_filtered, 6),
            "breath_interval_s": None if self.breath_interval_s is None else round(self.breath_interval_s, 3),
            "seconds_since_breath": None if self.seconds_since_breath is None else round(self.seconds_since_breath, 2),
            "breaths_detected": int(self.breaths_detected),
            "window_samples": int(self.window_samples),
        }


class RespirationEstimator:
    def __init__(self, cfg: RespirationConfig | None = None) -> None:
        self.cfg = cfg or RespirationConfig()
        self._t: deque[float] = deque()
        self._v: deque[float] = deque()
        self._filtered: deque[tuple[float, float]] = deque()
        self._last_peak_t: float | None = None
        self._last_breath_t: float | None = None
        self._interval: float | None = None
        self._breaths = 0
        self._ref_amp: float | None = None  # breathing amplitude while breaths occur
        self._sos: tuple[float, np.ndarray] | None = None

    def reset(self) -> None:
        self.__init__(self.cfg)  # type: ignore[misc]

    def update(self, timestamp_s: float, motion: float) -> RespirationState:
        c = self.cfg
        t = float(timestamp_s)
        value = float(motion) if math.isfinite(float(motion)) else 0.0
        if self._t and t < self._t[-1]:
            t = self._t[-1]

        self._t.append(t)
        self._v.append(value)
        keep = max(c.window_s, c.baseline_s) + 2.0
        while self._t and self._t[0] < t - keep:
            self._t.popleft()
            self._v.popleft()

        state = RespirationState(motion_raw=value, window_samples=len(self._v))
        window = [(tt, vv) for tt, vv in zip(self._t, self._v) if tt >= t - c.window_s]
        if len(window) < 8 or (window[-1][0] - window[0][0]) < c.min_window_s:
            state = self._finish(state, t)
            if state.seconds_since_breath is not None and state.seconds_since_breath > c.no_rate_after_gap_s:
                state.rate_bpm = None
                state.confidence = 0.0
            return state

        times = np.fromiter((p[0] for p in window), dtype=np.float64)
        values = np.fromiter((p[1] for p in window), dtype=np.float64)
        dt = float(np.median(np.diff(times)))
        if not math.isfinite(dt) or dt <= 0:
            return self._finish(state, t)
        fs = 1.0 / dt
        grid = np.arange(times[0], times[-1] + dt * 0.5, dt)
        if grid.size < 8:
            return self._finish(state, t)
        signal = np.interp(grid, times, values)

        smooth = self._detrend(signal, fs)
        filtered = self._bandpass(smooth, fs)
        if filtered is None or not np.all(np.isfinite(filtered)):
            return self._finish(state, t)

        state.window_samples = int(values.size)
        state.motion_filtered = float(filtered[-1])
        # One new filtered sample per update: the baseline spans several windows.
        self._filtered.append((float(grid[-1]), float(filtered[-1])))
        while self._filtered and self._filtered[0][0] < t - c.baseline_s:
            self._filtered.popleft()

        rate, peak_hz, confidence = self._spectrum(filtered, fs)
        if rate is not None and c.rr_min <= rate <= c.rr_max and confidence >= c.min_confidence:
            state.rate_bpm = rate
            state.spectral_peak_hz = peak_hz
            state.confidence = confidence

        self._detect_breaths(grid, filtered, fs)
        state.breaths_detected = self._breaths
        state.breath_interval_s = self._interval
        state = self._finish(state, t)
        # A quiet chest has no rate: an FFT peak in noise is not a breath rate.
        if state.seconds_since_breath is not None and state.seconds_since_breath > c.no_rate_after_gap_s:
            state.rate_bpm = None
            state.confidence = 0.0
            state.spectral_peak_hz = None
        return state

    # -- pieces ----------------------------------------------------------
    def _detrend(self, signal: np.ndarray, fs: float) -> np.ndarray:
        win = int(round(self.cfg.detrend_s * fs)) | 1
        if win >= 5 and win < signal.size:
            try:
                baseline = savgol_filter(signal, win, 2)
                return signal - baseline
            except ValueError:
                pass
        return signal - float(np.mean(signal))

    def _bandpass(self, signal: np.ndarray, fs: float) -> np.ndarray | None:
        nyq = fs / 2.0
        low = max(1e-4, self.cfg.band_low_hz / nyq)
        high = min(0.999, self.cfg.band_high_hz / nyq)
        if low >= high:
            return None
        if self._sos is None or abs(self._sos[0] - fs) > 1e-6:
            try:
                sos = butter(self.cfg.order, [low, high], btype="bandpass", output="sos")
            except ValueError:
                return None
            self._sos = (fs, sos)
        sos = self._sos[1]
        padlen = 3 * (2 * sos.shape[0] + 1)
        if signal.size <= padlen:
            return None
        try:
            return sosfiltfilt(sos, signal)
        except ValueError:
            return None

    @staticmethod
    def _spectrum(signal: np.ndarray, fs: float) -> tuple[float | None, float | None, float]:
        n = int(2 ** math.ceil(math.log2(max(8, signal.size))))
        windowed = signal * np.hanning(signal.size)
        power = np.abs(np.fft.rfft(windowed, n)) ** 2
        freqs = np.fft.rfftfreq(n, d=1.0 / fs)
        band = (freqs >= 0.30) & (freqs <= 1.50)
        if not np.any(band):
            return None, None, 0.0
        band_power = power[band]
        band_freqs = freqs[band]
        idx = int(np.argmax(band_power))
        total = float(np.sum(band_power))
        confidence = float(band_power[idx] / total) if total > 0 else 0.0

        freq = float(band_freqs[idx])
        if 0 < idx < band_power.size - 1:
            a, b, g = (float(x) for x in band_power[idx - 1: idx + 2])
            denom = a - 2 * b + g
            if abs(denom) > 1e-12:
                delta = 0.5 * (a - g) / denom
                if -0.5 <= delta <= 0.5:
                    freq += delta * float(band_freqs[1] - band_freqs[0])
        return freq * 60.0, freq, confidence

    def _detect_breaths(self, grid: np.ndarray, filtered: np.ndarray, fs: float) -> None:
        # Gate on the breathing amplitude measured while breaths were present.
        # Holding that reference is what keeps a quiet chest quiet instead of
        # letting the gate decay to the noise floor.
        amp = float(np.percentile(np.abs(filtered), 90))
        reference = self._ref_amp if self._ref_amp is not None else amp
        gate = reference * self.cfg.gate_ratio
        if gate <= 0:
            return
        peaks, _ = find_peaks(
            filtered,
            distance=max(1, int(round(self.cfg.peak_distance_s * fs))),
            prominence=gate,
        )
        accepted = 0
        for idx in peaks:
            tp = float(grid[int(idx)])
            if self._last_peak_t is not None:
                gap = tp - self._last_peak_t
                if gap <= self.cfg.peak_distance_s:
                    continue  # same breath seen again as the window shifted
                self._interval = gap if self._interval is None else 0.7 * self._interval + 0.3 * gap
            self._last_peak_t = tp
            self._last_breath_t = tp
            self._breaths += 1
            accepted += 1
        if accepted:
            self._ref_amp = amp if self._ref_amp is None else 0.9 * self._ref_amp + 0.1 * amp

    def _finish(self, state: RespirationState, t: float) -> RespirationState:
        if self._last_breath_t is not None:
            state.seconds_since_breath = max(0.0, t - self._last_breath_t)
        return state
