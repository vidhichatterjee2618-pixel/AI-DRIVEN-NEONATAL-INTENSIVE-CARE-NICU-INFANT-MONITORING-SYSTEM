import 'package:flutter_test/flutter_test.dart';
import 'package:provider/provider.dart';
import 'package:material_ui/material_ui.dart';
import 'package:nicu_mobile/models/alert_model.dart';
import 'package:nicu_mobile/models/monitoring_model.dart';
import 'package:nicu_mobile/models/pose_model.dart';
import 'package:nicu_mobile/models/vitals_model.dart';
import 'package:nicu_mobile/providers/monitoring_provider.dart';
import 'package:nicu_mobile/screens/alerts_screen.dart';
import 'package:nicu_mobile/services/monitoring_service.dart';
import 'package:nicu_mobile/utils/constants.dart';

class _NoAlertService extends MonitoringService {
  @override
  Future<MonitoringModel> loadMockData() async => const MonitoringModel(
        infantId: 'NICU_001',
        timestamp: 1794500000,
        vitals: VitalsModel(respirationRate: 45, stressScore: 25.5),
        pose: PoseModel(orientation: 'supine'),
        alert: AlertModel(isActive: false, severity: 'normal', message: 'Stable'),
      );
}

class _ActiveAlertService extends MonitoringService {
  @override
  Future<MonitoringModel> loadMockData() async => const MonitoringModel(
        infantId: 'NICU_001',
        timestamp: 1794500000,
        vitals: VitalsModel(respirationRate: 28, stressScore: 65.0),
        pose: PoseModel(orientation: 'prone'),
        alert: AlertModel(
          isActive: true,
          severity: 'critical',
          message: 'Tachypnea / Apnea threshold exceeded',
        ),
      );
}

/// Returns a fixed snapshot, so a test controls exactly what is reported.
class _FixedService extends MonitoringService {
  final MonitoringModel model;

  _FixedService(this.model);

  @override
  Future<MonitoringModel> loadMockData() async => model;
}

/// Simulates a failed load, so the provider ends up with no data.
class _FailingService extends MonitoringService {
  @override
  Future<MonitoringModel> loadMockData() async =>
      throw Exception('Simulated load error');
}

Widget _wrap(Widget child, {MonitoringService? service}) {
  return ChangeNotifierProvider<MonitoringProvider>(
    create: (_) {
      final p = MonitoringProvider(service: service ?? _NoAlertService());
      p.loadInitialData();
      return p;
    },
    child: MaterialApp(home: child),
  );
}

void main() {
  group('AlertsScreen Tests', () {
    testWidgets('Renders AppBar with Caregiver Alerts and DEMO chip',
        (tester) async {
      await tester.pumpWidget(_wrap(const AlertsScreen()));
      await tester.pumpAndSettle();

      expect(find.text('Caregiver Alerts'), findsOneWidget);
      expect(find.text('DEMO'), findsOneWidget);
    });

    testWidgets('Shows normal vitals banner when no active alert is present',
        (tester) async {
      await tester.pumpWidget(_wrap(const AlertsScreen()));
      await tester.pumpAndSettle();

      expect(
        find.text('All monitored vitals within simulated normal range'),
        findsOneWidget,
      );
    });

    testWidgets('Shows LIVE ALARM banner when active alert is present',
        (tester) async {
      await tester.pumpWidget(
        _wrap(const AlertsScreen(), service: _ActiveAlertService()),
      );
      await tester.pumpAndSettle();

      expect(find.text('LIVE ALARM'), findsOneWidget);
      expect(
        find.text('Tachypnea / Apnea threshold exceeded'),
        findsOneWidget,
      );
      expect(find.text('Active Alarms'), findsOneWidget);
    });

    testWidgets('Displays Alerts Log & Management header and patient ID',
        (tester) async {
      await tester.pumpWidget(_wrap(const AlertsScreen()));
      await tester.pumpAndSettle();

      expect(find.text('Alerts Log & Management'), findsOneWidget);
      expect(find.text('Patient: NICU_001'), findsOneWidget);
    });

    testWidgets('Displays initial demo alert history records', (tester) async {
      await tester.pumpWidget(_wrap(const AlertsScreen()));
      await tester.pumpAndSettle();

      expect(
        find.text(
          'Respiration rate dropped to 26 bpm (simulated apnea indicator)',
        ),
        findsOneWidget,
      );
      expect(
        find.text('Elevated motion and tremor detected in upper limb ROI'),
        findsOneWidget,
      );
      expect(find.text('DEMO EVENT'), findsWidgets);
    });

    testWidgets('Filtering by Critical shows only critical alerts',
        (tester) async {
      await tester.pumpWidget(_wrap(const AlertsScreen()));
      await tester.pumpAndSettle();

      final criticalChip = find.widgetWithText(ChoiceChip, 'Critical');
      expect(criticalChip, findsOneWidget);

      await tester.tap(criticalChip);
      await tester.pumpAndSettle();

      expect(
        find.text(
          'Respiration rate dropped to 26 bpm (simulated apnea indicator)',
        ),
        findsOneWidget,
      );
      expect(
        find.text('Elevated motion and tremor detected in upper limb ROI'),
        findsNothing,
      );
    });

    testWidgets('Tapping an alert item toggles read/unread status',
        (tester) async {
      await tester.pumpWidget(_wrap(const AlertsScreen()));
      await tester.pumpAndSettle();

      // alt-001 starts as unread -> shows "Tap to mark read"
      expect(find.text('Tap to mark read'), findsWidgets);

      // Tap on the first alert
      await tester.tap(find.text(
        'Respiration rate dropped to 26 bpm (simulated apnea indicator)',
      ));
      await tester.pumpAndSettle();

      // It should now be marked read
      expect(find.text('Tap to mark unread'), findsWidgets);
    });

    testWidgets('Mark all as read button marks all alerts as read',
        (tester) async {
      await tester.pumpWidget(_wrap(const AlertsScreen()));
      await tester.pumpAndSettle();

      // Find the mark all read icon button
      final markAllBtn = find.byTooltip('Mark all as read');
      expect(markAllBtn, findsOneWidget);

      await tester.tap(markAllBtn);
      await tester.pumpAndSettle();

      // After marking all as read, Unread filter chip is 'Unread' without count
      final unreadChip = find.widgetWithText(ChoiceChip, 'Unread');
      expect(unreadChip, findsOneWidget);

      // Switching to Unread filter now shows empty state
      await tester.tap(unreadChip);
      await tester.pumpAndSettle();

      expect(find.text('No Alerts Found'), findsOneWidget);
    });

    testWidgets('Displays academic disclaimer in footer', (tester) async {
      await tester.pumpWidget(_wrap(const AlertsScreen()));
      await tester.pumpAndSettle();

      final disclaimerFinder = find.text(AppConstants.academicDisclaimer);
      final verticalScrollable = find.byType(Scrollable).first;
      await tester.scrollUntilVisible(
        disclaimerFinder,
        100,
        scrollable: verticalScrollable,
      );
      expect(disclaimerFinder, findsOneWidget);
    });
  });

  group('AlertsScreen — monitoring data availability', () {
    const unavailableText = 'Monitoring data unavailable';
    const normalText = 'All monitored vitals within simulated normal range';

    Future<void> pumpWith(WidgetTester tester, MonitoringService service) async {
      await tester.pumpWidget(_wrap(const AlertsScreen(), service: service));
      await tester.pumpAndSettle();
    }

    void expectUnavailable() {
      expect(find.text(unavailableText), findsOneWidget);
      expect(find.text(normalText), findsNothing);
      expect(find.text('LIVE ALARM'), findsNothing);
      // Active Alarms must not read "0" (which would look like "all clear").
      expect(find.text('--'), findsOneWidget);
      expect(find.text('0'), findsNothing);
    }

    testWidgets('no monitoring data shows unavailable, not normal',
        (tester) async {
      await pumpWith(tester, _FailingService());
      expectUnavailable();
    });

    testWidgets('snapshot with no vitals and no alert shows unavailable',
        (tester) async {
      await pumpWith(
        tester,
        _FixedService(const MonitoringModel(infantId: 'NICU_001')),
      );
      expectUnavailable();
    });

    testWidgets('vitals present but alert missing shows unavailable',
        (tester) async {
      await pumpWith(
        tester,
        _FixedService(const MonitoringModel(
          infantId: 'NICU_001',
          vitals: VitalsModel(respirationRate: 45),
        )),
      );
      expectUnavailable();
    });

    testWidgets('alert present but isActive unknown shows unavailable',
        (tester) async {
      await pumpWith(
        tester,
        _FixedService(const MonitoringModel(
          infantId: 'NICU_001',
          vitals: VitalsModel(respirationRate: 45),
          alert: AlertModel(severity: 'normal'),
        )),
      );
      expectUnavailable();
    });

    testWidgets('alert inactive but vitals missing shows unavailable',
        (tester) async {
      await pumpWith(
        tester,
        _FixedService(const MonitoringModel(
          infantId: 'NICU_001',
          alert: AlertModel(isActive: false, severity: 'normal'),
        )),
      );
      expectUnavailable();
    });

    testWidgets('valid data with no active alert shows the normal message',
        (tester) async {
      await pumpWith(tester, _NoAlertService());
      expect(find.text(normalText), findsOneWidget);
      expect(find.text(unavailableText), findsNothing);
      expect(find.text('LIVE ALARM'), findsNothing);
      expect(find.text('0'), findsOneWidget); // Active Alarms count
    });

    testWidgets('valid data with an active alert shows the live alarm',
        (tester) async {
      await pumpWith(tester, _ActiveAlertService());
      expect(find.text('LIVE ALARM'), findsOneWidget);
      expect(find.text('Tachypnea / Apnea threshold exceeded'), findsOneWidget);
      expect(find.text(normalText), findsNothing);
      expect(find.text(unavailableText), findsNothing);
      expect(find.text('1'), findsOneWidget); // Active Alarms count
    });

    testWidgets('an active alert is still shown when vitals are missing',
        (tester) async {
      await pumpWith(
        tester,
        _FixedService(const MonitoringModel(
          infantId: 'NICU_001',
          alert: AlertModel(
            isActive: true,
            severity: 'critical',
            message: 'Alert without vitals',
          ),
        )),
      );
      expect(find.text('LIVE ALARM'), findsOneWidget);
      expect(find.text('Alert without vitals'), findsOneWidget);
      expect(find.text(unavailableText), findsNothing);
      expect(find.text(normalText), findsNothing);
    });
  });
}
