import 'package:material_ui/material_ui.dart';
import '../utils/analytics_calculator.dart';
import '../utils/chart_axis.dart';

/// A small line chart of [points] over time, drawn with a [CustomPainter]
/// (no chart package is needed).
///
/// - X axis: time, proportional to the real timestamps.
/// - Y axis: the value in [unit], with rounded tick values.
///
/// Only valid readings should be passed in; the chart never invents or
/// zero-fills anything. With no points it shows "Data unavailable".
class TrendChart extends StatelessWidget {
  const TrendChart({
    super.key,
    required this.points,
    required this.color,
    required this.unit,
    this.height = 200,
  });

  /// Readings sorted oldest first.
  final List<ChartPoint> points;
  final Color color;

  /// Unit label drawn at the top-left of the plot, e.g. "bpm".
  final String unit;
  final double height;

  @override
  Widget build(BuildContext context) {
    if (points.isEmpty) {
      return SizedBox(
        height: height,
        child: Center(
          child: Text(
            'Data unavailable',
            style: TextStyle(fontSize: 12, color: Colors.grey.shade600),
          ),
        ),
      );
    }

    return Semantics(
      label: 'Line chart with ${points.length} readings in $unit',
      child: SizedBox(
        height: height,
        width: double.infinity,
        child: CustomPaint(
          painter: _TrendChartPainter(
            points: points,
            color: color,
            unit: unit,
          ),
        ),
      ),
    );
  }
}

class _TrendChartPainter extends CustomPainter {
  _TrendChartPainter({
    required this.points,
    required this.color,
    required this.unit,
  });

  final List<ChartPoint> points;
  final Color color;
  final String unit;

  static const double _leftPad = 40;
  static const double _rightPad = 14;
  static const double _topPad = 18;
  static const double _bottomPad = 24;

  static const TextStyle _labelStyle = TextStyle(
    fontSize: 10,
    color: Color(0xFF757575),
  );

  @override
  void paint(Canvas canvas, Size size) {
    if (points.isEmpty) return;

    final plot = Rect.fromLTRB(
      _leftPad,
      _topPad,
      size.width - _rightPad,
      size.height - _bottomPad,
    );
    if (plot.width <= 0 || plot.height <= 0) return;

    final scale = ChartScale.fromValues(
      points.map((point) => point.value).toList(),
    );
    final firstTs = points.first.timestamp;
    final lastTs = points.last.timestamp;
    final span = lastTs - firstTs;

    double xFor(ChartPoint point) {
      if (span <= 0) return plot.center.dx;
      return plot.left + plot.width * (point.timestamp - firstTs) / span;
    }

    double yFor(double value) {
      final t = (value - scale.min) / (scale.max - scale.min);
      return plot.bottom - plot.height * t;
    }

    // Grid lines and Y labels.
    final gridPaint = Paint()
      ..color = const Color(0xFFE0E0E0)
      ..strokeWidth = 1;
    for (final tick in scale.ticks) {
      final y = yFor(tick);
      canvas.drawLine(Offset(plot.left, y), Offset(plot.right, y), gridPaint);
      _drawText(
        canvas,
        scale.format(tick),
        Offset(plot.left - 6, y),
        alignRight: true,
        centerVertically: true,
      );
    }

    // Unit label.
    _drawText(canvas, unit, const Offset(0, 0));

    // X labels.
    for (final label in buildXAxisLabels(points)) {
      final x = plot.left + plot.width * label.position;
      _drawText(
        canvas,
        label.text,
        Offset(x, plot.bottom + 6),
        centerHorizontally: true,
      );
    }

    // Line.
    if (points.length > 1) {
      final path = Path()..moveTo(xFor(points.first), yFor(points.first.value));
      for (final point in points.skip(1)) {
        path.lineTo(xFor(point), yFor(point.value));
      }
      canvas.drawPath(
        path,
        Paint()
          ..color = color
          ..style = PaintingStyle.stroke
          ..strokeWidth = 2
          ..strokeJoin = StrokeJoin.round
          ..strokeCap = StrokeCap.round,
      );
    }

    // Dots.
    final dotPaint = Paint()..color = color;
    final dotRing = Paint()..color = Colors.white;
    for (final point in points) {
      final center = Offset(xFor(point), yFor(point.value));
      canvas.drawCircle(center, 4.5, dotRing);
      canvas.drawCircle(center, 3.2, dotPaint);
    }
  }

  void _drawText(
    Canvas canvas,
    String text,
    Offset anchor, {
    bool alignRight = false,
    bool centerVertically = false,
    bool centerHorizontally = false,
  }) {
    final painter = TextPainter(
      text: TextSpan(text: text, style: _labelStyle),
      textDirection: TextDirection.ltr,
      maxLines: 1,
    )..layout();
    var dx = anchor.dx;
    var dy = anchor.dy;
    if (alignRight) dx -= painter.width;
    if (centerHorizontally) dx -= painter.width / 2;
    if (centerVertically) dy -= painter.height / 2;
    painter.paint(canvas, Offset(dx, dy));
  }

  @override
  bool shouldRepaint(covariant _TrendChartPainter oldDelegate) =>
      !identical(points, oldDelegate.points) ||
      color != oldDelegate.color ||
      unit != oldDelegate.unit;
}
