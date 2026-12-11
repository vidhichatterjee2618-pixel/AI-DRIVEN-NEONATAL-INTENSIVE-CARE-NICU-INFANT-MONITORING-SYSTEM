/// Date ranges offered by the History screen's filter chips.
///
/// Filtering works on the snapshot's Unix-epoch-seconds `timestamp`.
///
/// A record without a usable timestamp (null, zero or negative) can only be
/// shown under [all]. It cannot be placed in a date range, so the other
/// filters exclude it instead of guessing.
enum HistoryFilter {
  all('All'),
  today('Today'),
  last7Days('Last 7 Days');

  const HistoryFilter(this.label);

  /// Text shown on the filter chip.
  final String label;

  /// Whether a record stamped [timestamp] belongs to this range, judged
  /// against the moment [now].
  ///
  /// - [today]: same local calendar day as [now].
  /// - [last7Days]: not earlier than exactly 7 x 24 hours before [now].
  bool includes(int? timestamp, DateTime now) {
    if (this == HistoryFilter.all) return true;
    if (timestamp == null || timestamp <= 0) return false;

    final time = DateTime.fromMillisecondsSinceEpoch(timestamp * 1000);
    switch (this) {
      case HistoryFilter.all:
        return true;
      case HistoryFilter.today:
        return time.year == now.year &&
            time.month == now.month &&
            time.day == now.day;
      case HistoryFilter.last7Days:
        return !time.isBefore(now.subtract(const Duration(days: 7)));
    }
  }
}
