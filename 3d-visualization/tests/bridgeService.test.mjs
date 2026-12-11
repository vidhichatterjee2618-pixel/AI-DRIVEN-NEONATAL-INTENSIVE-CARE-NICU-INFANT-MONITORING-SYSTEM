// Regression tests for the live bridge adapter (run: node --test tests/).
// Uses the real DataManager + JSONParser with stub avatar/indicators.
import test from 'node:test';
import assert from 'node:assert/strict';
import { BridgeService, contractToPacket } from '../src/bridgeService.js';
import { DataManager } from '../src/dataManager.js';

function harness() {
  const seen = { pose: [], rr: [], stress: [], resets: 0, results: [] };
  const poseMapper = { mapPose: (p) => seen.pose.push(p), reset() {} };
  const avatar = {
    setRespirationRate: (v) => seen.rr.push(v), setHeartRate() {}, setStressScore: (v) => seen.stress.push(v),
    reset: () => { seen.resets += 1; },
  };
  const indicators = { update: (r) => seen.results.push(r) };
  const dm = new DataManager({ poseMapper, avatar, indicators });
  return { dm, seen, svc: new BridgeService(dm, { url: 'ws://test' }) };
}

function rec(session, seq, { rate = 42.0, shoulders = [0.5, 0.37], hips = [0.5, 0.6], status = 'ok', wall = 1797000000 + seq } = {}) {
  return {
    session_id: session, seq, status, source_ts_s: seq / 10, wall_ts: wall,
    tracking: { state: shoulders ? 'pose' : 'lost' },
    contract: {
      session_id: session, seq, status, wall_ts: wall,
      pose: { shoulder_position: shoulders, hip_position: hips, orientation: shoulders ? 'right lateral' : null },
      vitals: { respiration_rate: rate, stress_score: 12.5, posture: 'normal', movement_status: 'normal' },
    },
  };
}

test('epoch seconds become ISO timestamps (not milliseconds)', () => {
  const p = contractToPacket(rec('S1', 1, { wall: 1797000000 }));
  assert.equal(p.timestamp, new Date(1797000000 * 1000).toISOString());
});

test('telemetry from an old session cannot overwrite the current one', () => {
  const { svc, seen } = harness();
  svc.handle({ type: 'session_start', data: { session_id: 'S2' } });
  assert.equal(svc.applyRecord(rec('S1', 5)), false);
  assert.equal(svc.applyRecord(rec('S2', 1)), true);
  assert.equal(svc.applyRecord(rec('S1', 99)), false);
  assert.deepEqual(seen.rr, [42.0]);
});

test('duplicate or replayed seq is ignored after reconnect', () => {
  const { svc, seen } = harness();
  svc.handle({ type: 'session_start', data: { session_id: 'S1' } });
  svc.applyRecord(rec('S1', 1));
  svc.applyRecord(rec('S1', 2));
  assert.equal(svc.applyRecord(rec('S1', 2)), false);
  assert.equal(seen.rr.length, 2);
});

test('a new session resets viewer state', () => {
  const { svc, seen } = harness();
  svc.handle({ type: 'session_start', data: { session_id: 'S1' } });
  svc.applyRecord(rec('S1', 50));
  svc.handle({ type: 'session_start', data: { session_id: 'S2' } });
  assert.equal(svc.lastSeq, 0);
  assert.ok(seen.resets >= 2);
  assert.equal(svc.applyRecord(rec('S2', 1)), true);
});

test('null respiration stays null (never 0) and missing landmarks are flagged stale', () => {
  const { svc, seen } = harness();
  svc.handle({ type: 'session_start', data: { session_id: 'S1' } });
  svc.applyRecord(rec('S1', 1));
  svc.applyRecord(rec('S1', 2, { rate: null, shoulders: null, hips: null, status: 'tracking_lost' }));
  assert.equal(seen.rr[1], null);
  const last = seen.results.at(-1);
  assert.equal(last.data.vitals.respiration_available, false);
  assert.equal(last.data.pose.isStale, true);
  assert.equal(last.data.pose.shoulderAvailable, false);
});

test('alerts are de-duplicated by event_id', () => {
  const { svc } = harness();
  svc.handle({ type: 'session_start', data: { session_id: 'S1' } });
  const a = { session_id: 'S1', event_id: 'S1:apnea:54.57', kind: 'apnea' };
  svc.handle({ type: 'alert', data: a });
  svc.handle({ type: 'alert', data: a });
  assert.equal(svc.alerts.size, 1);
});
