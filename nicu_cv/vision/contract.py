"""Pose/vitals contract block shared with the dashboard and the 3D view."""

from __future__ import annotations

CONTRACT_VERSION = 1

__all__ = ["CONTRACT_VERSION", "build_contract_frame"]


def build_contract_frame(frame, motion_history=None) -> dict:
    """Return the ``pose`` / ``vitals`` / ``meta`` block for one frame.

    ``motion_history`` is accepted for callers that keep one (the bridge passes
    it); the pose contract does not need it.
    """
    del motion_history
    return frame.pose_result.to_contract(frame.stress.posture_anomaly)
