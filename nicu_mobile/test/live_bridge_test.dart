// Contract-v2 live bridge handling in MonitoringProvider (no socket needed).
import 'package:flutter_test/flutter_test.dart';
import 'package:nicu_mobile/providers/monitoring_provider.dart';
import 'package:nicu_mobile/utils/formatters.dart';

Map<String, dynamic> rec(String session, int seq,
    {double? rate = 44.0,
    String status = 'ok',
    double? ts,
    List<Map<String, dynamic>> alerts = const [],
    bool alertActive = false,
    bool snapshot = false}) {
  final t = ts ?? seq / 10.0;
  return {
    'session_id': session,
    'seq': seq,
    'status': status,
    'source_ts_s': t,
    'alerts': alerts,
    'history_snapshot': snapshot,
    'contract': {
      'contract_version': 2,
      'infant_id': 'NICU_001',
      'session_id': session,
      'seq': seq,
      'status': status,
      'timestamp': 1797000000 + seq,
      'source_ts_s': t,
      'pose': {'shoulder_position': null, 'hip_position': null, 'orientation': null},
      'vitals': {
        'respiration_rate': rate,
        'stress_score': 12.5,
        'posture': 'normal',
        'movement_status': 'normal',
        'anomaly_detected': alertActive,
      },
      'alert': {
        'is_active': alertActive,
        'severity': alertActive ? 'critical' : 'normal',
        'message': alertActive ? 'TEST: No breath detected for 20 s' : null,
      },
    },
  };
}

Map<String, dynamic> event(String session, String id) => {
      'event_id': id,
      'session_id': session,
      'kind': 'apnea',
      'severity': 'critical',
      'message': 'TEST: No breath detected for 20 s',
      'started_at': 54.57,
      'wall_ts': 1797000055,
      'test': true,
      'label': 'TEST',
    };

void main() {
  late MonitoringProvider p;

  setUp(() {
    p = MonitoringProvider();
    p.handleBridgeMessage({
      'type': 'session_start',
      'data': {'session_id': 'S-B', 'clip_id': 'synthetic_test', 'test': true},
    });
  });

  test('dashboard data updates from incoming telemetry', () {
    p.handleBridgeMessage({'type': 'telemetry', 'data': rec('S-B', 1, rate: 44.0)});
    expect(p.data?.vitals?.respirationRate, 44.0);
    expect(p.signalStatus, 'ok');
    expect(p.sessionId, 'S-B');
  });

  test('missing respiration stays null and renders as --, never 0', () {
    p.handleBridgeMessage({
      'type': 'telemetry',
      'data': rec('S-B', 1, rate: null, status: 'tracking_lost'),
    });
    expect(p.data?.vitals?.respirationRate, isNull);
    expect(p.signalStatus, 'tracking_lost');
    expect(AppFormatters.formatRespirationRate(p.data?.vitals?.respirationRate),
        isNot(contains('0')));
  });

  test('an old session cannot overwrite the current session', () {
    p.handleBridgeMessage({'type': 'telemetry', 'data': rec('S-B', 1, rate: 44.0)});
    p.handleBridgeMessage({'type': 'telemetry', 'data': rec('S-A', 900, rate: 70.0)});
    expect(p.data?.vitals?.respirationRate, 44.0);
    expect(p.staleDropped, 1);
  });

  test('a new session clears stale client state', () {
    p.handleBridgeMessage({'type': 'telemetry', 'data': rec('S-B', 1)});
    p.handleBridgeMessage({'type': 'alert', 'data': event('S-B', 'S-B:apnea:54.57')});
    p.handleBridgeMessage({
      'type': 'session_start',
      'data': {'session_id': 'S-C', 'clip_id': 'demo-air-400-s05-23', 'test': false},
    });
    expect(p.data, isNull);
    expect(p.liveEvents, isEmpty);
    expect(p.sessionHistory, isEmpty);
    p.handleBridgeMessage({'type': 'telemetry', 'data': rec('S-C', 1)});
    expect(p.sessionId, 'S-C');
    expect(p.data, isNotNull);
  });

  test('one continuous event is one alert, and resync does not duplicate it', () {
    final ev = event('S-B', 'S-B:apnea:54.57');
    p.handleBridgeMessage({'type': 'alert', 'data': ev});
    p.handleBridgeMessage({'type': 'alert', 'data': ev});
    expect(p.liveEvents.length, 1);
    expect(p.liveEvents.single.isTest, isTrue);
    // Reconnect: the bridge sends a snapshot with the same event and rows.
    p.handleBridgeMessage({
      'type': 'snapshot',
      'data': {
        'session': {'session_id': 'S-B', 'clip_id': 'synthetic_test', 'test': true},
        'history': [rec('S-B', 1), rec('S-B', 2)],
        'alerts': [ev],
      },
    });
    p.handleBridgeMessage({'type': 'alert', 'data': ev});
    expect(p.liveEvents.length, 1);
  });

  test('replayed seq after reconnect is ignored; history rows are the bridge snapshots', () {
    for (var i = 1; i <= 120; i++) {
      p.handleBridgeMessage({
        'type': 'telemetry',
        'data': rec('S-B', i, ts: i / 10.0, snapshot: i % 50 == 1),
      });
    }
    final before = p.sessionHistory.length;
    p.handleBridgeMessage({'type': 'telemetry', 'data': rec('S-B', 51, rate: 99.0, snapshot: true)});
    expect(p.data?.vitals?.respirationRate, 44.0);
    expect(before, 3); // seq 1, 51, 101 were persisted by the bridge
    expect(p.sessionHistory.length, before);
    // The persisted copy of the same rows (after a reconnect) does not duplicate them.
    p.handleBridgeMessage({
      'type': 'history',
      'session_id': 'S-B',
      'snapshots': [rec('S-B', 1)['contract'], rec('S-B', 51)['contract'], rec('S-B', 101)['contract']],
    });
    expect(p.sessionHistory.length, 3);
  });

  test('alert records are persisted history rows and the active alert flows through', () {
    p.handleBridgeMessage({'type': 'telemetry', 'data': rec('S-B', 1, ts: 0.1)});
    p.handleBridgeMessage({
      'type': 'telemetry',
      'data': rec('S-B', 2,
          ts: 0.2, rate: null, status: 'no_estimate', alertActive: true,
          alerts: [event('S-B', 'S-B:apnea:54.57')], snapshot: true),
    });
    expect(p.sessionHistory.length, 1);
    expect(p.sessionHistory.single.vitals?.respirationRate, isNull);
    expect(p.data?.alert?.isActive, isTrue);
  });

  test('session_end marks the replay finished with its reason', () {
    p.handleBridgeMessage({
      'type': 'session_end',
      'data': {'session_id': 'S-B', 'end_reason': 'error', 'error': 'input video not found: x.mp4'},
    });
    expect(p.signalStatus, 'ended');
    expect(p.sessionEndReason, 'error');
    expect(p.sessionError, contains('not found'));
  });

  test('reconnecting to an ended session shows it as ended', () {
    p.handleBridgeMessage({
      'type': 'snapshot',
      'data': {
        'session': {'session_id': 'S-B', 'clip_id': 'x', 'end_reason': 'completed'},
        'history': [rec('S-B', 1), rec('S-B', 2)],
        'alerts': [],
      },
    });
    expect(p.signalStatus, 'ended');
    expect(p.data, isNotNull);
  });
}
