# Technical Handover — `nicu_mobile`

This document gives an incoming developer or AI coding agent complete technical context on the `nicu_mobile` codebase, conventions, contracts, and integration boundaries as of **2026-12-10**.

---

## 1. Complete Folder Structure

Excluding generated build/IDE folders (`.dart_tool/`, `build/`, `.idea/`):

```text
nicu_mobile/
├── .metadata
├── README.md
├── PROJECT_STATUS.md
├── TECHNICAL_HANDOVER.md
├── analysis_options.yaml
├── nicu_mobile.iml
├── pubspec.yaml
├── pubspec.lock
├── assets/
│   └── mock_data/
│       └── infant_data.json
├── android/
│   ├── build.gradle.kts
│   ├── gradle.properties
│   ├── local.properties
│   ├── settings.gradle.kts
│   ├── gradlew / gradlew.bat
│   ├── gradle/wrapper/gradle-wrapper.properties
│   └── app/
│       ├── build.gradle.kts
│       └── src/main/
│           ├── AndroidManifest.xml
│           └── kotlin/com/example/nicu_mobile/MainActivity.kt
├── lib/
│   ├── main.dart
│   ├── models/
│   │   ├── alert_model.dart
│   │   ├── monitoring_model.dart
│   │   ├── pose_model.dart
│   │   └── vitals_model.dart
│   ├── providers/
│   │   └── monitoring_provider.dart
│   ├── screens/
│   │   ├── alerts_screen.dart
│   │   ├── analytics_screen.dart
│   │   ├── dashboard_screen.dart
│   │   ├── history_screen.dart
│   │   └── main_navigation_screen.dart
│   ├── services/
│   │   └── monitoring_service.dart
│   ├── utils/
│   │   ├── constants.dart
│   │   └── formatters.dart
│   └── widgets/
│       ├── alert_banner.dart
│       ├── metric_card.dart
│       └── status_badge.dart
└── test/
    ├── alerts_screen_test.dart
    ├── dashboard_screen_test.dart
    ├── formatters_test.dart
    ├── monitoring_model_test.dart
    ├── monitoring_provider_test.dart
    ├── navigation_test.dart
    ├── widget_test.dart
    └── widgets_test.dart
```

---

## 2. Explanation of Important Files

| File | Role |
|---|---|
| `lib/main.dart` | App entry point (`main()`, `NicuApp`). Wraps `MaterialApp` in `ChangeNotifierProvider<MonitoringProvider>`, configures Material 3 theme (`Roboto`, seed `AppConstants.primaryBlue`), sets `home: const MainNavigationScreen()`. |
| `lib/models/monitoring_model.dart` | Root payload model combining `infantId`, `timestamp`, `VitalsModel?`, `PoseModel?`, and `AlertModel?`. |
| `lib/models/vitals_model.dart` | Holds `respirationRate`, `stressScore`, `posture`, `movementStatus`, `anomalyDetected`. |
| `lib/models/pose_model.dart` | Holds `shoulderPosition` (`List<num>?`), `hipPosition` (`List<num>?`), and `orientation` (`String?`). |
| `lib/models/alert_model.dart` | Holds `isActive` (`bool?`), `severity` (`String?`), and `message` (`String?`). |
| `lib/services/monitoring_service.dart` | Loads `assets/mock_data/infant_data.json` using `rootBundle.loadString` and parses it via `MonitoringModel.fromJson`. |
| `lib/providers/monitoring_provider.dart` | Single source of truth for live telemetry state, loading/error states, pull-to-refresh, optional demo `Timer.periodic` simulation, and `updateFromExternalSource()`. |
| `lib/utils/constants.dart` | Static UI colors, reference ranges, severity string constants, `demoDataLabel`, and `academicDisclaimer`. |
| `lib/utils/formatters.dart` | Null-safe formatting helpers for timestamps, units, capitalization, severity colors/icons, and posture orientation icons. |
| `lib/widgets/status_badge.dart` | Rounded pill chip with `StatusBadge.fromSeverity` and `StatusBadge.fromAnomaly` factories. |
| `lib/widgets/metric_card.dart` | `MetricCard` and `UnavailableMetricCard` for telemetry tiles. |
| `lib/widgets/alert_banner.dart` | Full-width conditional alert stripe shown when `isActive == true`, always displaying `AppConstants.demoDataLabel`. |
| `lib/screens/main_navigation_screen.dart` | `StatefulWidget` with Material 3 `NavigationBar` and `IndexedStack` hosting the 4 main tabs. |
| `lib/screens/dashboard_screen.dart` | Full live-monitoring screen with `_PatientHeader`, `AlertBanner`, 2-column `SliverGrid` (6 metric cards), `_DisclaimerFooter`, `_SimulationFab`, and loading/error/empty states. |
| `lib/screens/alerts_screen.dart` | Caregiver Alerts tab with local `AlertRecord` list, live alarm section from `MonitoringProvider`, summary counts, filter chips, read/unread toggle, mark-all-read action, and empty state. |
| `lib/screens/history_screen.dart` | Placeholder screen (`Planned for Step 5C`). |
| `lib/screens/analytics_screen.dart` | Placeholder screen (`Planned for Step 5D`). |
| `assets/mock_data/infant_data.json` | Mock JSON snapshot matching the proposed team JSON contract. |

---

## 3. Classes, Functions, Models, and Services

### Models (`lib/models/`)
All model constructors are `const`, all fields are nullable, and all `fromJson` factories perform explicit `is` type checks (returning `null` rather than throwing on missing keys or mismatched types):
- **`MonitoringModel`**:
  - Fields: `String? infantId`, `int? timestamp`, `VitalsModel? vitals`, `PoseModel? pose`, `AlertModel? alert`.
  - Methods: `MonitoringModel.fromJson(Map<String, dynamic> json)` (uses `_parseMap` helper so `Map<dynamic, dynamic>` from Firebase snapshots converts safely via `Map<String, dynamic>.from`), `toJson()`.
- **`VitalsModel`**:
  - Fields: `num? respirationRate`, `num? stressScore`, `String? posture`, `String? movementStatus`, `bool? anomalyDetected`.
  - Methods: `fromJson`, `toJson`.
- **`PoseModel`**:
  - Fields: `List<num>? shoulderPosition`, `List<num>? hipPosition`, `String? orientation`.
  - Methods: `fromJson` (uses `_parsePosition` checking `value is List && value.every((item) => item is num)`), `toJson`.
- **`AlertModel`**:
  - Fields: `bool? isActive`, `String? severity`, `String? message`.
  - Methods: `fromJson`, `toJson`.

### Services & Providers
- **`MonitoringService`** (`lib/services/monitoring_service.dart`):
  - `Future<MonitoringModel> loadMockData()` — reads `assets/mock_data/infant_data.json`.
- **`MonitoringProvider extends ChangeNotifier`** (`lib/providers/monitoring_provider.dart`):
  - Constructor: `MonitoringProvider({MonitoringService? service})` (allows injecting test fakes).
  - Getters: `data`, `isLoading`, `errorMessage`, `hasData`, `isSimulatedStreamActive`, `isUsingMockData`, `dataSourceLabel`.
  - Methods:
    - `Future<void> loadInitialData()` — sets loading state, loads via `_service.loadMockData()`, captures exceptions into `_errorMessage`.
    - `Future<void> refresh()` — reloads mock data for pull-to-refresh without clearing existing data on error.
    - `void startSimulation({Duration interval = const Duration(seconds: 3)})` — starts a periodic timer fluctuating `respirationRate` (clamped `30–60`), `stressScore` (clamped `10.0–40.0`), and `timestamp` (`DateTime.now().millisecondsSinceEpoch ~/ 1000`). Does **not** fabricate medical alerts.
    - `void stopSimulation()` / `void toggleSimulation()`.
    - `void updateFromExternalSource(MonitoringModel newData)` — sets `_data = newData`, `_isUsingMockData = false`, clears `_errorMessage`, calls `notifyListeners()`.
    - `dispose()` — cancels `_simulationTimer`.

### Utilities (`lib/utils/`)
- **`AppConstants`**:
  - Strings: `appTitle` (`'NICU Monitor'`), `dashboardTitle` (`'Live Infant Monitoring'`), `academicDisclaimer`, `demoDataLabel` (`'DEMO / SIMULATED DATA'`).
  - Ranges: `normalMinRespirationRate = 30`, `normalMaxRespirationRate = 60`, `normalMaxStressScore = 30.0`, `elevatedStressScore = 60.0`.
  - Severity strings: `'normal'`, `'warning'`, `'critical'`.
  - Colors: `primaryBlue` (`0xFF0D47A1`), `primaryLight` (`0xFF1976D2`), `accentTeal` (`0xFF00897B`), `backgroundLight` (`0xFFF5F7FB`), `cardBackground` (`Colors.white`), `statusNormal` (`0xFF2E7D32`), `statusWarning` (`0xFFED6C02`), `statusCritical` (`0xFFD32F2F`), `statusInactive` (`0xFF757575`).
- **`AppFormatters`**:
  - `formatTimestamp(int? timestamp)` → `"HH:MM:SS • DD Mon YYYY"` or `'--:--'`.
  - `formatTimeOnly(int? timestamp)` → `"HH:MM:SS"` or `'--:--:--'`.
  - `formatRespirationRate(num? rate)` → `"45 bpm"` or `'-- bpm'`.
  - `formatStressScore(num? score)` → `"25.5 / 100"` or `'--'`.
  - `capitalize(String? text)` → capitalized string or `'--'`.
  - `getSeverityColor(String? severity)` → maps `'critical'/'high'`, `'warning'/'medium'/'elevated'`, `'normal'/'low'`, default.
  - `getSeverityIcon(String? severity)` → maps severity to Material icon.
  - `getOrientationIcon(String? orientation)` → maps `'supine'`, `'prone'`, `'side'`, default.

### Widgets & Screens
- **`StatusBadge`**: `StatusBadge.fromSeverity(String? severity, {bool large = false})`, `StatusBadge.fromAnomaly(bool? anomalyDetected)`.
- **`MetricCard` / `UnavailableMetricCard`**: Uses `LayoutBuilder` and `InkWell` inside `Card` (`borderRadius: 16`).
- **`AlertBanner`**: Returns `SizedBox.shrink()` when `isActive == false`.
- **`DashboardScreen`**: Uses `addPostFrameCallback` to call `loadInitialData()`, renders `_LoadingView` when `provider.isLoading || (!provider.hasData && provider.errorMessage == null)` (prevents initial-frame flicker before post-frame callback runs), grid `childAspectRatio: 0.95` to prevent overflow on 360dp Android widths.
- **`AlertRecord`** (in `lib/screens/alerts_screen.dart`): Local UI model (`id`, `severity`, `category`, `message`, `timestamp`, `isRead`) with `copyWith()`.

---

## 4. Frontend and Backend Architecture

### Frontend (`nicu_mobile`)
- Unidirectional state flow: `MonitoringService` → `MonitoringProvider` (`ChangeNotifier`) → `Consumer<MonitoringProvider>` in screens.
- `MainNavigationScreen` uses `IndexedStack` with `const` screen children (`DashboardScreen`, `AlertsScreen`, `HistoryScreen`, `AnalyticsScreen`).
- Note on `navigation_test.dart`: Several tests in `test/navigation_test.dart` tap tabs and assert specific strings (e.g., `'Caregiver Alerts'`, `'Historical Monitoring Records'`, `'Telemetry Trends & Analytics'`). Keep this in mind when replacing `HistoryScreen` and `AnalyticsScreen` placeholders.

### Backend (External — Not in This Repo)
- Planned architecture: Python backend layer combines outputs from Member 1 (CV/Pose) and Member 2 (Respiration/Stress) and writes combined JSON snapshots to Firebase Realtime Database (`NICU/NICU_001/live` and `NICU/NICU_001/history`).
- **Current reality:** No Python backend, integration script, or Firebase project configuration exists inside `nicu_mobile`. This app operates 100% standalone using local mock JSON.
- Note on disk context: A sibling directory `../AI-DRIVEN-NEONATAL-INTENSIVE-CARE-NICU-INFANT-MONITORING-SYSTEM` exists outside `nicu_mobile` containing an earlier snapshot of `nicu_mobile` and Member 4's `3d-visualization` web app (`Three.js`). `nicu_mobile` is intentionally decoupled from the 3D visualization—both are meant to independently read from the shared data source.

---

## 5. Computer Vision Implementation Status

- **Status inside `nicu_mobile`: Not applicable / Not present.**
- By team charter, `nicu_mobile` must **never** implement MediaPipe Pose, OpenCV, chest ROI extraction, optical flow, or clinical thresholds. It only consumes processed JSON metrics from the backend.
- No CV code exists in `nicu_mobile`.

---

## 6. Firebase, REST API, and WebSocket Integration Status

| Integration | Current Status | Notes |
|---|---|---|
| **Firebase Core / RTDB** | **Not implemented** | Not in `pubspec.yaml`; no `google-services.json` in `android/app/`. Future entry point: add `FirebaseService` and push updates into `MonitoringProvider.updateFromExternalSource()`. |
| **Firebase Cloud Messaging (FCM)** | **Not implemented** | No `firebase_messaging` dependency or `POST_NOTIFICATIONS` permission in `AndroidManifest.xml`. Planned for Phase 6. |
| **REST API** | **Not implemented** | App reads bundled `assets/mock_data/infant_data.json` only. |
| **WebSockets** | **Not implemented** | Project plan designates Firebase RTDB as the initial live layer; keep `MonitoringService` modular so a WebSocket implementation can be swapped in later if required. |

---

## 7. Data Formats and JSON Contracts

### Current Mock Contract (`assets/mock_data/infant_data.json`)
```json
{
  "infant_id": "NICU_001",
  "timestamp": 1794500000,
  "vitals": {
    "respiration_rate": 45,
    "stress_score": 25.5,
    "posture": "normal",
    "movement_status": "normal",
    "anomaly_detected": false
  },
  "pose": {
    "shoulder_position": [0.45, 0.32],
    "hip_position": [0.48, 0.72],
    "orientation": "supine"
  },
  "alert": {
    "is_active": false,
    "severity": "normal",
    "message": null
  }
}
```

### Proposed Firebase Realtime Database Path Structure (Planned)
```text
NICU/
  NICU_001/
    live/
      infant_id
      timestamp
      vitals/
      pose/
      alert/
    history/
      event_001/
      event_002/
```

**Contract Rules:**
- `timestamp` is Unix epoch seconds (`int`); `AppFormatters` multiplies by `1000` for `DateTime.fromMillisecondsSinceEpoch`.
- Missing or unavailable measurements must remain `null` (displayed as `'--'`, `'-- bpm'`, or `UnavailableMetricCard`), never coerced to `0`.
- Alert triggers (`alert.is_active`, `alert.severity`, `alert.message`) are owned by the backend; the mobile UI should not invent clinical diagnostic thresholds.

---

## 8. Dependencies and Versions

From `pubspec.yaml` and `pubspec.lock`:

### Direct Dependencies
- `flutter`: SDK (`3.50.0` stable; Dart `3.14.0`, `sdk: ^3.14.0` in `pubspec.yaml`)
- `provider`: `^6.1.2` (locked: `6.1.5+1`)
- `cupertino_icons`: `^1.0.8` (locked: `1.0.9`)
- `material_ui`: `^1.11.1` (locked: `1.11.1`)

### Direct Dev Dependencies
- `flutter_test`: SDK
- `flutter_lints`: `^6.0.0` (locked: `6.0.0`)

### Key Android Toolchain Settings
- Gradle wrapper: `9.5.0-all` (`android/gradle/wrapper/gradle-wrapper.properties`)
- Android Gradle Plugin: `9.3.1` (`android/settings.gradle.kts`)
- Kotlin Android plugin: `2.4.20` (`android/settings.gradle.kts`)
- Java target: `JavaVersion.VERSION_17` (`android/app/build.gradle.kts`)
- Android SDK in environment: `36.0.0`, platform `android-37.0`, emulator `Medium_Phone_API_37.0`
- Namespace & Application ID: `com.example.nicu_mobile`

---

## 9. Important Architectural Decisions & Guardrails

1. **Preserve `package:material_ui/material_ui.dart`**: Every UI file (`lib/main.dart`, screens, widgets, provider, utils, widget tests) imports `package:material_ui/material_ui.dart` instead of `package:flutter/material.dart`. Keep this consistent unless explicitly asked by the user to change it.
2. **Preserve Existing Working Code**: Make incremental changes per step; do not overwrite existing models, `MonitoringService`, `MonitoringProvider`, `DashboardScreen`, or `AlertsScreen` unnecessarily.
3. **Android-First & Responsive**: Target Android phones (`childAspectRatio: 0.95` on the 2-column dashboard grid avoids overflow on compact 360dp screens; avoid iOS-specific config).
4. **Academic / Demo Transparency**: Always retain `DEMO` / `DEMO / SIMULATED DATA` labels and `AppConstants.academicDisclaimer` while using mock data. Never frame prototype metrics as clinical diagnoses.
5. **Beginner-Friendly & Test-Backed**: Prefer simple, readable Dart classes over heavy abstractions/packages, and run `flutter analyze` + `flutter test` after every step.

---

## 10. Known Limitations and Unresolved Issues

1. **Static Alert History & Hardcoded Patient Chip (`AlertsScreen`)**: `_alertHistory` uses 4 static demo `AlertRecord` items initialized in `initState()`, read/unread flags are not persisted, live simulated alerts aren't appended, and `'Patient: NICU_001'` is hardcoded in `_buildSummaryHeaderCard`.
2. **Placeholder Screens**: `HistoryScreen` (Step 5C) and `AnalyticsScreen` (Step 5D) are placeholders only.
3. **No Live Backend / Persistence**: No Firebase packages, auth, RTDB listeners, local storage, or FCM push notifications are implemented yet.
4. **Template Android Identifiers & Signing**: `android/app/build.gradle.kts` uses `com.example.nicu_mobile` and debug signing for release builds.
5. **Local Shell Proxy Issue for `flutter test`**: When `HTTP_PROXY` is set on the host without `NO_PROXY`, `flutter test` fails to connect to `127.0.0.1` (`403`) unless `NO_PROXY=127.0.0.1,localhost` is exported.
