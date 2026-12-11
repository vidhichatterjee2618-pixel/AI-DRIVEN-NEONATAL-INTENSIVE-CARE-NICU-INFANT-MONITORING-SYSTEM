"""Regression tests for the integration fixes (contract v2, sessions, gating).

Each test pins one integration failure found while wiring the producer to the
Flutter app and the 3D viewers:

* a missing / invalid signal was fed to the estimator as zero motion and could
  raise a "no breath" (apnea) alert                      -> signal gating
* old replay sessions could overwrite the current one    -> session guard
* alerts were re-sent on every reconnect snapshot         -> event ids + store
* the consumers expected vitals.respiration_rate / stress_score which the
  producer never sent                                     -> contract block
"""

from __future__ import annotations

import math
import sys
import tempfile
import unittest
from importlib.util import find_spec
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

DEPS = all(find_spec(n) is not None for n in ("cv2", "numpy", "scipy"))

if DEPS:
    import numpy as np

    from bridge.sessions import SessionInfo, SessionStore, event_id_for
    from vision.contract import build_contract_frame
    from vision.fixtures import MotionPause, parse_pause
    from vision.pipeline import Pipeline, SourceError, VideoSource
    from vision.pose import PoseResult
    from vision.telemetry import build_record, orientation_label, validate_record

FPS = 30.0


class StubMotion:
    """Replaces the optical-flow stage with a scripted chest-motion signal."""

    def __init__(self, script):
        self.script = script  # t -> (value, valid)
        self.t = 0.0
        self.last_valid = False

    def update(self, frame, roi):
        value, valid = self.script(self.t)
        self.last_valid = valid
        return value if valid else 0.0

    def reset(self):
        pass


class StubPose:
    """Pose stage stub: detected (with shoulders/hips) while script says so."""

    def __init__(self, detected_fn):
        self.detected_fn = detected_fn
        self.backend = "stub"

    def update_bgr(self, frame, t, idx):
        if self.detected_fn(t):
            return PoseResult(detected=True, posture="supine", posture_score=0.9,
                              shoulder_position=[0.5, 0.37], hip_position=[0.5, 0.6], shoulder_width_norm=0.2,
                              landmarks={"left_shoulder": [0.45, 0.37, 0.0]}, stability=0.9,
                              mean_visibility=0.9, face_visibility=0.9)
        return PoseResult(detected=False, stale=True)

    def reset(self):
        pass

    def close(self):
        pass


def breathing(t: float) -> float:
    return 0.002 * (1.0 + math.sin(2 * math.pi * 0.75 * t))  # 45 breaths/min


def run_script(seconds: float, motion_script, pose_fn=lambda t: False, fixture=None):
    pipe = Pipeline(motion_fixture=fixture)
    stub = StubMotion(motion_script)
    pipe.motion = stub
    pipe.pose = StubPose(pose_fn)
    frame = np.zeros((720, 960, 3), dtype=np.uint8)
    out = []
    session = {"session_id": "S-test", "test": fixture is not None}
    for i in range(int(seconds * FPS)):
        t = i / FPS
        stub.t = t
        tf = pipe.process(frame, t, i, "test", FPS)
        rec = build_record(tf, session=session, seq=i + 1, infant_id="NICU_001", active_alert=None,
                           contract_frame=build_contract_frame(tf))
        out.append((tf, rec))
    return out


@unittest.skipUnless(DEPS, "numpy/scipy/OpenCV not installed")
class SignalGatingTests(unittest.TestCase):
    def test_missing_signal_is_never_zero_and_never_a_pause_alert(self):
        # 15 s breathing, 25 s with no valid motion sample, 10 s breathing again.
        def script(t):
            if 15.0 <= t < 40.0:
                return float("nan"), False
            return breathing(t), True

        rows = run_script(50.0, script)
        alerts = [a for tf, _ in rows for a in tf.alerts]
        self.assertEqual([a for a in alerts if a.get("kind") == "apnea"], [], "gap raised an apnea alert")
        for tf, rec in rows:
            self.assertEqual(validate_record(rec), [], rec["seq"])
            self.assertNotEqual(rec["respiration"]["rate_bpm"], 0)
        gap_status = {rec["status"] for tf, rec in rows if 16.5 <= tf.monotonic < 40.0}
        self.assertEqual(gap_status, {"invalid_input"})
        self.assertTrue(all(rec["contract"]["vitals"]["respiration_rate"] is None
                            for tf, rec in rows if 16.5 <= tf.monotonic < 40.0))
        # After the gap the estimator warms up again instead of reporting a 25 s pause.
        after = [rec["status"] for tf, rec in rows if 40.0 <= tf.monotonic < 44.0]
        self.assertIn("warming_up", after)
        self.assertFalse(any(tf.stress.apnea for tf, _ in rows))

    def test_lost_tracking_is_explicit_and_not_a_pause(self):
        # Pose locks on, then is lost for 25 s: the fallback box is not trusted.
        rows = run_script(45.0, lambda t: (breathing(t) if t < 12 or t >= 37 else 1e-7, True),
                          pose_fn=lambda t: not (12.0 <= t < 37.0))
        lost = [rec for tf, rec in rows if 13.0 <= tf.monotonic < 37.0]
        self.assertTrue(lost)
        self.assertEqual({r["status"] for r in lost}, {"tracking_lost"})
        self.assertEqual({r["tracking"]["state"] for r in lost}, {"lost"})
        self.assertTrue(all(r["contract"]["pose"]["shoulder_position"] is None for r in lost))
        self.assertFalse(any(tf.stress.apnea for tf, _ in rows))
        self.assertEqual([a for tf, _ in rows for a in tf.alerts if a.get("kind") == "apnea"], [])

    def test_deterministic_pause_with_valid_tracking_raises_one_alert(self):
        # TEST fixture at the motion input: 30 s pause starting at 30 s.
        fixture = MotionPause(30.0, 30.0)
        rows = run_script(75.0, lambda t: (breathing(t), True), fixture=fixture)
        apnea = [a for tf, _ in rows for a in tf.alerts if a.get("kind") == "apnea"]
        self.assertEqual(len(apnea), 1, apnea)
        self.assertGreaterEqual(apnea[0]["started_at"], 50.0)
        self.assertLess(apnea[0]["started_at"], 53.0)
        during = {rec["status"] for tf, rec in rows if 36.0 <= tf.monotonic < 60.0}
        self.assertEqual(during, {"no_estimate"})
        self.assertTrue(all(rec["tracking"]["state"] == "fallback_roi" for _, rec in rows))
        # Breathing resumes and the estimate returns.
        self.assertEqual(rows[-1][1]["status"], "ok")

    def test_pause_spec_parsing(self):
        self.assertEqual(parse_pause("40:30"), MotionPause(40.0, 30.0))
        self.assertIsNone(parse_pause(None))
        with self.assertRaises(ValueError):
            parse_pause("forty")


@unittest.skipUnless(DEPS, "numpy/scipy/OpenCV not installed")
class ContractTests(unittest.TestCase):
    def test_contract_block_matches_consumers(self):
        rows = run_script(20.0, lambda t: (breathing(t), True), pose_fn=lambda t: True)
        tf, rec = rows[-1]
        c = rec["contract"]
        self.assertEqual(validate_record(rec), [])
        # Flutter MonitoringModel / 3D JSONParser keys.
        for k in ("infant_id", "timestamp", "vitals", "pose", "alert", "session_id", "seq", "source_ts_s"):
            self.assertIn(k, c)
        for k in ("respiration_rate", "stress_score", "posture", "movement_status", "anomaly_detected"):
            self.assertIn(k, c["vitals"])
        self.assertIsInstance(c["timestamp"], int)
        self.assertAlmostEqual(c["vitals"]["respiration_rate"], 45.0, delta=2.0)
        self.assertLessEqual(c["vitals"]["stress_score"], 100.0)
        self.assertEqual(c["pose"]["orientation"], "supine")
        self.assertAlmostEqual(c["source_ts_s"], tf.monotonic, places=3)

    def test_orientation_vocabulary(self):
        self.assertEqual(orientation_label("left_lateral"), "left lateral")
        self.assertEqual(orientation_label("right_lateral"), "right lateral")
        self.assertEqual(orientation_label("lateral"), "unknown")
        self.assertIsNone(orientation_label(None))


@unittest.skipUnless(DEPS, "numpy/scipy/OpenCV not installed")
class SourceTests(unittest.TestCase):
    def test_missing_file_fails_visibly(self):
        with self.assertRaises(SourceError) as ctx:
            list(VideoSource("/nonexistent/clip.mp4").frames())
        self.assertIn("not found", str(ctx.exception))

    def test_unreadable_file_fails_visibly(self):
        with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as fh:
            fh.write(b"this is not a video")
        with self.assertRaises(SourceError):
            list(VideoSource(fh.name).frames())


class SessionStoreTests(unittest.TestCase):
    def test_events_deduplicate_and_persist(self):
        with tempfile.TemporaryDirectory() as d:
            db = Path(d) / "h.sqlite3"
            store = SessionStore(db)
            info = SessionInfo("S-1", "replay", "clip", "clip.mp4", test=True)
            store.upsert_session(info)
            ev = {"event_id": event_id_for("S-1", "apnea", 54.567), "session_id": "S-1", "kind": "apnea",
                  "severity": "critical", "message": "TEST", "started_at": 54.57, "wall_ts": 1.0, "test": True,
                  "label": "TEST"}
            self.assertTrue(store.add_event(ev))
            self.assertFalse(store.add_event(dict(ev)))  # reconnect/resync
            store.close()
            again = SessionStore(db)  # restart
            self.assertEqual(len(again.events("S-1")), 1)
            self.assertEqual(again.sessions()[0]["session_id"], "S-1")
            again.close()

    def test_snapshots_are_periodic(self):
        store = SessionStore(":memory:", snapshot_every_s=5.0)
        stored = 0
        for i in range(300):  # 30 s at 10 Hz
            rec = {"session_id": "S-1", "seq": i + 1, "source_ts_s": i / 10.0, "wall_ts": 0.0, "status": "ok",
                   "contract": {"seq": i + 1}}
            stored += store.maybe_snapshot(rec)
        self.assertEqual(stored, 6)
        self.assertEqual(len(store.snapshots("S-1")), 6)


@unittest.skipUnless(DEPS and find_spec("websockets") is not None, "websockets not installed")
class BridgeGuardTests(unittest.TestCase):
    def test_old_session_cannot_overwrite_current(self):
        import server  # noqa: WPS433

        store = SessionStore(":memory:")
        bridge = server.Bridge(server.Config(), store)
        bridge.begin_session(SessionInfo("S-new", "replay", "clip", "clip.mp4"))
        old = {"session_id": "S-old", "seq": 999, "frame_index": 1, "source_ts_s": 1.0, "status": "ok",
               "respiration": {"rate_bpm": 40.0}, "stress": {"score": 0.1}, "contract": {}}
        bridge.ingest(old, [])
        self.assertEqual(bridge.stale_dropped, 1)
        self.assertIsNone(bridge.history.latest())


if __name__ == "__main__":
    unittest.main()
