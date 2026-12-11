import 'package:flutter_test/flutter_test.dart';
import 'package:provider/provider.dart';
import 'package:material_ui/material_ui.dart';
import 'package:nicu_mobile/main.dart';
import 'package:nicu_mobile/models/alert_model.dart';
import 'package:nicu_mobile/models/monitoring_model.dart';
import 'package:nicu_mobile/models/pose_model.dart';
import 'package:nicu_mobile/models/vitals_model.dart';
import 'package:nicu_mobile/providers/monitoring_provider.dart';
import 'package:nicu_mobile/screens/main_navigation_screen.dart';
import 'package:nicu_mobile/services/monitoring_service.dart';

class _MockService extends MonitoringService {
  @override
  Future<MonitoringModel> loadMockData() async => const MonitoringModel(
        infantId: 'NICU_001',
        timestamp: 1794500000,
        vitals: VitalsModel(respirationRate: 45, stressScore: 25.5),
        pose: PoseModel(orientation: 'supine'),
        alert: AlertModel(isActive: false),
      );
}

Widget _wrap(Widget child) {
  return ChangeNotifierProvider<MonitoringProvider>(
    create: (_) => MonitoringProvider(service: _MockService()),
    child: MaterialApp(home: child),
  );
}

void main() {
  group('MainNavigationScreen Tests', () {
    testWidgets('Renders NavigationBar with 4 tabs', (tester) async {
      await tester.pumpWidget(_wrap(const MainNavigationScreen()));
      await tester.pumpAndSettle();

      expect(find.byType(NavigationBar), findsOneWidget);
      expect(find.text('Dashboard'), findsOneWidget);
      expect(find.text('Alerts'), findsOneWidget);
      expect(find.text('History'), findsOneWidget);
      expect(find.text('Analytics'), findsOneWidget);
    });

    testWidgets('Initial tab is Dashboard', (tester) async {
      await tester.pumpWidget(_wrap(const MainNavigationScreen()));
      await tester.pumpAndSettle();

      expect(find.text('NICU_001'), findsOneWidget);
      expect(find.text('Respiration Rate'), findsOneWidget);
    });

    testWidgets('Switching to Alerts tab shows AlertsScreen', (tester) async {
      await tester.pumpWidget(_wrap(const MainNavigationScreen()));
      await tester.pumpAndSettle();

      await tester.tap(find.text('Alerts'));
      await tester.pumpAndSettle();

      expect(find.text('Caregiver Alerts'), findsOneWidget);
      expect(find.text('Alerts Log & Management'), findsOneWidget);
    });

    testWidgets('Switching to History tab shows HistoryScreen', (tester) async {
      await tester.pumpWidget(_wrap(const MainNavigationScreen()));
      await tester.pumpAndSettle();

      await tester.tap(find.text('History'));
      await tester.pumpAndSettle();

      expect(find.text('Monitoring History'), findsOneWidget);
      expect(find.textContaining('Previously recorded'), findsOneWidget);
    });

    testWidgets('Switching to Analytics tab shows AnalyticsScreen', (tester) async {
      await tester.pumpWidget(_wrap(const MainNavigationScreen()));
      await tester.pumpAndSettle();

      await tester.tap(find.text('Analytics'));
      await tester.pumpAndSettle();

      expect(find.text('Vitals Analytics'), findsOneWidget);
      expect(find.textContaining('Trends and statistics'), findsOneWidget);
    });

    testWidgets('State is preserved when switching back to Dashboard', (tester) async {
      await tester.pumpWidget(_wrap(const MainNavigationScreen()));
      await tester.pumpAndSettle();

      // Start on dashboard
      expect(find.text('NICU_001'), findsOneWidget);

      // Switch to Alerts
      await tester.tap(find.text('Alerts'));
      await tester.pumpAndSettle();
      expect(find.text('Caregiver Alerts'), findsOneWidget);

      // Switch back to Dashboard
      await tester.tap(find.text('Dashboard'));
      await tester.pumpAndSettle();

      // Telemetry still loaded
      expect(find.text('NICU_001'), findsOneWidget);
      expect(find.text('Respiration Rate'), findsOneWidget);
    });

    testWidgets('NicuApp boots with MainNavigationScreen', (tester) async {
      await tester.pumpWidget(const NicuApp());
      // First frame check
      expect(find.byType(MainNavigationScreen), findsOneWidget);
      expect(find.byType(NavigationBar), findsOneWidget);
    });
  });
}
