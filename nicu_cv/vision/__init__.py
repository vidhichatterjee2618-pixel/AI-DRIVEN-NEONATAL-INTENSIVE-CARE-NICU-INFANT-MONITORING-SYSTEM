"""Computer-vision pipeline for the NICU infant monitor (academic prototype).

Import of this package must stay cheap and dependency-free: MediaPipe/OpenCV are
imported lazily by :mod:`vision.pose`, so the rest of the system (and the tests)
work on a machine without them.

Pose tracking / keypoint stability / posture logic live in:

* :mod:`vision.pose`     - MediaPipe PoseLandmarker adapter, keypoint stabilisation
* :mod:`vision.posture`  - posture classification and rule-based posture anomalies
"""

from __future__ import annotations

__all__ = ["pose", "posture"]

SCHEMA_VERSION = 1
