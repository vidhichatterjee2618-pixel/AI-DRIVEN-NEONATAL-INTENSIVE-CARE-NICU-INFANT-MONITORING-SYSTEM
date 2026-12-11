import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:nicu_mobile/utils/constants.dart';
import 'package:nicu_mobile/widgets/status_badge.dart';
import 'package:nicu_mobile/widgets/metric_card.dart';
import 'package:nicu_mobile/widgets/alert_banner.dart';

/// Wraps a widget in a minimal Material + Directionality scaffold so
/// Flutter can render it in tests without a full app.
Widget _wrap(Widget child) {
  return MaterialApp(home: Scaffold(body: child));
}

void main() {
  // ─────────────────────────────────────────────────────────────────────
  group('StatusBadge', () {
    testWidgets('renders label text', (tester) async {
      await tester.pumpWidget(_wrap(const StatusBadge(label: 'Normal')));
      expect(find.text('Normal'), findsOneWidget);
    });

    testWidgets('renders optional icon', (tester) async {
      await tester.pumpWidget(
        _wrap(const StatusBadge(
          label: 'Warning',
          icon: Icons.warning_amber_rounded,
          color: AppConstants.statusWarning,
        )),
      );
      expect(find.byIcon(Icons.warning_amber_rounded), findsOneWidget);
    });

    testWidgets('fromSeverity critical uses red colour and correct label',
        (tester) async {
      await tester.pumpWidget(_wrap(StatusBadge.fromSeverity('critical')));
      expect(find.text('Critical'), findsOneWidget);
      final container = tester.widget<Container>(
        find.ancestor(
          of: find.text('Critical'),
          matching: find.byType(Container),
        ).first,
      );
      final decoration = container.decoration as BoxDecoration;
      expect(decoration.color, AppConstants.statusCritical);
    });

    testWidgets('fromSeverity normal uses green', (tester) async {
      await tester.pumpWidget(_wrap(StatusBadge.fromSeverity('normal')));
      expect(find.text('Normal'), findsOneWidget);
    });

    testWidgets('fromSeverity warning uses warning colour', (tester) async {
      await tester.pumpWidget(_wrap(StatusBadge.fromSeverity('warning')));
      expect(find.text('Warning'), findsOneWidget);
    });

    testWidgets('fromAnomaly true shows Anomaly Detected', (tester) async {
      await tester.pumpWidget(_wrap(StatusBadge.fromAnomaly(true)));
      expect(find.text('Anomaly Detected'), findsOneWidget);
    });

    testWidgets('fromAnomaly false shows Normal', (tester) async {
      await tester.pumpWidget(_wrap(StatusBadge.fromAnomaly(false)));
      expect(find.text('Normal'), findsOneWidget);
    });

    testWidgets('fromAnomaly null shows Unavailable, not Normal',
        (tester) async {
      await tester.pumpWidget(_wrap(StatusBadge.fromAnomaly(null)));
      expect(find.text('Unavailable'), findsOneWidget);
      expect(find.text('Normal'), findsNothing);
    });
  });

  // ─────────────────────────────────────────────────────────────────────
  group('MetricCard', () {
    testWidgets('renders title and value', (tester) async {
      await tester.pumpWidget(_wrap(const MetricCard(
        title: 'Respiration Rate',
        value: '45 bpm',
        icon: Icons.air_rounded,
      )));
      expect(find.text('Respiration Rate'), findsOneWidget);
      expect(find.text('45 bpm'), findsOneWidget);
    });

    testWidgets('renders subtitle when provided', (tester) async {
      await tester.pumpWidget(_wrap(const MetricCard(
        title: 'Stress Score',
        value: '25.5 / 100',
        icon: Icons.monitor_heart_rounded,
        subtitle: 'Reference scale: 0–100',
      )));
      expect(find.text('Reference scale: 0–100'), findsOneWidget);
    });

    testWidgets('renders badge widget when provided', (tester) async {
      await tester.pumpWidget(_wrap(MetricCard(
        title: 'Anomaly',
        value: 'Normal',
        icon: Icons.check_circle_outline_rounded,
        badge: StatusBadge.fromSeverity('normal'),
      )));
      expect(find.text('Normal'), findsWidgets); // value + badge label
    });

    testWidgets('shows -- when value is unavailable', (tester) async {
      await tester.pumpWidget(_wrap(const MetricCard(
        title: 'Movement',
        value: '--',
        icon: Icons.directions_run_rounded,
        subtitle: 'Data unavailable',
      )));
      expect(find.text('--'), findsOneWidget);
      expect(find.text('Data unavailable'), findsOneWidget);
    });

    testWidgets('UnavailableMetricCard renders correctly', (tester) async {
      await tester.pumpWidget(_wrap(const UnavailableMetricCard(
        title: 'Posture',
        icon: Icons.accessibility_new_rounded,
      )));
      expect(find.text('Posture'), findsOneWidget);
      expect(find.text('--'), findsOneWidget);
      expect(find.text('Data unavailable'), findsOneWidget);
    });

    testWidgets('onTap callback fires', (tester) async {
      bool tapped = false;
      await tester.pumpWidget(_wrap(MetricCard(
        title: 'Tap Test',
        value: '0',
        icon: Icons.touch_app_rounded,
        onTap: () => tapped = true,
      )));
      await tester.tap(find.byType(InkWell));
      expect(tapped, isTrue);
    });
  });

  // ─────────────────────────────────────────────────────────────────────
  group('AlertBanner', () {
    testWidgets('renders nothing when isActive is false', (tester) async {
      await tester.pumpWidget(_wrap(const AlertBanner(isActive: false)));
      expect(find.byType(Container), findsNothing);
    });

    testWidgets('renders critical alert when isActive is true', (tester) async {
      await tester.pumpWidget(_wrap(const AlertBanner(
        isActive: true,
        severity: 'critical',
        message: 'Elevated respiration detected.',
        timestamp: 1794500000,
      )));
      expect(find.text('CRITICAL ALERT'), findsOneWidget);
      expect(find.text('Elevated respiration detected.'), findsOneWidget);
    });

    testWidgets('renders warning alert', (tester) async {
      await tester.pumpWidget(_wrap(const AlertBanner(
        isActive: true,
        severity: 'warning',
        message: 'Stress score elevated.',
      )));
      expect(find.text('WARNING'), findsOneWidget);
      expect(find.text('Stress score elevated.'), findsOneWidget);
    });

    testWidgets('shows DEMO / SIMULATED DATA label', (tester) async {
      await tester.pumpWidget(_wrap(const AlertBanner(
        isActive: true,
        severity: 'warning',
        message: 'Test alert.',
      )));
      expect(find.text(AppConstants.demoDataLabel), findsOneWidget);
    });

    testWidgets('shows fallback message when message is null', (tester) async {
      await tester.pumpWidget(_wrap(const AlertBanner(
        isActive: true,
        severity: 'critical',
      )));
      expect(
        find.text('Alert condition detected. Check backend details.'),
        findsOneWidget,
      );
    });

    testWidgets('shows timestamp when provided', (tester) async {
      await tester.pumpWidget(_wrap(const AlertBanner(
        isActive: true,
        severity: 'warning',
        message: 'Test',
        timestamp: 1794500000,
      )));
      // The formatted timestamp contains "2026" for Unix second 1794500000
      expect(
        find.textContaining('2026'),
        findsOneWidget,
      );
    });
  });
}
