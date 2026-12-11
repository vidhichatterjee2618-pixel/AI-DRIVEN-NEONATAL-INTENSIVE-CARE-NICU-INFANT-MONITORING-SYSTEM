"""
Configuration module for the NICU Respiration Estimation Module.

All configurable parameters for video processing, chest ROI extraction,
motion extraction, signal filtering, respiration estimation, anomaly
detection, and stress scoring are stored here in one place so they can be
adjusted without touching the algorithm code.
"""

import os

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
# Root directory of this module (NICU_Respiration_Module/)
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# Input video file. Place a sample video in data/ and update this path.
INPUT_VIDEO_PATH = os.path.join(BASE_DIR, "data", "sample_infant_video.mp4")

# Directory where JSON results and visualizations will be written.
OUTPUT_DIR = os.path.join(BASE_DIR, "outputs")

# JSON output file name.
OUTPUT_JSON_FILE = "respiration_output.json"

# ---------------------------------------------------------------------------
# Video processing
# ---------------------------------------------------------------------------
# Target frame size for resizing as (width, height).
# None keeps the original frame size.
TARGET_FRAME_SIZE = None  # e.g., (640, 480)

# Number of frames to process in one batch. None processes all available frames.
FRAME_BATCH_SIZE = None

# Chest ROI bounding box as (x, y, width, height).
# None means the chest must be detected automatically per frame.
CHEST_ROI_BBOX = None

# ---------------------------------------------------------------------------
# Motion extraction
# ---------------------------------------------------------------------------
# Optical flow method: "farneback" or "lucas_kanade".
OPTICAL_FLOW_METHOD = "farneback"

# Farneback optical flow parameters.
FARNEBACK_PYR_SCALE = 0.5
FARNEBACK_LEVELS = 3
FARNEBACK_WINSIZE = 15
FARNEBACK_ITERATIONS = 3
FARNEBACK_POLY_N = 5
FARNEBACK_POLY_SIGMA = 1.1

# Motion extraction method: "frame_difference" or "optical_flow".
MOTION_EXTRACTION_METHOD = "frame_difference"

# ---------------------------------------------------------------------------
# Signal processing (Butterworth bandpass filter)
# ---------------------------------------------------------------------------
# Sampling frequency in Hz (frames per second of the input video).
SAMPLING_FREQUENCY_HZ = 30.0

# Low cutoff frequency in Hz (typical respiration ~0.1 - 0.5 Hz).
LOW_CUT_HZ = 0.1

# High cutoff frequency in Hz.
HIGH_CUT_HZ = 1.0

# Filter order.
BUTTERWORTH_ORDER = 4

# ---------------------------------------------------------------------------
# Respiration estimation
# ---------------------------------------------------------------------------
# Minimum number of samples required to estimate a respiration rate.
MIN_SAMPLES_FOR_RATE = 30

# ---------------------------------------------------------------------------
# Anomaly detection
# ---------------------------------------------------------------------------
# Minimum signal duration (seconds) required before anomaly detection runs.
MIN_DURATION_SECONDS_FOR_ANOMALY = 10.0

# Ratio of rolling motion energy to baseline energy below which a window
# counts as "low motion". Generic scaling value, not a clinical threshold.
RATIO_TO_BASELINE = 0.3

# Number of consecutive low-motion windows required before flagging.
CONSECUTIVE_WINDOWS_REQUIRED = 3

# Duration (seconds) of each rolling analysis window.
WINDOW_SECONDS = 5.0

# Minimum lag-1 autocorrelation for a window to count as periodic.
# Generic signal-quality criterion, not a clinical threshold.
PERIODICITY_MIN_CORRELATION = 0.5

# Absolute RMS below which a window counts as low-amplitude motion.
# Generic scaling value, not a clinical threshold.
LOW_AMPLITUDE_REFERENCE = 0.05

# ---------------------------------------------------------------------------
# Stress scoring
# ---------------------------------------------------------------------------
# Weight for the respiration component (0.0 to 1.0).
STRESS_WEIGHT_RESPIRATION = 0.5

# Weight for the anomaly component (0.0 to 1.0).
STRESS_WEIGHT_ANOMALY = 0.5

# Composite stress score output range (generic, not clinical thresholds).
STRESS_SCORE_MIN = 0.0
STRESS_SCORE_MAX = 100.0

# Weights for normalized motion-signal features used in the composite score.
# These weights are configurable and have no clinical meaning by themselves.
STRESS_WEIGHT_MOTION_VARIABILITY = 0.4
STRESS_WEIGHT_MOTION_AMPLITUDE = 0.3
STRESS_WEIGHT_MOTION_IRREGULARITY = 0.3

# Minimum number of samples required to compute normalized motion features.
STRESS_MIN_SAMPLES = 20

# Reference amplitude for normalization (typical motion-signal magnitude).
# This is a generic scaling constant, not a clinical threshold.
STRESS_REFERENCE_AMPLITUDE = 1.0

# Reference coefficient-of-variation for normalization.
STRESS_REFERENCE_VARIABILITY = 1.0
