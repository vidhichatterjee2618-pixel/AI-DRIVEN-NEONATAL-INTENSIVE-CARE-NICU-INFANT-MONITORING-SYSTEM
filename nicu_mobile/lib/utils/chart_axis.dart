import 'dart:math' as math;

import 'analytics_calculator.dart';
import 'formatters.dart';

/// Y-axis scale for a trend chart: "nice" rounded bounds and tick values.
class ChartScale {
  const ChartScale({
    required this.min,
    required this.max,
    required this.step,
  });

  final double min;
  final double max;
  final double step;

  /// Chooses rounded bounds that contain every value in [values].
  ///
  /// [values] must be non-empty and finite. A single or constant value gets a
  /// padded range so the line is not drawn on the chart edge.
  factory ChartScale.fromValues(List<double> values) {
    assert(values.isNotEmpty);
    var lo = values.reduce(math.min);
    var hi = values.reduce(math.max);
    if (hi - lo < 1e-9) {
      final pad = hi.abs() < 1e-9 ? 1.0 : hi.abs() * 0.1;
      lo -= pad;
      hi += pad;
    }
    final step = _niceStep((hi - lo) / 4);
    final min = (lo / step).floorToDouble() * step;
    final max = (hi / step).ceilToDouble() * step;
    return ChartScale(min: min, max: max, step: step);
  }

  /// Tick values from [min] to [max] inclusive.
  List<double> get ticks {
    final count = ((max - min) / step).round();
    return [for (var i = 0; i <= count; i++) min + i * step];
  }

  /// Decimal places needed to print a tick without noise.
  int get decimals => step >= 1 ? 0 : (step >= 0.1 ? 1 : 2);

  String format(double value) => value.toStringAsFixed(decimals);

  static double _niceStep(double raw) {
    final exponent = (math.log(raw) / math.ln10).floor();
    final magnitude = math.pow(10, exponent).toDouble();
    final fraction = raw / magnitude;
    final nice = fraction <= 1
        ? 1
        : fraction <= 2
            ? 2
            : fraction <= 5
                ? 5
                : 10;
    return nice * magnitude;
  }
}

/// A label on the time axis, placed at [position] (0 = left edge, 1 = right).
class AxisLabel {
  const AxisLabel({required this.position, required this.text});

  final double position;
  final String text;
}

/// Time-axis labels for [points] (which must be sorted oldest first).
///
/// - no points: none.
/// - one point: a single centred label with date and time.
/// - otherwise: start, middle and end. The text is "HH:MM" when every point
///   falls on the same local day, otherwise "DD Mon". A middle label that
///   would repeat an end label is dropped.
List<AxisLabel> buildXAxisLabels(List<ChartPoint> points) {
  if (points.isEmpty) return const [];
  if (points.length == 1) {
    final ts = points.first.timestamp;
    return [
      AxisLabel(
        position: 0.5,
        text: '${AppFormatters.formatDayMonth(ts)} '
            '${AppFormatters.formatShortTime(ts)}',
      ),
    ];
  }

  final first = points.first.time;
  final last = points.last.time;
  final sameDay = first.year == last.year &&
      first.month == last.month &&
      first.day == last.day;

  String text(ChartPoint p) => sameDay
      ? AppFormatters.formatShortTime(p.timestamp)
      : AppFormatters.formatDayMonth(p.timestamp);

  final start = text(points.first);
  final end = text(points.last);
  final midTs = ((points.first.timestamp + points.last.timestamp) / 2).round();
  final mid = sameDay
      ? AppFormatters.formatShortTime(midTs)
      : AppFormatters.formatDayMonth(midTs);

  return [
    AxisLabel(position: 0, text: start),
    if (mid != start && mid != end) AxisLabel(position: 0.5, text: mid),
    AxisLabel(position: 1, text: end),
  ];
}
