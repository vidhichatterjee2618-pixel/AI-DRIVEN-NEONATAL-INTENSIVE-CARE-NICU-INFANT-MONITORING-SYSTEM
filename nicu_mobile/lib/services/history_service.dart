import '../models/monitoring_model.dart';
import 'mock_history_data.dart';

/// Supplies previously recorded monitoring snapshots to the History screen.
///
/// CURRENT BEHAVIOUR: returns clearly labelled DEMO data generated on the
/// device (see `mock_history_data.dart`). It does NOT read Firebase or any
/// backend.
///
/// The screen depends only on [loadHistory], so a future implementation can
/// subclass this class (or replace it) without any change to the screen.
class HistoryService {
  HistoryService({DateTime Function()? clock}) : _clock = clock ?? DateTime.now;

  final DateTime Function() _clock;

  /// Set by `main()` when the app runs against the live replay bridge. The
  /// History and Analytics screens then show the current session's stored
  /// snapshots instead of the demo records.
  static Future<List<MonitoringModel>> Function()? liveSource;

  /// Returns the recorded snapshots, in no particular order.
  Future<List<MonitoringModel>> loadHistory() async {
    final live = liveSource;
    if (live != null) return live();
    return buildMockHistory(_clock());
  }
}
