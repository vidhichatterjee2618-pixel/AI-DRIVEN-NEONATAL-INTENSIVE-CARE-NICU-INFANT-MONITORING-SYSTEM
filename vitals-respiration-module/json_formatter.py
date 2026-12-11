"""
JSON output generation for integration with other team modules.

This module is responsible ONLY for formatting results into the agreed JSON
structure. It does not perform respiration estimation or signal processing.
Unavailable measurements are represented as null (None in Python).
"""

from typing import Optional, Dict, Any


def format_output(
    respiration_rate: Optional[float] = None,
    stress_score: Optional[float] = None,
    anomaly_detected: Optional[bool] = None,
) -> Dict[str, Any]:
    """
    Build the module output dictionary matching the agreed JSON structure.

    Parameters
    ----------
    respiration_rate : Optional[float]
        Estimated respiration rate in bpm, or None if unavailable.
    stress_score : Optional[float]
        Composite stress/anomaly score, or None if unavailable.
    anomaly_detected : Optional[bool]
        Whether an anomaly was detected, or None if unavailable.

    Returns
    -------
    Dict[str, Any]
        Dictionary ready to be serialized as JSON.
    """
    if anomaly_detected is None:
        is_active = False
        severity = "normal"
        message = None
    elif anomaly_detected:
        is_active = True
        severity = "elevated"
        message = "Anomaly detected"
    else:
        is_active = False
        severity = "normal"
        message = None

    return {
        "vitals": {
            "respiration_rate": respiration_rate,
            "stress_score": stress_score,
            "anomaly_detected": anomaly_detected,
        },
        "alert": {
            "is_active": is_active,
            "severity": severity,
            "message": message,
        },
    }


def to_json_string(data: Dict[str, Any]) -> str:
    """
    Serialize the output dictionary to a JSON-formatted string.

    Parameters
    ----------
    data : Dict[str, Any]
        Output dictionary from format_output().

    Returns
    -------
    str
        JSON-formatted string.
    """
    import json

    return json.dumps(data, indent=2, allow_nan=False)


def write_json_file(
    data: Dict[str, Any],
    file_path: str,
) -> None:
    """
    Write the output dictionary to a JSON file.

    Parameters
    ----------
    data : Dict[str, Any]
        Output dictionary from format_output().
    file_path : str
        Destination file path.
    """
    import json
    import os

    directory = os.path.dirname(os.path.abspath(file_path))
    if directory:
        os.makedirs(directory, exist_ok=True)

    with open(file_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, allow_nan=False)
