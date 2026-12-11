import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:nicu_mobile/models/alert_model.dart';
import 'package:nicu_mobile/models/monitoring_model.dart';
import 'package:nicu_mobile/models/vitals_model.dart';
import 'package:nicu_mobile/screens/history_screen.dart';
import 'package:nicu_mobile/services/history_service.dart';
import 'package:nicu_mobile/services/mock_history_data.dart';
import 'package:nicu_mobile/utils/constants.dart';
import 'package:nicu_mobile/utils/history_filter.dart';

// ── Test doubles & helpers ───────────────────────────────────────────────────

/// Fixed "current time" used by every widget test.
final DateTime _now = DateTime(2026, 12, 11, 12, 0);

int _ts(DateTime time) => time.millisecondsSinceEpoch ~/ 1000;

MonitoringModel _record(
  DateTime? time, {
  VitalsModel? vitals,
  AlertModel? alert,
}) {
  return MonitoringModel(
    infantId: 'NICU_001',
    timestamp: time == null ? null : _ts(time),
    vitals: vitals,
    alert: alert,
  );
}

const VitalsModel _okVitals = VitalsModel(
  respirationRate: 45,
  stressScore: 25.0,
  posture: 'normal',
  movementStatus: 'normal',
);

/// Returns exactly the records it is given.
class _FakeHistoryService extends HistoryService {
  _FakeHistoryService(this.records);

  final List<MonitoringModel> records;

  @override
  Future<List<MonitoringModel>> loadHistory() async => records;
}

class _FailingHistoryService extends HistoryService {
  @override
  Future<List<MonitoringModel>> loadHistory() async =>
      throw Exception('Simulated history failure');
}

/// Six records relative to [_now]:
///   today 10:00 (no alert), today 11:00 (warning alert),
///   yesterday 09:00 (critical alert), 5 days ago (no alert),
///   20 days ago (warning alert), and one with no timestamp.
/// => All: 6 entries / 3 alerts, Today: 2 / 1, Last 7 Days: 4 / 2.
List<MonitoringModel> _sampleRecords() => [
      _record(
        DateTime(2026, 12, 11, 10, 0),
        vitals: _okVitals,
        alert: const AlertModel(isActive: false, severity: 'normal'),
      ),
      _record(
        DateTime(2026, 12, 11, 11, 0),
        vitals: _okVitals,
        alert: const AlertModel(
          isActive: true,
          severity: 'warning',
          message: 'Test warning alert',
        ),
      ),
      _record(
        DateTime(2026, 12, 10, 9, 0),
        vitals: _okVitals,
        alert: const AlertModel(
          isActive: true,
          severity: 'critical',
          message: 'Test critical alert',
        ),
      ),
      _record(DateTime(2026, 12, 6, 8, 0), vitals: _okVitals),
      _record(
        DateTime(2026, 11, 21, 8, 0),
        vitals: _okVitals,
        alert: const AlertModel(
          isActive: true,
          severity: 'warning',
          message: 'Old alert',
        ),
      ),
      _record(null, vitals: _okVitals),
    ];

/// Pumps the History screen on a tall surface (so the lazily built list
/// renders every item) with a fixed clock.
Future<void> _pumpHistory(WidgetTester tester, HistoryService service) async {
  tester.view.physicalSize = const Size(800, 6000);
  tester.view.devicePixelRatio = 1.0;
  addTearDown(tester.view.reset);

  await tester.pumpWidget(
    MaterialApp(
      home: HistoryScreen(service: service, clock: () => _now),
    ),
  );
  await tester.pumpAndSettle();
}

Future<void> _selectFilter(WidgetTester tester, String label) async {
  await tester.tap(find.widgetWithText(ChoiceChip, label));
  await tester.pumpAndSettle();
}

void _expectSummary({required int entries, required int alerts}) {
  expect(
    find.descendant(
      of: find.byKey(const Key('history_summary_entries')),
      matching: find.text('$entries'),
    ),
    findsOneWidget,
  );
  expect(
    find.descendant(
      of: find.byKey(const Key('history_summary_alerts')),
      matching: find.text('$alerts'),
    ),
    findsOneWidget,
  );
}

Finder _byKeyPrefix(String prefix) => find.byWidgetPredicate((widget) {
      final key = widget.key;
      return key is ValueKey<String> && key.value.startsWith(prefix);
    });

// ── Tests ────────────────────────────────────────────────────────────────────

void main() {
  group('HistoryScreen — layout', () {
    testWidgets('shows title, description, filter chips and demo labelling',
        (tester) async {
      await _pumpHistory(tester, _FakeHistoryService(_sampleRecords()));

      expect(find.text('Monitoring History'), findsOneWidget);
      expect(find.text('DEMO'), findsOneWidget);
      expect(find.textContaining('Previously recorded'), findsOneWidget);
      expect(find.textContaining('not read from Firebase'), findsOneWidget);

      expect(find.widgetWithText(ChoiceChip, 'All'), findsOneWidget);
      expect(find.widgetWithText(ChoiceChip, 'Today'), findsOneWidget);
      expect(find.widgetWithText(ChoiceChip, 'Last 7 Days'), findsOneWidget);

      expect(find.text(AppConstants.demoDataLabel), findsOneWidget);
      expect(find.text(AppConstants.academicDisclaimer), findsOneWidget);
    });

    testWidgets('shows a loading indicator before the records arrive',
        (tester) async {
      await tester.pumpWidget(
        MaterialApp(
          home: HistoryScreen(
            service: _FakeHistoryService(_sampleRecords()),
            clock: () => _now,
          ),
        ),
      );
      expect(find.byType(CircularProgressIndicator), findsOneWidget);
      await tester.pumpAndSettle();
      expect(find.byType(CircularProgressIndicator), findsNothing);
    });

    testWidgets('shows an error view with Retry when loading fails',
        (tester) async {
      await _pumpHistory(tester, _FailingHistoryService());

      expect(find.text('Could not load monitoring history'), findsOneWidget);
      expect(find.textContaining('Simulated history failure'), findsOneWidget);
      expect(find.text('Retry'), findsOneWidget);
    });
  });

  group('HistoryScreen — summary and date filters', () {
    testWidgets('"All" shows every record and every recorded alert',
        (tester) async {
      await _pumpHistory(tester, _FakeHistoryService(_sampleRecords()));

      _expectSummary(entries: 6, alerts: 3);
      expect(_byKeyPrefix('history_entry_'), findsNWidgets(6));
      expect(_byKeyPrefix('history_alert_'), findsNWidgets(3));
      expect(find.text('Old alert'), findsOneWidget);
    });

    testWidgets('"Today" only shows records from today', (tester) async {
      await _pumpHistory(tester, _FakeHistoryService(_sampleRecords()));
      await _selectFilter(tester, 'Today');

      _expectSummary(entries: 2, alerts: 1);
      expect(_byKeyPrefix('history_entry_'), findsNWidgets(2));
      expect(find.text('Test warning alert'), findsOneWidget);
      expect(find.text('Test critical alert'), findsNothing);
      expect(find.text('Old alert'), findsNothing);
    });

    testWidgets('"Last 7 Days" excludes older and undated records',
        (tester) async {
      await _pumpHistory(tester, _FakeHistoryService(_sampleRecords()));
      await _selectFilter(tester, 'Last 7 Days');

      _expectSummary(entries: 4, alerts: 2);
      expect(_byKeyPrefix('history_entry_'), findsNWidgets(4));
      expect(find.text('Test warning alert'), findsOneWidget);
      expect(find.text('Test critical alert'), findsOneWidget);
      expect(find.text('Old alert'), findsNothing);
      expect(find.text('Date unavailable'), findsNothing);
    });

    testWidgets('switching back to "All" restores every record',
        (tester) async {
      await _pumpHistory(tester, _FakeHistoryService(_sampleRecords()));
      await _selectFilter(tester, 'Today');
      await _selectFilter(tester, 'All');

      _expectSummary(entries: 6, alerts: 3);
    });

    testWidgets('records are listed newest first', (tester) async {
      await _pumpHistory(tester, _FakeHistoryService(_sampleRecords()));

      final newer = tester.getTopLeft(find.text('Test warning alert')).dy;
      final older = tester.getTopLeft(find.text('Test critical alert')).dy;
      expect(newer, lessThan(older));
    });

    testWidgets('summary shows the most recent entry', (tester) async {
      await _pumpHistory(tester, _FakeHistoryService(_sampleRecords()));

      expect(find.text('Most recent entry: '), findsOneWidget);
      // Newest record is today 11:00 -> "11:00:00 • 11 Dec 2026".
      expect(find.text('11:00:00 • 11 Dec 2026'), findsOneWidget);
    });
  });

  group('HistoryScreen — empty state', () {
    testWidgets('shows a filter-specific message when nothing matches',
        (tester) async {
      await _pumpHistory(
        tester,
        _FakeHistoryService([
          _record(DateTime(2026, 11, 1, 8, 0), vitals: _okVitals),
        ]),
      );
      await _selectFilter(tester, 'Today');

      expect(find.text('No Records Found'), findsOneWidget);
      expect(find.text('No records match the "Today" filter.'), findsOneWidget);
      _expectSummary(entries: 0, alerts: 0);
      expect(_byKeyPrefix('history_entry_'), findsNothing);
    });

    testWidgets('shows a general message when there are no records at all',
        (tester) async {
      await _pumpHistory(tester, _FakeHistoryService(const []));

      expect(find.text('No Records Found'), findsOneWidget);
      expect(find.text('No monitoring records are available.'), findsOneWidget);
      expect(find.text('Unavailable'), findsOneWidget); // most recent entry
    });

    testWidgets('says so when the range has records but no alerts',
        (tester) async {
      await _pumpHistory(
        tester,
        _FakeHistoryService([
          _record(DateTime(2026, 12, 11, 9, 0), vitals: _okVitals),
        ]),
      );

      expect(
        find.text('No alert events recorded in the selected range.'),
        findsOneWidget,
      );
    });
  });

  group('HistoryScreen — values and statuses', () {
    testWidgets('missing values are Unavailable, never zero or normal',
        (tester) async {
      await _pumpHistory(
        tester,
        _FakeHistoryService([
          _record(DateTime(2026, 12, 11, 9, 0), vitals: const VitalsModel()),
        ]),
      );

      expect(find.text('Unavailable'), findsNWidgets(4)); // one per cell
      expect(find.text('-- bpm'), findsOneWidget);
      expect(find.text('--'), findsNWidgets(3)); // stress, posture, movement
      expect(find.text('0 bpm'), findsNothing);
      expect(find.text('Normal'), findsNothing);
      expect(find.text('Warning'), findsNothing);
    });

    testWidgets('a record with no vitals object is fully unavailable',
        (tester) async {
      await _pumpHistory(
        tester,
        _FakeHistoryService([_record(DateTime(2026, 12, 11, 9, 0))]),
      );

      expect(find.text('Unavailable'), findsNWidgets(4));
      expect(find.text('Normal'), findsNothing);
    });

    testWidgets('blank posture and movement are Unavailable', (tester) async {
      await _pumpHistory(
        tester,
        _FakeHistoryService([
          _record(
            DateTime(2026, 12, 11, 9, 0),
            vitals: const VitalsModel(
              respirationRate: 45,
              stressScore: 25.0,
              posture: '   ',
              movementStatus: '',
            ),
          ),
        ]),
      );

      expect(find.text('Unavailable'), findsNWidgets(2));
    });

    testWidgets('in-range values show a Normal status', (tester) async {
      await _pumpHistory(
        tester,
        _FakeHistoryService([
          _record(DateTime(2026, 12, 11, 9, 0), vitals: _okVitals),
        ]),
      );

      expect(find.text('45 bpm'), findsOneWidget);
      expect(find.text('25.0 / 100'), findsOneWidget);
      expect(find.text('Warning'), findsNothing);
      expect(find.text('Unavailable'), findsNothing);
    });

    testWidgets('out-of-reference values show a Warning status',
        (tester) async {
      await _pumpHistory(
        tester,
        _FakeHistoryService([
          _record(
            DateTime(2026, 12, 11, 9, 0),
            vitals: const VitalsModel(
              respirationRate: 62,
              stressScore: 25.0,
              posture: 'normal',
              movementStatus: 'elevated',
            ),
          ),
        ]),
      );

      expect(find.text('62 bpm'), findsOneWidget);
      expect(find.text('Elevated'), findsOneWidget);
      // Respiration and movement are flagged; stress and posture are not.
      expect(find.text('Warning'), findsNWidgets(2));
    });

    testWidgets('a very high stress score shows a Critical status',
        (tester) async {
      await _pumpHistory(
        tester,
        _FakeHistoryService([
          _record(
            DateTime(2026, 12, 11, 9, 0),
            vitals: const VitalsModel(
              respirationRate: 45,
              stressScore: 66.0,
              posture: 'normal',
              movementStatus: 'normal',
            ),
          ),
        ]),
      );

      expect(find.text('Critical'), findsOneWidget);
    });

    testWidgets('a record without a timestamp shows Date unavailable',
        (tester) async {
      await _pumpHistory(
        tester,
        _FakeHistoryService([_record(null, vitals: _okVitals)]),
      );

      expect(find.text('Date unavailable'), findsOneWidget);
      expect(find.text('--:--:--'), findsOneWidget);
      // Nothing can be said about the most recent entry.
      expect(find.text('Unavailable'), findsOneWidget);
    });
  });

  group('HistoryScreen — alert history', () {
    testWidgets('shows severity, message and timestamp for each alert',
        (tester) async {
      await _pumpHistory(tester, _FakeHistoryService(_sampleRecords()));

      expect(find.text('Test warning alert'), findsOneWidget);
      expect(find.text('Test critical alert'), findsOneWidget);
      expect(find.text('Critical'), findsOneWidget); // severity badge
      expect(find.text('DEMO EVENT'), findsNWidgets(3));
      expect(find.text('10 Dec 2026'), findsNWidgets(2)); // alert + timeline
    });

    testWidgets('an alert without severity or message is not invented',
        (tester) async {
      await _pumpHistory(
        tester,
        _FakeHistoryService([
          _record(
            DateTime(2026, 12, 11, 9, 0),
            vitals: _okVitals,
            alert: const AlertModel(isActive: true),
          ),
        ]),
      );

      expect(find.text('Unknown'), findsOneWidget);
      expect(find.text('Alert message unavailable'), findsOneWidget);
    });

    testWidgets('inactive alerts are not listed as alert events',
        (tester) async {
      await _pumpHistory(
        tester,
        _FakeHistoryService([
          _record(
            DateTime(2026, 12, 11, 9, 0),
            vitals: _okVitals,
            alert: const AlertModel(isActive: false, severity: 'normal'),
          ),
        ]),
      );

      expect(_byKeyPrefix('history_alert_'), findsNothing);
      _expectSummary(entries: 1, alerts: 0);
    });
  });

  group('HistoryFilter', () {
    final now = DateTime(2026, 12, 11, 12, 0);

    test('all includes everything, even a missing timestamp', () {
      expect(HistoryFilter.all.includes(null, now), isTrue);
      expect(HistoryFilter.all.includes(0, now), isTrue);
      expect(HistoryFilter.all.includes(_ts(DateTime(2020)), now), isTrue);
    });

    test('today includes only the same calendar day', () {
      expect(
        HistoryFilter.today.includes(_ts(DateTime(2026, 12, 11)), now),
        isTrue,
      );
      expect(
        HistoryFilter.today.includes(_ts(DateTime(2026, 12, 11, 11, 59)), now),
        isTrue,
      );
      expect(
        HistoryFilter.today.includes(
          _ts(DateTime(2026, 12, 10, 23, 59, 59)),
          now,
        ),
        isFalse,
      );
      expect(HistoryFilter.today.includes(null, now), isFalse);
      expect(HistoryFilter.today.includes(0, now), isFalse);
    });

    test('last7Days includes up to exactly seven days back', () {
      final boundary = now.subtract(const Duration(days: 7));
      expect(HistoryFilter.last7Days.includes(_ts(boundary), now), isTrue);
      expect(
        HistoryFilter.last7Days.includes(
          _ts(boundary.subtract(const Duration(seconds: 1))),
          now,
        ),
        isFalse,
      );
      expect(
        HistoryFilter.last7Days.includes(_ts(DateTime(2026, 12, 11, 8)), now),
        isTrue,
      );
      expect(HistoryFilter.last7Days.includes(null, now), isFalse);
    });
  });

  group('buildMockHistory', () {
    // Checked at several times of day, including just after midnight, so the
    // demo filters always show different results.
    final moments = <DateTime>[
      DateTime(2026, 12, 11, 0, 0),
      DateTime(2026, 12, 11, 0, 4),
      DateTime(2026, 12, 11, 12, 0),
      DateTime(2026, 12, 11, 23, 59),
      DateTime(2026, 3, 1, 6, 30),
    ];

    for (final moment in moments) {
      test('filters give different, non-empty results at $moment', () {
        final all = buildMockHistory(moment);
        int count(HistoryFilter filter) => all
            .where((record) => filter.includes(record.timestamp, moment))
            .length;

        final today = count(HistoryFilter.today);
        final last7 = count(HistoryFilter.last7Days);

        expect(today, greaterThan(0));
        expect(last7, greaterThan(today));
        expect(all.length, greaterThan(last7));
        expect(all.every((record) => record.timestamp != null), isTrue);
        expect(
          all.where((record) => record.alert?.isActive == true),
          isNotEmpty,
        );
      });
    }

    test('includes records with deliberately missing values', () {
      final all = buildMockHistory(DateTime(2026, 12, 11, 12, 0));
      expect(all.any((record) => record.vitals?.stressScore == null), isTrue);
      expect(all.any((record) => record.alert == null), isTrue);
    });
  });
}
