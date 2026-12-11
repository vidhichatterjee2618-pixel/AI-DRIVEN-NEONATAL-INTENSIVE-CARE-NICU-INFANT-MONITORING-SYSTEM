import 'package:flutter_test/flutter_test.dart';
import 'package:provider/provider.dart';
import 'package:material_ui/material_ui.dart';
import 'package:nicu_mobile/models/alert_model.dart';
import 'package:nicu_mobile/models/monitoring_model.dart';
import 'package:nicu_mobile/models/pose_model.dart';
import 'package:nicu_mobile/models/vitals_model.dart';
import 'package:nicu_mobile/providers/monitoring_provider.dart';
import 'package:nicu_mobile/screens/dashboard_screen.dart';
import 'package:nicu_mobile/services/monitoring_service.dart';
import 'package:nicu_mobile/utils/constants.dart';
import 'package:nicu_mobile/widgets/metric_card.dart';

// ── Test doubles ─────────────────────────────────────────────────────────────

/// A [MonitoringService] that returns a fully populated snapshot.
class _OkService extends MonitoringService {
  @override
  Future<MonitoringModel> loadMockData() async => const MonitoringModel(
        infantId: 'NICU_001',
        timestamp: 1794500000,
        vitals: VitalsModel(
          respirationRate: 45,
          stressScore: 25.5,
          posture: 'normal',
          movementStatus: 'normal',
          anomalyDetected: false,
        ),
        pose: PoseModel(
          shoulderPosition: [0.45, 0.32],
          hipPosition: [0.48, 0.72],
          orientation: 'supine',
        ),
        alert: AlertModel(isActive: false, severity: 'normal', message: null),
      );
}

/// A [MonitoringService] that returns an active alert.
class _AlertService extends MonitoringService {
  @override
  Future<MonitoringModel> loadMockData() async => const MonitoringModel(
        infantId: 'NICU_001',
        timestamp: 1794500000,
        vitals: VitalsModel(
          respirationRate: 45,
          stressScore: 65.0,
          posture: 'normal',
          movementStatus: 'elevated',
          anomalyDetected: true,
        ),
        alert: AlertModel(
          isActive: true,
          severity: 'critical',
          message: 'High stress score detected.',
        ),
      );
}

/// A [MonitoringService] that simulates an I/O failure.
class _ErrorService extends MonitoringService {
  @override
  Future<MonitoringModel> loadMockData() async =>
      throw Exception('Mock I/O failure');
}

/// A [MonitoringService] that returns minimal data with many null fields.
class _NullFieldService extends MonitoringService {
  @override
  Future<MonitoringModel> loadMockData() async => const MonitoringModel(
        infantId: 'NICU_002',
        timestamp: null,
        vitals: null,
        pose: null,
        alert: null,
      );
}

/// Vitals are present, but the backend did not report `anomaly_detected`.
class _NullAnomalyService extends MonitoringService {
  @override
  Future<MonitoringModel> loadMockData() async => const MonitoringModel(
        infantId: 'NICU_001',
        timestamp: 1794500000,
        vitals: VitalsModel(
          respirationRate: 45,
          stressScore: 25.5,
          posture: 'normal',
          movementStatus: 'normal',
          anomalyDetected: null,
        ),
        pose: PoseModel(orientation: 'supine'),
        alert: AlertModel(isActive: false, severity: 'normal', message: null),
      );
}

/// Returns the given vitals with everything else fixed, so a test can vary
/// one vitals field at a time.
class _VitalsService extends MonitoringService {
  final VitalsModel vitals;

  _VitalsService(this.vitals);

  @override
  Future<MonitoringModel> loadMockData() async => MonitoringModel(
        infantId: 'NICU_001',
        timestamp: 1794500000,
        vitals: vitals,
        pose: const PoseModel(orientation: 'supine'),
        alert: const AlertModel(
          isActive: false,
          severity: 'normal',
          message: null,
        ),
      );
}

/// Vitals for the posture / movement tests: all valid unless overridden.
VitalsModel _vitals({String? posture = 'normal', String? movement = 'normal'}) {
  return VitalsModel(
    respirationRate: 45,
    stressScore: 25.5,
    posture: posture,
    movementStatus: movement,
    anomalyDetected: false,
  );
}

// ── Helper ────────────────────────────────────────────────────────────────────

/// Builds a testable widget tree with a custom service.
Widget _buildApp(MonitoringService service) {
  return ChangeNotifierProvider<MonitoringProvider>(
    create: (_) => MonitoringProvider(service: service),
    child: const MaterialApp(home: DashboardScreen()),
  );
}

/// Pumps the dashboard, scrolls the Anomaly Detection card into view and
/// returns a finder for that card, so assertions can be scoped to it.
Future<Finder> _showAnomalyCard(
  WidgetTester tester,
  MonitoringService service,
) async {
  await tester.pumpWidget(_buildApp(service));
  await tester.pumpAndSettle();
  await tester.scrollUntilVisible(find.text('Anomaly Detection'), 200);
  return find.ancestor(
    of: find.text('Anomaly Detection'),
    matching: find.byType(MetricCard),
  );
}

/// Pumps the dashboard, scrolls the card titled [title] into view and returns
/// a finder for that card, so assertions can be scoped to it.
Future<Finder> _showMetricCard(
  WidgetTester tester,
  MonitoringService service,
  String title,
) async {
  await tester.pumpWidget(_buildApp(service));
  await tester.pumpAndSettle();
  await tester.scrollUntilVisible(find.text(title), 200);
  return find.ancestor(of: find.text(title), matching: find.byType(MetricCard));
}

/// Asserts that [card] is the neutral "unavailable" card: no value, no badge.
void _expectUnavailable(Finder card) {
  expect(find.descendant(of: card, matching: find.text('--')), findsOneWidget);
  expect(find.descendant(of: card, matching: find.text('Data unavailable')),
      findsOneWidget);
  expect(find.descendant(of: card, matching: find.text('Warning')),
      findsNothing);
  expect(find.descendant(of: card, matching: find.text('Normal')),
      findsNothing);
}

// ── Tests ─────────────────────────────────────────────────────────────────────

void main() {
  // pumpAndSettle waits for all animations and async callbacks to complete.

  group('DashboardScreen — loading state', () {
    testWidgets('Shows loading indicator on first frame', (tester) async {
      await tester.pumpWidget(_buildApp(_OkService()));
      // Before pumpAndSettle: initState has fired addPostFrameCallback,
      // but loadInitialData hasn't completed yet.
      expect(find.byType(CircularProgressIndicator), findsOneWidget);
    });

    testWidgets('Loading indicator disappears after data loads', (tester) async {
      await tester.pumpWidget(_buildApp(_OkService()));
      await tester.pumpAndSettle();
      expect(find.byType(CircularProgressIndicator), findsNothing);
    });
  });

  group('DashboardScreen — data loaded correctly', () {
    testWidgets('Shows infant ID in header after load', (tester) async {
      await tester.pumpWidget(_buildApp(_OkService()));
      await tester.pumpAndSettle();
      expect(find.text('NICU_001'), findsOneWidget);
    });

    testWidgets('Shows DEMO / SIMULATED DATA label in header', (tester) async {
      await tester.pumpWidget(_buildApp(_OkService()));
      await tester.pumpAndSettle();
      expect(find.textContaining(AppConstants.demoDataLabel), findsWidgets);
    });

    testWidgets('Respiration Rate metric card is rendered', (tester) async {
      await tester.pumpWidget(_buildApp(_OkService()));
      await tester.pumpAndSettle();
      expect(find.text('Respiration Rate'), findsOneWidget);
      expect(find.text('45 bpm'), findsOneWidget);
    });

    testWidgets('Stress Score metric card is rendered', (tester) async {
      await tester.pumpWidget(_buildApp(_OkService()));
      await tester.pumpAndSettle();
      expect(find.text('Stress Score'), findsOneWidget);
      expect(find.text('25.5 / 100'), findsOneWidget);
    });

    testWidgets('Posture metric card shows formatted posture', (tester) async {
      await tester.pumpWidget(_buildApp(_OkService()));
      await tester.pumpAndSettle();
      expect(find.text('Posture'), findsOneWidget);
      expect(find.text('Normal'), findsWidgets); // capitalized
    });

    testWidgets('Orientation card shows Supine from pose data', (tester) async {
      await tester.pumpWidget(_buildApp(_OkService()));
      await tester.pumpAndSettle();
      await tester.scrollUntilVisible(find.text('Orientation'), 200);
      expect(find.text('Orientation'), findsOneWidget);
      expect(find.text('Supine'), findsOneWidget);
    });

    testWidgets('AlertBanner is NOT visible when alert is inactive',
        (tester) async {
      await tester.pumpWidget(_buildApp(_OkService()));
      await tester.pumpAndSettle();
      expect(find.text('CRITICAL ALERT'), findsNothing);
      expect(find.text('WARNING'), findsNothing);
    });

    testWidgets('Academic disclaimer is visible', (tester) async {
      await tester.pumpWidget(_buildApp(_OkService()));
      await tester.pumpAndSettle();
      await tester.scrollUntilVisible(
        find.textContaining('Academic Proof-of-Concept'),
        200,
      );
      expect(find.textContaining('Academic Proof-of-Concept'), findsOneWidget);
    });
  });

  group('DashboardScreen — active alert', () {
    testWidgets('AlertBanner appears when alert.is_active is true',
        (tester) async {
      await tester.pumpWidget(_buildApp(_AlertService()));
      await tester.pumpAndSettle();
      expect(find.text('CRITICAL ALERT'), findsOneWidget);
      expect(find.text('High stress score detected.'), findsOneWidget);
    });

    testWidgets('DEMO label is visible inside active alert banner',
        (tester) async {
      await tester.pumpWidget(_buildApp(_AlertService()));
      await tester.pumpAndSettle();
      expect(find.text(AppConstants.demoDataLabel), findsWidgets);
    });
  });

  group('DashboardScreen — error state', () {
    testWidgets('Shows error UI when service throws', (tester) async {
      await tester.pumpWidget(_buildApp(_ErrorService()));
      await tester.pumpAndSettle();
      expect(find.text('Could not load monitoring data'), findsOneWidget);
      expect(find.text('Retry'), findsOneWidget);
    });

    testWidgets('No metric cards rendered in error state', (tester) async {
      await tester.pumpWidget(_buildApp(_ErrorService()));
      await tester.pumpAndSettle();
      expect(find.text('Respiration Rate'), findsNothing);
    });
  });

  group('DashboardScreen — null / partial data', () {
    testWidgets('Shows UnavailableMetricCards when vitals is null',
        (tester) async {
      await tester.pumpWidget(_buildApp(_NullFieldService()));
      await tester.pumpAndSettle();
      // All 6 cards still appear; they fall back to UnavailableMetricCard
      expect(find.text('Data unavailable'), findsWidgets);
      // Header infant ID still shows
      expect(find.text('NICU_002'), findsOneWidget);
    });
  });

  group('DashboardScreen — Anomaly Detection card', () {
    testWidgets('null anomalyDetected shows unavailable, not None or Normal',
        (tester) async {
      final card = await _showAnomalyCard(tester, _NullAnomalyService());
      expect(find.descendant(of: card, matching: find.text('--')),
          findsOneWidget);
      expect(find.descendant(of: card, matching: find.text('Data unavailable')),
          findsOneWidget);
      expect(find.descendant(of: card, matching: find.text('None')),
          findsNothing);
      expect(find.descendant(of: card, matching: find.text('Detected')),
          findsNothing);
      expect(find.descendant(of: card, matching: find.text('Normal')),
          findsNothing);
    });

    testWidgets('anomalyDetected false still shows None with Normal badge',
        (tester) async {
      final card = await _showAnomalyCard(tester, _OkService());
      expect(find.descendant(of: card, matching: find.text('None')),
          findsOneWidget);
      expect(find.descendant(of: card, matching: find.text('Normal')),
          findsOneWidget);
      expect(find.descendant(of: card, matching: find.text('--')),
          findsNothing);
    });

    testWidgets('anomalyDetected true still shows Detected with alert badge',
        (tester) async {
      final card = await _showAnomalyCard(tester, _AlertService());
      expect(find.descendant(of: card, matching: find.text('Detected')),
          findsOneWidget);
      expect(
          find.descendant(of: card, matching: find.text('Anomaly Detected')),
          findsOneWidget);
      expect(find.descendant(of: card, matching: find.text('None')),
          findsNothing);
    });
  });

  group('DashboardScreen — Posture card', () {
    Future<Finder> show(WidgetTester tester, VitalsModel vitals) =>
        _showMetricCard(tester, _VitalsService(vitals), 'Posture');

    testWidgets('null posture shows unavailable, not a Warning badge',
        (tester) async {
      _expectUnavailable(await show(tester, _vitals(posture: null)));
    });

    testWidgets('empty posture shows unavailable', (tester) async {
      _expectUnavailable(await show(tester, _vitals(posture: '')));
    });

    testWidgets('whitespace-only posture shows unavailable', (tester) async {
      _expectUnavailable(await show(tester, _vitals(posture: '   ')));
    });

    testWidgets('posture "normal" shows Normal with a Normal badge',
        (tester) async {
      final card = await show(tester, _vitals(posture: 'normal'));
      // Once as the value, once as the badge label.
      expect(find.descendant(of: card, matching: find.text('Normal')),
          findsNWidgets(2));
      expect(find.descendant(of: card, matching: find.text('Warning')),
          findsNothing);
    });

    testWidgets('non-normal posture still shows its value with a Warning badge',
        (tester) async {
      final card = await show(tester, _vitals(posture: 'elevated'));
      expect(find.descendant(of: card, matching: find.text('Elevated')),
          findsOneWidget);
      expect(find.descendant(of: card, matching: find.text('Warning')),
          findsOneWidget);
      expect(find.descendant(of: card, matching: find.text('Normal')),
          findsNothing);
    });
  });

  group('DashboardScreen — Movement Status card', () {
    Future<Finder> show(WidgetTester tester, VitalsModel vitals) =>
        _showMetricCard(tester, _VitalsService(vitals), 'Movement Status');

    testWidgets('null movementStatus shows unavailable, not a Warning badge',
        (tester) async {
      _expectUnavailable(await show(tester, _vitals(movement: null)));
    });

    testWidgets('empty movementStatus shows unavailable', (tester) async {
      _expectUnavailable(await show(tester, _vitals(movement: '')));
    });

    testWidgets('whitespace-only movementStatus shows unavailable',
        (tester) async {
      _expectUnavailable(await show(tester, _vitals(movement: '   ')));
    });

    testWidgets('movementStatus "normal" shows Normal with a Normal badge',
        (tester) async {
      final card = await show(tester, _vitals(movement: 'normal'));
      expect(find.descendant(of: card, matching: find.text('Normal')),
          findsNWidgets(2));
      expect(find.descendant(of: card, matching: find.text('Warning')),
          findsNothing);
    });

    testWidgets(
        'non-normal movementStatus still shows its value with a Warning badge',
        (tester) async {
      final card = await show(tester, _vitals(movement: 'elevated'));
      expect(find.descendant(of: card, matching: find.text('Elevated')),
          findsOneWidget);
      expect(find.descendant(of: card, matching: find.text('Warning')),
          findsOneWidget);
      expect(find.descendant(of: card, matching: find.text('Normal')),
          findsNothing);
    });
  });

  group('DashboardScreen — Simulation FAB', () {
    testWidgets('FAB is present after data loads', (tester) async {
      await tester.pumpWidget(_buildApp(_OkService()));
      await tester.pumpAndSettle();
      expect(find.byType(FloatingActionButton), findsOneWidget);
      expect(find.text('Start Simulation'), findsOneWidget);
    });

    testWidgets('Tapping FAB starts simulation and label changes',
        (tester) async {
      await tester.pumpWidget(_buildApp(_OkService()));
      await tester.pumpAndSettle();

      await tester.tap(find.byType(FloatingActionButton));
      await tester.pump();

      expect(find.text('Stop Simulation'), findsOneWidget);

      // Clean up: stop simulation before widget disposal
      await tester.tap(find.byType(FloatingActionButton));
      await tester.pump();
    });
  });
}
