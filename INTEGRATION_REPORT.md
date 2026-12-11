# Integration report: AI-Driven NICU Infant Monitoring System

Academic replay and evaluation prototype. Nothing here is a clinical diagnosis or a medical device.

Verified on 2026-12-11 in a Linux container (Python 3.13.18, Flutter 3.50.0 / Dart 3.14.0, Node 22,
headless Chrome). Git history: `60a2155` baseline (components as supplied, footage and build output
excluded) and `27526eb` integration, plus a final commit for this report and the README numbers, so
`git diff 60a2155` shows every change.

## 1. Exact commands

Setup (once):

```bash
cd nicu_cv && python -m venv ../.venv && . ../.venv/bin/activate && pip install -r requirements.txt
# Linux only, for MediaPipe pose: sudo apt-get install -y libegl1 libgles2
cd ../nicu_mobile && flutter pub get
cd ../3d-visualization && npm install          # only needed for the stand-alone Vite mode
```

Run the system (bridge + replay + UIs, one command):

```bash
cd nicu_cv
python run.py                                        # synthetic fixture, real time
python run.py --video data/synthetic_test.mp4 --speed 2   # alert demo: one TEST apnea event at ~54.6 s
python run.py --video ../footage/demo-air-400-s05-23.mp4  # genuine AIR-400 clip (kept outside git)
```

Open `http://127.0.0.1:8123/web/index.html`, `http://127.0.0.1:8123/viz/index.html?live=1` and
`http://127.0.0.1:8123/threejs/index.html`. Flutter:

```bash
cd nicu_mobile
flutter run --dart-define=NICU_WS_URL=ws://10.0.2.2:8765      # emulator; phone: ws://<laptop LAN IP>:8765
flutter build apk --debug --dart-define=NICU_WS_URL=ws://<laptop LAN IP>:8765
```

Verification (separately runnable):

```bash
# Unit / mocked
cd nicu_cv && python -m unittest discover -s tests                         # 48 tests
cd 3d-visualization && npm test && python test_suite.py                    # 6 node tests + 12 checks
cd nicu_mobile && flutter analyze && flutter test                          # 193 tests + 1 e2e skipped
# Live acceptance (launches the real launcher, two probe clients, restarts, bad inputs)
cd nicu_cv && python -m bridge.acceptance --speed 4 --expect-alerts 1 --test-session --out acceptance.json
# Flutter provider against a live bridge (start run.py first)
cd nicu_mobile && NICU_E2E_WS_URL=ws://127.0.0.1:8765 NICU_E2E_FOLLOW_SECONDS=120 \
  NICU_E2E_REPORT=/tmp/flutter_e2e.json flutter test test/live_bridge_e2e_test.dart
# Accuracy on the AIR clip (record, then score)
cd nicu_cv && python run.py --video ../footage/demo-air-400-s05-23.mp4 --record ../footage/air_session.jsonl
python -m vision.tools.eval_air --telemetry ../footage/air_session.jsonl --annotation ../footage/S05_23.hdf5 --fps 10
# Build
cd nicu_mobile && flutter build apk --debug
```

## 2. Files changed, added, moved, deleted

Added

| File | Why |
|---|---|
| `nicu_cv/vision/telemetry.py` | Contract v2 record (session_id, seq, source/wall timestamps, explicit status, tracking state, signal quality, anomaly, contract block in the Flutter/3D shape) and validator |
| `nicu_cv/vision/fixtures.py` | Deterministic, TEST-labelled pause injection at the motion input (`--inject-pause`) |
| `nicu_cv/bridge/sessions.py` | SQLite session, event and snapshot store; event ids; dedupe across reconnects and restarts |
| `nicu_cv/bridge/acceptance.py` | 17-check live acceptance harness |
| `nicu_cv/vision/tools/eval_air.py` | MAE against AIR `.hdf5` annotations with eligible/evaluated/excluded counts |
| `nicu_cv/tests/test_integration.py` | 11 regression tests (missing signal, lost tracking, deterministic alert, contract, bad input, store, stale session) |
| `3d-visualization/src/bridgeService.js` | Adapter from the bridge to the existing 3D module's data manager (no viewer rewrite) |
| `3d-visualization/tests/bridgeService.test.mjs` | 6 node tests for the adapter |
| `3d-visualization/.env.example`, `.gitignore` | Restored from the supplied zip (were missing from the folder) |
| `nicu_mobile/lib/services/telemetry_service.dart` | `dart:io` WebSocket client with reconnect backoff (no new package) |
| `nicu_mobile/lib/models/live_event.dart` | Bridge event model (event_id, TEST flag) |
| `nicu_mobile/test/live_bridge_test.dart`, `live_bridge_e2e_test.dart` | 9 provider tests; e2e test against a live bridge (skipped without `NICU_E2E_WS_URL`) |
| `README.md`, `.gitignore`, `attic/README.md`, `INTEGRATION_REPORT.md` | Handoff docs; ignore rules for footage, annotations, databases, secrets and build output |

Changed

| File | Why |
|---|---|
| `nicu_cv/vision/pipeline.py`, `motion.py`, `anomaly.py` | Signal gating only (no algorithm replaced): invalid motion is not fed to the estimator, >1 s signal loss resets to warm-up, apnea only on a valid signal, missing values are null never 0; input errors raise `SourceError` |
| `nicu_cv/server.py` | Sessions with ids and start/end messages, paced replay (`--speed`), no endless loop by default, stale-session dropping, event ids and TEST labels, history/snapshot/events requests, `start_session`, SIGTERM shutdown, `--db --media-dir --record --exit-on-end --inject-pause` |
| `nicu_cv/run.py` | Serves the 3D module at `/viz/`, blocks footage over HTTP, passes new flags, fails with exit 2 on missing input, stops the bridge child on SIGTERM |
| `nicu_cv/web/*`, `nicu_cv/threejs/index.html` | Session reset, stale-session drop, event dedupe, status display |
| `3d-visualization/src/main.js` | Wires the adapter in `?live=1` mode; skips mock baseline in live mode |
| `3d-visualization/test_suite.py` | Hard-coded Windows path replaced by the script's own folder |
| `3d-visualization/package.json` | `test` script |
| `nicu_mobile/lib/providers/monitoring_provider.dart`, `main.dart`, `screens/dashboard_screen.dart`, `screens/alerts_screen.dart`, `services/history_service.dart` | Opt-in live mode (`NICU_WS_URL`): live status strip, session/clip, alerts from bridge events, history from bridge snapshots; mock mode unchanged |
| `nicu_mobile/android/app/src/main/AndroidManifest.xml` | `INTERNET` and `usesCleartextTraffic` so `ws://` reaches the laptop |
| `nicu_cv/README.md`, `nicu_mobile/README.md`, `3d-visualization/README.md` | Clean-start walkthrough, live mode, AIR source and usage conditions, results, limitations |

Moved to `attic/` (purpose uncertain or duplicate; nothing imports them; reasons in `attic/README.md`)

| From | To |
|---|---|
| `nicu_cv/main.dart`, `theme.dart`, `pubspec.yaml` | `attic/nicu_cv_flutter_stub/` (stub app that referenced files that never existed) |
| `nicu_cv/synthetic_test.mp4`, `.truth.json`, `.jsonl` | `attic/nicu_cv_root_duplicates/` (mp4 and truth byte-identical to `nicu_cv/data/`; mp4 is git-ignored) |
| `nicu_cv/ws_client.py` | `attic/nicu_cv_scripts/` (debug client, superseded by the acceptance harness) |
| `3d-visualization/NICU_3D_Visualization.zip` | `attic/3d-visualization/` (copy of the folder; differs only in line endings) |

Deleted: only output I generated myself during the baseline run (`vitals-respiration-module/outputs/`
plots and frames) and `__pycache__`. No supplied file was deleted.

## 3. Clip and session identifiers

| Run | Clip | Session ID |
|---|---|---|
| Genuine footage, final code | `demo-air-400-s05-23` (AIR-400 subject S05, video 23; SHA-256 `66b987a4e380b97c7a737090c65d2e04e931a4690ac72bb3129c0898fbb996f5`; 1920×1080, 10 fps, 608 frames) | `S-20261211T155035Z-5771c5` |
| Synthetic alert run (acceptance, first session) | `synthetic_test` | `S-20261211T154059Z-e33b76`, event `S-20261211T154059Z-e33b76:apnea:54.57` (TEST) |
| Synthetic restart (acceptance, second session) | `synthetic_test` | `S-20261211T154159Z-a1c911` |

The footage, annotation, recorded telemetry, databases and screenshots stay outside the repository and
the project folder.

## 4. Acceptance checks

| Check | Result | Observed evidence |
|---|---|---|
| Baseline: each component as supplied | PASS with findings | nicu_cv 37/37 tests; Flutter analyze clean, 184/184 tests; 3D `test_suite.py` failed on a hard-coded Windows path (fixed); replay looped forever unpaced with no session id (fixed) |
| Python unit and regression tests | PASS | 48/48 (`unittest discover`), final code |
| 3D module tests | PASS | `npm test` 6/6, `test_suite.py` 12/12 |
| Flutter analyze and tests | PASS | No issues; 193 passed, 1 e2e skipped by design |
| Clean launch, all UI routes | PASS | `/web`, `/threejs`, `/viz`, `/viz/src/bridgeService.js` all HTTP 200 |
| Footage not served over HTTP | PASS | `/data/synthetic_test.mp4` → 404 |
| Replay reaches completion (no endless loop) | PASS | `session_end reason=completed`; AIR run 608/608 frames |
| Flutter and 3D on the same live replay | PASS | AIR run: Flutter provider, `/viz`, `/web` and `/threejs` all on `S-20261211T155035Z-5771c5`; 54 Flutter samples and 139 `/viz` samples match the recorded telemetry exactly (0 mismatches; 10 shared seqs between Flutter and `/viz`, 0 mismatches); no browser console errors |
| Timestamps preserved, monotonic seq | PASS | Source timestamps from the clip (e.g. seq 450 at t = 44.9 s); seq strictly increasing per client |
| Missing signal never shown as 0 | PASS | Unit test + acceptance `no_zero_respiration`; null with status `warming_up`/`invalid_input`/`no_estimate` |
| One logical alert per event, labelled TEST | PASS | Exactly one event, `…:apnea:54.57`, label TEST, message "TEST: No breath detected for 20 s" |
| Reconnect does not duplicate alerts or history | PASS | Acceptance `reconnect_no_duplicate_history`; Flutter e2e: same event set and unique history timestamps after a forced drop |
| Dropped connection visible and recovers | PASS | Acceptance + Flutter e2e (disconnected → connected, same session) |
| History in backend, survives restart | PASS | Acceptance `history_survives_restart`; AIR run: 13 snapshots in SQLite, 13 history rows in Flutter |
| Restart clears stale state; old session cannot overwrite | PASS | Second session starts at seq 1, 0 stale records shown; unit test for bridge dropping old-session records |
| Unknown clip, missing file, unreadable file | PASS | Visible error to clients; launcher exits 2 with "input video not found"; corrupt file ends with an error reason |
| Genuine infant footage runs end to end | PASS | AIR clip at source speed; pose tracked on 608/608 frames; status ok 534, invalid_input 41, warming_up 33 |
| Flutter e2e against the live AIR replay | PASS, 1 unexplained failure | Passed on the first AIR run and the final run (`All tests passed`, end reason `completed`); one run in between failed with no error message printed (see section 5) |
| Respiration accuracy on annotated footage | PASS (measured), result poor | vs `S05/out/23.hdf5`: 608 records; excluded 80 warm-up, 8 after annotation, 26 without reference; 494 eligible, 29 no estimate, **465 evaluated; MAE 46.7 bpm** (median 46.4; 0 % within 5 bpm; mean reference 23.2 vs estimate 69.9; 64.5 % near a 2–3× harmonic). One clip, one subject, no tuning done |
| Synthetic accuracy unchanged by integration | PASS | MAE / median 5.36 / 0.77 (n = 2081) before vs 5.37 / 0.78 (n = 2080) after |
| Android debug build | PASS | `flutter build apk --debug` built `app-debug.apk`; `aapt` shows INTERNET and cleartext enabled |
| App running on an emulator or device | BLOCKED | No `/dev/kvm` in the build container, so no emulator; no device attached |
| Remote push notification | BLOCKED | No Firebase project, `google-services.json` or server key supplied; FCM is not implemented in the app. In-app alerts work (above) |

## 5. Remaining issues and what verifies each

| Issue | Exact requirement to verify or close |
|---|---|
| App not run on Android | Run `flutter run --dart-define=NICU_WS_URL=ws://10.0.2.2:8765` on an emulator with hardware acceleration (for example Medium_Phone_API_37.0) while `python run.py --video data/synthetic_test.mp4 --speed 2` runs; confirm the live strip shows the session, the TEST apnea alert appears once in Alerts, and History survives an app restart |
| Push notifications | A Firebase project with `google-services.json` and an FCM server credential, plus FCM code in the app and a sender in the bridge; then one TEST push per event id on a device |
| Respiration accuracy on real infants | MAE 46.7 bpm on S05/23 shows the estimator follows a harmonic, not breathing. Needs annotated AIR clips with a subject-level train/test split; tune only on training subjects and report MAE on held-out subjects |
| Flutter e2e failed once without a message | Re-run the e2e command in section 1 three times against fresh AIR replays with `--reporter expanded`; all three must pass. The failure happened after the report was written, so a late async error during teardown is the most likely cause (a guess, not confirmed) |
| AIR-400 usage terms | No licence file on the dataset server. Confirm with the dataset authors before any use beyond academic replay and evaluation; do not redistribute the clip or frames |
| Cleartext `ws://` in the Android manifest | Acceptable for the local academic demo only; replace with `wss://` before any other deployment |
| 3D pages load three.js from a CDN | First load needs internet (or a local copy of three@0.160.0) |
