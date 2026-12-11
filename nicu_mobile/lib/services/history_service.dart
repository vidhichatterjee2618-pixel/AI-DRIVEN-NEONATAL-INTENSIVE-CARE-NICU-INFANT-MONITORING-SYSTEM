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

  /// Returns the recorded snapshots, in no particular order.
  Future<List<MonitoringModel>> loadHistory() async {
    return buildMockHistory(_clock());
  }
}
