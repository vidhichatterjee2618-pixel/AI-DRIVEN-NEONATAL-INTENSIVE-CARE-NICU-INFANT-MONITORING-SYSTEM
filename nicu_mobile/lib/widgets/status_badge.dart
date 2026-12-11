import 'package:material_ui/material_ui.dart';
import '../utils/constants.dart';

/// StatusBadge — a compact pill chip showing a status label.
///
/// Used throughout the dashboard to visually indicate:
///   - "Normal", "Elevated", "Anomaly Detected", "Active Alert", etc.
///
/// Design: rounded pill with a solid accent colour and white label.
/// Android-first: touch target is comfortably sized, text is legible at all
/// common Android font-scale settings.
class StatusBadge extends StatelessWidget {
  /// Text shown inside the badge, e.g. "Normal" or "Anomaly Detected".
  final String label;

  /// Background colour. Defaults to [AppConstants.statusNormal].
  final Color color;

  /// Optional icon shown to the left of the label.
  final IconData? icon;

  /// Whether to use a slightly larger badge (for headers/banners).
  final bool large;

  const StatusBadge({
    super.key,
    required this.label,
    this.color = AppConstants.statusNormal,
    this.icon,
    this.large = false,
  });

  /// Convenience factory for severity strings from the JSON contract.
  factory StatusBadge.fromSeverity(String? severity, {bool large = false}) {
    final Color badgeColor;
    final IconData badgeIcon;
    final String badgeLabel;

    switch ((severity ?? 'unknown').toLowerCase().trim()) {
      case 'critical':
      case 'high':
        badgeColor = AppConstants.statusCritical;
        badgeIcon = Icons.error_rounded;
        badgeLabel = 'Critical';
        break;
      case 'warning':
      case 'elevated':
      case 'medium':
        badgeColor = AppConstants.statusWarning;
        badgeIcon = Icons.warning_amber_rounded;
        badgeLabel = 'Warning';
        break;
      case 'normal':
      case 'low':
        badgeColor = AppConstants.statusNormal;
        badgeIcon = Icons.check_circle_rounded;
        badgeLabel = 'Normal';
        break;
      default:
        badgeColor = AppConstants.statusInactive;
        badgeIcon = Icons.help_outline_rounded;
        badgeLabel = severity ?? 'Unknown';
    }

    return StatusBadge(
      label: badgeLabel,
      color: badgeColor,
      icon: badgeIcon,
      large: large,
    );
  }

  /// Convenience factory for a boolean anomaly flag.
  ///
  /// A null flag means the backend did not report it, so a neutral
  /// "Unavailable" badge is returned instead of implying "Normal".
  factory StatusBadge.fromAnomaly(bool? anomalyDetected) {
    if (anomalyDetected == null) {
      return const StatusBadge(
        label: 'Unavailable',
        color: AppConstants.statusInactive,
        icon: Icons.help_outline_rounded,
      );
    }
    if (anomalyDetected == true) {
      return const StatusBadge(
        label: 'Anomaly Detected',
        color: AppConstants.statusCritical,
        icon: Icons.warning_rounded,
      );
    }
    return const StatusBadge(
      label: 'Normal',
      color: AppConstants.statusNormal,
      icon: Icons.check_circle_outline_rounded,
    );
  }

  @override
  Widget build(BuildContext context) {
    final double fontSize = large ? 13.0 : 11.5;
    final double iconSize = large ? 15.0 : 13.0;
    final EdgeInsets padding = large
        ? const EdgeInsets.symmetric(horizontal: 12, vertical: 6)
        : const EdgeInsets.symmetric(horizontal: 9, vertical: 4);

    return Container(
      padding: padding,
      decoration: BoxDecoration(
        color: color,
        borderRadius: BorderRadius.circular(20),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          if (icon != null) ...[
            Icon(icon, color: Colors.white, size: iconSize),
            const SizedBox(width: 4),
          ],
          Text(
            label,
            style: TextStyle(
              color: Colors.white,
              fontSize: fontSize,
              fontWeight: FontWeight.w600,
              letterSpacing: 0.2,
            ),
          ),
        ],
      ),
    );
  }
}
