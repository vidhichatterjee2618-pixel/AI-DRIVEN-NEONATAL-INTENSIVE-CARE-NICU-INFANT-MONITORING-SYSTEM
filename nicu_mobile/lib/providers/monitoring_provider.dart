import 'dart:async';
import 'package:material_ui/material_ui.dart';
import '../models/live_event.dart';
import '../models/monitoring_model.dart';
import '../models/vitals_model.dart';
import '../services/monitoring_service.dart';
import '../services/telemetry_service.dart';
import '../utils/constants.dart';

/// MonitoringProvider manages real-time/mock infant monitoring telemetry state.
/// 
/// Uses [ChangeNotifier] to broadcast data updates to subscribing UI widgets.
/// 
/// Academic Proof-of-Concept for College PBL Project.
/// All simulated data is strictly for academic and demonstration purposes.
class MonitoringProvider extends ChangeNotifier {
  final MonitoringService _service;

  MonitoringModel? _data;
  bool _isLoading = false;
  String? _errorMessage;
  bool _isSimulatedStreamActive = false;
  Timer? _simulationTimer;

  // Track whether data is from local mock or external stream
  bool _isUsingMockData = true;

  // ── Live replay bridge (contract v2) ──────────────────────────────────
  TelemetryService? _telemetry;
  BridgeConnection _connection = BridgeConnection.idle;
  String? _connectionDetail;
  String? _sessionId;
  String? _clipId;
  bool _sessionIsTest = false;
  String? _signalStatus;
  double? _sourceTs;
  String? _sessionEndReason;
  String? _sessionError;
  int _lastSeq = 0;
  final List<LiveEvent> _liveEvents = [];
  final Set<String> _eventIds = {};
  final Map<int, MonitoringModel> _sessionHistory = {};
  Completer<List<MonitoringModel>>? _pendingHistory;

  /// Records rejected because they belonged to another (older) session.
  int staleDropped = 0;

  MonitoringProvider({MonitoringService? service})
      : _service = service ?? MonitoringService();

  // Getters for UI consumption
  MonitoringModel? get data => _data;
  bool get isLoading => _isLoading;
  String? get errorMessage => _errorMessage;
  bool get hasData => _data != null;
  bool get isSimulatedStreamActive => _isSimulatedStreamActive;
  bool get isUsingMockData => _isUsingMockData;

  String get dataSourceLabel => isLive
      ? (_sessionIsTest ? 'LIVE REPLAY • TEST' : 'LIVE REPLAY')
      : AppConstants.demoDataLabel;

  bool get isLive => _telemetry != null;
  BridgeConnection get connection => _connection;
  String? get connectionDetail => _connectionDetail;
  String? get sessionId => _sessionId;

  /// Sequence number of the latest applied record in this session.
  int get lastSeq => _lastSeq;
  String? get clipId => _clipId;
  bool get sessionIsTest => _sessionIsTest;

  /// Backend status of the latest record: ok, warming_up, no_estimate,
  /// tracking_lost, invalid_input, or ended.
  String? get signalStatus => _signalStatus;
  double? get sourceTimestamp => _sourceTs;
  String? get sessionEndReason => _sessionEndReason;
  String? get sessionError => _sessionError;
  List<LiveEvent> get liveEvents => List.unmodifiable(_liveEvents);

  /// Snapshots of the current session, newest first.
  List<MonitoringModel> get sessionHistory {
    final keys = _sessionHistory.keys.toList()..sort((a, b) => b.compareTo(a));
    return [for (final k in keys) _sessionHistory[k]!];
  }

  /// Connects to the replay bridge. Mock loading is disabled while live.
  void attachTelemetry(TelemetryService service) {
    _telemetry = service;
    _isUsingMockData = false;
    service.onConnection = (state, detail) {
      _connection = state;
      _connectionDetail = detail;
      notifyListeners();
    };
    service.onMessage = handleBridgeMessage;
    service.start();
  }

  /// Asks the bridge for the persisted history of the current session.
  Future<List<MonitoringModel>> loadSessionHistory() async {
    final service = _telemetry;
    if (service == null || service.state != BridgeConnection.connected) {
      return sessionHistory;
    }
    _pendingHistory ??= Completer<List<MonitoringModel>>();
    final pending = _pendingHistory!;
    service.send({'type': 'request_history', 'session_id': _sessionId, 'n': 1});
    try {
      return await pending.future.timeout(const Duration(seconds: 3));
    } catch (_) {
      _pendingHistory = null;
      return sessionHistory;
    }
  }

  /// Asks the bridge to start a new replay session (same clip by default).
  void requestNewSession({String? clip, String? injectPause}) {
    _telemetry?.send({
      'type': 'start_session',
      'clip': ?clip,
      'inject_pause': ?injectPause,
    });
  }

  void _resetSession(Map<String, dynamic>? session) {
    _sessionId = session?['session_id'] as String?;
    _clipId = session?['clip_id'] as String?;
    _sessionIsTest = session?['test'] == true;
    final reason = session?['end_reason'];
    _sessionEndReason = reason is String ? reason : null;
    final err = session?['error'];
    _sessionError = err is String ? err : null;
    _lastSeq = 0;
    _liveEvents.clear();
    _eventIds.clear();
    _sessionHistory.clear();
    _signalStatus = _sessionEndReason != null ? 'ended' : null;
    _sourceTs = null;
    _data = null;
  }

  static Map<String, dynamic>? _map(dynamic v) =>
      v is Map ? Map<String, dynamic>.from(v) : null;

  /// Applies one bridge message. Public so it can be unit-tested without a socket.
  void handleBridgeMessage(Map<String, dynamic> msg) {
    final type = msg['type'];
    final data = msg['data'];
    switch (type) {
      case 'snapshot':
        final d = _map(data) ?? const <String, dynamic>{};
        // A (re)connect is a full resync from the bridge: no stale state and
        // no duplicate alerts or history rows.
        _resetSession(_map(d['session']));
        final history = d['history'];
        if (history is List) {
          for (final row in history) {
            final rec = _map(row);
            if (rec != null) _applyRecord(rec, notify: false);
          }
        }
        final alerts = d['alerts'];
        if (alerts is List) {
          for (final a in alerts.reversed) {
            final m = _map(a);
            if (m != null) _addEvent(m);
          }
        }
        if (_sessionEndReason != null) _signalStatus = 'ended';
        if (_sessionId != null) {
          _telemetry?.send({'type': 'request_history', 'session_id': _sessionId, 'n': 1});
        }
        notifyListeners();
        break;
      case 'session_start':
        _resetSession(_map(data));
        notifyListeners();
        break;
      case 'session_end':
        final d = _map(data);
        if (d != null && d['session_id'] == _sessionId) {
          final reason = d['end_reason'];
          final err = d['error'];
          _sessionEndReason = reason is String ? reason : 'ended';
          _sessionError = err is String ? err : null;
          _signalStatus = 'ended';
          notifyListeners();
        }
        break;
      case 'telemetry':
        final rec = _map(data);
        if (rec != null) _applyRecord(rec);
        break;
      case 'alert':
        final d = _map(data);
        if (d != null && _addEvent(d)) notifyListeners();
        break;
      case 'history':
        if (msg['session_id'] == _sessionId) {
          final snaps = msg['snapshots'];
          if (snaps is List) {
            for (final s in snaps) {
              final c = _map(s);
              if (c != null) _addHistory(c);
            }
          }
          _pendingHistory?.complete(sessionHistory);
          _pendingHistory = null;
          notifyListeners();
        }
        break;
      default:
        break;
    }
  }

  bool _addEvent(Map<String, dynamic> json) {
    final ev = LiveEvent.fromJson(json);
    if (ev == null) return false;
    if (_sessionId != null && ev.sessionId != _sessionId) return false;
    if (!_eventIds.add(ev.eventId)) return false; // one logical alert
    _liveEvents.insert(0, ev);
    return true;
  }

  void _addHistory(Map<String, dynamic> contract) {
    final seq = contract['seq'];
    if (seq is! int) return;
    _sessionHistory[seq] = MonitoringModel.fromJson(contract);
  }

  void _applyRecord(Map<String, dynamic> rec, {bool notify = true}) {
    final session = rec['session_id'];
    if (session is String) {
      if (_sessionId == null) {
        _sessionId = session;
      } else if (session != _sessionId) {
        staleDropped += 1; // an old session must never overwrite current data
        return;
      }
    }
    final seq = rec['seq'];
    if (seq is int) {
      if (seq <= _lastSeq) return; // replayed after a reconnect
      _lastSeq = seq;
    }
    final contract = _map(rec['contract']);
    if (contract == null) return;
    _data = MonitoringModel.fromJson(contract);
    _isUsingMockData = false;
    _errorMessage = null;
    final st = contract['status'];
    _signalStatus = st is String ? st : null;
    final ts = contract['source_ts_s'];
    _sourceTs = ts is num ? ts.toDouble() : null;
    // History rows are exactly the records the bridge persisted.
    if (rec['history_snapshot'] == true) {
      _addHistory(contract);
    }
    if (notify) notifyListeners();
  }

  /// Loads initial telemetry data from MonitoringService.
  Future<void> loadInitialData() async {
    if (isLive) {
      // Live mode: the bridge snapshot fills the dashboard; never show mock data.
      return;
    }
    _isLoading = true;
    _errorMessage = null;
    notifyListeners();

    try {
      _data = await _service.loadMockData();
      _isUsingMockData = true;
    } catch (e) {
      _errorMessage = 'Failed to load monitoring data: ${e.toString()}';
    } finally {
      _isLoading = false;
      notifyListeners();
    }
  }

  /// Refreshes telemetry data on-demand (e.g. for Android pull-to-refresh).
  Future<void> refresh() async {
    if (isLive) {
      _telemetry?.send({'type': 'request_snapshot'});
      return;
    }
    try {
      _data = await _service.loadMockData();
      _errorMessage = null;
    } catch (e) {
      _errorMessage = 'Refresh failed: ${e.toString()}';
    } finally {
      notifyListeners();
    }
  }

  /// Manually starts an optional mock stream simulation.
  /// Fluctuate values subtly to demonstrate reactive live updates in viva.
  /// Does NOT generate new clinical diagnoses or severe alarms.
  void startSimulation({Duration interval = const Duration(seconds: 3)}) {
    if (_isSimulatedStreamActive) return;

    _isSimulatedStreamActive = true;
    _simulationTimer?.cancel();

    _simulationTimer = Timer.periodic(interval, (timer) {
      if (_data == null) return;

      final currentVitals = _data?.vitals;
      if (currentVitals == null) return;

      // Small realistic demonstration variance (+1, -1, or 0)
      final step = (timer.tick % 3) - 1; // -1, 0, or 1
      final baseRate = currentVitals.respirationRate ?? 45;
      final newRate = (baseRate + step).clamp(
        AppConstants.normalMinRespirationRate,
        AppConstants.normalMaxRespirationRate,
      );

      final baseStress = currentVitals.stressScore ?? 25.0;
      final newStress = (baseStress + (step * 0.4)).clamp(10.0, 40.0);

      final updatedVitals = VitalsModel(
        respirationRate: newRate,
        stressScore: double.parse(newStress.toStringAsFixed(1)),
        posture: currentVitals.posture,
        movementStatus: currentVitals.movementStatus,
        anomalyDetected: currentVitals.anomalyDetected,
      );

      _data = MonitoringModel(
        infantId: _data?.infantId,
        timestamp: DateTime.now().millisecondsSinceEpoch ~/ 1000,
        vitals: updatedVitals,
        pose: _data?.pose,
        alert: _data?.alert,
      );

      notifyListeners();
    });

    notifyListeners();
  }

  /// Stops mock stream simulation.
  void stopSimulation() {
    _simulationTimer?.cancel();
    _simulationTimer = null;
    _isSimulatedStreamActive = false;
    notifyListeners();
  }

  /// Toggles simulation on/off for easy manual control.
  void toggleSimulation() {
    if (_isSimulatedStreamActive) {
      stopSimulation();
    } else {
      startSimulation();
    }
  }

  /// Future-proof hook for Phase 5 (Firebase Realtime Database live listener)
  void updateFromExternalSource(MonitoringModel newData) {
    _data = newData;
    _isUsingMockData = false;
    _errorMessage = null;
    notifyListeners();
  }

  @override
  void dispose() {
    _telemetry?.dispose();
    _simulationTimer?.cancel();
    _simulationTimer = null;
    super.dispose();
  }
}
