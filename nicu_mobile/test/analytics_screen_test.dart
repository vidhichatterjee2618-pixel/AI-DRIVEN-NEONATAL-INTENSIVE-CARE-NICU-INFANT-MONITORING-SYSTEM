import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:nicu_mobile/models/alert_model.dart';
import 'package:nicu_mobile/models/monitoring_model.dart';
import 'package:nicu_mobile/models/vitals_model.dart';
import 'package:nicu_mobile/screens/analytics_screen.dart';
import 'package:nicu_mobile/services/history_service.dart';
import 'package:nicu_mobile/utils/analytics_calculator.dart';
import 'package:nicu_mobile/utils/constants.dart';
import 'package:nicu_mobile/widgets/trend_chart.dart';

// ── Test doubles & helpers ───────────────────────────────────────────────────

/// Fixed "current time" used by every widget test.
final DateTime _now = DateTime(2026, 12, 11, 12, 0);

int _ts(DateTime time) => time.millisecondsSinceEpoch ~/ 1000;

MonitoringModel _record(
  DateTime? time, {
  num? resp,
  num? stress,
  String? posture,
  String? movement,
  bool? alert,
  bool withVitals = true,
}) {
  return MonitoringModel(
    infantId: 'NICU_001',
    timestamp: time == null ? null : _ts(time),
    vitals: withVitals
        ? VitalsModel(
            respirationRate: resp,
            stressScore: stress,
            posture: posture,
            movementStatus: movement,
          )
        : null,
    alert: alert == null ? null : AlertModel(isActive: alert),
  );
}

/// A: today 10:00, B: today 11:00, C: Dec 6, D: Nov 21, E: 45 days ago.
///
/// Today:        2 records, 1 alert, avg resp 45.0, avg stress 25.0
/// Last 7 Days:  3 records, 1 alert, avg resp 50.0, avg stress 40.0
/// Last 30 Days: 4 records, 2 alerts, avg resp 47.0, avg stress 32.5
List<MonitoringModel> _sampleRecords() => [
      _record(DateTime(2026, 12, 11, 10, 0),
          resp: 40, stress: 20, posture: 'normal', movement: 'normal', alert: false),
      _record(DateTime(2026, 12, 11, 11, 0),
          resp: 50, stress: 30, posture: 'normal', movement: 'elevated', alert: true),
      _record(DateTime(2026, 12, 6, 8, 0),
          resp: 60, stress: 70, posture: 'prone', movement: 'normal'),
      _record(DateTime(2026, 11, 21, 8, 0),
          resp: 38, stress: 10, movement: 'normal', alert: true),
      _record(_now.subtract(const Duration(days: 45)),
          resp: 90, stress: 90, posture: 'supine', movement: 'normal'),
    ];

/// Returns exactly the records it is given.
class _FakeHistoryService extends HistoryService {
  _FakeHistoryService(this.records);

  final List<MonitoringModel> records;

  @override
  Future<List<MonitoringModel>> loadHistory() async => records;
}

/// Fails on the first call, then succeeds.
class _FlakyHistoryService extends HistoryService {
  _FlakyHistoryService(this.records);

  final List<MonitoringModel> records;
  int calls = 0;

  @override
  Future<List<MonitoringModel>> loadHistory() async {
    calls++;
    if (calls == 1) throw Exception('Simulated analytics failure');
    return records;
  }
}

class _FailingHistoryService extends HistoryService {
  @override
  Future<List<MonitoringModel>> loadHistory() async =>
      throw Exception('Simulated analytics failure');
}

/// Pumps the Analytics screen on a tall surface (so the lazily built list
/// renders every card) with a fixed clock.
Future<void> _pumpAnalytics(
  WidgetTester tester,
  HistoryService service, {
  double width = 800,
  bool settle = true,
}) async {
  tester.view.physicalSize = Size(width, 6000);
  tester.view.devicePixelRatio = 1.0;
  addTearDown(tester.view.reset);

  await tester.pumpWidget(
    MaterialApp(
      home: AnalyticsScreen(service: service, clock: () => _now),
    ),
  );
  if (settle) await tester.pumpAndSettle();
}

Future<void> _selectRange(WidgetTester tester, String label) async {
  await tester.tap(find.widgetWithText(ChoiceChip, label));
  await tester.pumpAndSettle();
}

Finder _inCard(String key, String text) => find.descendant(
      of: find.byKey(Key(key)),
      matching: find.text(text),
    );

void _expectSummary({
  required String total,
  required String alerts,
  required String avgResp,
  required String avgStress,
}) {
  expect(_inCard('analytics_card_total_records', total), findsOneWidget);
  expect(_inCard('analytics_card_alerts', alerts), findsOneWidget);
  expect(_inCard('analytics_card_avg_respiration', avgResp), findsOneWidget);
  expect(_inCard('analytics_card_avg_stress', avgStress), findsOneWidget);
}

// ── Tests ────────────────────────────────────────────────────────────────────

void main() {
  group('AnalyticsScreen — layout and states', () {
    testWidgets('shows a loading indicator, then the content', (tester) async {
      await _pumpAnalytics(
        tester,
        _FakeHistoryService(_sampleRecords()),
        settle: false,
      );
      expect(find.byType(CircularProgressIndicator), findsOneWidget);

      await tester.pumpAndSettle();
      expect(find.byType(CircularProgressIndicator), findsNothing);
      expect(find.textContaining('Trends and statistics'), findsOneWidget);
    });

    testWidgets('keeps the app bar title and the DEMO chip', (tester) async {
      await _pumpAnalytics(tester, _FakeHistoryService(_sampleRecords()));
      expect(find.text('Vitals Analytics'), findsOneWidget);
      expect(find.text('DEMO'), findsOneWidget);
    });

    testWidgets('shows all three filter chips with Last 7 Days selected',
        (tester) async {
      await _pumpAnalytics(tester, _FakeHistoryService(_sampleRecords()));
      for (final label in ['Today', 'Last 7 Days', 'Last 30 Days']) {
        expect(find.widgetWithText(ChoiceChip, label), findsOneWidget);
      }
      final selected = tester.widget<ChoiceChip>(
        find.widgetWithText(ChoiceChip, 'Last 7 Days'),
      );
      expect(selected.selected, isTrue);
    });

    testWidgets('shows the sections: cards, two charts, two distributions',
        (tester) async {
      await _pumpAnalytics(tester, _FakeHistoryService(_sampleRecords()));
      expect(find.text('Avg Respiration'), findsOneWidget);
      expect(find.text('Avg Stress Score'), findsOneWidget);
      expect(find.text('Total Records'), findsOneWidget);
      expect(find.text('Recorded Alerts'), findsOneWidget);
      expect(find.text('Respiration Rate Trend'), findsOneWidget);
      expect(find.text('Stress Score Trend'), findsOneWidget);
      expect(find.text('Posture Distribution'), findsOneWidget);
      expect(find.text('Movement Distribution'), findsOneWidget);
      expect(find.byType(TrendChart), findsNWidgets(2));
    });

    testWidgets('states that the data is demo data, not Firebase',
        (tester) async {
      await _pumpAnalytics(tester, _FakeHistoryService(_sampleRecords()));
      expect(find.textContaining('not read from Firebase'), findsOneWidget);
      expect(find.text(AppConstants.demoDataLabel), findsOneWidget);
      expect(find.text(AppConstants.academicDisclaimer), findsOneWidget);
    });

    testWidgets('shows an error view and recovers on Retry', (tester) async {
      final service = _FlakyHistoryService(_sampleRecords());
      await _pumpAnalytics(tester, service);

      expect(find.text('Could not load analytics'), findsOneWidget);
      expect(find.text('Retry'), findsOneWidget);
      expect(find.byType(TrendChart), findsNothing);

      await tester.tap(find.text('Retry'));
      await tester.pumpAndSettle();

      expect(find.text('Could not load analytics'), findsNothing);
      expect(find.byType(TrendChart), findsNWidgets(2));
      expect(service.calls, 2);
    });

    testWidgets('shows the error view when loading always fails',
        (tester) async {
      await _pumpAnalytics(tester, _FailingHistoryService());
      expect(find.text('Could not load analytics'), findsOneWidget);
      expect(find.textContaining('Simulated analytics failure'), findsOneWidget);
    });

    testWidgets('does not overflow on a 360 px wide phone', (tester) async {
      await _pumpAnalytics(
        tester,
        _FakeHistoryService(_sampleRecords()),
        width: 360,
      );
      expect(tester.takeException(), isNull);
      for (final label in ['Today', 'Last 7 Days', 'Last 30 Days']) {
        await _selectRange(tester, label);
        expect(tester.takeException(), isNull, reason: label);
      }
    });
  });

  group('AnalyticsScreen — date filters update every section', () {
    testWidgets('default (Last 7 Days) summary', (tester) async {
      await _pumpAnalytics(tester, _FakeHistoryService(_sampleRecords()));
      _expectSummary(
        total: '3',
        alerts: '1',
        avgResp: '50.0 bpm',
        avgStress: '40.0',
      );
    });

    testWidgets('Today recalculates the summary', (tester) async {
      await _pumpAnalytics(tester, _FakeHistoryService(_sampleRecords()));
      await _selectRange(tester, 'Today');
      _expectSummary(
        total: '2',
        alerts: '1',
        avgResp: '45.0 bpm',
        avgStress: '25.0',
      );
    });

    testWidgets('Last 30 Days recalculates the summary', (tester) async {
      await _pumpAnalytics(tester, _FakeHistoryService(_sampleRecords()));
      await _selectRange(tester, 'Last 30 Days');
      _expectSummary(
        total: '4',
        alerts: '2',
        avgResp: '47.0 bpm',
        avgStress: '32.5',
      );
    });

    testWidgets('switching back restores the earlier numbers', (tester) async {
      await _pumpAnalytics(tester, _FakeHistoryService(_sampleRecords()));
      await _selectRange(tester, 'Last 30 Days');
      await _selectRange(tester, 'Today');
      await _selectRange(tester, 'Last 7 Days');
      _expectSummary(
        total: '3',
        alerts: '1',
        avgResp: '50.0 bpm',
        avgStress: '40.0',
      );
    });

    testWidgets('chart captions follow the selected range', (tester) async {
      await _pumpAnalytics(tester, _FakeHistoryService(_sampleRecords()));
      for (final entry in {
        'Today': '2 of 2',
        'Last 7 Days': '3 of 3',
        'Last 30 Days': '4 of 4',
      }.entries) {
        await _selectRange(tester, entry.key);
        final caption = '${entry.value} records have a valid reading';
        expect(_inCard('analytics_chart_respiration', caption), findsOneWidget,
            reason: entry.key);
        expect(_inCard('analytics_chart_stress', caption), findsOneWidget,
            reason: entry.key);
      }
    });

    testWidgets('posture distribution follows the selected range',
        (tester) async {
      await _pumpAnalytics(tester, _FakeHistoryService(_sampleRecords()));

      await _selectRange(tester, 'Today');
      expect(_inCard('analytics_distribution_posture', 'Normal'), findsOneWidget);
      expect(_inCard('analytics_distribution_posture', '2 · 100%'), findsOneWidget);
      expect(_inCard('analytics_distribution_posture', 'Prone'), findsNothing);

      await _selectRange(tester, 'Last 30 Days');
      expect(_inCard('analytics_distribution_posture', '2 · 50%'), findsOneWidget);
      expect(_inCard('analytics_distribution_posture', 'Prone'), findsOneWidget);
      expect(_inCard('analytics_distribution_posture', '1 · 25%'), findsNWidgets(2));
      expect(_inCard('analytics_distribution_posture', 'Unavailable'), findsOneWidget);
    });

    testWidgets('movement distribution follows the selected range',
        (tester) async {
      await _pumpAnalytics(tester, _FakeHistoryService(_sampleRecords()));

      await _selectRange(tester, 'Today');
      expect(_inCard('analytics_distribution_movement', '1 · 50%'), findsNWidgets(2));

      await _selectRange(tester, 'Last 30 Days');
      expect(_inCard('analytics_distribution_movement', 'Normal'), findsOneWidget);
      expect(_inCard('analytics_distribution_movement', '3 · 75%'), findsOneWidget);
      expect(_inCard('analytics_distribution_movement', 'Elevated'), findsOneWidget);
      expect(_inCard('analytics_distribution_movement', '1 · 25%'), findsOneWidget);
    });
  });

  group('AnalyticsScreen — unavailable and empty data', () {
    testWidgets('no records at all shows the empty state', (tester) async {
      await _pumpAnalytics(tester, _FakeHistoryService(const []));
      expect(find.text('No Analytics Available'), findsOneWidget);
      expect(find.text('No monitoring records are available.'), findsOneWidget);
      expect(find.byType(TrendChart), findsNothing);
      expect(find.byKey(const Key('analytics_card_total_records')), findsNothing);
    });

    testWidgets('records outside the range show a filter-specific empty state',
        (tester) async {
      await _pumpAnalytics(
        tester,
        _FakeHistoryService([
          _record(_now.subtract(const Duration(days: 45)), resp: 40, stress: 20),
        ]),
      );
      expect(find.text('No Analytics Available'), findsOneWidget);
      expect(
        find.text('No records match the "Last 7 Days" filter.'),
        findsOneWidget,
      );

      await _selectRange(tester, 'Today');
      expect(find.text('No records match the "Today" filter.'), findsOneWidget);
    });

    testWidgets('filters stay usable from the empty state', (tester) async {
      await _pumpAnalytics(
        tester,
        _FakeHistoryService([
          _record(DateTime(2026, 11, 21, 8, 0), resp: 40, stress: 20),
        ]),
      );
      expect(find.text('No Analytics Available'), findsOneWidget);

      await _selectRange(tester, 'Last 30 Days');
      expect(find.text('No Analytics Available'), findsNothing);
      expect(_inCard('analytics_card_total_records', '1'), findsOneWidget);
    });

    testWidgets('records without readings show unavailable, never zero',
        (tester) async {
      await _pumpAnalytics(
        tester,
        _FakeHistoryService([
          _record(DateTime(2026, 12, 11, 10, 0), withVitals: false),
          _record(DateTime(2026, 12, 11, 11, 0)),
        ]),
      );

      expect(_inCard('analytics_card_total_records', '2'), findsOneWidget);
      expect(_inCard('analytics_card_avg_respiration', '--'), findsOneWidget);
      expect(
        _inCard('analytics_card_avg_respiration', 'Data unavailable'),
        findsOneWidget,
      );
      expect(_inCard('analytics_card_avg_stress', '--'), findsOneWidget);
      expect(
        _inCard('analytics_card_avg_stress', 'Data unavailable'),
        findsOneWidget,
      );
      expect(find.textContaining('0.0 bpm'), findsNothing);

      expect(find.byType(TrendChart), findsNothing);
      expect(
        find.text('No valid respiration readings in this range.'),
        findsOneWidget,
      );
      expect(
        find.text('No valid stress readings in this range.'),
        findsOneWidget,
      );
      expect(
        _inCard('analytics_chart_respiration', '0 of 2 records have a valid reading'),
        findsOneWidget,
      );
      expect(_inCard('analytics_distribution_posture', 'Unavailable'), findsOneWidget);
      expect(_inCard('analytics_distribution_posture', '2 · 100%'), findsOneWidget);
    });

    testWidgets('partly missing readings are left out of the averages',
        (tester) async {
      await _pumpAnalytics(
        tester,
        _FakeHistoryService([
          _record(DateTime(2026, 12, 11, 10, 0), resp: 40, stress: 20),
          _record(DateTime(2026, 12, 11, 11, 0)),
        ]),
      );
      _expectSummary(
        total: '2',
        alerts: '0',
        avgResp: '40.0 bpm',
        avgStress: '20.0',
      );
      expect(
        _inCard('analytics_chart_respiration', '1 of 2 records have a valid reading'),
        findsOneWidget,
      );
    });

    testWidgets('a real zero reading is shown as a value, not unavailable',
        (tester) async {
      await _pumpAnalytics(
        tester,
        _FakeHistoryService([
          _record(DateTime(2026, 12, 11, 10, 0), resp: 0, stress: 0),
        ]),
      );
      expect(_inCard('analytics_card_avg_respiration', '0.0 bpm'), findsOneWidget);
      expect(_inCard('analytics_card_avg_stress', '0.0'), findsOneWidget);
      expect(find.byType(TrendChart), findsNWidgets(2));
    });
  });

  group('TrendChart', () {
    Future<void> pumpChart(WidgetTester tester, List<ChartPoint> points) async {
      await tester.pumpWidget(
        MaterialApp(
          home: Scaffold(
            body: TrendChart(
              points: points,
              color: AppConstants.primaryLight,
              unit: 'bpm',
            ),
          ),
        ),
      );
    }

    ChartPoint at(int hour, double value) => ChartPoint(
          timestamp: _ts(DateTime(2026, 12, 11, hour, 0)),
          value: value,
        );

    testWidgets('no points shows "Data unavailable"', (tester) async {
      await pumpChart(tester, const []);
      expect(find.text('Data unavailable'), findsOneWidget);
    });

    testWidgets('paints one point without errors', (tester) async {
      await pumpChart(tester, [at(10, 45)]);
      expect(tester.takeException(), isNull);
      expect(find.text('Data unavailable'), findsNothing);
    });

    testWidgets('paints many points without errors', (tester) async {
      await pumpChart(tester, [for (var h = 0; h < 24; h++) at(h, 30 + h * 1.5)]);
      expect(tester.takeException(), isNull);
    });

    testWidgets('paints identical values and identical times', (tester) async {
      await pumpChart(tester, [at(9, 50), at(10, 50), at(11, 50)]);
      expect(tester.takeException(), isNull);
      await pumpChart(tester, [at(9, 40), at(9, 50)]);
      expect(tester.takeException(), isNull);
    });
  });
}
