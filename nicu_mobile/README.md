# NICU Mobile — AI-Driven Neonatal Infant Monitoring System

> **Academic Proof-of-Concept Disclaimer:** This application is developed as a 5th-semester Computer Science & Engineering Project-Based Learning (PBL) prototype. It is **not** a clinically validated medical device and must not be used for clinical diagnosis, medical decision-making, or real patient care. All telemetry currently displayed in the app is **DEMO / SIMULATED DATA**.

---

## 1. Project Introduction and Objectives

**Project Title:** AI-Driven Neonatal Intensive Care (NICU) Infant Monitoring System using Computer Vision and Interactive Visualizations.

The overall system aims to demonstrate contactless neonatal monitoring using pre-recorded, ethically sourced infant video datasets—estimating respiration rate, stress indicators, posture, movement, and anomaly states without physical contact sensors.

This repository (`nicu_mobile`) is the **Android-first Flutter Mobile Application module** (Member 3's module in a 4-member team):

| Team Member | Module / Responsibility | Repository Status |
|---|---|---|
| **Member 1 — Vidhi Chatterjee** | Computer Vision / Pose Tracking (MediaPipe Pose, OpenCV, body keypoints, posture & posture anomalies) | External Python module (not in this repo) |
| **Member 2 — Tejasvita Satyarshi** | Respiration & Signal Processing (Chest ROI, optical flow/frame differencing, bandpass filter, respiration rate, composite stress score, apnea-like anomaly detection) | External Python module (not in this repo) |
| **Member 3 — Varun Choudhary (Owner)** | **Flutter Mobile Application (`nicu_mobile`)** — Dashboard, Alerts, History, Analytics, Firebase RTDB & FCM notifications | **Active in this repository** |
| **Member 4 — Vepa Sai Krishna Sarma** | 3D Visualization (Three.js / Unity infant avatar, joint-angle mapping, stress heatmap) | Separate module outside `nicu_mobile` |

### Core Objectives of `nicu_mobile`
1. Consume the shared backend JSON contract cleanly with strict null-safety and resilient parsing (never treating unavailable metrics as `0`).
2. Provide a clean, Android-first Material 3 medical monitoring UI across four primary screens: **Dashboard**, **Alerts**, **History**, and **Analytics**.
3. Run standalone on mock JSON data with an optional, manually controlled live simulation toggle for viva/project demonstrations.
4. Integrate seamlessly with Firebase Realtime Database (live telemetry) and Firebase Cloud Messaging (caregiver push notifications) in upcoming phases without rewriting the UI.

---

## 2. Features and Functionality

### Implemented Features
- **Material 3 Navigation Shell (`MainNavigationScreen`)**: Bottom `NavigationBar` with `IndexedStack` preserving live state and active simulations across **Dashboard**, **Alerts**, **History**, and **Analytics** tabs.
- **Live Monitoring Dashboard (`DashboardScreen`)**:
  - Patient session header displaying Infant ID, simulated/static data source indicator (`DEMO / SIMULATED DATA`), and formatted last-update timestamp.
  - Conditional `AlertBanner` displayed only when `alert.is_active == true`, showing severity, message, timestamp, and `DEMO / SIMULATED DATA` badge.
  - Responsive 2-column `SliverGrid` displaying six reusable `MetricCard` / `UnavailableMetricCard` tiles:
    1. **Respiration Rate** (`bpm`, academic reference `30–60 bpm` badge)
    2. **Stress Score** (`0–100` backend-defined scale badge)
    3. **Posture** (`Normal` / warning badge)
    4. **Movement Status** (`Normal` / warning badge)
    5. **Anomaly Detection** (`Detected` / `None`)
    6. **Orientation** (`Supine` / `Prone` / `Side` with orientation icons)
  - Pull-to-refresh (`RefreshIndicator`), loading/error/empty views, academic disclaimer footer, and a `FloatingActionButton` (`Start Simulation` / `Stop Simulation`) to toggle reactive mock telemetry updates.
- **Caregiver Alerts Screen (`AlertsScreen`)**:
  - Live alarm status banner synced with `MonitoringProvider.data?.alert`.
  - Summary metrics card (Active Alarms, Unread count, Total Logged).
  - Filter chips (`All`, `Unread`, `Critical`, `Warning`).
  - Interactive alert history list with severity badges, category tags (`Respiration`, `Movement`, `Posture`, `System`), timestamps, tap-to-toggle read/unread state, and "Mark all as read" toolbar action.
  - Empty state when no alerts match the active filter, pull-to-refresh, `DEMO` / `DEMO EVENT` badges, and academic disclaimer footer.

### Planned / Placeholder Features
- **Monitoring History (`HistoryScreen`)**: Currently a placeholder screen (`Planned for Step 5C`). Will show historical vital snapshots, posture logs, past alerts, and session/date filtering.
- **Vitals Analytics (`AnalyticsScreen`)**: Currently a placeholder screen (`Planned for Step 5D`). Will render respiration & stress trend charts, anomaly summaries, and explicit unavailable-data handling.
- **Firebase & Push Notifications (Phases 5–6)**: Firebase Realtime Database live listener, Firebase Cloud Messaging (FCM) foreground/background notifications with deduplication, and Android APK verification on emulator/device.

---

## 3. Technology Stack

| Layer | Technology / Version | Notes |
|---|---|---|
| **Framework** | Flutter `3.50.0` (`stable`) | Android-first target |
| **Language** | Dart `3.14.0` (`sdk: ^3.14.0`) | Strict null-safety enabled |
| **UI Package** | `material_ui: ^1.11.1` (Material 3 enabled) | **Project convention:** UI files import `package:material_ui/material_ui.dart` instead of `package:flutter/material.dart` |
| **State Management** | `provider: ^6.1.2` (resolved `6.1.5+1`) | `ChangeNotifier` + `Consumer` |
| **Icons** | `cupertino_icons: ^1.0.8` (resolved `1.0.9`) | Standard Flutter icons |
| **Linting** | `flutter_lints: ^6.0.0` | Configured in `analysis_options.yaml` |
| **Android Build** | Gradle `9.5.0`, AGP `9.3.1`, Kotlin `2.4.20`, Java `17` target, Android SDK `36.0.0` (`android-37.0`) | Kotlin DSL (`build.gradle.kts`) |
| **Data (Current)** | Local JSON asset (`assets/mock_data/infant_data.json`) | Mock snapshot + timer simulation |
| **Data (Planned)** | Firebase Realtime Database + Firebase Cloud Messaging | Not yet wired in `pubspec.yaml` |

---

## 4. Installation and Setup

### Prerequisites
- **Flutter SDK:** `3.50.0` (or compatible stable SDK supporting Dart `^3.14.0`)
- **Android SDK / Android Studio:** Android SDK 36+, Java 17+ JDK configured, and an Android Emulator (e.g., `Medium_Phone_API_37.0`) or physical Android device with USB debugging enabled.

### Setup Steps
1. Open a terminal in the project root (`nicu_mobile/`).
2. Verify Flutter and Android toolchain:
   ```powershell
   flutter doctor -v
   ```
3. Install Dart/Flutter dependencies:
   ```powershell
   flutter pub get
   ```
4. Check available emulators or connected Android devices:
   ```powershell
   flutter emulators
   flutter devices
   ```

---

## 5. Commands to Run the Project

### Static Analysis
```powershell
flutter analyze
```

### Run Automated Tests
```powershell
flutter test
```
> **Windows Proxy Note:** If `HTTP_PROXY` / `HTTPS_PROXY` is set in your shell without `NO_PROXY`, `flutter test` may fail to connect to the local test runner WebSocket on `127.0.0.1` (HTTP 403). Bypass local proxy for tests with:
> ```powershell
> $env:NO_PROXY='127.0.0.1,localhost'; flutter test
> ```

### Run on Android Emulator
```powershell
# Launch the configured emulator (if not already running)
flutter emulators --launch Medium_Phone_API_37.0

# Run the app in debug mode
flutter run
```

### Build Android APK (Debug / Release)
```powershell
flutter build apk --debug
# Or for testing release packaging (currently uses debug signing config):
flutter build apk --release
```

---

### Live Replay Mode (Integrated System)

The app can follow the live replay bridge in `../nicu_cv` instead of the bundled mock JSON. Live
mode is opt-in; without the define the app behaves exactly as before (mock/demo data).

```bash
# 1. on the laptop: start bridge + replay (see ../nicu_cv/README.md)
cd ../nicu_cv && python run.py
# 2. Android emulator (10.0.2.2 = the laptop's loopback)
cd ../nicu_mobile && flutter run --dart-define=NICU_WS_URL=ws://10.0.2.2:8765
#    physical phone on the same Wi-Fi: ws://<laptop LAN IP>:8765
```

| Piece | File |
|---|---|
| WebSocket client (`dart:io`, no new package), reconnect with back-off | `lib/services/telemetry_service.dart` |
| Session rules: reset on `session_start`, drop other sessions, ignore replayed `seq`, de-duplicate alerts by `event_id` | `MonitoringProvider.handleBridgeMessage` |
| Live alert events (TEST-labelled) | `lib/models/live_event.dart`, Alerts tab |
| Link / session / signal status strip (connected, warming up, no estimate, tracking lost, replay ended) | `LiveStatusStrip` in `dashboard_screen.dart` |
| Session history from the bridge database | `HistoryService.liveSource` (History + Analytics tabs) |

A missing respiration estimate is shown as `-- bpm` with the bridge's reason, never as 0.
`android/app/src/main/AndroidManifest.xml` now declares `INTERNET` and `usesCleartextTraffic` for the
LAN `ws://` link (academic prototype only).

Tests: `test/live_bridge_test.dart` (unit, always run) and `test/live_bridge_e2e_test.dart` (needs a
running bridge: `NICU_E2E_WS_URL=ws://127.0.0.1:8765 flutter test test/live_bridge_e2e_test.dart`).

## 6. Overall Architecture

`nicu_mobile` follows a clean, layered MVVM/Provider separation so mock data can later be swapped for Firebase Realtime Database streams without modifying UI screens:

```text
assets/mock_data/infant_data.json  (later: Firebase RTDB / WebSocket stream)
        │
        ▼
lib/services/monitoring_service.dart   ──► Decodes JSON → MonitoringModel.fromJson()
        │
        ▼
lib/providers/monitoring_provider.dart ──► ChangeNotifier (loading, error, data, demo timer)
        │
        ▼
lib/screens/main_navigation_screen.dart (Material 3 NavigationBar + IndexedStack)
   ├── DashboardScreen  ──► MetricCard, UnavailableMetricCard, StatusBadge, AlertBanner
   ├── AlertsScreen     ──► Live alarm banner + local demo alert history & read/unread filters
   ├── HistoryScreen    ──► Placeholder (Step 5C)
   └── AnalyticsScreen  ──► Placeholder (Step 5D)
```

For full status details and developer handover notes, see:
- [`PROJECT_STATUS.md`](PROJECT_STATUS.md)
- [`TECHNICAL_HANDOVER.md`](TECHNICAL_HANDOVER.md)
