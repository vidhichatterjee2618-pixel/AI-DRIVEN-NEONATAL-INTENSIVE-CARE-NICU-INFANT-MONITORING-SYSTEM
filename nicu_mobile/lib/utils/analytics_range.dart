import 'history_filter.dart';

/// Date ranges offered by the Analytics screen's filter chips.
///
/// Like [HistoryFilter], filtering works on the snapshot's Unix-epoch-seconds
/// `timestamp`. A record without a usable timestamp (null, zero or negative)
/// cannot be placed in any range, so every range excludes it.
enum AnalyticsRange {
  today('Today'),
  last7Days('Last 7 Days'),
  last30Days('Last 30 Days');

  const AnalyticsRange(this.label);

  /// Text shown on the filter chip.
  final String label;

  /// Whether a record stamped [timestamp] belongs to this range, judged
  /// against the moment [now].
  ///
  /// - [today]: same local calendar day as [now].
  /// - [last7Days]: not earlier than exactly 7 x 24 hours before [now].
  /// - [last30Days]: not earlier than exactly 30 x 24 hours before [now].
  bool includes(int? timestamp, DateTime now) {
    switch (this) {
      case AnalyticsRange.today:
        return HistoryFilter.today.includes(timestamp, now);
      case AnalyticsRange.last7Days:
        return HistoryFilter.last7Days.includes(timestamp, now);
      case AnalyticsRange.last30Days:
        if (timestamp == null || timestamp <= 0) return false;
        final time = DateTime.fromMillisecondsSinceEpoch(timestamp * 1000);
        return !time.isBefore(now.subtract(const Duration(days: 30)));
    }
  }
}
