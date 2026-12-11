# Project Status — `nicu_mobile`

**Last Verified:** 2026-12-10
**Flutter SDK:** `3.50.0` (stable) | **Dart SDK:** `3.14.0`
**Active Project Path:** `c:\Users\VARUN CHOUDHARY\OneDrive\Desktop\NICUUU\nicu_mobile`

---

## 1. Current Development Progress

The project is being built incrementally in numbered phases and steps:

| Phase / Step | Scope | Status |
|---|---|---|
| **Phase 1** | Environment verification, existing Flutter project & Android SDK check | **Completed** |
| **Phase 2** | Models (`MonitoringModel`, `VitalsModel`, `PoseModel`, `AlertModel`), mock JSON asset, `MonitoringService` | **Completed** |
| **Phase 3 — Step 1** | `lib/utils/constants.dart` & `lib/utils/formatters.dart` + unit tests | **Completed** |
| **Phase 3 — Step 2** | `lib/providers/monitoring_provider.dart` (`ChangeNotifier`, loading/error states, optional demo simulation timer) + unit tests | **Completed** |
| **Phase 3 — Step 3** | Reusable widgets (`StatusBadge`, `MetricCard`, `UnavailableMetricCard`, `AlertBanner`) + widget tests | **Completed** |
| **Phase 3 — Step 4** | `DashboardScreen` (live header, conditional alert banner, 2-col metric grid, pull-to-refresh, simulation FAB, loading/error/empty/unavailable states) + widget tests | **Completed** |
| **Phase 4 — Step 5A** | `MainNavigationScreen` (Material 3 `NavigationBar` + `IndexedStack`) & screen placeholders + navigation tests | **Completed** |
| **Phase 4 — Step 5B** | `AlertsScreen` (live alarm banner, demo alert history, severity/category chips, filter chips, read/unread toggle, mark all read, empty state) + widget tests | **Completed** |
| **Phase 4 — Step 5C** | `HistoryScreen` & historical snapshot/event service + tests | **Pending (Next Task)** |
| **Phase 4 — Step 5D** | `AnalyticsScreen` & trend charts (`respiration_chart.dart`, stress chart, anomaly summary) + tests | **Pending** |
| **Phase 5** | Firebase Realtime Database integration (`firebase_core`, `firebase_database`, live listeners, security rules) | **Pending** |
| **Phase 6** | Push Notifications via FCM (permissions, foreground/background/tap handling, deduplication) | **Pending** |
| **Phase 7** | Team integration (Python CV/signal backend JSON validation & shared RTDB schema verification) | **Pending** |
| **Phase 8** | End-to-end reliability testing, null/offline edge cases, APK build verification on Android emulator/device | **Pending** |

**Estimated Mobile App Completion:** ~55–60% (core architecture, models, provider, reusable widgets, Dashboard, Navigation shell, and Alerts screen complete; History, Analytics, Firebase RTDB, and FCM notifications remain).

---

## 2. Completed Features (Verified in Codebase)

1. **Defensive JSON Data Models (`lib/models/`)**:
   - `MonitoringModel`, `VitalsModel`, `PoseModel`, and `AlertModel` all use nullable fields, runtime type checks in `fromJson()`, and full `toJson()` serialization.
   - Unknown, missing, or incorrectly typed JSON fields safely resolve to `null` instead of throwing cast exceptions.
2. **Mock Telemetry Loader (`lib/services/monitoring_service.dart`)**:
   - Reads and decodes `assets/mock_data/infant_data.json` via `rootBundle`.
3. **Constants & Safe Formatters (`lib/utils/`)**:
   - `AppConstants` defines theme colors (`primaryBlue`, `primaryLight`, `accentTeal`, `backgroundLight`, `statusNormal/Warning/Critical/Inactive`), academic reference ranges (`30–60 bpm`, stress `30.0`/`60.0`), `demoDataLabel`, and `academicDisclaimer`.
   - `AppFormatters` safely formats Unix epoch timestamps (`formatTimestamp`, `formatTimeOnly`), respiration rates (`-- bpm` for null), stress scores (`--` for null), capitalized labels, severity colors/icons, and orientation icons.
4. **State Management (`lib/providers/monitoring_provider.dart`)**:
   - Manages `data`, `isLoading`, `errorMessage`, `hasData`, `isSimulatedStreamActive`, and `isUsingMockData`.
   - Supports `loadInitialData()`, `refresh()`, `startSimulation()`, `stopSimulation()`, `toggleSimulation()`, and `updateFromExternalSource(MonitoringModel)` (hook for future Firebase stream).
   - Properly cancels and cleans up `Timer` in `dispose()`.
5. **Reusable UI Components (`lib/widgets/`)**:
   - `StatusBadge` (`fromSeverity`, `fromAnomaly`), `MetricCard`, `UnavailableMetricCard`, and `AlertBanner`.
6. **Dashboard Screen (`lib/screens/dashboard_screen.dart`)**:
   - Automatically triggers `loadInitialData()` once after the first frame (`addPostFrameCallback`).
   - Handles all 4 states cleanly: loading (`CircularProgressIndicator`), error (retry button), empty (`Load Demo Data` button), and loaded data (`RefreshIndicator` + `CustomScrollView`).
   - Renders 6 metric cards (`Respiration Rate`, `Stress Score`, `Posture`, `Movement Status`, `Anomaly Detection`, `Orientation`) with `UnavailableMetricCard` fallback when `vitals` or `pose` is `null`.
   - Includes a `FloatingActionButton.extended` to start/stop demo telemetry fluctuation.
7. **Material 3 Bottom Navigation (`lib/screens/main_navigation_screen.dart`)**:
   - Connects 4 tabs (`Dashboard`, `Alerts`, `History`, `Analytics`) using `IndexedStack` to keep `DashboardScreen` and active simulations alive across tab switches.
8. **Caregiver Alerts Screen (`lib/screens/alerts_screen.dart`)**:
   - Displays live alarm banner when `provider.data?.alert?.isActive == true`, or a calm normal-range indicator when inactive.
   - Displays summary counts (`Active Alarms`, `Unread`, `Total Logged`), filter chips (`All`, `Unread`, `Critical`, `Warning`), tap-to-toggle read/unread status, "Mark all as read" toolbar button, empty filter state, pull-to-refresh, and academic disclaimer.

---

## 3. Partially Completed Features

- **Alerts Persistence & Dynamic Alert Capture (`lib/screens/alerts_screen.dart`)**:
  - *What works:* Live alarm banner at the top reads `MonitoringProvider.data?.alert`. Filter chips, read/unread toggles, and empty states work on `AlertRecord` items.
  - *What is partial/simulated:* The alert history list (`_alertHistory`) is initialized from a local hardcoded list of 4 demo `AlertRecord` entries (`alt-001` through `alt-004`) inside `_AlertsScreenState`. Read/unread state is held in widget state only (resets on app restart), incoming live/simulated alerts are not yet automatically appended to history, and the summary header chip `'Patient: NICU_001'` is hardcoded in `alerts_screen.dart` rather than reading `provider.data?.infantId`.
- **Android Release & App Identity Configuration (`android/app/build.gradle.kts`)**:
  - Builds cleanly with Gradle/AGP, but still uses template `applicationId = "com.example.nicu_mobile"` and `signingConfig = signingConfigs.getByName("debug")` for release builds.

---

## 4. Pending Features

1. **Step 5C — History Screen (`lib/screens/history_screen.dart`)**:
   - Currently a static placeholder screen. Needs historical snapshots (respiration rate, stress score, posture, past alert events), date/session filtering, sensible empty/unavailable states, and focused widget/unit tests.
2. **Step 5D — Analytics Screen (`lib/screens/analytics_screen.dart`)**:
   - Currently a static placeholder screen. Needs respiration trend chart, stress score trend chart, anomaly event summaries, session summaries, and explicit unavailable-data rendering (without misleading zeros).
3. **Phase 5 — Firebase Realtime Database Integration**:
   - `firebase_core`, `firebase_database`, `google-services.json`, RTDB listeners on `NICU/<infant_id>/live` and `NICU/<infant_id>/history`, true connection status state, and security rules.
4. **Phase 6 — Push Notifications (FCM)**:
   - `firebase_messaging`, notification permissions (Android 13+ `POST_NOTIFICATIONS`), foreground/background/tap handling, and alert deduplication.
5. **Phase 7–8 — Backend Integration & Full Emulator/Device Testing**:
   - Connecting Python CV/signal-processing outputs from Members 1 & 2, testing missing/null/offline edge cases, and building/testing the installable Android APK.
6. **Optional `WebSocket` Adapter**:
   - Only if required by the backend team later; no WebSocket client or server exists yet.

---

## 5. Current Bugs, Limitations, and Environment Notes

1. **No Compile/Lint/Test Failures in App Code:**
   - `flutter analyze` passes with **0 issues**.
   - All **68** unit and widget tests pass.
2. **Hardcoded Patient ID in Alerts Summary Card:**
   - In `lib/screens/alerts_screen.dart` (line 367), `'Patient: NICU_001'` is hardcoded instead of dynamically reading `provider.data?.infantId ?? 'Unknown ID'`.
3. **Host Shell Proxy Interferes with Bare `flutter test` on Windows:**
   - In the current Windows development environment, `HTTP_PROXY` and `HTTPS_PROXY` are set to `http://127.0.0.1:56992` while `NO_PROXY` is unset (`flutter doctor -v` flags `[!] Proxy Configuration`).
   - Running bare `flutter test` causes `flutter_tester` to attempt WebSocket connections to `127.0.0.1:<port>` through the proxy and fail with `HTTP status code: 403`.
   - Workaround (no code change required): run `$env:NO_PROXY='127.0.0.1,localhost'; flutter test`.
   - Additionally, `flutter doctor -v` reports SSL certificate handshake errors (`SEC_E_UNTRUSTED_ROOT` / `Handshake error in client`) against external hosts (`pub.dev`, `github.com`, `maven.google.com`) under that proxy—ensure normal internet/certificate access before running `flutter pub add` for Firebase packages later.
4. **Live Android Emulator Execution Not Re-verified This Session:**
   - Emulator `Medium_Phone_API_37.0` is detected by `flutter emulators`, and widget tests verify responsive rendering, but an interactive `flutter run` / APK install on the live emulator should be verified after completing Step 5C/5D or before Firebase setup.

---

## 6. Latest Testing & Analysis Results (Verified 2026-12-10)

### Static Analysis
Command: `flutter analyze`
Result: **Passed — `No issues found!`**

### Test Suite
Command: `$env:NO_PROXY='127.0.0.1,localhost'; flutter test`
Result: **Passed — `68` / `68` tests passed across `8` test files**

| Test File | Test Count | Coverage Summary |
|---|---|---|
| `test/monitoring_model_test.dart` | 1 | Parses `assets/mock_data/infant_data.json` into `MonitoringModel` |
| `test/formatters_test.dart` | 6 | Epoch timestamp formatting, nulls/negatives, respiration/stress formatting, capitalize, severity colors |
| `test/monitoring_provider_test.dart` | 5 | Initial state, `loadInitialData()`, error handling, simulation start/stop, `updateFromExternalSource()` |
| `test/widgets_test.dart` | 20 | `StatusBadge` (8), `MetricCard` & `UnavailableMetricCard` (6), `AlertBanner` (6) |
| `test/dashboard_screen_test.dart` | 17 | Loading, loaded cards, active alert banner, error view, null fields fallback, disclaimer, simulation FAB |
| `test/widget_test.dart` | 3 | App boot smoke checks on `DashboardScreen` |
| `test/navigation_test.dart` | 7 | 4-tab `NavigationBar`, tab switching, `IndexedStack` state preservation, `NicuApp` boot |
| `test/alerts_screen_test.dart` | 9 | AppBar/DEMO badge, normal vs `LIVE ALARM` banner, alert history, filter chips, read/unread toggle, mark all read, empty state, disclaimer |
| **Total** | **68** | **All passing, 0 skipped, 0 failures** |

---

## 7. Recent Implementation Changes

Most recently completed work before this handover:
- **Step 5A:** Created `lib/screens/main_navigation_screen.dart` with Material 3 `NavigationBar` and `IndexedStack`, updated `lib/main.dart` to boot `MainNavigationScreen`, created placeholders for `alerts_screen.dart`, `history_screen.dart`, and `analytics_screen.dart`, and added `test/navigation_test.dart`.
- **Step 5B:** Replaced placeholder `lib/screens/alerts_screen.dart` with the functional Caregiver Alerts screen (`AlertRecord`, live alarm banner from `MonitoringProvider`, summary card, `All`/`Unread`/`Critical`/`Warning` filters, read/unread state toggle, mark-all-read action, empty state, pull-to-refresh, `DEMO` badges, disclaimer) and added `test/alerts_screen_test.dart` (9 tests).

---

## 8. Exact Next Development Task

**Next Task: Step 5C — Implement `HistoryScreen` (`lib/screens/history_screen.dart`)**

Recommended scope for Step 5C (matching project style and constraints):
1. Preserve `package:material_ui/material_ui.dart` imports and avoid modifying `pubspec.yaml`, existing models, `DashboardScreen`, `AlertsScreen`, or `MainNavigationScreen`.
2. Design a lightweight snapshot/history data structure (and optionally `lib/services/history_service.dart` or mock history JSON under `assets/mock_data/` if helpful, using existing `MonitoringModel` / `VitalsModel` / `AlertModel` cleanly).
3. Replace the placeholder in `lib/screens/history_screen.dart` with:
   - Session / date filtering UI.
   - Timestamped history records showing respiration rate, stress score, posture, movement/orientation, and past alert events (never storing every frame; meaningful snapshots and alert events only).
   - Explicit handling of missing/null measurements (`--` or `"Data unavailable"`, never `0`).
   - Empty state, pull-to-refresh, `DEMO` / `DEMO / SIMULATED DATA` labels, and `AppConstants.academicDisclaimer`.
4. Add focused tests in `test/history_screen_test.dart` (and verify `test/navigation_test.dart` expectations—note `test/navigation_test.dart` lines 63–72 currently assert `'Historical Monitoring Records'` on the History tab, so either retain that heading or update `navigation_test.dart` accordingly).
5. Run `flutter analyze` and `flutter test` until 0 issues and all tests pass.
