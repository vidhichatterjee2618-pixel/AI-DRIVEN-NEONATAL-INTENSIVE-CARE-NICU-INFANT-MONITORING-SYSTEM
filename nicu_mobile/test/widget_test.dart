// Smoke test: verifies the app boots, the DashboardScreen is rendered,
// and no layout exceptions are thrown.
import 'package:flutter_test/flutter_test.dart';
import 'package:provider/provider.dart';
import 'package:material_ui/material_ui.dart';
import 'package:nicu_mobile/providers/monitoring_provider.dart';
import 'package:nicu_mobile/screens/dashboard_screen.dart';
import 'package:nicu_mobile/utils/constants.dart';

void main() {
  testWidgets('App boots and DashboardScreen renders without crashing',
      (WidgetTester tester) async {
    await tester.pumpWidget(
      ChangeNotifierProvider<MonitoringProvider>(
        create: (_) => MonitoringProvider(),
        child: const MaterialApp(home: DashboardScreen()),
      ),
    );

    // First frame: loading state must be visible
    expect(find.byType(CircularProgressIndicator), findsOneWidget);
    expect(find.byType(DashboardScreen), findsOneWidget);
  });

  testWidgets('DashboardScreen app bar contains the dashboard title',
      (WidgetTester tester) async {
    await tester.pumpWidget(
      ChangeNotifierProvider<MonitoringProvider>(
        create: (_) => MonitoringProvider(),
        child: const MaterialApp(home: DashboardScreen()),
      ),
    );

    expect(find.text(AppConstants.dashboardTitle), findsOneWidget);
  });

  testWidgets('DashboardScreen shows DEMO label in app bar',
      (WidgetTester tester) async {
    await tester.pumpWidget(
      ChangeNotifierProvider<MonitoringProvider>(
        create: (_) => MonitoringProvider(),
        child: const MaterialApp(home: DashboardScreen()),
      ),
    );

    expect(find.text('DEMO'), findsOneWidget);
  });
}
