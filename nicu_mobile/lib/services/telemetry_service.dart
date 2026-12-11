import 'dart:async';
import 'dart:convert';
import 'dart:io';

/// Connection states shown on the dashboard.
enum BridgeConnection { idle, connecting, connected, disconnected }

/// WebSocket client for the NICU replay telemetry bridge (contract v2).
///
/// Uses `dart:io` [WebSocket], so no extra package is needed. It only moves
/// JSON messages; session rules live in `MonitoringProvider.handleBridgeMessage`.
///
/// Endpoint: `--dart-define=NICU_WS_URL=ws://10.0.2.2:8765` on the Android
/// emulator (10.0.2.2 is the host's loopback), or `ws://<laptop LAN IP>:8765`
/// on a phone on the same Wi-Fi.
class TelemetryService {
  TelemetryService(
    this.url, {
    Future<WebSocket> Function(String url)? connector,
    this.maxBackoff = const Duration(seconds: 10),
  }) : _connector = connector ?? WebSocket.connect;

  /// Value of `--dart-define=NICU_WS_URL=...`; empty means mock mode.
  static const String configuredUrl = String.fromEnvironment('NICU_WS_URL');

  final String url;
  final Duration maxBackoff;
  final Future<WebSocket> Function(String url) _connector;

  void Function(Map<String, dynamic> message)? onMessage;
  void Function(BridgeConnection state, String? detail)? onConnection;

  WebSocket? _socket;
  StreamSubscription<dynamic>? _sub;
  Timer? _retry;
  Timer? _ping;
  Duration _backoff = const Duration(seconds: 1);
  bool _closed = false;
  BridgeConnection state = BridgeConnection.idle;

  void _set(BridgeConnection next, [String? detail]) {
    state = next;
    onConnection?.call(next, detail);
  }

  Future<void> start() async {
    _closed = false;
    await _connect();
  }

  Future<void> _connect() async {
    if (_closed) return;
    _set(BridgeConnection.connecting, url);
    try {
      final socket = await _connector(url).timeout(const Duration(seconds: 5));
      if (_closed) {
        await socket.close();
        return;
      }
      _socket = socket;
      _backoff = const Duration(seconds: 1);
      _set(BridgeConnection.connected, url);
      _ping?.cancel();
      _ping = Timer.periodic(const Duration(seconds: 15), (_) => send({'type': 'ping'}));
      _sub = socket.listen(
        _onData,
        onDone: _onDropped,
        onError: (_) => _onDropped(),
        cancelOnError: true,
      );
    } catch (e) {
      _set(BridgeConnection.disconnected, 'connect failed: $e');
      _scheduleRetry();
    }
  }

  void _onData(dynamic raw) {
    if (raw is! String) return;
    try {
      final decoded = jsonDecode(raw);
      if (decoded is Map) {
        onMessage?.call(Map<String, dynamic>.from(decoded));
      }
    } catch (_) {
      // Malformed frame: ignored, the next valid record resyncs.
    }
  }

  void _onDropped() {
    _ping?.cancel();
    _socket = null;
    if (_closed) return;
    _set(BridgeConnection.disconnected, 'connection lost, retrying');
    _scheduleRetry();
  }

  void _scheduleRetry() {
    if (_closed) return;
    _retry?.cancel();
    final wait = _backoff;
    _retry = Timer(wait, _connect);
    final next = _backoff * 2;
    _backoff = next > maxBackoff ? maxBackoff : next;
  }

  void send(Map<String, dynamic> message) {
    final socket = _socket;
    if (socket == null) return;
    try {
      socket.add(jsonEncode(message));
    } catch (_) {}
  }

  /// Drop the current socket (used by tests and the "reconnect" action).
  Future<void> dropConnection() async {
    await _socket?.close();
  }

  Future<void> dispose() async {
    _closed = true;
    _retry?.cancel();
    _ping?.cancel();
    await _sub?.cancel();
    await _socket?.close();
    _socket = null;
    _set(BridgeConnection.idle);
  }
}
