# NICU Respiration Estimation Module

AI-Driven Neonatal Intensive Care (NICU) Infant Monitoring System
**Your module:** Vitals / Respiration Estimation and Signal Processing

This module processes a pre-recorded infant video and produces the agreed JSON
output for integration with Flutter, Firebase, and 3D visualization modules.

> **Status:** The full pipeline is implemented: video validation, manual chest
> ROI selection, motion extraction (frame differencing / Farneback optical flow),
> Butterworth bandpass filtering with plots, FFT-based respiration rate
> estimation, anomaly detection, and composite stress scoring. Unavailable
> values are `null`. This is an **academic prototype** with **no clinical
> validation**.

---

## Pipeline overview

```
video file
  -> video_processor.py      validate video, metadata, frames + timestamps
  -> chest_roi.py            manual ROI on first frame, same ROI on all frames
  -> motion_extractor.py     frame difference / optical flow -> 1-D motion signal
  -> signal_processor.py     Butterworth bandpass filter + raw/filtered plots
  -> respiration_estimator   dominant FFT frequency -> breaths per minute
  -> anomaly_detector.py     sustained low motion + loss of periodicity
  -> stress_calculator.py    composite 0-100 score from normalized motion features
  -> json_formatter.py       agreed JSON contract (null for unavailable values)
```

Run the pipeline with `--pipeline`. Without it, `main.py` runs the video/ROI/motion
inspection mode only and does not write measurements.

---

## Folder Structure

```
NICU_Respiration_Module/
├── main.py                     # Entry point / pipeline orchestrator
├── video_processor.py          # Video loading, metadata, frame extraction
├── chest_roi.py                # Manual chest ROI selection and cropping
├── motion_extractor.py         # Frame differencing & optical flow motion signal
├── signal_processor.py         # Butterworth bandpass filter + signal plots
├── respiration_estimator.py    # Respiration rate estimation (bpm, FFT-based)
├── anomaly_detector.py         # Apnea-like anomaly detection
├── stress_calculator.py        # Composite 0-100 stress score
├── json_formatter.py           # Agreed JSON output structure
├── config.py                   # All configurable parameters
├── requirements.txt            # Python dependencies
├── README.md                   # This file
├── data/                       # Place input videos here
└── outputs/                    # JSON results, sample frames and plots
```

---

## Purpose of Each Python File

| File | Purpose |
|------|---------|
| `main.py` | Runs the inspection mode or the full pipeline and writes JSON with `--pipeline`. |
| `video_processor.py` | Validates videos, reports metadata, extracts frames + timestamps, saves sample frames. |
| `chest_roi.py` | Manual chest ROI selection/cropping (no YOLO or pretrained models). |
| `motion_extractor.py` | Computes frame differences and optical flow; produces a 1-D motion signal and visualizations. |
| `signal_processor.py` | Designs and applies a Butterworth bandpass filter; saves raw and filtered signal plots. |
| `respiration_estimator.py` | Estimates respiration rate in breaths per minute using FFT peak detection. |
| `anomaly_detector.py` | Detects apnea-like absence of periodic motion using configurable, generic thresholds. |
| `stress_calculator.py` | Computes a 0-100 composite score from normalized raw motion-signal features. |
| `json_formatter.py` | Formats results into the agreed JSON structure (null for unavailable values). |
| `config.py` | Central location for all tunable parameters and paths. |

---

## Technology Stack

- Python 3.10+
- OpenCV (`opencv-python`) - video processing, optical flow
- NumPy - numerical operations
- SciPy - Butterworth filtering and zero-phase filtering
- Matplotlib - raw/filtered signal plots
- Pandas - available for data handling if required

No pretrained models, YOLO, face detection, or deep-learning dependencies are used.

---

## Installation

1. Open a terminal in the project workspace (the folder that contains `NICU_Respiration_Module/`).

2. (Recommended) Create and activate a virtual environment:

   ```powershell
   python -m venv venv
   venv\Scripts\activate
   ```

3. Install dependencies:

   ```powershell
   pip install -r NICU_Respiration_Module/requirements.txt
   ```

   Packages: `opencv-python>=4.5.0`, `numpy>=1.21.0`, `scipy>=1.7.0`,
   `matplotlib>=3.4.0`, `pandas>=1.3.0`.

---

## Terminal Commands to Run

### 1. Install dependencies (one-time)

```powershell
pip install -r NICU_Respiration_Module/requirements.txt
```

### 2. Inspect a video (metadata + sample frames)

```powershell
cd NICU_Respiration_Module
python main.py --video data/demo-air-400-s05-23.mp4
```

This prints video metadata, extracts all frames with timestamps, and saves three
evenly spaced sample frames to `outputs/`.

### 3. Select a chest ROI

```powershell
# Interactively draw the chest ROI on the first frame (GUI required)
python main.py --video data/demo-air-400-s05-23.mp4 --select-roi

# Or pass explicit coordinates: x,y,width,height
python main.py --video data/demo-air-400-s05-23.mp4 --roi 650,380,850,450

# Show cropped ROI frames in OpenCV windows (GUI required)
python main.py --video data/demo-air-400-s05-23.mp4 --select-roi --display
```

The same ROI is applied to every frame. Cropped samples are saved as
`outputs/chest_roi_XX_frameYYYY.png`, and the annotated first frame is saved as
`outputs/chest_roi_overlay.png`.

### 4. Run the full pipeline and write JSON

```powershell
python main.py --video data/demo-air-400-s05-23.mp4 --roi 650,380,850,450 --pipeline
```

The pipeline regenerates, on every run:

- frame-difference and optical-flow visualizations in `outputs/`
- `outputs/raw_signal.png` and `outputs/filtered_signal.png`
- `outputs/respiration_output.json`

Custom destination:

```powershell
python main.py --video data/demo-air-400-s05-23.mp4 --roi 650,380,850,450 --pipeline --output outputs/respiration_output.json
```

Running `python main.py` without `--video` prints usage instructions instead of
inventing measurements.

### 5. Verify imports and synthetic tests

```powershell
python -c "import config, video_processor, chest_roi, motion_extractor, signal_processor, respiration_estimator, anomaly_detector, stress_calculator, json_formatter, main; print('All modules imported successfully.')"

python respiration_estimator.py
python anomaly_detector.py
python stress_calculator.py
```

---

## Module APIs

### Video processor

| Function | Returns | Purpose |
|----------|---------|---------|
| `load_video(path)` | `(capture, error)` | Opens and validates a video; capture is `None` on failure. |
| `get_video_metadata(path)` | `dict` | FPS, frame count, width, height, duration, warnings, error. |
| `extract_frames(path)` | `dict` | Frames + timestamps in seconds, warnings, error. |
| `save_sample_frames(...)` | `List[str]` | Writes evenly spaced PNG frames. |
| `display_video_info(path)` | `bool` | Prints metadata in a readable table. |

Unavailable values are `None`. Timestamps are `None` when FPS is invalid because
they cannot be derived without a real frame rate.

### Chest ROI

| Function | Returns | Purpose |
|----------|---------|---------|
| `validate_roi(bbox, frame_shape)` | `(roi, error)` | Checks numeric values, positive size, and frame bounds. |
| `select_roi_interactive(frame)` | `(roi, error)` | Mouse selection using `cv2.selectROI`. |
| `extract_roi_from_frames(frames, bbox)` | `dict` | Applies the same ROI to every frame. |
| `save_roi_samples(...)` | `List[str]` | Saves evenly spaced cropped frames. |
| `save_roi_overlay(...)` | `Optional[str]` | Saves a frame with the ROI rectangle drawn. |

### Motion, filtering and estimation

| Function | Returns | Purpose |
|----------|---------|---------|
| `extract_motion_signal_from_roi_frames(...)` | `dict` | 1-D motion signal + visualizations from ROI frames. |
| `bandpass_filter(data, lowcut, highcut, fs, order)` | `(signal, error)` | Butterworth zero-phase bandpass filtering. |
| `filter_and_plot(signal_data, output_dir, lowcut, highcut, fs, order)` | `dict` | Filters and writes raw/filtered plots. |
| `estimate_respiration_rate(filtered_signal, fs)` | `Optional[float]` | FFT dominant frequency in bpm. |
| `detect_apnea_like_anomaly(motion_signal, fs, ...)` | `Optional[bool]` | Sustained low-motion / periodicity check. |
| `calculate_stress_score_from_signal(motion_signal, ...)` | `Optional[float]` | Composite 0-100 score from raw motion features. |

---

## Example JSON output

When all measurements are available:

```json
{
  "vitals": {
    "respiration_rate": 22.73,
    "stress_score": 72.52,
    "anomaly_detected": false
  },
  "alert": {
    "is_active": false,
    "severity": "normal",
    "message": null
  }
}
```

When data are insufficient (for example no ROI was selected):

```json
{
  "vitals": {
    "respiration_rate": null,
    "stress_score": null,
    "anomaly_detected": null
  },
  "alert": {
    "is_active": false,
    "severity": "normal",
    "message": null
  }
}
```

The structure is unchanged from the team agreement. `None` in Python becomes
`null` in JSON. JSON formatting lives entirely in `json_formatter.py`, so
teammates can import `format_output()` without pulling in video or signal code.

**Alert mapping:** `anomaly_detected = None` or `False` gives
`is_active = false`, `severity = "normal"`, `message = null`. `True` gives
`is_active = true`, `severity = "elevated"`, `message = "Anomaly detected"`.
These are prototype labels, not clinical alert classifications.

---

## Configurable parameters (`config.py`)

- Video: `INPUT_VIDEO_PATH`, `OUTPUT_DIR`, `OUTPUT_JSON_FILE`
- Motion: `MOTION_EXTRACTION_METHOD`, Farneback parameters
- Filtering: `LOW_CUT_HZ`, `HIGH_CUT_HZ`, `BUTTERWORTH_ORDER`
- Respiration: `MIN_SAMPLES_FOR_RATE`
- Anomaly: `MIN_DURATION_SECONDS_FOR_ANOMALY`, `RATIO_TO_BASELINE`,
  `CONSECUTIVE_WINDOWS_REQUIRED`, `WINDOW_SECONDS`
- Stress: `STRESS_SCORE_MIN/MAX`, feature weights, `STRESS_MIN_SAMPLES`,
  normalization references

---

## Current limitations (important)

1. **No clinical validation.** Rates, anomaly flags, stress values, and alert
   labels are prototype indicators only. They must not be used for clinical
   decisions.
2. **Manual ROI only.** Automatic chest detection is not implemented. You must
   pass `--roi` or use `--select-roi`. A poor ROI directly degrades every later
   stage.
3. **Motion artifacts.** Frame differencing and optical flow respond to
   whole-body movement, blanket motion, camera shake, and illumination changes
   as well as breathing.
4. **FFT resolution and window length.** Respiration rate is the dominant
   spectral peak in the 0.1-1.0 Hz band. Very short clips, very low FPS, or
   irregular breathing can give an unreliable peak; the estimator returns
   `None` on insufficient data but cannot detect every unreliable peak.
5. **Generic thresholds.** Anomaly and stress thresholds are configurable
   generic constants, not clinically derived limits.
6. **Stress uses the raw motion signal.** The composite score is computed from
   normalized raw motion features (amplitude, variability, irregularity), not
   from the filtered signal or from a physiological model.
7. **GUI requirement.** `--select-roi` and `--display` need a desktop GUI. In a
   headless environment, use `--roi` and inspect saved PNG files.
8. **No ground truth.** No reference respiration sensor is integrated, so
   accuracy has not been measured against a clinical standard.

---

## Integration requirement

Your module's JSON output matches the agreed structure. Flutter, Firebase, and
3D visualization modules can consume `outputs/respiration_output.json` or import
`format_output()` directly. No pretrained model files need to be downloaded.
