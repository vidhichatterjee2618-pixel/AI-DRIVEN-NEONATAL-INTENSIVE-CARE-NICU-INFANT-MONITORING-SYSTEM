# AI-Driven NICU Infant Monitoring System — Prototype

**Academic proof of concept. NOT a medical device. NOT clinically validated.**

Non-contact, camera-based estimation of infant respiration rate and posture from video, with a
caregiver dashboard, a 3D avatar visualizer, and a reproducible evaluation harness.

```
nicu-vision/
├── vision/          # CV pipeline (pose, ROI, motion, respiration, anomaly)
├── bridge/          # module entry point for server.py
├── web/             # Caregiver dashboard (PWA)
├── threejs/         # Interactive 3D avatar visualizer
├── tests/           # pose/posture tests + pipeline smoke tests
├── models/          # MediaPipe pose_landmarker_lite.task (downloaded)
├── data/            # Synthetic fixture, ground truth, telemetry JSONL
├── main.dart        # Flutter app sources (theme.dart, pubspec.yaml)
└── server.py, run.py
```

## Quick start — one command, laptop + phone

```bash
pip install -r requirements.txt
python run.py            # or: start.bat   on Windows
```

That single command:

1. uses the demo fixture in `data/` (generates it only when the generator is present),
2. starts the telemetry bridge on `0.0.0.0:8765`,
3. serves the UIs on `0.0.0.0:8123`,
4. opens the dashboard on your laptop,
5. prints the URLs to type on your phone.

It refuses to start if either port is already taken, rather than silently clobbering a running instance.

```
======================================================
  NICU Infant Monitor - academic prototype, NOT a medical device
======================================================
  Laptop  dashboard : http://127.0.0.1:8123/web/index.html
           3D view  : http://127.0.0.1:8123/threejs/index.html
  Phone   dashboard : http://192.168.31.93:8123/web/index.html
           3D view  : http://192.168.31.93:8123/threejs/index.html
```

### Using it on a phone

1. Phone and laptop on the **same Wi-Fi**.
2. Open the phone dashboard URL in Chrome/Safari.
3. **Install:** Chrome menu → *Add to Home screen* (an in-app **Install** button appears once the PWA
   criteria are met). It then launches full-screen like a native app.
4. Turn on **alerts** (🔇 button) to get an audible tone on critical events — mobile browsers block
   audio until you interact with the page.

If the page will not load on the phone, Windows Firewall is blocking inbound traffic. Allow Python on
ports 8123 and 8765 for *Private* networks:

```powershell
New-NetFirewallRule -DisplayName "NICU UI"     -Direction Inbound -LocalPort 8123 -Protocol TCP -Profile Private -Action Allow
New-NetFirewallRule -DisplayName "NICU Bridge" -Direction Inbound -LocalPort 8765 -Protocol TCP -Profile Private -Action Allow
```

### Running the pieces separately

```bash
python -m bridge.server --video data/synthetic_test.mp4   # telemetry bridge
python -m http.server 8123                               # static UIs
```

### Offline / recorded demo (no bridge needed)

```bash
python -m vision.tools.run_video --video data/synthetic_test.mp4 --out data/synthetic_test.jsonl
```
```
http://127.0.0.1:8123/web/index.html?mock=/data/synthetic_test.jsonl&instant=1
```
`&instant=1` renders the whole run at once; `&speed=20` replays it in near-real time.

## Command reference

| Command | Purpose |
|---|---|
| `python run.py --camera 0` | live webcam instead of a file |
| `python run.py --motion diff` | frame-difference motion instead of optical flow |
| `python -m vision.tools.run_video --video X --out Y.jsonl` | run the pipeline, emit telemetry |
| `python -m vision.tools.pose_check --jsonl data/synthetic_test.jsonl` | pose/posture summary from recorded landmarks |
| `python -m vision.tools.pose_check --video X` | pose/posture summary from a video (needs MediaPipe) |
| `python -m unittest discover -s tests` | run all tests (37) |

## Optical flow backends

`--motion` selects the motion implementation:

| Backend | Status | Notes |
|---|---|---|
| `flow` (default) | included | Farneback dense optical flow, soft ellipse mask, ROI normalised |
| `diff` | included | frame difference; cheaper, noisier, useful as a comparison point |
| `pyflow` | **not bundled** | the vendored C++ backend is not part of this checkout; selecting it raises a clear error |

## Pipeline

| Stage | Module | Notes |
|---|---|---|
| Pose tracking | `vision/pose.py` | MediaPipe PoseLandmarker (Tasks API). Throttled to every Nth frame. Degrades to a fixed chest ROI if the model or detection is unavailable. One-Euro keypoint smoothing, glitch rejection, jitter/stability metrics; see `vision/POSE.md`. |
| Chest ROI | `vision/roi.py` | Derived from shoulder/hip keypoints, EMA-smoothed. Falls back to a configurable central box. |
| Motion extraction | `vision/motion.py` | Dense optical flow (Farneback, PyFlow or frame diff), weighted by a soft elliptical **core mask**. |
| Bandpass | `vision/respiration.py` | Butterworth SOS filter, 0.3–1.5 Hz (18–90 bpm), Savitzky-Golay detrend. |
| Rate estimation | `vision/respiration.py` | Sliding-window FFT with parabolic peak interpolation + spectral confidence; peak-interval cross-check. |
| Anomaly / stress | `vision/anomaly.py` | Breath-gap apnea detection (clinical 20 s definition), RR variability, posture irregularity → composite 0–1 stress score. Posture rules live in `vision/posture.py` (tested offline; see `vision/POSE.md`). |

Two design points worth calling out, both found by measurement rather than assumption:

- **Core masking matters.** `mean(|flow|)` rectifies the flow field, because chest expansion reverses
  direction on exhale. That injects a strong 2nd harmonic which can beat the true fundamental and pins
  the estimate at the top of the band. Restricting the flow average to a central ellipse cut the
  2nd-harmonic ratio from 0.84 to 0.11 and roughly doubled spectral SNR
  (verified with a sine-wave unit test and the synthetic run).
- **Apnea needs an absolute gate, not just relative prominence.** A prominence-only detector finds
  "peaks" in near-silence. Breath detection is gated against a long-horizon amplitude baseline, so a
  quiet signal yields *no* breath rather than spurious ones.

## Telemetry schema

One JSON record per frame, shared by all four tracks (`vision/schema.py`, `SCHEMA_VERSION = 1`):

```jsonc
{
  "schema_version": 1,
  "timestamp": 1752000000.123, "monotonic": 41.2, "frame_index": 1236,
  "source": "synthetic", "fps": 30.0, "roi": {"x":370,"y":238,"w":221,"h":158}, "roi_mode": "pose",
  "respiration": { "rate_bpm": 45.2, "confidence": 0.23, "spectral_peak_hz": 0.753,
                   "seconds_since_breath": 0.3, "breaths_detected": 118 },
  "pose":        { "detected": true, "posture": "supine", "posture_score": 0.82,
                   "landmarks": { "nose": [0.5, 0.22, 0.0], "...": [] } },
  "stress":      { "score": 0.06, "band": "normal", "apnea": false, "apnea_seconds": 0.0,
                   "contributors": [], "detail": {} },
  "alerts":      [ { "kind": "apnea", "severity": "critical", "message": "...", "started_at": 55.5 } ]
}
```

## WebSocket bridge

`python -m bridge.server --video <path> --port 8765`

| Message | Direction | Payload |
|---|---|---|
| `snapshot` | server → client on connect | latest frame + recent history + alerts + stats |
| `telemetry` | server → client, broadcast | one schema record, added `seq` |
| `alert` | server → client | a single alert event |
| `ping` / `pong` | either | keepalive |
| `request_history` | client → server | `{n: 300}` |
| `request_snapshot` | client → server | full resync |

## Evaluation

The evaluation harness (`evaluation/`) is **not** part of this checkout. The numbers below were
measured by running `vision.tools.run_video` on the fixture and comparing each frame with the
`bpm_true` label in `data/synthetic_test.truth.json`.

### Measured results (synthetic fixture, 104 s)

| Metric | Value |
|---|---|
| Median absolute error | **0.78 bpm** |
| MAE | 5.39 bpm |
| Within 10 bpm | 80.0 % |
| Rate bias | +0.84 bpm |
| Harmonic-error rate | 6.0 % |
| Apnea events detected | 1 / 1 (no false alarm) |
| Apnea detection latency | 20.6 s from apnea onset (20 s is the clinical threshold) |
| Throughput | ~43 fps at 960×720, single thread, pose unavailable (fallback ROI) |

Per-segment medians: 44.8 bpm (true 45), 77.4 (true 78), 45.0 (true 45), and 56.2 in the irregular
segment (true 42.8), where the 8 s window cannot follow the injected jitter. Residual error is
concentrated at segment boundaries, where the window inherently lags.

## Flutter app

The Dart sources are at the repository root (`main.dart`, `theme.dart`, `pubspec.yaml`).

**This code has not been compiled or run** — no Flutter SDK was available in this environment. Treat
it as source to review, not a verified build. To use it:

```bash
cd flutter
flutter create .            # generates the platform scaffolding
flutter pub get
flutter run --dart-define=WS_HOST=10.0.2.2   # 10.0.2.2 = host loopback from an emulator
```

`AndroidManifest.xml` sets `usesCleartextTraffic="true"` so plain `ws://` reaches a local bridge.
Remove that before any real deployment.

The `web/` PWA is the verified alternative: it was built and screenshotted against real pipeline
output and needs no extra toolchain.

## Known limitations

- Respiration accuracy figures above are measured on a **synthetic fixture**, not on infant video.
  They validate the signal-processing chain end-to-end; they are not a clinical accuracy claim.
- **No AIR-125/AIR-400 evaluation has been run.** The harness is written and ready, but the dataset is
  license-gated and has not been obtained. There is currently no reportable accuracy number against
  real annotated infant data.
- MediaPipe Pose is trained on adults and does **not** detect a pose in the synthetic fixture, so the
  pose-derived chest ROI and posture scoring are exercised only via injected landmarks and on real
  video. The pipeline falls back to a fixed central ROI, which is why `roi_mode` reads `fallback`.
- The pose model is bundled (`models/pose_landmarker_lite.task`), but MediaPipe needs system GL
  libraries (`libEGL`). This build machine does not have them, so the run above uses the fallback ROI.
  The MediaPipe adapter itself is covered by a stubbed test; run `pose_check --video <clip>` on a
  laptop to confirm real inference.
- Calibration defaults were tuned on the synthetic fixture only. Re-tune on AIR-125/AIR-400 once
  the licensed data is available; do not quote synthetic-tuned numbers as dataset results.
- Throughput is ~43 fps at 960×720 on the synthetic fixture (fallback ROI, single thread). Pose
  inference adds cost that was not measurable on this build machine.
- The service worker caches assets network-first. After editing `web/`, hard-refresh once or bump
  `CACHE` in `web/sw.js`, otherwise a phone may keep serving the old build.
- `threejs/index.html` loads Three.js from a CDN and needs network access on first load.
- Phone access requires both devices on the same network and inbound firewall access to ports
  8123/8765.