/// One alert event from the replay bridge.
///
/// [eventId] is unique per logical alert (`<session>:<kind>:<start s>`), so a
/// reconnect or resync can never create a duplicate entry. Simulated cases
/// carry `label == 'TEST'`.
class LiveEvent {
  final String eventId;
  final String sessionId;
  final String kind;
  final String severity;
  final String message;
  final double? startedAt;
  final int? wallTs;
  final bool isTest;

  const LiveEvent({
    required this.eventId,
    required this.sessionId,
    required this.kind,
    required this.severity,
    required this.message,
    this.startedAt,
    this.wallTs,
    this.isTest = false,
  });

  static LiveEvent? fromJson(Map<String, dynamic> json) {
    final id = json['event_id'];
    final session = json['session_id'];
    if (id is! String || session is! String) return null;
    final wall = json['wall_ts'];
    final started = json['started_at'];
    return LiveEvent(
      eventId: id,
      sessionId: session,
      kind: json['kind'] is String ? json['kind'] as String : 'event',
      severity: json['severity'] is String ? json['severity'] as String : 'warning',
      message: json['message'] is String ? json['message'] as String : '',
      startedAt: started is num ? started.toDouble() : null,
      wallTs: wall is num ? wall.toInt() : null,
      isTest: json['test'] == true || json['label'] == 'TEST',
    );
  }

  /// Category used by the Alerts screen chips.
  String get category {
    if (kind == 'apnea') return 'Respiration';
    if (kind.startsWith('posture')) return 'Posture';
    return 'System';
  }
}
