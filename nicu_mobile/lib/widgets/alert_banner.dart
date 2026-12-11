import 'package:material_ui/material_ui.dart';
import '../utils/constants.dart';
import '../utils/formatters.dart';

/// AlertBanner — a prominent notification stripe displayed at the top of the
/// dashboard whenever the JSON contract reports `alert.is_active == true`.
///
/// Layout:
///   ┌───────────────────────────────────────────────────────────────┐
///   │  [severity icon]  Severity Label           [dismiss icon?]    │
///   │  Alert message text                                           │
///   │  [DEMO / SIMULATED DATA label]       Timestamp               │
///   └───────────────────────────────────────────────────────────────┘
///
/// Important design decisions:
///  - The banner is only rendered when [isActive] is true; callers should
///    conditionally include it in the widget tree.
///  - The [AppConstants.demoDataLabel] is always shown so reviewers / viva
///    assessors cannot mistake simulated data for real clinical output.
///  - Colours come from [AppConstants] via [AppFormatters.getSeverityColor].
///  - No medical thresholds are evaluated here; alert state comes exclusively
///    from the backend JSON contract.
class AlertBanner extends StatelessWidget {
  /// Whether an alert is currently active (`alert.is_active` from JSON).
  final bool isActive;

  /// Severity string from JSON: "normal", "warning", "critical", etc.
  final String? severity;

  /// Human-readable alert message from JSON (`alert.message`).
  final String? message;

  /// Unix timestamp (seconds) of the data snapshot carrying this alert.
  final int? timestamp;

  const AlertBanner({
    super.key,
    required this.isActive,
    this.severity,
    this.message,
    this.timestamp,
  });

  @override
  Widget build(BuildContext context) {
    // Guard — render nothing when no alert is active.
    if (!isActive) return const SizedBox.shrink();

    final Color bannerColor = AppFormatters.getSeverityColor(severity);
    final IconData bannerIcon = AppFormatters.getSeverityIcon(severity);
    final String severityLabel = _severityLabel(severity);

    return Container(
      width: double.infinity,
      margin: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
      decoration: BoxDecoration(
        color: bannerColor.withAlpha(26),     // light tinted background
        border: Border.all(color: bannerColor, width: 1.4),
        borderRadius: BorderRadius.circular(14),
      ),
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            // ── Severity header row ───────────────────────────────────────
            Row(
              children: [
                Icon(bannerIcon, color: bannerColor, size: 20),
                const SizedBox(width: 8),
                Text(
                  severityLabel,
                  style: TextStyle(
                    fontSize: 14,
                    fontWeight: FontWeight.bold,
                    color: bannerColor,
                    letterSpacing: 0.3,
                  ),
                ),
                const Spacer(),
                // Demo label — always visible
                Container(
                  padding: const EdgeInsets.symmetric(
                    horizontal: 7,
                    vertical: 2,
                  ),
                  decoration: BoxDecoration(
                    color: Colors.grey.shade200,
                    borderRadius: BorderRadius.circular(6),
                  ),
                  child: Text(
                    AppConstants.demoDataLabel,
                    style: TextStyle(
                      fontSize: 9,
                      color: Colors.grey.shade600,
                      fontWeight: FontWeight.w600,
                      letterSpacing: 0.5,
                    ),
                  ),
                ),
              ],
            ),

            const SizedBox(height: 6),

            // ── Alert message ─────────────────────────────────────────────
            Text(
              message ?? 'Alert condition detected. Check backend details.',
              style: TextStyle(
                fontSize: 13,
                color: bannerColor.withAlpha(230),
                height: 1.4,
              ),
            ),

            const SizedBox(height: 8),

            // ── Timestamp ─────────────────────────────────────────────────
            if (timestamp != null)
              Row(
                children: [
                  Icon(
                    Icons.access_time_rounded,
                    size: 12,
                    color: Colors.grey.shade500,
                  ),
                  const SizedBox(width: 4),
                  Text(
                    AppFormatters.formatTimestamp(timestamp),
                    style: TextStyle(
                      fontSize: 11,
                      color: Colors.grey.shade500,
                    ),
                  ),
                ],
              ),
          ],
        ),
      ),
    );
  }

  String _severityLabel(String? severity) {
    switch ((severity ?? '').toLowerCase().trim()) {
      case 'critical':
      case 'high':
        return 'CRITICAL ALERT';
      case 'warning':
      case 'elevated':
      case 'medium':
        return 'WARNING';
      case 'normal':
      case 'low':
        return 'ALERT (Normal)';
      default:
        return 'ALERT';
    }
  }
}
