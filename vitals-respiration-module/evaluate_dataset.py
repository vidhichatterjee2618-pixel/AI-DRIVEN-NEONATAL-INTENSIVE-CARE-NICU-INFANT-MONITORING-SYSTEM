#!/usr/bin/env python3
"""
Standalone evaluation of respiration-rate predictions against the reference
values stored in the Stata metadata file.

This script does NOT modify and is NOT part of the video-processing pipeline.
It only reads:
  * the .dta metadata (reference respiratory_rate per video filename), and
  * JSON prediction files previously written by the pipeline.

Unavailable or invalid predictions are reported as missing and excluded from
the MAE. No measurement is fabricated and no clinical accuracy is claimed.
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd


BASE_DIR = Path(__file__).resolve().parent
DEFAULT_DTA_PATH = BASE_DIR / "data" / "Data Respiratory Rate Counting from Video Recording.dta"
DEFAULT_PREDICTIONS_DIR = BASE_DIR / "outputs"

REQUIRED_COLUMNS = ["filename", "respiratory_rate"]
OPTIONAL_CHILD_COLUMN = "child_id"

# Naming conventions accepted when looking for a prediction JSON for a video.
# The pipeline's explicit --output path is the most reliable; these are
# conveniences for batch evaluation.
PREDICTION_NAME_TEMPLATES = (
    "{stem}.json",
    "respiration_{stem}.json",
    "{stem}_respiration.json",
    "prediction_{stem}.json",
    "{stem}_output.json",
)


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description=(
            "Compare pipeline respiration-rate predictions with the reference "
            "rates in the Stata metadata. Missing predictions are reported "
            "safely and excluded from the MAE."
        )
    )
    parser.add_argument(
        "--dta",
        type=str,
        default=str(DEFAULT_DTA_PATH),
        help="Path to the Stata .dta metadata file.",
    )
    parser.add_argument(
        "--predictions-dir",
        type=str,
        default=str(DEFAULT_PREDICTIONS_DIR),
        help="Directory containing prediction JSON files.",
    )
    parser.add_argument(
        "--filename",
        type=str,
        default=None,
        help="Only evaluate this video filename (e.g. 100-4616).",
    )
    parser.add_argument(
        "--prediction-json",
        type=str,
        default=None,
        help=(
            "Explicit prediction JSON path. Use with --filename for a single "
            "video when the JSON is not named after the video."
        ),
    )
    return parser.parse_args()


def normalize_filename(value: Any) -> Optional[str]:
    """Normalize a .dta filename field to a comparison stem."""
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return None
    text = str(value).strip()
    if not text:
        return None
    # The dataset stores stems such as '100-4616'; tolerate common extensions.
    for suffix in (".mp4", ".MP4", ".json", ".avi", ".mov"):
        if text.endswith(suffix):
            text = text[: -len(suffix)]
    return text.strip() or None


def prediction_candidates(predictions_dir: Path, stem: str) -> List[Path]:
    """Return existing prediction JSON candidates for a video stem."""
    candidates: List[Path] = []
    for template in PREDICTION_NAME_TEMPLATES:
        path = predictions_dir / template.format(stem=stem)
        if path.is_file() and path not in candidates:
            candidates.append(path)
    return candidates


def read_respiration_rate_from_json(
    path: Path,
) -> Tuple[Optional[float], Optional[str]]:
    """
    Read and validate a prediction JSON file.

    Returns
    -------
    Tuple[Optional[float], Optional[str]]
        (rate, status). ``rate`` is a finite float on success. On failure
        ``rate`` is None and ``status`` explains why.
    """
    if not path.is_file():
        return None, "missing file"
    try:
        with path.open("r", encoding="utf-8") as handle:
            payload = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        return None, f"unreadable JSON ({type(exc).__name__})"

    if not isinstance(payload, dict):
        return None, "JSON root is not an object"
    vitals = payload.get("vitals")
    if not isinstance(vitals, dict):
        return None, "missing 'vitals' object"
    if "respiration_rate" not in vitals:
        return None, "missing respiration_rate"
    raw = vitals["respiration_rate"]
    if raw is None:
        return None, "null respiration_rate"
    if isinstance(raw, bool):
        return None, "invalid respiration_rate"
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return None, "invalid respiration_rate"
    if not math.isfinite(value):
        return None, "non-finite respiration_rate"
    return value, None


def load_metadata(dta_path: Path) -> pd.DataFrame:
    """Load and validate the Stata metadata file."""
    if not dta_path.is_file():
        raise FileNotFoundError(f"Metadata file not found: {dta_path}")
    frame = pd.read_stata(str(dta_path), convert_categoricals=False)
    missing = [column for column in REQUIRED_COLUMNS if column not in frame.columns]
    if missing:
        raise ValueError(f"Metadata is missing required columns: {missing}")
    return frame


def build_comparison_rows(
    metadata: pd.DataFrame,
    predictions_dir: Path,
    requested_filename: Optional[str],
    explicit_prediction: Optional[Path],
) -> List[Dict[str, Any]]:
    """Build one comparison record per metadata row."""
    rows: List[Dict[str, Any]] = []

    for _, record in metadata.iterrows():
        stem = normalize_filename(record.get("filename"))
        if stem is None:
            continue
        if requested_filename is not None and stem != requested_filename:
            continue

        raw_reference = record.get("respiratory_rate")
        try:
            reference = float(raw_reference)
        except (TypeError, ValueError):
            reference = float("nan")
        if not math.isfinite(reference):
            rows.append(
                {
                    "child_id": record.get(OPTIONAL_CHILD_COLUMN, ""),
                    "filename": stem,
                    "reference": None,
                    "prediction": None,
                    "abs_error": None,
                    "source": "-",
                    "status": "invalid reference rate",
                }
            )
            continue

        if explicit_prediction is not None:
            candidates = [explicit_prediction]
        else:
            candidates = prediction_candidates(predictions_dir, stem)

        if not candidates:
            rows.append(
                {
                    "child_id": record.get(OPTIONAL_CHILD_COLUMN, ""),
                    "filename": stem,
                    "reference": reference,
                    "prediction": None,
                    "abs_error": None,
                    "source": "-",
                    "status": "missing prediction JSON",
                }
            )
            continue

        prediction = None
        source = "-"
        status = None
        for path in candidates:
            prediction, status = read_respiration_rate_from_json(path)
            if prediction is not None:
                source = str(path)
                break

        abs_error = None if prediction is None else abs(prediction - reference)
        rows.append(
            {
                "child_id": record.get(OPTIONAL_CHILD_COLUMN, ""),
                "filename": stem,
                "reference": reference,
                "prediction": prediction,
                "abs_error": abs_error,
                "source": source if prediction is not None else "-",
                "status": status,
            }
        )

    return rows


def print_table(rows: List[Dict[str, Any]]) -> None:
    """Print a readable comparison table."""
    header = (
        f"{'ChildID':>8}  {'Filename':<14} {'Reference':>10} "
        f"{'Predicted':>10} {'AbsError':>10}  Status / source"
    )
    print(header)
    print("-" * len(header))

    def fmt(value: Optional[float]) -> str:
        return "-" if value is None else f"{value:.3f}"

    for row in rows:
        source = row["source"]
        if source != "-":
            try:
                source = Path(source).name
            except (TypeError, ValueError):
                source = str(source)
        status = row["status"] or source
        print(
            f"{str(row['child_id']):>8}  {row['filename']:<14} "
            f"{fmt(row['reference']):>10} {fmt(row['prediction']):>10} "
            f"{fmt(row['abs_error']):>10}  {status}"
        )


def print_summary(rows: List[Dict[str, Any]]) -> None:
    """Print counts and MAE over rows with usable predictions only."""
    evaluated = [row for row in rows if row["abs_error"] is not None]
    missing = [row for row in rows if row["abs_error"] is None]
    print("")
    print(f"Metadata rows evaluated      : {len(rows)}")
    print(f"Rows with usable prediction  : {len(evaluated)}")
    print(f"Rows without usable prediction: {len(missing)}")
    if evaluated:
        mae = sum(row["abs_error"] for row in evaluated) / len(evaluated)
        print(f"MAE (breaths/min)            : {mae:.3f}")
    else:
        print("MAE (breaths/min)            : unavailable (no usable predictions)")
    print("Reference values are dataset annotations; no clinical accuracy is claimed.")


def main() -> int:
    """Run the evaluation and return an exit code."""
    args = parse_args()

    dta_path = Path(args.dta)
    predictions_dir = Path(args.predictions_dir)
    explicit_prediction = (
        Path(args.prediction_json) if args.prediction_json is not None else None
    )

    if explicit_prediction is not None and args.filename is None:
        print(
            "[ERROR] --prediction-json must be used together with --filename "
            "so the prediction is applied to exactly one video."
        )
        return 2

    try:
        metadata = load_metadata(dta_path)
    except (FileNotFoundError, ValueError, OSError) as exc:
        print(f"[ERROR] Could not load metadata: {exc}")
        return 2

    rows = build_comparison_rows(
        metadata,
        predictions_dir,
        args.filename,
        explicit_prediction,
    )
    if not rows:
        print("[ERROR] No metadata rows matched the requested filter.")
        return 1

    print_table(rows)
    print_summary(rows)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
