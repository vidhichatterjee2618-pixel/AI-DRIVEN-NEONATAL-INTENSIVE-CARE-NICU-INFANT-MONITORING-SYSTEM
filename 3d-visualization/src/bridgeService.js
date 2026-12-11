/**
 * bridgeService.js
 * Live adapter: NICU telemetry bridge (WebSocket, contract v2) -> DataManager.
 *
 * Sits beside firebaseService.js and feeds the same DataManager entry point
 * (processIncomingData) with the `contract` block of each telemetry record,
 * which already has the agreed pose/vitals shape this module validates.
 *
 * Session rules (shared with the Flutter app and the web dashboard):
 * - `session_start` or a new session in a snapshot resets the viewer state.
 * - telemetry whose session_id differs from the current session is dropped,
 *   so an old replay can never overwrite current telemetry.
 * - `seq` must increase inside a session (duplicates after reconnect ignored).
 * - a null respiration_rate is shown as unavailable with the backend's reason
 *   (warming up / no estimate / tracking lost), never as 0.
 *
 * Enabled with `?live=1` (ws://<page host>:8765) or `?ws=ws://host:port`.
 */

const STATUS_TEXT = {
  ok: 'Active Breathing',
  warming_up: 'Warming Up (no estimate yet)',
  no_estimate: 'No Estimate',
  tracking_lost: 'Tracking Lost',
  invalid_input: 'Invalid Input',
  ended: 'Replay Ended'
};

export function contractToPacket(rec) {
  const c = rec && rec.contract;
  if (!c) return null;
  // The parser's out-of-order guard uses Date(); epoch seconds are converted
  // explicitly so they are not misread as milliseconds.
  const wall = typeof c.wall_ts === 'number' ? c.wall_ts : rec.wall_ts;
  return {
    pose: c.pose,
    vitals: c.vitals,
    timestamp: typeof wall === 'number' ? new Date(wall * 1000).toISOString() : undefined,
    session_id: c.session_id,
    seq: c.seq,
    status: c.status
  };
}

export class BridgeService {
  constructor(dataManager, { url, onStatusChange } = {}) {
    this.dataManager = dataManager;
    this.url = url;
    this.onStatusChange = onStatusChange || null;
    this.sessionId = null;
    this.lastSeq = 0;
    this.lastRecord = null;
    this.ws = null;
    this.retryMs = 1000;
    this.stopped = false;
    this.alerts = new Map();
  }

  static urlFromLocation(loc = window.location) {
    const params = new URLSearchParams(loc.search);
    if (params.get('ws')) return params.get('ws');
    if (params.get('live') === '1') return `ws://${loc.hostname || '127.0.0.1'}:8765`;
    return null;
  }

  _status(state, detail) {
    if (this.onStatusChange) this.onStatusChange(state, detail, this);
  }

  connect() {
    this.stopped = false;
    let ws;
    try {
      ws = new WebSocket(this.url);
    } catch (err) {
      this._status('error', `bad url ${this.url}`);
      return;
    }
    this.ws = ws;
    this._status('connecting', this.url);
    ws.onopen = () => {
      this.retryMs = 1000;
      this._status('connected', this.url);
    };
    ws.onclose = () => {
      this._status('disconnected', `retrying in ${(this.retryMs / 1000).toFixed(0)}s`);
      if (!this.stopped) {
        setTimeout(() => this.connect(), this.retryMs);
        this.retryMs = Math.min(10000, this.retryMs * 2);
      }
    };
    ws.onerror = () => this._status('error', 'connection error');
    ws.onmessage = (evt) => {
      let msg;
      try {
        msg = JSON.parse(evt.data);
      } catch (_) {
        return;
      }
      this.handle(msg);
    };
  }

  disconnect() {
    this.stopped = true;
    if (this.ws) this.ws.close();
  }

  _resetFor(session) {
    this.sessionId = session ? session.session_id : null;
    this.lastSeq = 0;
    this.lastRecord = null;
    this.alerts.clear();
    this.dataManager.reset();
    this._status('session', session);
  }

  handle(msg) {
    const d = msg.data;
    switch (msg.type) {
      case 'snapshot':
        this._resetFor(d && d.session);
        if (d && d.latest) this.applyRecord(d.latest);
        for (const a of (d && d.alerts) || []) this.alerts.set(a.event_id, a);
        break;
      case 'session_start':
        this._resetFor(d);
        break;
      case 'session_end':
        if (d && d.session_id === this.sessionId) this._status('session_end', d);
        break;
      case 'telemetry':
        this.applyRecord(d);
        break;
      case 'alert':
        if (d && d.session_id === this.sessionId && d.event_id && !this.alerts.has(d.event_id)) {
          this.alerts.set(d.event_id, d);
          this._status('alert', d);
        }
        break;
      default:
        break;
    }
  }

  applyRecord(rec) {
    if (!rec) return false;
    if (rec.session_id && this.sessionId && rec.session_id !== this.sessionId) return false; // stale session
    if (rec.session_id && !this.sessionId) this.sessionId = rec.session_id;
    if (typeof rec.seq === 'number' && rec.seq <= this.lastSeq) return false; // duplicate / out of order
    this.lastSeq = rec.seq || this.lastSeq;
    const packet = contractToPacket(rec);
    if (!packet) return false;
    this.lastRecord = rec;
    this.dataManager.processIncomingData(packet);
    this._renderStatus(rec);
    this._status('telemetry', rec);
    return true;
  }

  _renderStatus(rec) {
    if (typeof document === 'undefined') return;
    const el = document.getElementById('status-respiration');
    const status = rec.status || 'ok';
    if (el && status !== 'ok') {
      el.textContent = STATUS_TEXT[status] || status;
      el.className = status === 'tracking_lost' || status === 'invalid_input'
        ? 'status-tag status-warning'
        : 'status-tag status-unavailable';
    }
    const track = document.getElementById('status-tracking');
    if (track && rec.tracking && rec.tracking.state === 'lost') {
      track.textContent = 'Tracking Lost - Landmarks Missing';
      track.className = 'status-tag status-warning';
    }
  }
}
