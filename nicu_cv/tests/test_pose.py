"""Tests for pose tracking, keypoint stability and posture logic.

Run with:  python -m unittest discover -s tests -v

No MediaPipe/OpenCV needed: the MediaPipe adapter is exercised through a stubbed
landmarker, and everything else runs on plain landmark dicts.
"""

from __future__ import annotations

import json
import random
import sys
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from vision.pose import (  # noqa: E402
    LANDMARK_NAMES,
    OneEuroFilter,
    PoseConfig,
    PoseTracker,
)
from vision.posture import (  # noqa: E402
    PostureAnomalyDetector,
    PostureConfig,
    classify_posture,
)

BASE: dict[str, tuple[float, float, float]] = {
    "nose": (0.50, 0.22, 0.00),
    "left_eye": (0.47, 0.21, 0.01),
    "right_eye": (0.53, 0.21, 0.01),
    "left_ear": (0.45, 0.22, 0.00),
    "right_ear": (0.55, 0.22, 0.00),
    "mouth_left": (0.48, 0.25, 0.00),
    "mouth_right": (0.52, 0.25, 0.00),
    "left_shoulder": (0.40, 0.36, 0.00),
    "right_shoulder": (0.60, 0.36, 0.00),
    "left_elbow": (0.34, 0.48, 0.02),
    "right_elbow": (0.66, 0.48, 0.02),
    "left_wrist": (0.31, 0.58, 0.03),
    "right_wrist": (0.69, 0.58, 0.03),
    "left_hip": (0.42, 0.60, 0.00),
    "right_hip": (0.58, 0.60, 0.00),
    "left_knee": (0.40, 0.74, 0.01),
    "right_knee": (0.60, 0.74, 0.01),
    "left_ankle": (0.38, 0.87, 0.02),
    "right_ankle": (0.62, 0.87, 0.02),
}

FACE = ("nose", "left_eye", "right_eye", "left_ear", "right_ear", "mouth_left", "mouth_right")
TELEMETRY_KEYS = {
    "detected",
    "mean_visibility",
    "landmarks",
    "posture",
    "posture_score",
    "torso_angle_deg",
    "shoulder_width_norm",
    "jitter",
    "stability",
    "stale",
}


def pose_dict(**changes: tuple[float, float, float]) -> dict[str, list[float]]:
    out = {k: list(v) for k, v in BASE.items()}
    out.update({k: list(v) for k, v in changes.items()})
    return out


def vis_map(face: float = 0.95, body: float = 0.95) -> dict[str, float]:
    return {k: (face if k in FACE else body) for k in LANDMARK_NAMES}


def make_tracker(**overrides) -> PoseTracker:
    return PoseTracker(PoseConfig(**({"frame_stride": 1, **overrides})))


class SchemaTests(unittest.TestCase):
    def test_supine_telemetry_and_contract(self) -> None:
        tracker = make_tracker()
        result = tracker.update_landmarks(pose_dict(), 0.0, 0)

        self.assertTrue(result.detected)
        self.assertEqual(result.posture, "supine")
        self.assertGreater(result.posture_score, 0.5)
        self.assertGreater(result.stability, 0.5)

        tel = result.to_telemetry()
        self.assertEqual(set(tel), TELEMETRY_KEYS)
        self.assertEqual(set(tel["landmarks"]), set(LANDMARK_NAMES))
        self.assertIsInstance(tel["landmarks"]["nose"][0], float)
        json.dumps(tel, allow_nan=False)

        contract = result.to_contract()
        self.assertEqual(set(contract), {"pose", "vitals", "meta"})
        self.assertEqual(set(contract["pose"]), {"shoulder_position", "hip_position", "orientation"})
        self.assertEqual(set(contract["vitals"]), {"posture", "movement_status"})
        self.assertEqual(
            set(contract["meta"]),
            {"detected", "posture_score", "torso_angle_deg", "mean_visibility", "jitter", "frame_index"},
        )
        self.assertEqual(contract["pose"]["orientation"], "supine")
        self.assertEqual(contract["vitals"]["posture"], "normal")
        self.assertAlmostEqual(contract["pose"]["shoulder_position"][0], 0.5, places=2)
        json.dumps(contract, allow_nan=False)

    def test_not_detected_is_clean(self) -> None:
        tracker = make_tracker()
        result = tracker.update_landmarks({}, 0.0, 0)
        tel = result.to_telemetry()
        self.assertFalse(tel["detected"])
        self.assertEqual(tel["posture"], "unknown")
        self.assertEqual(tel["landmarks"], {})
        contract = result.to_contract()
        self.assertIsNone(contract["pose"]["orientation"])
        self.assertIsNone(contract["vitals"]["posture"])
        self.assertEqual(contract["meta"]["detected"], 0.0)
        json.dumps(tel, allow_nan=False)

    def test_nan_and_short_landmarks_do_not_crash(self) -> None:
        tracker = make_tracker()
        dirty = pose_dict()
        dirty["nose"] = [float("nan"), 0.2, 0.0]
        dirty["left_hip"] = [0.42]
        result = tracker.update_landmarks(dirty, 0.0, 0)
        # A NaN landmark is dropped, never rewritten to (0, 0, 0).
        nose = result.landmarks.get("nose")
        self.assertTrue(nose is None or nose[:2] != [0.0, 0.0])
        json.dumps(result.to_telemetry(), allow_nan=False)

    def test_classifier_thresholds(self) -> None:
        cfg = PostureConfig()
        self.assertEqual(
            classify_posture(detected=True, mean_visibility=0.9, face_visibility=0.9,
                             shoulder_tilt_deg=5.0, torso_angle_deg=2.0, cfg=cfg).posture,
            "supine",
        )
        self.assertEqual(
            classify_posture(detected=True, mean_visibility=0.9, face_visibility=0.1,
                             shoulder_tilt_deg=5.0, torso_angle_deg=2.0, cfg=cfg).posture,
            "prone",
        )
        self.assertEqual(
            classify_posture(detected=True, mean_visibility=0.9, face_visibility=0.9,
                             shoulder_tilt_deg=65.0, torso_angle_deg=2.0, cfg=cfg).posture,
            "lateral",
        )
        self.assertEqual(
            classify_posture(detected=False, mean_visibility=0.0, face_visibility=0.0,
                             shoulder_tilt_deg=None, torso_angle_deg=None, cfg=cfg).posture,
            "unknown",
        )


class ClassifierTests(unittest.TestCase):
    def test_occluded_face_is_prone(self) -> None:
        tracker = make_tracker()
        result = tracker.update_landmarks(pose_dict(), 0.0, 0, visibility=vis_map(face=0.05))
        self.assertTrue(result.detected)
        self.assertEqual(result.posture, "prone")
        self.assertGreater(result.posture_score, 0.5)

    def test_rolled_shoulders_is_lateral(self) -> None:
        tracker = make_tracker()
        # Roll the shoulder line to 60 deg and bring the left side nearer the camera.
        rolled = pose_dict(
            right_shoulder=(0.52, 0.66, 0.0),
            left_shoulder=(0.40, 0.33, -0.10),
        )
        result = tracker.update_landmarks(rolled, 0.0, 0)
        self.assertEqual(result.posture, "left_lateral")
        self.assertIsNotNone(result.shoulder_tilt_deg)
        self.assertGreaterEqual(result.shoulder_tilt_deg or 0.0, 40.0)

    def test_low_visibility_never_scores_high(self) -> None:
        decision = classify_posture(
            detected=True,
            mean_visibility=0.05,
            face_visibility=0.4,
            shoulder_tilt_deg=1.0,
            torso_angle_deg=1.0,
        )
        self.assertLess(decision.score, 0.6)


class StabilityTests(unittest.TestCase):
    def test_one_euro_reduces_jitter(self) -> None:
        rng = random.Random(7)
        f = OneEuroFilter(min_cutoff=1.2, beta=0.35)
        raw_steps, out_steps = [], []
        t = 0.0
        prev_raw = prev_out = None
        for _ in range(240):
            raw = 0.5 + rng.gauss(0.0, 0.002)
            out = f.filter(raw, t)
            if prev_raw is not None:
                raw_steps.append(abs(raw - prev_raw))
                out_steps.append(abs(out - prev_out))
            prev_raw, prev_out = raw, out
            t += 1 / 30
        self.assertGreater(sum(raw_steps) / len(raw_steps), 0.0)
        self.assertLess(sum(out_steps) / len(out_steps), 0.5 * (sum(raw_steps) / len(raw_steps)))

    def test_one_euro_tracks_a_step_without_long_lag(self) -> None:
        f = OneEuroFilter(min_cutoff=1.2, beta=0.35)
        t = 0.0
        for _ in range(30):
            f.filter(0.5, t)
            t += 1 / 30
        for _ in range(11):  # 0.37 s
            out = f.filter(0.55, t)
            t += 1 / 30
        self.assertGreater(out, 0.545)  # >90 % of the step

    def test_tracker_output_is_smoother_than_input(self) -> None:
        rng = random.Random(3)
        tracker = make_tracker()
        prev_in = prev_out = None
        in_steps, out_steps = [], []
        for i in range(120):
            noisy = pose_dict()
            for name in ("left_shoulder", "right_shoulder", "left_hip", "right_hip", "nose"):
                x, y, z = BASE[name]
                noisy[name] = [x + rng.gauss(0.0, 0.0015), y + rng.gauss(0.0, 0.0015), z]
            res = tracker.update_landmarks(noisy, i / 30, i)
            point = res.landmarks.get("left_shoulder")
            if prev_in is not None and point is not None:
                in_steps.append(abs(noisy["left_shoulder"][0] - prev_in[0]))
                out_steps.append(abs(point[0] - prev_out[0]))
            prev_in, prev_out = noisy["left_shoulder"], point
        self.assertTrue(in_steps)
        self.assertLess(sum(out_steps) / len(out_steps), 0.5 * (sum(in_steps) / len(in_steps)))
        self.assertEqual(res.posture, "supine")
        self.assertGreater(res.stability, 0.55)

    def test_single_glitch_frame_is_rejected(self) -> None:
        tracker = make_tracker()
        t = 0.0
        for i in range(10):
            res = tracker.update_landmarks(pose_dict(), t, i)
            t += 1 / 30
        before = list(res.landmarks["left_shoulder"])
        spike = {k: (v[0] + 0.25, v[1], v[2]) for k, v in BASE.items()}
        res = tracker.update_landmarks(spike, t, 10)
        self.assertGreaterEqual(res.rejected_frames, 1)
        self.assertEqual(res.posture, "supine")
        self.assertAlmostEqual(res.landmarks["left_shoulder"][0], before[0], places=3)

    def test_dropout_is_reported_after_hold(self) -> None:
        tracker = make_tracker(max_hold_s=1.0)
        self.assertTrue(tracker.update_landmarks(pose_dict(), 0.0, 0).detected)
        held = tracker.update_landmarks({}, 0.4, 1)
        self.assertFalse(held.detected)  # empty input is never a detection
        late = tracker.update_landmarks({}, 2.0, 2)
        self.assertFalse(late.detected)
        self.assertEqual(late.to_telemetry()["posture"], "unknown")

    def test_reset_clears_state(self) -> None:
        tracker = make_tracker()
        tracker.update_landmarks(pose_dict(), 0.0, 0)
        tracker.reset()
        res = tracker.update_landmarks(pose_dict(), 1.0, 0)
        self.assertTrue(res.detected)
        self.assertEqual(res.jitter, 0.0)  # no previous frame to compare with


class AnomalyTests(unittest.TestCase):
    def setUp(self) -> None:
        self.det = PostureAnomalyDetector()

    def feed(self, t: float, posture: str = "supine", *, face: float = 0.9, detected: bool = True,
             stability: float = 0.9, score: float = 0.9, jitter: float = 0.002):
        return self.det.update(
            t, posture=posture, score=score, stability=stability,
            face_visibility=face, detected=detected, jitter=jitter,
        )

    def test_prone_with_face_hidden_needs_duration(self) -> None:
        t = 0.0
        while t < 7.9:
            out = self.feed(t, "prone", face=0.1)
            self.assertFalse(out.flags["prone_face_occluded"], f"early flag at {t}")
            t += 0.2
        out = self.feed(8.0, "prone", face=0.1)
        self.assertTrue(out.flags["prone_face_occluded"])
        self.assertTrue(out.irregular)
        self.assertTrue(out.onset)
        self.assertEqual(out.component, 1.0)
        self.assertEqual(out.severity, "critical")

    def test_prone_with_visible_face_is_not_flagged(self) -> None:
        for i in range(80):
            out = self.feed(i * 0.2, "prone", face=0.9)
        self.assertFalse(out.flags["prone_face_occluded"])
        self.assertFalse(out.irregular)
        self.assertEqual(out.component, 0.0)

    def test_flag_clears_after_exit_time(self) -> None:
        t = 0.0
        while t <= 10.0:
            self.feed(t, "prone", face=0.1)
            t += 0.2
        self.assertTrue(self.feed(t, "supine").flags["prone_face_occluded"])
        out = self.feed(t + 3.2, "supine")
        self.assertFalse(out.flags["prone_face_occluded"])
        self.assertFalse(out.irregular)

    def test_reentry_keeps_the_flag_until_a_full_exit(self) -> None:
        # Regression: an old exit timer must not clear a flag right after re-entry.
        t = 0.0
        while t <= 10.0:
            self.feed(t, "prone", face=0.1)
            t += 1.0
        self.assertTrue(self.feed(t, "prone", face=0.1).flags["prone_face_occluded"])
        t = 11.0
        while t <= 15.0:
            out = self.feed(t, "supine")
            t += 1.0
        self.assertFalse(out.flags["prone_face_occluded"])
        t = 16.0
        while t <= 24.0:
            out = self.feed(t, "prone", face=0.1)
            t += 1.0
        self.assertTrue(out.flags["prone_face_occluded"])
        self.assertTrue(self.feed(25.0, "supine").flags["prone_face_occluded"])
        self.assertFalse(self.feed(29.0, "supine").flags["prone_face_occluded"])

    def test_single_bad_frame_does_not_raise_flag(self) -> None:
        self.feed(0.0)
        out = self.feed(0.2, "prone", face=0.1)
        self.assertFalse(out.flags["prone_face_occluded"])
        out = self.feed(0.4)
        self.assertFalse(out.flags["prone_face_occluded"])

    def test_cooldown_suppresses_repeated_onset(self) -> None:
        t = 0.0
        while t <= 12.0:
            self.feed(t, "prone", face=0.1)
            t += 0.2
        onsets = 0
        while t <= 17.0:
            self.feed(t, "supine")
            t += 0.2
        while t <= 27.0:
            out = self.feed(t, "prone", face=0.1)
            if out.onset:
                onsets += 1
            t += 0.2
        self.assertTrue(out.flags["prone_face_occluded"])
        self.assertEqual(onsets, 0)  # within the 30 s cooldown

    def test_restlessness_needs_changes_in_window(self) -> None:
        t = 0.0
        # 4 postures = 3 changes: below the threshold of 4 changes / 60 s.
        order = ["supine", "left_lateral", "supine", "right_lateral"]
        for i, posture in enumerate(order):
            t = i * 2.0
            out = self.feed(t, posture)
        self.assertFalse(out.flags["posture_restless"])
        out = self.feed(t + 2.0, "supine")
        self.assertTrue(out.flags["posture_restless"])
        self.assertTrue(out.irregular)
        self.assertEqual(out.severity, "warning")

    def test_long_change_history_is_kept_for_the_long_window(self) -> None:
        # 3 changes early, then quiet: the short movement window must not erase
        # the long unrest window's history.
        t = 0.0
        for p in ("supine", "left_lateral", "supine", "right_lateral"):
            self.feed(t, p)
            t += 1.0
        for _ in range(100):
            self.feed(t, "right_lateral")
            t += 0.5
        out = self.feed(t, "supine")  # 4th change, ~51 s after the first
        self.assertTrue(out.flags["posture_restless"])

    def test_quality_flags_are_not_clinical(self) -> None:
        out = None
        for i in range(80):
            out = self.feed(i * 0.2, detected=False, posture="unknown", face=0.0, stability=0.0, score=0.0)
        assert out is not None
        self.assertTrue(out.flags["pose_lost"])
        self.assertFalse(out.irregular)
        self.assertEqual(out.component, 0.0)
        self.assertGreater(out.quality_component, 0.0)

    def test_unstable_keypoints_are_quality_only(self) -> None:
        out = None
        for i in range(50):
            out = self.feed(i * 0.2, stability=0.1)
        assert out is not None
        self.assertTrue(out.flags["tracking_unstable"])
        self.assertFalse(out.irregular)

    def test_movement_status(self) -> None:
        self.assertEqual(self.feed(0.0).movement_status, "normal")
        self.feed(1.0, "left_lateral")
        self.assertEqual(self.feed(2.0, "supine").movement_status, "elevated")
        self.assertEqual(self.feed(3.0, "supine", jitter=0.05).movement_status, "elevated")
        self.assertEqual(self.feed(4.0, "supine", detected=False).movement_status, "normal")

    def test_out_of_order_timestamps_are_monotonic(self) -> None:
        self.feed(5.0)
        out = self.feed(4.0)
        self.assertFalse(out.irregular)  # must not go back in time or raise
        json.dumps(out.to_dict(), allow_nan=False)

    def test_low_confidence_posture_does_not_count_as_change(self) -> None:
        self.feed(0.0, "supine")
        for i in range(10):
            out = self.feed(1.0 + i * 0.5, "left_lateral", score=0.2)
        self.assertFalse(out.flags["posture_restless"])


class BackendTests(unittest.TestCase):
    def test_missing_model_is_safe(self) -> None:
        tracker = PoseTracker(PoseConfig(model_path="/definitely/not/a/model.task", frame_stride=1))
        self.assertEqual(tracker.backend, "unavailable")
        self.assertIn("model", (tracker.error or "").lower())
        # An explicit bad path is reported as-is; it must not fall back silently.
        self.assertIn("/definitely/not/a/model.task", tracker.error or "")
        res = tracker.update(None, 0.0, 0)
        self.assertFalse(res.detected)
        json.dumps(res.to_telemetry(), allow_nan=False)

    def test_stub_mediapipe_adapter(self) -> None:
        try:
            import numpy as np
        except ImportError:  # pragma: no cover
            self.skipTest("numpy not installed")

        from vision import pose as pose_mod

        calls: list[int] = []

        def fake_landmarker(_cfg, _path):  # noqa: ANN001
            class Stub:
                def detect_for_video(self, _image, ts_ms):  # noqa: ANN001
                    calls.append(ts_ms)
                    landmarks = [types.SimpleNamespace(x=0.5, y=0.5, z=0.0, visibility=0.99, presence=0.99) for _ in range(33)]
                    for name, index in pose_mod._MEDIAPIPE_INDEX.items():
                        x, y, z = BASE[name]
                        landmarks[index] = types.SimpleNamespace(x=x, y=y, z=z, visibility=0.95, presence=0.95)
                    return types.SimpleNamespace(pose_landmarks=[landmarks])

            return Stub()

        shapes: list[tuple[int, ...]] = []

        class StubTracker(PoseTracker):
            def _make_image(self, arr):  # noqa: ANN001
                shapes.append(tuple(arr.shape))
                return arr

        original = pose_mod._build_mediapipe_landmarker
        pose_mod._build_mediapipe_landmarker = fake_landmarker
        try:
            tracker = StubTracker(PoseConfig(model_path=str(ROOT / "requirements.txt"), frame_stride=3))
            self.assertEqual(tracker.backend, "mediapipe")
            frame = np.zeros((48, 64, 3), dtype=np.uint8)
            first = tracker.update(frame, 0.0, 0)
            self.assertTrue(first.detected)
            self.assertEqual(first.posture, "supine")
            # Throttling: stride 3 -> one detector call per 3 frames.
            for i in range(1, 9):
                tracker.update(frame, i / 30, i)
            self.assertEqual(len(calls), 3)
            self.assertEqual(calls, sorted(set(calls)))  # strictly increasing
            # Repeated timestamps must still produce increasing ms.
            tracker.update(frame, 0.5, 9)
            self.assertEqual(len(set(calls)), len(calls))
            self.assertGreater(tracker.update(frame, 0.5, 9).stability, 0.0)
            # An RGBA frame is reduced to 3 channels before it reaches MediaPipe.
            tracker.update(np.zeros((48, 64, 4), dtype=np.uint8), 0.6, 10)
            self.assertEqual(shapes[-1], (48, 64, 3))
        finally:
            pose_mod._build_mediapipe_landmarker = original

    def test_bad_frame_does_not_raise(self) -> None:
        try:
            import numpy as np
        except ImportError:  # pragma: no cover
            self.skipTest("numpy not installed")
        from vision import pose as pose_mod

        original = pose_mod._build_mediapipe_landmarker
        pose_mod._build_mediapipe_landmarker = lambda cfg, path: types.SimpleNamespace(
            detect_for_video=lambda image, ts: types.SimpleNamespace(pose_landmarks=[])
        )
        try:
            tracker = PoseTracker(PoseConfig(model_path=str(ROOT / "requirements.txt"), frame_stride=1))
            for bad in (None, "text", np.zeros((2, 2, 3), dtype=np.uint8), np.zeros((20, 20, 1), dtype=np.uint8)):
                res = tracker.update(bad, 0.0, 0)
                self.assertFalse(res.detected)
        finally:
            pose_mod._build_mediapipe_landmarker = original


class RobustnessTests(unittest.TestCase):
    def test_config_from_namespace(self) -> None:
        ns = types.SimpleNamespace(
            model_path=None,
            frame_stride=2,
            max_hold_s=2.5,
            unknown_field=1,
            posture=PostureConfig(face_occluded=0.5),
        )
        tracker = PoseTracker(ns)
        self.assertEqual(tracker.cfg.frame_stride, 2)
        self.assertEqual(tracker.cfg.max_hold_s, 2.5)
        self.assertEqual(tracker.cfg.posture.face_occluded, 0.5)
        self.assertEqual(PoseTracker(PoseConfig(), frame_stride=7).cfg.frame_stride, 7)
        self.assertEqual(PoseTracker({"posture": {"unrest_changes": 2}}).cfg.posture.unrest_changes, 2)

    def test_fuzz_landmarks_never_raise(self) -> None:
        rng = random.Random(11)
        junk = [None, "", "ab", b"xx", {}, {"0": 1, "1": 2}, [], [0.5], (0.1, 0.2),
                [float("nan"), 0.2, 0.0], [1e9, -1e9, 0.0], ["x", None, object()], [0.5, 0.5, 0.5, 9]]
        tracker = make_tracker()
        for i in range(400):
            data: dict[str, object] = {k: rng.choice(junk) for k in LANDMARK_NAMES}
            if rng.random() < 0.5:
                data[rng.choice(LANDMARK_NAMES)] = pose_dict()[rng.choice(LANDMARK_NAMES)]
            result = tracker.update_landmarks(data, i / 30, i)  # type: ignore[arg-type]
            json.dumps(result.to_telemetry(), allow_nan=False)
            json.dumps(result.to_contract(), allow_nan=False)
        self.assertGreater(tracker._rejected, 0)

    def test_fuzz_anomaly_never_raises(self) -> None:
        rng = random.Random(5)
        det = PostureAnomalyDetector()
        for i in range(600):
            out = det.update(
                rng.choice([-5.0, 0.0, i / 7, float("nan"), 1e9]),
                posture=rng.choice(["supine", "prone", "left_lateral", "junk", ""]),
                score=rng.choice([0.0, 0.5, 1.0, float("nan")]),
                stability=rng.choice([0.0, 0.5, 1.0, float("inf")]),
                face_visibility=rng.choice([0.0, 0.5, 1.0, float("nan")]),
                detected=rng.random() < 0.7,
                jitter=rng.choice([0.0, 0.01, float("nan")]),
            )
            json.dumps(out.to_dict(), allow_nan=False)
            self.assertTrue(0.0 <= out.component <= 1.0)
            self.assertIn(out.severity, ("info", "warning", "critical"))


class ReplayTests(unittest.TestCase):
    def test_mock_pose_jsonl_replay(self) -> None:
        path = ROOT / "mock_pose.jsonl"
        if not path.is_file():
            self.skipTest("mock_pose.jsonl not present")
        rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
        tracker = make_tracker()
        postures: dict[str, int] = {}
        for i, row in enumerate(rows):
            pose = row["pose"]
            res = tracker.update_landmarks(pose["landmarks"], row["monotonic"], row.get("frame_index", i))
            self.assertTrue(res.detected, f"frame {i} not detected")
            postures[res.posture] = postures.get(res.posture, 0) + 1
            tel = res.to_telemetry()
            self.assertEqual(set(tel), TELEMETRY_KEYS)
            json.dumps(tel, allow_nan=False)
        self.assertEqual(max(postures, key=postures.get), "supine")
        self.assertGreater(res.stability, 0.5)
        self.assertLess(res.jitter, 0.02)


if __name__ == "__main__":
    unittest.main(verbosity=2)
