"""Smoke tests for the runtime pipeline (needs numpy, scipy and OpenCV)."""

from __future__ import annotations

import json
import math
import sys
import unittest
from importlib.util import find_spec
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

DEPS = all(find_spec(name) is not None for name in ("cv2", "numpy", "scipy"))

if DEPS:
    from vision.config import Config, RespirationConfig
    from vision.pipeline import Pipeline, VideoSource
    from vision.respiration import RespirationEstimator
    from vision.roi import ROIEstimator
    from vision.schema import RECORD_KEYS


class FakePose:
    detected = True
    shoulder_position = [0.40, 0.36]
    hip_position = [0.42, 0.60]
    shoulder_width_norm = 0.20


class FakeMissingPose:
    detected = False
    shoulder_position = None
    hip_position = None
    shoulder_width_norm = None


@unittest.skipUnless(DEPS, "numpy/scipy/OpenCV not installed")
class PipelineTests(unittest.TestCase):
    def test_roi_from_pose_and_fallback(self) -> None:
        roi, mode = ROIEstimator().update(FakePose(), (720, 960, 3))
        self.assertEqual(mode, "pose")
        self.assertGreater(roi.w, 24)
        self.assertLessEqual(roi.x + roi.w, 960)
        self.assertLessEqual(roi.y + roi.h, 720)

        roi, mode = ROIEstimator().update(FakeMissingPose(), (720, 960, 3))
        self.assertEqual(mode, "fallback")
        self.assertGreater(roi.area, 0)

    def test_respiration_rate_on_a_known_sine(self) -> None:
        est = RespirationEstimator(RespirationConfig())
        state = None
        for i in range(600):  # 20 s at 30 fps, 45 breaths/min
            state = est.update(i / 30.0, 0.001 * math.sin(2 * math.pi * 0.75 * i / 30.0))
        assert state is not None
        self.assertIsNotNone(state.rate_bpm)
        self.assertAlmostEqual(state.rate_bpm, 45.0, delta=1.5)
        self.assertGreater(state.confidence, 0.2)
        self.assertGreater(state.breaths_detected, 5)

    def test_quiet_signal_gives_no_rate(self) -> None:
        est = RespirationEstimator(RespirationConfig())
        for i in range(450):  # 15 s of breathing
            est.update(i / 30.0, 0.001 * math.sin(2 * math.pi * 0.75 * i / 30.0))
        state = None
        for i in range(450, 1200):  # 25 s of a quiet chest
            state = est.update(i / 30.0, 0.0)
        assert state is not None
        self.assertIsNone(state.rate_bpm)
        self.assertGreater(state.seconds_since_breath or 0.0, 20.0)

    def test_fixture_frames_end_to_end(self) -> None:
        video = ROOT / "data" / "synthetic_test.mp4"
        if not video.is_file():
            self.skipTest("synthetic fixture not present")
        cfg = Config()
        cfg.pose.frame_stride = 3
        pipe = Pipeline(cfg)
        try:
            source = VideoSource(str(video), "test", fps=30.0)
            frames = []
            for i, tf in enumerate(pipe.run(source)):
                frames.append(tf)
                if i >= 89:
                    break
        finally:
            pipe.close()
        self.assertEqual(len(frames), 90)
        rec = frames[-1].to_dict()
        self.assertEqual(tuple(rec), RECORD_KEYS)
        self.assertIn(rec["roi_mode"], ("fallback", "pose"))
        self.assertGreaterEqual(rec["roi"]["w"], 24)
        self.assertIsInstance(rec["alerts"], list)
        json.dumps(rec, allow_nan=False)
        self.assertGreater(frames[-1].monotonic, frames[0].monotonic)


if __name__ == "__main__":
    unittest.main(verbosity=2)
