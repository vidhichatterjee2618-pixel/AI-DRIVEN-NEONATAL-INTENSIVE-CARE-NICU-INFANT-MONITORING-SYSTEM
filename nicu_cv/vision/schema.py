"""Telemetry schema constants.

One JSON record per analysed frame. The dashboard reads the fields below; extra
fields are additive and ignored by the current UIs.
"""

from __future__ import annotations

SCHEMA_VERSION = 1

ALERT_SEVERITIES = ("info", "warning", "critical")

RECORD_KEYS = (
    "schema_version",
    "timestamp",
    "monotonic",
    "frame_index",
    "source",
    "fps",
    "roi",
    "roi_mode",
    "respiration",
    "pose",
    "stress",
    "alerts",
)
