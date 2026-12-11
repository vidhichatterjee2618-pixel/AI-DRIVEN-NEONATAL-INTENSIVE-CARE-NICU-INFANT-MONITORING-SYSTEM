# AI-Driven NICU Infant Monitoring System — Prototype

**Academic replay and evaluation prototype. NOT a medical device. NOT clinically validated. Nothing it
shows is a clinical diagnosis.**

Non-contact, camera-based estimation of infant respiration rate and posture from prerecorded video,
with a caregiver dashboard, a Flutter Android app, two 3D viewers, and a reproducible evaluation harness.
This folder is the integration hub: the launcher, the CV pipeline and the telemetry bridge live here,
and the sibling folders plug into it.

```
<workspace>/
├── nicu_cv/                    # this folder: pipeline + bridge + launcher + web UIs
│   ├── vision/                 # CV pipeline (pose, ROI, motion, respiration, anomaly) + telemetry.py (contract v2)
│   ├── bridge/                 # server entry point, sessions.py (SQLite history), acceptance.py
│   ├── web/                    # caregiver dashboard (PWA)            -> /web/index.html
│   ├── threejs/                # simple 3D posture view               -> /threejs/index.html
│   ├── tests/                  # pose/posture, pipeline and integration regression tests
│   ├── models/                 # MediaPipe pose_landmarker_lite.task
│   ├── data/                   # synthetic fixture + truth; data/runtime/ = history DB (git-ignored)
│   └── server.py, run.py, start.bat
├── 3d-visualization/           # full 3D avatar module (GLB)          -> /viz/index.html?live=1
├── nicu_mobile/                # Flutter Android app (live mode via --dart-define=NICU_WS_URL=...)
├── vitals-respiration-module/  # standalone batch respiration module (offline, manual ROI)
└── attic/                      # files moved out of the way during integration (see attic/README.md)
```

## Clean-start walkthrough (integrated system)

### Required versions (as verified on 2026-12-11)

| Component | Version used for verification |
|---|---|
| Python | 3.13.18 (3.10+ expected to work) |
| Python packages | opencv-python 5.1.0.95, mediapipe 1.3.0, numpy 2.5.5, scipy 1.18.1, websockets 17.4, h5py 3.16.0 (`requirements.txt`) |
| MediaPipe on Linux | needs `libegl1 libgles2` (without them pose falls back to the fixed chest box) |
| Flutter / Dart | Flutter 3.50.0 stable, Dart 3.14.0 (`nicu_mobile/pubspec.lock` unchanged) |
| Node.js (tests only) | 22.x, for `node --test` in `3d-visualization` |
| Browser | any current Chrome/Edge/Firefox; the 3D pages load three.js 0.160.0 from a CDN on first load |

### Environment variables and build-time settings

| Name | Where | Purpose |
|---|---|---|
| `NICU_WS_URL` | `flutter run --dart-define=NICU_WS_URL=...` | bridge URL for the Flutter app; empty = original mock/demo mode |
| `NICU_VIZ_DIR` | launcher (optional) | path of the 3D module served at `/viz/` (default `../3d-visualization`) |
| `NICU_E2E_WS_URL`, `NICU_E2E_REPORT`, `NICU_E2E_FOLLOW_SECONDS`, `NICU_E2E_EXPECT_ALERT` | Flutter e2e test | run `test/live_bridge_e2e_test.dart` against a live bridge |
| `VITE_FIREBASE_*` | `3d-visualization/.env` | Firebase adapter of the 3D module; not used by this integration (no project/credentials were supplied) |

No secrets are needed to run the integrated system.

### Dataset paths

| Data | Path | Notes |
|---|---|---|
| Synthetic fixture (supplied) | `nicu_cv/data/synthetic_test.mp4` + `.truth.json` | 104 s, 30 fps, annotated apnea 34–64 s |
| AIR-400 demo clip (genuine infant video) | **outside the repository**, e.g. `../footage/demo-air-400-s05-23.mp4` | download command below; never commit it |
| AIR-400 annotation for the same clip | `../footage/S05_23.hdf5` | `S05/out/23.hdf5` on the dataset server |
| History database | `nicu_cv/data/runtime/nicu_history.sqlite3` | created on first run, git-ignored; `--db` to change |

### Service startup order

1. **Bridge + UIs** (one command): `python run.py` — starts the telemetry bridge (`ws://0.0.0.0:8765`),
   starts a replay session of the chosen clip, and serves the UIs on `http://0.0.0.0:8123`.
2. **Viewers**: open the printed URLs (dashboard, `/viz/index.html?live=1`, `/threejs/index.html`).
3. **Flutter app**: `flutter run --dart-define=NICU_WS_URL=ws://10.0.2.2:8765` (emulator) or the
   laptop's LAN IP (phone). Order of 2 and 3 does not matter; late joiners get a snapshot of the
   current session.

### Run the normal demo

```bash
cd nicu_cv
pip install -r requirements.txt
python run.py                       # synthetic fixture, real time; Windows: start.bat
# or the genuine clip:
python run.py --video ../footage/demo-air-400-s05-23.mp4
```

Open:

| View | URL |
|---|---|
| Caregiver dashboard | `http://127.0.0.1:8123/web/index.html` |
| 3D avatar module (GLB, live) | `http://127.0.0.1:8123/viz/index.html?live=1` |
| Simple 3D posture view | `http://127.0.0.1:8123/threejs/index.html` |

The 3D module keeps its original stand-alone mode (`/viz/index.html` without `?live=1`, or
`python -m http.server 3000` inside `3d-visualization/`). The replay runs at source speed (`--speed 2`
for faster), ends with `session_end: completed`, and the bridge stays up: **New session** comes from
any client sending `{"type":"start_session"}` (the Flutter app's `requestNewSession()` does this), or
`--loop` starts one automatically after each completed replay.

### Run the alert demo

The supplied synthetic fixture contains an annotated 30 s breathing pause (34–64 s). Replaying it
raises exactly **one** apnea event at ≈54.6 s (20 s rule), labelled **TEST** because the clip is synthetic:

```bash
python run.py --video data/synthetic_test.mp4 --speed 2
```

For any clip, `--inject-pause START:DURATION` adds a deterministic **TEST** pause at the motion-signal
input while tracking stays valid (for example `--inject-pause 20:30`). The event appears in the
dashboard alert list, in the Flutter Alerts tab and dashboard banner, in the 3D module's console, and
in the history database (`request_events`). Reconnecting or replaying the snapshot does not duplicate
it (`event_id` is unique).

### Android connection settings

| Target | `NICU_WS_URL` |
|---|---|
| Android emulator on the same laptop | `ws://10.0.2.2:8765` (10.0.2.2 = host loopback) |
| Physical phone, same Wi-Fi | `ws://<laptop LAN IP>:8765` (the launcher prints it) |

```bash
cd ../nicu_mobile
flutter pub get
flutter run --dart-define=NICU_WS_URL=ws://10.0.2.2:8765
```

`AndroidManifest.xml` now declares `INTERNET` and `usesCleartextTraffic="true"` so plain `ws://`
reaches a LAN bridge (academic prototype only; remove before any real deployment). On Windows, allow
Python through the firewall on ports 8123 and 8765 for Private networks (commands below).

### Genuine infant footage (AIR-400)

| Item | Value |
|---|---|
| Source | AIR-400 quickstart demo video, linked from https://github.com/michaelwwan/air-400#quickstart-inference |
| URL | https://coe.northeastern.edu/Research/AClab/AIR-400/demo-air-400-s05-23.mp4 |
| Clip identifier | `demo-air-400-s05-23` = AIR-400 subject **S05**, video **23** (byte-identical to `S05/23.mp4`, SHA-256 `66b987a4…96f5`) |
| Format | 1920×1080, 10 fps, 608 frames (60.8 s) |
| Reference annotation | `S05/out/23.hdf5` (`respiration`, 600 samples at 10 Hz, one Gaussian bump per breath; 23 breaths) |
| Usage conditions | Linked by the dataset authors (Northeastern University ACLab) in the official quickstart as the input for trying the method. The dataset server's `readme.txt` and index state no separate licence terms; the GitHub repository (code) is MIT-licensed and asks users to cite *Overcoming Small Data Limitations in Video-Based Infant Respiration Estimation* (WACV 2026). This project therefore uses it for academic replay/evaluation only, cites the paper, and does not redistribute the video or any frame. Confirm with the authors before any other use. |

```bash
mkdir -p ../footage && cd ../footage
curl -LO https://coe.northeastern.edu/Research/AClab/AIR-400/demo-air-400-s05-23.mp4
curl -L -o S05_23.hdf5 https://coe.northeastern.edu/Research/AClab/AIR-400/S05/out/23.hdf5
cd ../nicu_cv
python run.py --video ../footage/demo-air-400-s05-23.mp4 --record ../footage/air_session.jsonl
python -m vision.tools.eval_air --telemetry ../footage/air_session.jsonl --annotation ../footage/S05_23.hdf5 --fps 10
```

The footage and the recorded telemetry stay outside the repository (`.gitignore` blocks `*.mp4`,
`*.hdf5`, `data/runtime/`). The HTTP server refuses to serve anything under `/data/` except `.jsonl`.

### Verify

```bash
python -m unittest discover -s tests                     # CV + integration tests (48)
python -m bridge.acceptance --speed 4 --expect-alerts 1 --test-session   # 17 live acceptance checks
cd ../3d-visualization && node --test tests/*.test.mjs && python test_suite.py
cd ../nicu_mobile && flutter analyze && flutter test
NICU_E2E_WS_URL=ws://127.0.0.1:8765 flutter test test/live_bridge_e2e_test.dart   # with run.py running
```

## Quick start — one command, laptop + phone

```bash
pip install -r requirements.txt
python run.py            # or: start.bat   on Windows
```

That single command:

1. uses the demo fixture in `data/` (or `--video <path>`; a missing file stops with exit code 2),
2. starts the telemetry bridge on `0.0.0.0:8765` and one replay session,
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
python -m bridge.server --video data/synthetic_test.mp4   # telemetry bridge (one session, then idle)
python -m http.server 8123                               # static UIs (no /viz route; use run.py for that)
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
| `python run.py --speed 2` | replay at 2x source speed (default 1.0 = real time) |
| `python run.py --inject-pause 20:30` | alert demo: deterministic TEST pause at the motion input |
| `python run.py --loop` | start a new session after each completed replay |
| `python run.py --record out.jsonl` | also write every published record (for evaluation) |
| `python run.py --media-dir ../footage` | clips the UIs may start by name (`start_session {clip}`) |
| `python -m vision.tools.eval_air --telemetry X.jsonl --annotation Y.hdf5 --fps 10` | MAE against an AIR annotation |
| `python -m bridge.acceptance --speed 4 --expect-alerts 1 --test-session` | live acceptance checks (17) |
| `python -m unittest discover -s tests` | run all tests (48) |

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

One JSON record per frame (`vision/schema.py`, `SCHEMA_VERSION = 1`), extended additively by the
integration adapter `vision/telemetry.py` (**contract v2**). The bridge, the dashboard, both 3D views
and the Flutter app all read this one shape.

```jsonc
{
  "schema_version": 1, "contract_version": 2,
  "session_id": "S-20261211T152641Z-5a8715",      // one per replay; clients drop other sessions
  "seq": 451,                                     // 1.. per session, strictly increasing
  "source_ts_s": 45.0,                            // source media time in seconds (frame_index / fps)
  "monotonic": 45.0, "frame_index": 450, "fps": 10.0,
  "wall_ts": 1797002846.2, "timestamp": 1797002846.2,   // wall clock, epoch seconds
  "status": "ok",          // ok | warming_up | no_estimate | tracking_lost | invalid_input ("ended" via session_end)
  "tracking": { "state": "pose", "pose_detected": true, "pose_stale": false, "roi_mode": "pose" },
  "signal_quality": { "motion_valid": true, "confidence": 0.21, "signal_age_s": 45.0 },
  "respiration": { "rate_bpm": 73.7, "confidence": 0.21, "seconds_since_breath": 0.4, "...": "..." },
  "pose":  { "detected": true, "posture": "right_lateral", "landmarks": { "nose": [0.51, 0.32, -0.4], "...": [] } },
  "stress": { "score": 0.06, "band": "normal", "apnea": false, "...": "..." },
  "anomaly": { "score": 0.06, "band": "normal", "apnea": false, "active_event_id": null },
  "alerts": [ { "event_id": "S-…:apnea:54.57", "kind": "apnea", "severity": "critical",
                "message": "TEST: No breath detected for 20 s", "started_at": 54.57, "test": true, "label": "TEST" } ],
  "history_snapshot": false,                      // true on the rows the bridge persisted
  "contract": {                                   // Flutter MonitoringModel + 3D JSONParser shape
    "infant_id": "NICU_001", "session_id": "…", "seq": 451, "status": "ok", "timestamp": 1797002846,
    "source_ts_s": 45.0,
    "pose":   { "shoulder_position": [0.52, 0.41], "hip_position": [0.47, 0.63],
                "orientation": "right lateral", "posture_label": "right_lateral",
                "tracking_state": "pose", "landmarks": { … }, "coordinates": "normalized_image_xy_down_origin_top_left" },
    "vitals": { "respiration_rate": 73.7, "respiration_confidence": 0.21, "stress_score": 6.0,
                "stress_band": "normal", "posture": "normal", "movement_status": "normal", "anomaly_detected": false },
    "alert":  { "is_active": false, "severity": "normal", "message": null, "event_id": null, "label": null }
  }
}
```

| Field | Contract |
|---|---|
| `session_id` | `S-<UTC start>-<6 hex>`; a `session_start` message resets every client |
| timestamps | `source_ts_s` = source media seconds (preserved through processing and replay); `wall_ts` / `timestamp` = epoch seconds (`contract.timestamp` is an int for Flutter; the 3D adapter converts it to ISO time) |
| respiration | `rate_bpm` / `vitals.respiration_rate` in breaths per minute, **`null` when there is no valid estimate, never 0** |
| quality / tracking | `signal_quality.motion_valid`, `confidence`; `tracking.state` = `pose` \| `fallback_roi` (pose never locked on, fixed chest box) \| `lost` (pose was tracked, then lost; motion not trusted) |
| landmarks | MediaPipe Pose names → indices: nose 0, left/right_eye 2/5, left/right_ear 7/8, mouth_left/right 9/10, left/right_shoulder 11/12, left/right_elbow 13/14, left/right_wrist 15/16, left/right_hip 23/24, left/right_knee 25/26, left/right_ankle 27/28 (`vision/telemetry.LANDMARK_IDS`). Coordinates are normalised image `[x, y, z]`: x right, y **down**, origin top-left, z relative depth |
| anomaly | `stress.score` 0–1 (`contract.vitals.stress_score` = ×100 for Flutter/3D), `band` normal/elevated/critical; events carry `event_id`, `started_at` (source s), `test`, `label` |
| states | `warming_up` (less than the 8 s window since the signal (re)started), `no_estimate` (valid signal but no rate, e.g. a quiet chest), `tracking_lost`, `invalid_input` (no valid motion sample this frame: first frame, ROI re-centred, unreadable crop), `ended` (`session_end`, reason `completed` / `stopped` / `error`) |

**Missing is never zero.** A frame without a valid motion sample is not fed to the estimator, a gap
longer than 1 s restarts warm-up, and the breath-gap (apnea) rule only runs on a valid signal, so a
lost or stale signal cannot raise a pause alert (`tests/test_integration.py`).

## WebSocket bridge

`python -m bridge.server --video <path> --port 8765` (normally started by `run.py`)

| Message | Direction | Payload |
|---|---|---|
| `snapshot` | server → client on connect / `request_snapshot` | current `session`, `latest`, `history` (this session), `alerts` (events of this session), `sessions` |
| `session_start` | server → all | new session metadata; clients clear their state |
| `telemetry` | server → all | one contract-v2 record |
| `alert` | server → all | one **new** event (stored first; a duplicate `event_id` is never re-sent) |
| `session_end` | server → all | `end_reason` completed / stopped / error, `error` text, `frames` |
| `history` / `sessions` / `events` | server → client | replies to `request_history {session_id}`, `request_sessions`, `request_events {session_id}` |
| `start_session` | client → server | `{clip?, inject_pause?, speed?}`; replies `start_ack` or `error` |
| `ping` / `pong` | either | keepalive |

Records whose `session_id` is not the current session are dropped by the bridge (`stale_dropped`) and
by every client, so an old replay can never overwrite current telemetry. History (sessions, events,
5 s snapshots plus one per event) is stored in SQLite and survives restarts.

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

Re-measured on 2026-12-11 before and after the integration changes (`run_video` on the fixture,
per-frame error vs `bpm_true`, apnea segment excluded): before MAE 5.36 / median 0.77 bpm / 80.2 %
within 10 bpm (n = 2081); after 5.37 / 0.78 / 80.1 % (n = 2080). The one-frame difference is the first
frame, which no longer counts as a zero-motion sample.

### AIR-400 demo clip (genuine infant video, S05/23)

Run through the live bridge at source speed (session `S-20261211T155035Z-5771c5`, 2026-12-11, final code) and
scored with `vision.tools.eval_air` against `S05/out/23.hdf5`:

| Metric | Value |
|---|---|
| Records | 608 published (all 608 frames; status ok 534, invalid_input 41, warming_up 33) |
| Excluded | 80 warm-up (t < 8 s), 8 after the 59.9 s annotation, 26 without a reference (fewer than 3 annotated breaths in the 8 s window) |
| Eligible / evaluated | 494 eligible, 29 with no estimate (null), **465 evaluated** |
| MAE | **46.7 bpm** (median 46.4; within 5 bpm: 0 %) |
| Mean reference vs estimate | 23.2 vs 69.9 bpm; 64.5 % of estimates are 1.8–3.2× the reference |
| Tracking | MediaPipe pose tracked the infant on every frame (`tracking.state = pose`) |

This is one clip of one subject, not a dataset result, and the defaults were tuned on the synthetic
fixture only. The estimator locks onto a harmonic / non-respiratory motion on this clip. No
parameters were changed after seeing this number; any re-tuning must keep a subject-level split (no
tuning on held-out AIR subjects).

## Flutter app

The Flutter app is `../nicu_mobile` (the earlier stub that lived here, `main.dart` / `theme.dart` /
`pubspec.yaml`, referenced files that never existed and is now in `../attic/nicu_cv_flutter_stub/`).
Live mode is opt-in, so the app's original mock/demo behaviour and its tests are unchanged:

```bash
cd ../nicu_mobile
flutter run --dart-define=NICU_WS_URL=ws://10.0.2.2:8765
```

In live mode `lib/services/telemetry_service.dart` (plain `dart:io` WebSocket, no new package)
feeds `MonitoringProvider.handleBridgeMessage`: the dashboard shows a live link/session/status strip,
the Alerts tab lists the bridge's events (TEST-labelled, de-duplicated by `event_id`), and the History
and Analytics tabs show the current session's rows persisted by the bridge.

## Known limitations

- Accuracy on genuine infant video is poor on the one clip evaluated (MAE 46.7 bpm, mostly a 2–3×
  harmonic). Synthetic-fixture numbers validate the signal chain only. Nothing here is a clinical claim.
- MediaPipe Pose is trained on adults. It tracks the AIR-400 demo infant, but does not detect a pose in
  the synthetic fixture, which therefore runs on the fixed chest box (`tracking.state = fallback_roi`).
- On Linux MediaPipe needs `libegl1 libgles2`; without them it reports `libEGL.so.1` missing and the
  pipeline uses the fixed chest box.
- Push notifications (FCM) are not implemented: there is no Firebase project or credentials. Alerts are
  delivered over the WebSocket to the dashboard, the Flutter app (in-app banner + Alerts tab) and the
  3D module. The 3D module's Firebase adapter is unchanged and unused.
- The Flutter app has not been run on an Android emulator or device in this integration (the build
  machine has no KVM). See the handoff report for the exact build status.
- The bridge runs one replay at a time; starting a session stops the previous one (`end_reason: stopped`).
- `invalid_input` appears briefly whenever the pose-derived chest box re-centres (one frame without a
  motion sample); the rate is shown as unavailable for that frame rather than invented.
- The service worker caches assets network-first. After editing `web/`, hard-refresh once or bump
  `CACHE` in `web/sw.js`.
- `threejs/index.html` and `3d-visualization` load Three.js from a CDN and need network access on
  first load.
- Phone access requires both devices on the same network and inbound firewall access to ports
  8123/8765.
