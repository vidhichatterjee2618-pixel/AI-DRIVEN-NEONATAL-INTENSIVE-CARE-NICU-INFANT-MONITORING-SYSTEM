"""Telemetry contract v2: one record shape for the bridge, the Flutter app and both 3D viewers.

This module is an *adapter*. It does not change any estimate; it takes the
per-frame :class:`vision.pipeline.FrameResult` and writes:

* the existing schema-v1 record (``FrameResult.to_dict()``), unchanged, plus
* session/timing/status fields every consumer needs to agree on, plus
* a ``contract`` block in the shape the Flutter ``MonitoringModel`` and the
  3D module's ``JSONParser`` already parse (``pose`` / ``vitals`` / ``alert``).

Rules enforced here (see ``docs`` in README "Telemetry contract v2"):

* ``respiration_rate`` is ``null`` whenever there is no valid estimate.
  It is never ``0`` because a signal is missing.
* ``status`` says *why* there is no estimate: ``warming_up``, ``no_estimate``,
  ``tracking_lost``, ``invalid_input``; ``ended`` is sent in ``session_end``.
* Landmarks are MediaPipe Pose names (index table below), normalised image
  coordinates: x to the right, y downward, origin top-left, z relative depth.
"""

from __future__ import annotations

import math
from typing import Any

CONTRACT_VERSION = 2

STATUS_OK = "ok"
STATUS_WARMING_UP = "warming_up"
STATUS_NO_ESTIMATE = "no_estimate"
STATUS_TRACKING_LOST = "tracking_lost"
STATUS_INVALID_INPUT = "invalid_input"
STATUS_ENDED = "ended"
STATUSES = (
    STATUS_OK,
    STATUS_WARMING_UP,
    STATUS_NO_ESTIMATE,
    STATUS_TRACKING_LOST,
    STATUS_INVALID_INPUT,
    STATUS_ENDED,
)

TRACKING_POSE = "pose"
TRACKING_FALLBACK = "fallback_roi"
TRACKING_LOST = "lost"

#: Landmark name -> MediaPipe Pose landmark index (the 19 written to telemetry).
LANDMARK_IDS: dict[str, int] = {
    "nose": 0,
    "left_eye": 2,
    "right_eye": 5,
    "left_ear": 7,
    "right_ear": 8,
    "mouth_left": 9,
    "mouth_right": 10,
    "left_shoulder": 11,
    "right_shoulder": 12,
    "left_elbow": 13,
    "right_elbow": 14,
    "left_wrist": 15,
    "right_wrist": 16,
    "left_hip": 23,
    "right_hip": 24,
    "left_knee": 25,
    "right_knee": 26,
    "left_ankle": 27,
    "right_ankle": 28,
}

COORDINATES = "normalized_image_xy_down_origin_top_left"

# Pipeline posture labels -> the orientation vocabulary of the 3D JSONParser /
# Flutter PoseModel. "lateral" (side not determined) has no roll the viewer
# can draw honestly, so it maps to "unknown" and the raw label is kept.
_ORIENTATION = {
    "supine": "supine",
    "prone": "prone",
    "left_lateral": "left lateral",
    "right_lateral": "right lateral",
    "lateral": "unknown",
    "unknown": "unknown",
}


def orientation_label(posture: str | None) -> str | None:
    if posture is None:
        return None
    return _ORIENTATION.get(str(posture), "unknown")


def _finite_or_none(value: Any, digits: int = 2) -> float | None:
    if value is None:
        return None
    try:
        out = float(value)
    except (TypeError, ValueError):
        return None
    return round(out, digits) if math.isfinite(out) else None


def derive_status(rate_bpm: float | None, tracking_state: str, motion_valid: bool, signal_age_s: float, warmup_s: float) -> str:
    """One status per record. Order matters: input/tracking problems win."""
    if not motion_valid:
        return STATUS_INVALID_INPUT
    if tracking_state == TRACKING_LOST:
        return STATUS_TRACKING_LOST
    if rate_bpm is not None:
        return STATUS_OK
    if signal_age_s < warmup_s:
        return STATUS_WARMING_UP
    return STATUS_NO_ESTIMATE


def build_record(
    frame: Any,
    *,
    session: dict,
    seq: int,
    infant_id: str,
    active_alert: dict | None,
    contract_frame: dict | None = None,
) -> dict:
    """Return the v2 telemetry record for one analysed frame.

    ``frame`` is a ``FrameResult`` that also carries ``tracking_state``,
    ``motion_valid`` and ``signal_age_s`` (set by ``Pipeline.process``).
    """
    rec = frame.to_dict()
    resp = rec["respiration"]
    pose = rec["pose"]
    stress = rec["stress"]

    tracking_state = getattr(frame, "tracking_state", TRACKING_FALLBACK)
    motion_valid = bool(getattr(frame, "motion_valid", True))
    signal_age = float(getattr(frame, "signal_age_s", 0.0))
    warmup_s = float(getattr(frame, "warmup_s", 8.0))

    rate = resp.get("rate_bpm")
    status = derive_status(rate, tracking_state, motion_valid, signal_age, warmup_s)
    if status in (STATUS_INVALID_INPUT, STATUS_TRACKING_LOST):
        # Belt and braces: never pass a rate through for an invalid signal.
        resp["rate_bpm"] = None
        rate = None

    source_ts = float(rec["monotonic"])
    rec.update(
        {
            "contract_version": CONTRACT_VERSION,
            "session_id": session["session_id"],
            "seq": int(seq),
            "test": bool(session.get("test", False)),
            "source_ts_s": round(source_ts, 3),
            "wall_ts": rec["timestamp"],
            "status": status,
            "tracking": {
                "state": tracking_state,
                "pose_detected": bool(pose.get("detected")),
                "pose_stale": bool(pose.get("stale", False)),
                "roi_mode": rec.get("roi_mode"),
            },
            "signal_quality": {
                "motion_valid": motion_valid,
                "confidence": resp.get("confidence", 0.0),
                "signal_age_s": round(signal_age, 2),
            },
            "anomaly": {
                "score": stress.get("score"),
                "band": stress.get("band"),
                "apnea": bool(stress.get("apnea")),
                "active_event_id": active_alert.get("event_id") if active_alert else None,
            },
        }
    )

    # Contract block: Flutter MonitoringModel + 3D JSONParser shape.
    pose_block = (contract_frame or {}).get("pose", {}) if contract_frame else {}
    vitals_block = (contract_frame or {}).get("vitals", {}) if contract_frame else {}
    detected = bool(pose.get("detected"))
    stress_score = stress.get("score")
    rec["contract"] = {
        "contract_version": CONTRACT_VERSION,
        "infant_id": infant_id,
        "session_id": session["session_id"],
        "seq": int(seq),
        "status": status,
        "test": bool(session.get("test", False)),
        # Flutter MonitoringModel.timestamp: epoch seconds (int).
        "timestamp": int(rec["timestamp"]),
        "wall_ts": rec["timestamp"],
        "source_ts_s": round(source_ts, 3),
        "pose": {
            "shoulder_position": pose_block.get("shoulder_position") if detected else None,
            "hip_position": pose_block.get("hip_position") if detected else None,
            "orientation": orientation_label(pose.get("posture")) if detected else None,
            "posture_label": pose.get("posture") if detected else None,
            "tracking_state": tracking_state,
            "landmarks": pose.get("landmarks") if detected else {},
            "coordinates": COORDINATES,
        },
        "vitals": {
            "respiration_rate": _finite_or_none(rate, 1),
            "respiration_confidence": _finite_or_none(resp.get("confidence"), 3),
            # 0-100 scale, as Flutter (AppConstants) and the 3D heatmap expect.
            "stress_score": None if stress_score is None else round(float(stress_score) * 100.0, 1),
            "stress_band": stress.get("band"),
            "posture": vitals_block.get("posture"),
            "movement_status": vitals_block.get("movement_status"),
            "anomaly_detected": bool(stress.get("apnea")) or bool(active_alert),
        },
        "alert": {
            "is_active": bool(active_alert),
            "severity": (active_alert or {}).get("severity", "normal"),
            "message": (active_alert or {}).get("message"),
            "event_id": (active_alert or {}).get("event_id"),
            "label": (active_alert or {}).get("label"),
        },
    }
    return rec


def validate_record(rec: dict) -> list[str]:
    """Return contract violations (empty list = valid). Used by tests and the bridge."""
    errors: list[str] = []
    for key in ("session_id", "seq", "source_ts_s", "status", "contract", "respiration", "tracking"):
        if key not in rec:
            errors.append(f"missing {key}")
    if errors:
        return errors
    if rec["status"] not in STATUSES:
        errors.append(f"bad status {rec['status']!r}")
    rate = rec["respiration"].get("rate_bpm")
    crate = rec["contract"]["vitals"].get("respiration_rate")
    if rate is not None and not (isinstance(rate, (int, float)) and rate > 0):
        errors.append(f"rate must be null or > 0, got {rate!r}")
    if (rate is None) != (crate is None):
        errors.append("contract respiration_rate disagrees with respiration.rate_bpm")
    if rec["status"] != STATUS_OK and rate is not None:
        errors.append(f"status {rec['status']} with a rate")
    if rec["status"] == STATUS_OK and rate is None:
        errors.append("status ok without a rate")
    if rec["contract"]["session_id"] != rec["session_id"]:
        errors.append("contract session_id mismatch")
    for name, xyz in (rec.get("pose", {}).get("landmarks") or {}).items():
        if name not in LANDMARK_IDS:
            errors.append(f"unknown landmark {name}")
        elif not all(isinstance(v, (int, float)) and math.isfinite(v) for v in xyz):
            errors.append(f"non-finite landmark {name}")
    return errors
