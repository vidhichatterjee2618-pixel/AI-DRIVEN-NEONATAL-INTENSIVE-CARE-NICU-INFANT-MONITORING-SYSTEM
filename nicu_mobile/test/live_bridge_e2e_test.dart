// End-to-end: real TelemetryService + MonitoringProvider against a running
// replay bridge. Skipped unless NICU_E2E_WS_URL is set, e.g.
//   NICU_E2E_WS_URL=ws://127.0.0.1:8765 flutter test test/live_bridge_e2e_test.dart
import 'dart:convert';
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:nicu_mobile/providers/monitoring_provider.dart';
import 'package:nicu_mobile/services/telemetry_service.dart';

final String? _url = Platform.environment['NICU_E2E_WS_URL'];
final String? _report = Platform.environment['NICU_E2E_REPORT'];

Future<void> waitFor(bool Function() cond, Duration timeout, String what) async {
  final end = DateTime.now().add(timeout);
  while (!cond()) {
    if (DateTime.now().isAfter(end)) fail('timed out waiting for $what');
    await Future<void>.delayed(const Duration(milliseconds: 100));
  }
}

void main() {
  test('Flutter provider follows the live replay, alert, reconnect', () async {
    final service = TelemetryService(_url!);
    final provider = MonitoringProvider();
    final statuses = <String>{};
    final samples = <Map<String, dynamic>>[];
    provider.addListener(() {
      final s = provider.signalStatus;
      if (s != null) statuses.add(s);
      final d = provider.data;
      if (d != null && provider.lastSeq % 10 == 0 && samples.length < 5000 &&
          (samples.isEmpty || samples.last['seq'] != provider.lastSeq)) {
        samples.add({
          'seq': provider.lastSeq,
          'session_id': provider.sessionId,
          'source_ts_s': provider.sourceTimestamp,
          'status': provider.signalStatus,
          'respiration_rate': d.vitals?.respirationRate,
          'stress_score': d.vitals?.stressScore,
          'orientation': d.pose?.orientation,
          'alert_active': d.alert?.isActive,
        });
      }
    });
    provider.attachTelemetry(service);

    await waitFor(() => provider.connection == BridgeConnection.connected,
        const Duration(seconds: 20), 'connection');
    await waitFor(() => provider.data != null, const Duration(seconds: 30), 'telemetry');
    final session = provider.sessionId;
    expect(session, isNotNull);

    // Optionally follow the replay to its end before testing reconnect.
    final follow = int.tryParse(Platform.environment['NICU_E2E_FOLLOW_SECONDS'] ?? '') ?? 0;
    if (follow > 0) {
      final end = DateTime.now().add(Duration(seconds: follow));
      while (provider.sessionEndReason == null && DateTime.now().isBefore(end)) {
        await Future<void>.delayed(const Duration(milliseconds: 200));
      }
    }

    final waitAlert = Platform.environment['NICU_E2E_EXPECT_ALERT'] == '1';
    if (waitAlert) {
      await waitFor(() => provider.liveEvents.isNotEmpty, const Duration(seconds: 240), 'alert');
      expect(provider.liveEvents.first.isTest, isTrue);
    }

    // Dropped connection: visible state change, then recovery without duplicates.
    final eventsBefore = provider.liveEvents.length;
    final ids = provider.liveEvents.map((e) => e.eventId).toSet();
    await service.dropConnection();
    await waitFor(() => provider.connection == BridgeConnection.disconnected,
        const Duration(seconds: 10), 'disconnect state');
    await waitFor(() => provider.connection == BridgeConnection.connected,
        const Duration(seconds: 20), 'reconnect');
    await waitFor(() => provider.data != null, const Duration(seconds: 20), 'telemetry after reconnect');
    expect(provider.sessionId, session);
    expect(provider.liveEvents.length, eventsBefore);
    expect(provider.liveEvents.map((e) => e.eventId).toSet(), ids);

    final history = await provider.loadSessionHistory();
    final seqs = history.map((m) => m.timestamp).toList();
    expect(history, isNotEmpty);

    if (_report != null) {
      File(_report!).writeAsStringSync(const JsonEncoder.withIndent('  ').convert({
        'session_id': session,
        'clip_id': provider.clipId,
        'statuses_seen': statuses.toList(),
        'events': [for (final e in provider.liveEvents) {'event_id': e.eventId, 'label': e.isTest ? 'TEST' : null, 'message': e.message}],
        'history_snapshots': history.length,
        'history_timestamps_unique': seqs.toSet().length == seqs.length,
        'stale_dropped': provider.staleDropped,
        'session_end_reason': provider.sessionEndReason,
        'signal_status_after_reconnect': provider.signalStatus,
        'samples': samples,
      }));
    }
    provider.dispose();
  }, skip: _url == null ? 'set NICU_E2E_WS_URL to run against a live bridge' : false,
      timeout: const Timeout(Duration(minutes: 6)));
}
