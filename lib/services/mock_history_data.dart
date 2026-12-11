import '../models/alert_model.dart';
import '../models/monitoring_model.dart';
import '../models/vitals_model.dart';

/// DEMO / SIMULATED history records for the History screen.
///
/// These are NOT read from Firebase or any backend. They reuse the existing
/// [MonitoringModel] shape (one snapshot per record) and add no new fields, so
/// they say nothing about the eventual backend history contract.
///
/// Timestamps are generated relative to [now] so that the "Today" and
/// "Last 7 Days" filters always have something meaningful to show:
///   - 3 records today (placed inside the part of the day that has elapsed, so
///     they stay "today" even just after midnight),
///   - 6 records on previous days within the last 7 days,
///   - 2 older records that only appear under "All".
///
/// A few values are deliberately missing (null) to demonstrate the
/// "unavailable" handling. Messages are labelled as demo events.
List<MonitoringModel> buildMockHistory(DateTime now) {
  final startOfToday = DateTime(now.year, now.month, now.day);
  final elapsedToday = now.difference(startOfToday);

  /// A moment today: [fraction] of the way through the elapsed part of today.
  DateTime today(double fraction) =>
      startOfToday.add(elapsedToday * fraction);

  /// A moment [days] calendar days ago at [hour]:[minute].
  DateTime daysAgo(int days, int hour, int minute) =>
      DateTime(now.year, now.month, now.day - days, hour, minute);

  return [
    // ── Today ──────────────────────────────────────────────────────────────
    _record(
      today(0.9),
      respiration: 44,
      stress: 22.0,
      posture: 'normal',
      movement: 'normal',
      alert: const AlertModel(isActive: false, severity: 'normal'),
    ),
    _record(
      today(0.55),
      respiration: 62,
      stress: 34.5,
      posture: 'normal',
      movement: 'elevated',
      alert: const AlertModel(
        isActive: true,
        severity: 'warning',
        message: 'Elevated motion detected (demo event)',
      ),
    ),
    // Stress score and posture were not reported for this record.
    _record(
      today(0.2),
      respiration: 47,
      movement: 'normal',
      alert: const AlertModel(isActive: false, severity: 'normal'),
    ),

    // ── Previous days (within the last 7 days) ─────────────────────────────
    _record(
      daysAgo(1, 21, 40),
      respiration: 26,
      stress: 61.0,
      posture: 'normal',
      movement: 'elevated',
      alert: const AlertModel(
        isActive: true,
        severity: 'critical',
        message: 'Respiration rate dropped to 26 bpm (simulated indicator)',
      ),
    ),
    _record(
      daysAgo(1, 9, 15),
      respiration: 41,
      stress: 18.5,
      posture: 'normal',
      movement: 'normal',
      alert: const AlertModel(isActive: false, severity: 'normal'),
    ),
    _record(
      daysAgo(2, 15, 5),
      respiration: 38,
      stress: 25.0,
      posture: 'normal',
      movement: 'normal',
      alert: const AlertModel(isActive: false, severity: 'normal'),
    ),
    _record(
      daysAgo(3, 11, 30),
      respiration: 52,
      stress: 31.0,
      posture: 'prone',
      movement: 'normal',
      alert: const AlertModel(
        isActive: true,
        severity: 'warning',
        message: 'Prolonged prone posture observed (demo event)',
      ),
    ),
    _record(
      daysAgo(5, 18, 20),
      respiration: 49,
      stress: 27.5,
      posture: 'normal',
      movement: 'normal',
      alert: const AlertModel(isActive: false, severity: 'normal'),
    ),
    // Respiration, movement and the alert status were not reported.
    _record(
      daysAgo(6, 7, 45),
      stress: 24.0,
      posture: 'normal',
    ),

    // ── Older than 7 days (only visible under "All") ───────────────────────
    _record(
      daysAgo(9, 13, 10),
      respiration: 45,
      stress: 20.0,
      posture: 'normal',
      movement: 'normal',
      alert: const AlertModel(isActive: false, severity: 'normal'),
    ),
    _record(
      daysAgo(12, 22, 0),
      respiration: 24,
      stress: 66.0,
      posture: 'normal',
      movement: 'elevated',
      alert: const AlertModel(
        isActive: true,
        severity: 'critical',
        message: 'Critical respiration alert (demo event)',
      ),
    ),
  ];
}

const String _mockInfantId = 'NICU_001';

MonitoringModel _record(
  DateTime time, {
  num? respiration,
  num? stress,
  String? posture,
  String? movement,
  AlertModel? alert,
}) {
  return MonitoringModel(
    infantId: _mockInfantId,
    timestamp: time.millisecondsSinceEpoch ~/ 1000,
    vitals: VitalsModel(
      respirationRate: respiration,
      stressScore: stress,
      posture: posture,
      movementStatus: movement,
    ),
    alert: alert,
  );
}
