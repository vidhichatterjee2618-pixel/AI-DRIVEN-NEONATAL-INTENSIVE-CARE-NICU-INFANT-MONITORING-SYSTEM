import '../models/monitoring_model.dart';
import 'analytics_range.dart';

/// One plotted reading: [value] measured at [timestamp] (epoch seconds).
class ChartPoint {
  const ChartPoint({required this.timestamp, required this.value});

  final int timestamp;
  final double value;

  DateTime get time =>
      DateTime.fromMillisecondsSinceEpoch(timestamp * 1000);
}

/// One bar of a posture / movement distribution.
class CategoryCount {
  const CategoryCount({
    required this.label,
    required this.count,
    this.isUnavailable = false,
  });

  final String label;
  final int count;

  /// True for the bucket holding records whose value is missing or blank.
  final bool isUnavailable;
}

/// Everything the Analytics screen shows for one date range.
class AnalyticsReport {
  const AnalyticsReport({
    required this.range,
    required this.totalRecords,
    required this.alertCount,
    required this.averageRespirationRate,
    required this.averageStressScore,
    required this.respirationSeries,
    required this.stressSeries,
    required this.postureDistribution,
    required this.movementDistribution,
  });

  final AnalyticsRange range;

  /// Records inside the range.
  final int totalRecords;

  /// Records inside the range whose `alert.is_active` is true.
  final int alertCount;

  /// Mean of the valid readings, or null when there is none. Never 0 by
  /// default: an absent average is "unavailable".
  final double? averageRespirationRate;
  final double? averageStressScore;

  /// Valid readings only, oldest first.
  final List<ChartPoint> respirationSeries;
  final List<ChartPoint> stressSeries;

  /// Most frequent first; the "Unavailable" bucket (if any) is last.
  final List<CategoryCount> postureDistribution;
  final List<CategoryCount> movementDistribution;

  bool get isEmpty => totalRecords == 0;
}

/// Pure calculations behind the Analytics screen (no Flutter, no UI).
class AnalyticsCalculator {
  const AnalyticsCalculator._();

  static const String unavailableLabel = 'Unavailable';

  /// Builds the report for [records] restricted to [range] as of [now].
  static AnalyticsReport build({
    required List<MonitoringModel> records,
    required AnalyticsRange range,
    required DateTime now,
  }) {
    final inRange = records
        .where((record) => range.includes(record.timestamp, now))
        .toList();

    final respiration = _series(
      inRange,
      (record) => record.vitals?.respirationRate,
    );
    final stress = _series(
      inRange,
      (record) => record.vitals?.stressScore,
    );

    return AnalyticsReport(
      range: range,
      totalRecords: inRange.length,
      alertCount:
          inRange.where((record) => record.alert?.isActive == true).length,
      averageRespirationRate: _average(respiration),
      averageStressScore: _average(stress),
      respirationSeries: respiration,
      stressSeries: stress,
      postureDistribution:
          _distribution(inRange.map((record) => record.vitals?.posture)),
      movementDistribution:
          _distribution(inRange.map((record) => record.vitals?.movementStatus)),
    );
  }

  /// Valid readings only (null and non-finite are skipped, never turned into
  /// zero), sorted oldest first. Callers pass records that already have a
  /// usable timestamp.
  static List<ChartPoint> _series(
    List<MonitoringModel> records,
    num? Function(MonitoringModel) pick,
  ) {
    final points = <ChartPoint>[];
    for (final record in records) {
      final timestamp = record.timestamp;
      final value = pick(record)?.toDouble();
      if (timestamp == null || timestamp <= 0) continue;
      if (value == null || !value.isFinite) continue;
      points.add(ChartPoint(timestamp: timestamp, value: value));
    }
    points.sort((a, b) => a.timestamp.compareTo(b.timestamp));
    return points;
  }

  static double? _average(List<ChartPoint> points) {
    if (points.isEmpty) return null;
    var sum = 0.0;
    for (final point in points) {
      sum += point.value;
    }
    return sum / points.length;
  }

  /// Groups values by trimmed, lower-cased text; null and blank values go to
  /// the "Unavailable" bucket, which is always listed last.
  static List<CategoryCount> _distribution(Iterable<String?> values) {
    final counts = <String, int>{};
    var unavailable = 0;
    for (final value in values) {
      final key = value?.trim().toLowerCase() ?? '';
      if (key.isEmpty) {
        unavailable++;
      } else {
        counts[key] = (counts[key] ?? 0) + 1;
      }
    }

    final entries = counts.entries.toList()
      ..sort((a, b) {
        final byCount = b.value.compareTo(a.value);
        return byCount != 0 ? byCount : a.key.compareTo(b.key);
      });

    return [
      for (final entry in entries)
        CategoryCount(
          label: entry.key[0].toUpperCase() + entry.key.substring(1),
          count: entry.value,
        ),
      if (unavailable > 0)
        CategoryCount(
          label: unavailableLabel,
          count: unavailable,
          isUnavailable: true,
        ),
    ];
  }
}
