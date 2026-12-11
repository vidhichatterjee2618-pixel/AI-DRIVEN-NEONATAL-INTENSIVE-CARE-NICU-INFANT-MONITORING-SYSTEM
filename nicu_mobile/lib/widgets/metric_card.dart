import 'package:material_ui/material_ui.dart';
import '../utils/constants.dart';

/// MetricCard — the core building block of the NICU dashboard.
///
/// Displays a single monitored measurement in a clean, rounded card:
///   ┌─────────────────────────────┐
///   │  [icon]  Title              │
///   │  Large Value + Unit         │
///   │  Subtitle / reference hint  │
///   │                  [badge]    │
///   └─────────────────────────────┘
///
/// Android-first design:
///  - Uses Material elevation shadow for card depth.
///  - Font sizes readable at standard Android display sizes.
///  - Generous touch target padding.
///  - [onTap] enables card-level tap interaction (future history drill-down).
class MetricCard extends StatelessWidget {
  /// Short title shown at the top of the card, e.g. "Respiration Rate".
  final String title;

  /// The main measurement value displayed large, e.g. "45 bpm" or "--".
  final String value;

  /// Optional descriptive subtitle, e.g. "Reference: 30–60 bpm".
  final String? subtitle;

  /// Icon displayed next to the title.
  final IconData icon;

  /// Accent/icon colour used for the icon and top bar. Defaults to primaryBlue.
  final Color accentColor;

  /// Optional badge widget in the lower-right (usually a [StatusBadge]).
  final Widget? badge;

  /// Optional tap callback — reserved for future navigation to history screen.
  final VoidCallback? onTap;

  /// When true, the value text uses the accent colour (highlights active metric).
  final bool highlightValue;

  const MetricCard({
    super.key,
    required this.title,
    required this.value,
    required this.icon,
    this.subtitle,
    this.accentColor = AppConstants.primaryBlue,
    this.badge,
    this.onTap,
    this.highlightValue = false,
  });

  @override
  Widget build(BuildContext context) {
    // LayoutBuilder lets the card adapt to any grid cell width on any Android
    // screen size without hardcoded pixel values.
    return LayoutBuilder(
      builder: (context, constraints) {
        return Card(
          elevation: 2,
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(16),
          ),
          color: AppConstants.cardBackground,
          child: InkWell(
            onTap: onTap,
            borderRadius: BorderRadius.circular(16),
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  // ── Header row: icon + title ──────────────────────────────
                  Row(
                    children: [
                      Container(
                        width: 36,
                        height: 36,
                        decoration: BoxDecoration(
                          color: accentColor.withAlpha(26), // ~10 % tint
                          borderRadius: BorderRadius.circular(10),
                        ),
                        child: Icon(icon, color: accentColor, size: 20),
                      ),
                      const SizedBox(width: 10),
                      Expanded(
                        child: Text(
                          title,
                          style: TextStyle(
                            fontSize: 13,
                            fontWeight: FontWeight.w600,
                            color: Colors.grey.shade700,
                            letterSpacing: 0.1,
                          ),
                          maxLines: 2,
                          overflow: TextOverflow.ellipsis,
                        ),
                      ),
                    ],
                  ),

                  const SizedBox(height: 14),

                  // ── Main value ────────────────────────────────────────────
                  Text(
                    value,
                    style: TextStyle(
                      fontSize: 26,
                      fontWeight: FontWeight.bold,
                      color: highlightValue
                          ? accentColor
                          : const Color(0xFF1A1A2E),
                      letterSpacing: -0.5,
                    ),
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                  ),

                  // ── Subtitle / reference hint ──────────────────────────
                  if (subtitle != null) ...[
                    const SizedBox(height: 4),
                    Text(
                      subtitle!,
                      style: TextStyle(
                        fontSize: 11,
                        color: Colors.grey.shade500,
                      ),
                      maxLines: 2,
                      overflow: TextOverflow.ellipsis,
                    ),
                  ],

                  // ── Status badge (bottom-right) ────────────────────────
                  if (badge != null) ...[
                    const SizedBox(height: 10),
                    Align(
                      alignment: Alignment.bottomRight,
                      child: badge!,
                    ),
                  ],
                ],
              ),
            ),
          ),
        );
      },
    );
  }
}

/// UnavailableMetricCard — shown when data for a metric has not arrived yet.
///
/// Explicitly labelled as "Data Unavailable" rather than showing a zero value
/// that might be misread as a real measurement.
class UnavailableMetricCard extends StatelessWidget {
  final String title;
  final IconData icon;

  const UnavailableMetricCard({
    super.key,
    required this.title,
    required this.icon,
  });

  @override
  Widget build(BuildContext context) {
    return MetricCard(
      title: title,
      value: '--',
      icon: icon,
      accentColor: AppConstants.statusInactive,
      subtitle: 'Data unavailable',
    );
  }
}
