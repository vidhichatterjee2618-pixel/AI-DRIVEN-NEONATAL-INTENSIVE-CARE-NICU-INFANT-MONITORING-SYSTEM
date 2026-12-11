"""Score recorded telemetry against an AIR-125/AIR-400 breath annotation (.hdf5).

    python -m vision.tools.eval_air --telemetry session.jsonl --annotation S05/out/23.hdf5 \
        --fps 10 --out eval.json

The AIR annotation ``respiration`` dataset is one sample per video frame with a
Gaussian bump centred on each annotated breath. Reference rate at time ``t``
uses the same trailing window as the estimator (8 s): breaths in ``(t-8, t]``,
``60 * (n-1) / (t_last - t_first)`` with at least 3 breaths.

Only records with a matching reference are scored. Every exclusion is counted:
warm-up (t < window), past the end of the annotation, no reference, and records
with no estimate (``rate_bpm`` null). Nothing is tuned here; this is a report.
Academic evaluation only, not a clinical accuracy claim.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np


def breath_times(annotation: Path, fps: float) -> tuple[np.ndarray, float]:
    import h5py
    from scipy.signal import find_peaks

    with h5py.File(annotation, "r") as fh:
        signal = np.asarray(fh["respiration"][:], dtype=float)
    peaks, _ = find_peaks(signal, height=0.5 * float(signal.max()) if signal.size else 0.0)
    return peaks / fps, (signal.size - 1) / fps


def reference_rate(t: float, breaths: np.ndarray, window_s: float) -> float | None:
    inside = breaths[(breaths > t - window_s) & (breaths <= t)]
    if inside.size < 3:
        return None
    span = float(inside[-1] - inside[0])
    return 60.0 * (inside.size - 1) / span if span > 0 else None


def evaluate(records: list[dict], breaths: np.ndarray, annot_end_s: float, window_s: float) -> dict:
    counts = {"records": len(records), "warmup_excluded": 0, "after_annotation_excluded": 0,
              "no_reference_excluded": 0, "eligible": 0, "no_estimate": 0, "evaluated": 0}
    errors, pairs = [], []
    for r in records:
        t = float(r["source_ts_s"])
        if t < window_s:
            counts["warmup_excluded"] += 1
            continue
        if t > annot_end_s:
            counts["after_annotation_excluded"] += 1
            continue
        ref = reference_rate(t, breaths, window_s)
        if ref is None:
            counts["no_reference_excluded"] += 1
            continue
        counts["eligible"] += 1
        est = r["respiration"]["rate_bpm"]
        if est is None:
            counts["no_estimate"] += 1
            continue
        counts["evaluated"] += 1
        errors.append(abs(est - ref))
        pairs.append((t, est, ref))
    out: dict = {"counts": counts, "window_s": window_s, "annotated_breaths": int(breaths.size),
                 "annotation_span_s": round(annot_end_s, 2)}
    if errors:
        e = np.asarray(errors)
        est = np.asarray([p[1] for p in pairs])
        ref = np.asarray([p[2] for p in pairs])
        ratio = est / ref
        out.update({
            "mae_bpm": round(float(e.mean()), 2),
            "median_ae_bpm": round(float(np.median(e)), 2),
            "within_5_bpm_pct": round(100.0 * float((e <= 5).mean()), 1),
            "mean_reference_bpm": round(float(ref.mean()), 2),
            "mean_estimate_bpm": round(float(est.mean()), 2),
            "near_2x_harmonic_pct": round(100.0 * float(((ratio > 1.8) & (ratio < 3.2)).mean()), 1),
        })
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--telemetry", required=True, type=Path, help="JSONL written by the bridge (--record)")
    ap.add_argument("--annotation", required=True, type=Path, help="AIR .hdf5 annotation for the same clip")
    ap.add_argument("--fps", type=float, required=True, help="video frame rate (annotation sample rate)")
    ap.add_argument("--window", type=float, default=8.0)
    ap.add_argument("--out", type=Path, default=None)
    args = ap.parse_args()
    records = [json.loads(line) for line in args.telemetry.read_text(encoding="utf-8").splitlines() if line.strip()]
    sessions = sorted({r.get("session_id") for r in records})
    breaths, end = breath_times(args.annotation, args.fps)
    result = {"telemetry": args.telemetry.name, "annotation": args.annotation.name, "sessions": sessions,
              **evaluate(records, breaths, end, args.window),
              "note": "Single clip, single subject; defaults were tuned on the synthetic fixture only. Not a clinical accuracy claim."}
    text = json.dumps(result, indent=2)
    if args.out:
        args.out.write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
