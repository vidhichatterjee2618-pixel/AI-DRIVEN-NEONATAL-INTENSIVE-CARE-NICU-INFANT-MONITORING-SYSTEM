import 'dart:math' as math;

import 'package:flutter_test/flutter_test.dart';
import 'package:nicu_mobile/models/alert_model.dart';
import 'package:nicu_mobile/models/monitoring_model.dart';
import 'package:nicu_mobile/models/vitals_model.dart';
import 'package:nicu_mobile/services/mock_history_data.dart';
import 'package:nicu_mobile/utils/analytics_calculator.dart';
import 'package:nicu_mobile/utils/analytics_range.dart';
import 'package:nicu_mobile/utils/chart_axis.dart';

/// Fixed "current time" used by every test here.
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

ChartPoint _point(DateTime time, double value) =>
    ChartPoint(timestamp: _ts(time), value: value);

/// A: today 10:00, B: today 11:00, C: 5 days ago, D: 20 days ago,
/// E: 45 days ago (outside every range).
List<MonitoringModel> _fixture() => [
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

AnalyticsReport _report(AnalyticsRange range, [List<MonitoringModel>? records]) =>
    AnalyticsCalculator.build(
      records: records ?? _fixture(),
      range: range,
      now: _now,
    );

void main() {
  group('AnalyticsRange.includes', () {
    test('today: same calendar day only', () {
      expect(AnalyticsRange.today.includes(_ts(DateTime(2026, 12, 11, 0, 0)), _now), isTrue);
      expect(AnalyticsRange.today.includes(_ts(DateTime(2026, 12, 10, 23, 59)), _now), isFalse);
    });

    test('last7Days boundary is exactly 7 x 24 hours', () {
      final edge = _now.subtract(const Duration(days: 7));
      expect(AnalyticsRange.last7Days.includes(_ts(edge), _now), isTrue);
      expect(
        AnalyticsRange.last7Days.includes(_ts(edge) - 1, _now),
        isFalse,
      );
    });

    test('last30Days boundary is exactly 30 x 24 hours', () {
      final edge = _now.subtract(const Duration(days: 30));
      expect(AnalyticsRange.last30Days.includes(_ts(edge), _now), isTrue);
      expect(
        AnalyticsRange.last30Days.includes(_ts(edge) - 1, _now),
        isFalse,
      );
      expect(
        AnalyticsRange.last30Days.includes(
          _ts(_now.subtract(const Duration(days: 29))),
          _now,
        ),
        isTrue,
      );
    });

    test('a missing or invalid timestamp is excluded from every range', () {
      for (final range in AnalyticsRange.values) {
        expect(range.includes(null, _now), isFalse, reason: range.label);
        expect(range.includes(0, _now), isFalse, reason: range.label);
        expect(range.includes(-10, _now), isFalse, reason: range.label);
      }
    });

    test('labels match the filter chips', () {
      expect(
        AnalyticsRange.values.map((r) => r.label).toList(),
        ['Today', 'Last 7 Days', 'Last 30 Days'],
      );
    });
  });

  group('AnalyticsCalculator — date filtering and summary statistics', () {
    test('Today: counts and averages', () {
      final report = _report(AnalyticsRange.today);
      expect(report.totalRecords, 2);
      expect(report.alertCount, 1);
      expect(report.averageRespirationRate, closeTo(45.0, 1e-9));
      expect(report.averageStressScore, closeTo(25.0, 1e-9));
    });

    test('Last 7 Days: counts and averages', () {
      final report = _report(AnalyticsRange.last7Days);
      expect(report.totalRecords, 3);
      expect(report.alertCount, 1);
      expect(report.averageRespirationRate, closeTo(50.0, 1e-9));
      expect(report.averageStressScore, closeTo(40.0, 1e-9));
    });

    test('Last 30 Days: counts and averages', () {
      final report = _report(AnalyticsRange.last30Days);
      expect(report.totalRecords, 4);
      expect(report.alertCount, 2);
      expect(report.averageRespirationRate, closeTo(47.0, 1e-9));
      expect(report.averageStressScore, closeTo(32.5, 1e-9));
    });

    test('changing the range changes every statistic', () {
      final today = _report(AnalyticsRange.today);
      final month = _report(AnalyticsRange.last30Days);
      expect(today.totalRecords, isNot(month.totalRecords));
      expect(today.averageRespirationRate, isNot(month.averageRespirationRate));
      expect(today.respirationSeries.length, isNot(month.respirationSeries.length));
      expect(today.postureDistribution.length, isNot(month.postureDistribution.length));
    });

    test('records with no timestamp are not counted in any range', () {
      final records = [..._fixture(), _record(null, resp: 99, stress: 99, alert: true)];
      for (final range in AnalyticsRange.values) {
        expect(
          _report(range, records).totalRecords,
          _report(range).totalRecords,
          reason: range.label,
        );
      }
    });

    test('the demo history produces sensible counts for each range', () {
      final history = buildMockHistory(_now);
      expect(_report(AnalyticsRange.today, history).totalRecords, 3);
      expect(_report(AnalyticsRange.last7Days, history).totalRecords, 9);
      expect(_report(AnalyticsRange.last30Days, history).totalRecords, 11);
    });
  });

  group('AnalyticsCalculator — unavailable readings', () {
    test('null readings are ignored in averages, never counted as zero', () {
      final report = _report(AnalyticsRange.today, [
        _record(DateTime(2026, 12, 11, 10, 0), resp: 40, stress: 20),
        _record(DateTime(2026, 12, 11, 11, 0), resp: null, stress: null),
      ]);
      expect(report.totalRecords, 2);
      // Would be 20.0 / 10.0 if null were treated as zero.
      expect(report.averageRespirationRate, closeTo(40.0, 1e-9));
      expect(report.averageStressScore, closeTo(20.0, 1e-9));
      expect(report.respirationSeries, hasLength(1));
      expect(report.stressSeries, hasLength(1));
    });

    test('a real zero is a valid reading and is kept', () {
      final report = _report(AnalyticsRange.today, [
        _record(DateTime(2026, 12, 11, 10, 0), resp: 0, stress: 0),
        _record(DateTime(2026, 12, 11, 11, 0), resp: 40, stress: 20),
      ]);
      expect(report.averageRespirationRate, closeTo(20.0, 1e-9));
      expect(report.averageStressScore, closeTo(10.0, 1e-9));
      expect(report.respirationSeries, hasLength(2));
    });

    test('NaN and infinite readings are ignored', () {
      final report = _report(AnalyticsRange.today, [
        _record(DateTime(2026, 12, 11, 9, 0), resp: double.nan, stress: double.infinity),
        _record(DateTime(2026, 12, 11, 10, 0), resp: 44, stress: 22),
        _record(DateTime(2026, 12, 11, 11, 0), resp: double.negativeInfinity),
      ]);
      expect(report.respirationSeries, hasLength(1));
      expect(report.stressSeries, hasLength(1));
      expect(report.averageRespirationRate, closeTo(44.0, 1e-9));
    });

    test('no valid readings gives a null average, not zero', () {
      final report = _report(AnalyticsRange.today, [
        _record(DateTime(2026, 12, 11, 10, 0), withVitals: false),
        _record(DateTime(2026, 12, 11, 11, 0)),
      ]);
      expect(report.totalRecords, 2);
      expect(report.averageRespirationRate, isNull);
      expect(report.averageStressScore, isNull);
      expect(report.respirationSeries, isEmpty);
      expect(report.stressSeries, isEmpty);
    });

    test('a missing alert object is not counted as an alert', () {
      final report = _report(AnalyticsRange.today, [
        _record(DateTime(2026, 12, 11, 10, 0), resp: 40),
        _record(DateTime(2026, 12, 11, 11, 0), resp: 40, alert: false),
      ]);
      expect(report.alertCount, 0);
    });
  });

  group('AnalyticsCalculator — chart data', () {
    test('series are sorted oldest first regardless of input order', () {
      final report = _report(AnalyticsRange.last30Days, _fixture().reversed.toList());
      final times = report.respirationSeries.map((p) => p.timestamp).toList();
      expect(times, orderedEquals([...times]..sort()));
      expect(report.respirationSeries.map((p) => p.value).toList(),
          [38.0, 60.0, 40.0, 50.0]);
      expect(report.stressSeries.map((p) => p.value).toList(),
          [10.0, 70.0, 20.0, 30.0]);
    });

    test('series only contain points inside the selected range', () {
      expect(_report(AnalyticsRange.today).respirationSeries, hasLength(2));
      expect(_report(AnalyticsRange.last7Days).respirationSeries, hasLength(3));
      expect(_report(AnalyticsRange.last30Days).respirationSeries, hasLength(4));
    });

    test('ChartPoint.time converts epoch seconds to a local DateTime', () {
      final p = _point(DateTime(2026, 12, 11, 9, 5), 1);
      expect(p.time, DateTime(2026, 12, 11, 9, 5));
    });
  });

  group('AnalyticsCalculator — distributions', () {
    test('posture: counted, sorted by count, Unavailable last', () {
      final report = _report(AnalyticsRange.last30Days);
      expect(
        report.postureDistribution.map((c) => '${c.label}:${c.count}').toList(),
        ['Normal:2', 'Prone:1', 'Unavailable:1'],
      );
      expect(report.postureDistribution.last.isUnavailable, isTrue);
      expect(report.postureDistribution.first.isUnavailable, isFalse);
    });

    test('movement: counted and sorted', () {
      final report = _report(AnalyticsRange.last30Days);
      expect(
        report.movementDistribution.map((c) => '${c.label}:${c.count}').toList(),
        ['Normal:3', 'Elevated:1'],
      );
    });

    test('values are trimmed and case-insensitive; blanks are Unavailable', () {
      final report = _report(AnalyticsRange.today, [
        _record(DateTime(2026, 12, 11, 8, 0), posture: ' Normal '),
        _record(DateTime(2026, 12, 11, 9, 0), posture: 'NORMAL'),
        _record(DateTime(2026, 12, 11, 10, 0), posture: '   '),
        _record(DateTime(2026, 12, 11, 11, 0), posture: ''),
        _record(DateTime(2026, 12, 11, 11, 30), withVitals: false),
      ]);
      expect(
        report.postureDistribution.map((c) => '${c.label}:${c.count}').toList(),
        ['Normal:2', 'Unavailable:3'],
      );
    });

    test('ties are ordered alphabetically', () {
      final report = _report(AnalyticsRange.today, [
        _record(DateTime(2026, 12, 11, 8, 0), posture: 'side'),
        _record(DateTime(2026, 12, 11, 9, 0), posture: 'prone'),
      ]);
      expect(report.postureDistribution.map((c) => c.label).toList(), ['Prone', 'Side']);
    });

    test('there is no Unavailable bucket when every value is present', () {
      final report = _report(AnalyticsRange.today);
      expect(report.postureDistribution.any((c) => c.isUnavailable), isFalse);
    });

    test('distribution counts add up to the total records', () {
      for (final range in AnalyticsRange.values) {
        final report = _report(range);
        final posture =
            report.postureDistribution.fold<int>(0, (sum, c) => sum + c.count);
        final movement =
            report.movementDistribution.fold<int>(0, (sum, c) => sum + c.count);
        expect(posture, report.totalRecords, reason: range.label);
        expect(movement, report.totalRecords, reason: range.label);
      }
    });
  });

  group('AnalyticsCalculator — empty datasets', () {
    test('no records at all', () {
      final report = _report(AnalyticsRange.last30Days, const []);
      expect(report.isEmpty, isTrue);
      expect(report.totalRecords, 0);
      expect(report.alertCount, 0);
      expect(report.averageRespirationRate, isNull);
      expect(report.averageStressScore, isNull);
      expect(report.respirationSeries, isEmpty);
      expect(report.postureDistribution, isEmpty);
      expect(report.movementDistribution, isEmpty);
    });

    test('records exist but none are in the range', () {
      final report = _report(AnalyticsRange.today, [
        _record(DateTime(2026, 12, 1, 10, 0), resp: 40, stress: 20),
      ]);
      expect(report.isEmpty, isTrue);
    });
  });

  group('ChartScale', () {
    test('rounds to nice bounds and ticks', () {
      final scale = ChartScale.fromValues([40, 50, 60]);
      expect(scale.min, 40);
      expect(scale.max, 60);
      expect(scale.step, 5);
      expect(scale.ticks, [40, 45, 50, 55, 60]);
      expect(scale.format(45), '45');
    });

    test('bounds always contain every value', () {
      final values = [37.2, 44.9, 51.3, 62.8];
      final scale = ChartScale.fromValues(values);
      expect(scale.min, lessThanOrEqualTo(values.reduce(math.min)));
      expect(scale.max, greaterThanOrEqualTo(values.reduce(math.max)));
    });

    test('a single value gets a padded range around it', () {
      final scale = ChartScale.fromValues([45]);
      expect(scale.min, lessThan(45));
      expect(scale.max, greaterThan(45));
      expect(scale.ticks.length, greaterThanOrEqualTo(2));
    });

    test('constant zero gets a padded range', () {
      final scale = ChartScale.fromValues([0, 0, 0]);
      expect(scale.min, closeTo(-1, 1e-9));
      expect(scale.max, closeTo(1, 1e-9));
      expect(scale.max - scale.min, greaterThan(0));
    });

    test('small ranges use decimals in tick labels', () {
      final scale = ChartScale.fromValues([0.1, 0.4]);
      expect(scale.decimals, greaterThanOrEqualTo(1));
    });
  });

  group('buildXAxisLabels', () {
    test('no points gives no labels', () {
      expect(buildXAxisLabels(const []), isEmpty);
    });

    test('a single point gets one centred label with date and time', () {
      final labels = buildXAxisLabels([_point(DateTime(2026, 12, 11, 9, 5), 1)]);
      expect(labels, hasLength(1));
      expect(labels.single.position, 0.5);
      expect(labels.single.text, '11 Dec 09:05');
    });

    test('points on one day are labelled with times', () {
      final labels = buildXAxisLabels([
        _point(DateTime(2026, 12, 11, 9, 0), 1),
        _point(DateTime(2026, 12, 11, 11, 0), 2),
      ]);
      expect(labels.map((l) => l.text).toList(), ['09:00', '10:00', '11:00']);
      expect(labels.map((l) => l.position).toList(), [0, 0.5, 1]);
    });

    test('points on different days are labelled with dates', () {
      final labels = buildXAxisLabels([
        _point(DateTime(2026, 12, 6, 8, 0), 1),
        _point(DateTime(2026, 12, 11, 10, 0), 2),
      ]);
      expect(labels.map((l) => l.text).toList(), ['06 Dec', '08 Dec', '11 Dec']);
    });

    test('a middle label that repeats an end label is dropped', () {
      final sameMinute = buildXAxisLabels([
        _point(DateTime(2026, 12, 11, 9, 0), 1),
        _point(DateTime(2026, 12, 11, 9, 1), 2),
      ]);
      expect(sameMinute, hasLength(2));

      final nextDay = buildXAxisLabels([
        _point(DateTime(2026, 12, 10, 23, 0), 1),
        _point(DateTime(2026, 12, 11, 1, 0), 2),
      ]);
      expect(nextDay.map((l) => l.text).toList(), ['10 Dec', '11 Dec']);
    });
  });
}
