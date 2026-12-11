"""
Entry point for the NICU Respiration Estimation Module.

Current stage
-------------
Video processing, manual chest ROI extraction, motion extraction, filtering,
respiration estimation, anomaly detection, and stress scoring are implemented.
Without flags the module inspects a video and saves sample frames; with
--pipeline it produces the agreed JSON output, using null values where a
reliable estimate cannot be computed. This is an academic prototype; no
clinical accuracy is claimed.

Run:
    python main.py --video data/sample_infant_video.mp4

Select the chest ROI with the mouse:
    python main.py --video data/sample_infant_video.mp4 --select-roi

Or pass explicit coordinates:
    python main.py --video data/sample_infant_video.mp4 --roi 100,80,120,80

Optional:
    python main.py --video data/sample_infant_video.mp4 --pipeline
"""

from typing import Optional

import argparse
import os
import sys

from config import INPUT_VIDEO_PATH, OUTPUT_DIR, OUTPUT_JSON_FILE
from video_processor import (
    display_video_info,
    extract_frames,
    save_sample_frames,
)
from chest_roi import (
    detect_chest_roi,
    display_roi_frames,
    draw_roi,
    extract_roi_frame,
    extract_roi_from_frames,
    save_roi_overlay,
    save_roi_samples,
    select_roi_interactive,
    validate_roi,
)
from motion_extractor import (
    compute_motion_signal_with_visualizations,
    extract_motion_signal_from_roi_frames,
)


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description=(
            "NICU Respiration Module - video processing and manual chest ROI "
            "extraction. Provide an infant video to inspect metadata, extract "
            "frames, and crop the chest region."
        )
    )
    parser.add_argument(
        "--video",
        type=str,
        default=None,
        help="Path to an input infant video file (e.g., data/sample_infant_video.mp4).",
    )
    parser.add_argument(
        "--output-dir",
        type=str,
        default=None,
        help=f"Directory for saved frames (default: {OUTPUT_DIR}).",
    )
    parser.add_argument(
        "--num-samples",
        type=int,
        default=3,
        help="Number of evenly spaced sample frames to save (default: 3).",
    )
    parser.add_argument(
        "--roi",
        type=str,
        default=None,
        help="Manual chest ROI as x,y,width,height in pixels.",
    )
    parser.add_argument(
        "--select-roi",
        action="store_true",
        help="Interactively draw the chest ROI on the first frame.",
    )
    parser.add_argument(
        "--display",
        action="store_true",
        help="Display cropped ROI frames in OpenCV windows (press any key to close).",
    )
    parser.add_argument(
        "--pipeline",
        action="store_true",
        help="Also run the full end-to-end pipeline and write JSON output.",
    )
    parser.add_argument(
        "--output",
        type=str,
        default=None,
        help="JSON output path used with --pipeline.",
    )
    return parser.parse_args()


def parse_roi_string(roi_str: Optional[str]) -> Optional[tuple]:
    """Parse a comma-separated ROI string into a tuple of integers."""
    if not roi_str:
        return None
    parts = roi_str.split(",")
    if len(parts) != 4:
        return None
    try:
        values = [float(part) for part in parts]
    except ValueError:
        return None
    return tuple(int(round(value)) for value in values)


def print_usage_instructions() -> None:
    """Show clear instructions when no video path is provided."""
    print("=" * 64)
    print(" NICU Respiration Module - Video Processing Test")
    print("=" * 64)
    print(" No video file was provided, so no measurements were produced.")
    print("")
    print(" How to use:")
    print("   1. Put a pre-recorded infant video in the data/ folder.")
    print("   2. Run the module with its path:")
    print("")
    print("        python main.py --video data/your_video.mp4")
    print("")
    print(" Chest ROI options:")
    print("   --select-roi        Draw the chest ROI with the mouse")
    print("   --roi x,y,w,h       Manual chest ROI coordinates")
    print("   --display           Show cropped ROI frames in a window")
    print("")
    print(" Other optional flags:")
    print("   --output-dir DIR    Folder for saved frames")
    print("   --num-samples N     Number of sample frames to save (default 3)")
    print("   --pipeline          Also run the full pipeline (writes JSON)")
    print("")
    print(f" Suggested default path: {INPUT_VIDEO_PATH}")
    print("=" * 64)


def run_video_test(
    video_path: str,
    output_dir: str,
    num_samples: int,
    roi_bbox: Optional[tuple] = None,
    select_roi: bool = False,
    display: bool = False,
):
    """
    Test the video-processing module and optionally extract the chest ROI.

    Parameters
    ----------
    video_path : str
        Path to the input video file.
    output_dir : str
        Directory for saved sample frames and cropped ROI frames.
    num_samples : int
        Number of evenly spaced sample frames to save.
    roi_bbox : Optional[tuple]
        Manual chest ROI as (x, y, width, height), or None.
    select_roi : bool
        If True and no manual ROI is supplied, let the user draw the ROI on
        the first frame.
    display : bool
        If True, show cropped ROI frames in OpenCV windows.

    Returns
    -------
    tuple
        ``(exit_code, resolved_roi)``. ``resolved_roi`` is the validated ROI
        that was used, or None if no ROI was applied.
    """
    print("=" * 64)
    print(" Step 1: Reading video metadata")
    print("=" * 64)
    if not display_video_info(video_path):
        print("[ERROR] Could not read video metadata. See the reason above.")
        return 1, None

    print("")
    print("=" * 64)
    print(" Step 2: Extracting frames")
    print("=" * 64)
    extraction = extract_frames(video_path)
    if not extraction["success"]:
        print(f"[ERROR] Frame extraction failed: {extraction['error']}")
        return 1, None

    frames = extraction["frames"]
    timestamps = extraction["timestamps"]
    fps = extraction["fps"]

    print(f"[OK] Frames extracted    : {extraction['frames_read']}")
    print(f"[OK] Timestamps available: {'yes' if fps is not None else 'no (invalid FPS)'}")
    if frames:
        print(f"[OK] First frame shape   : {frames[0].shape}")
    if timestamps and timestamps[0] is not None:
        print(f"[OK] First timestamp     : {timestamps[0]:.3f} s")
        print(f"[OK] Last timestamp      : {timestamps[-1]:.3f} s")

    for warning in extraction["warnings"]:
        print(f"[WARNING] {warning}")

    print("")
    print("=" * 64)
    print(f" Step 3: Saving sample frames to '{output_dir}'")
    print("=" * 64)
    saved_paths = save_sample_frames(
        frames,
        timestamps,
        output_dir=output_dir,
        num_samples=num_samples,
    )
    if saved_paths:
        print(f"[OK] Saved {len(saved_paths)} sample frame(s):")
        for path in saved_paths:
            print(f"     - {path}")
    else:
        print("[WARNING] No sample frames were saved.")

    # ------------------------------------------------------------------
    # Step 4: Chest ROI
    # ------------------------------------------------------------------
    print("")
    print("=" * 64)
    print(" Step 4: Chest ROI extraction")
    print("=" * 64)

    resolved_roi = None

    if roi_bbox is None and select_roi:
        print("[INFO] Draw the chest ROI with the mouse, then press SPACE/ENTER.")
        print("[INFO] Press 'c' or ESC to cancel.")
        resolved_roi, error = select_roi_interactive(frames[0])
        if resolved_roi is None:
            print(f"[ERROR] ROI selection failed: {error}")
            return 1, None
        print(
            f"[OK] Selected ROI: x={resolved_roi[0]}, y={resolved_roi[1]}, "
            f"width={resolved_roi[2]}, height={resolved_roi[3]}"
        )
    elif roi_bbox is not None:
        resolved_roi, error = validate_roi(roi_bbox, frames[0].shape)
        if resolved_roi is None:
            print(f"[ERROR] Invalid ROI: {error}")
            return 1, None
        print(
            f"[OK] Using ROI: x={resolved_roi[0]}, y={resolved_roi[1]}, "
            f"width={resolved_roi[2]}, height={resolved_roi[3]}"
        )

    if resolved_roi is None:
        print("[INFO] No ROI provided, so chest ROI extraction was skipped.")
        print("       Use --roi x,y,width,height or --select-roi to crop the chest.")
        return 0, None

    roi_result = extract_roi_from_frames(frames, resolved_roi)
    if not roi_result["success"]:
        print(f"[ERROR] ROI extraction failed: {roi_result['error']}")
        return 1, resolved_roi

    roi_frames = roi_result["frames"]
    print(f"[OK] Cropped frames      : {len(roi_frames)}")

    saved_roi_paths = save_roi_samples(
        roi_frames,
        output_dir=output_dir,
        num_samples=num_samples,
    )
    if saved_roi_paths:
        print(f"[OK] Saved {len(saved_roi_paths)} cropped ROI frame(s):")
        for path in saved_roi_paths:
            print(f"     - {path}")
    else:
        print("[WARNING] No cropped ROI frames were saved.")

    overlay_path = save_roi_overlay(
        frames[0],
        resolved_roi,
        output_dir=output_dir,
        filename="chest_roi_overlay.png",
    )
    if overlay_path:
        print(f"[OK] Saved ROI overlay   : {overlay_path}")

    # ------------------------------------------------------------------
    # Step 5: Motion extraction and visualization
    # ------------------------------------------------------------------
    print("")
    print("=" * 64)
    print(" Step 5: Motion extraction and visualization")
    print("=" * 64)

    # Compute motion signal and save visualizations.
    motion_result = compute_motion_signal_with_visualizations(
        roi_frames,
        output_dir=output_dir,
        method="frame_difference",
    )
    if motion_result["success"]:
        signal = motion_result["signal"]
        signal_len = motion_result["signal_length"]
        print(f"[OK] Motion signal computed: {signal_len} entries")
        print(f"[OK] Signal type: {'frame_difference'}")
        if motion_result["visualizations"]["diff_images"]:
            n_diff = len(motion_result["visualizations"]["diff_images"])
            print(f"[OK] Saved {n_diff} difference-image visualization(s):")
            for p in motion_result["visualizations"]["diff_images"]:
                print(f"     - {p}")
        else:
            print("[WARNING] No difference images were saved.")

        # Also try optical flow visualization (optional).
        flow_result = compute_motion_signal_with_visualizations(
            roi_frames,
            output_dir=output_dir,
            method="optical_flow",
        )
        if flow_result["success"]:
            n_flow = len(flow_result["visualizations"]["flow_visualizations"])
            if n_flow > 0:
                print(f"[OK] Saved {n_flow} optical-flow visualization(s).")
            else:
                print("[INFO] No optical-flow visualizations saved (may be "
                      "due to insufficient frame variation).")
        else:
            print("[INFO] Optical-flow computation did not produce results.")

    else:
        print(f"[WARNING] Motion signal could not be computed: "
              f"{motion_result['error']}")

    return 0, resolved_roi


def run_full_pipeline(
    video_path: str,
    output_path: str,
    roi_bbox: Optional[tuple],
) -> int:
    """
    Run the full end-to-end pipeline and write the JSON output.

    The motion, filtering, respiration, anomaly, and stress modules are
    implemented. Unavailable values stay null; no measurements are fabricated.

    Parameters
    ----------
    video_path : str
        Path to the input video file.
    output_path : str
        Destination JSON path.
    roi_bbox : Optional[tuple]
        Manual chest ROI as (x, y, width, height), or None.

    Returns
    -------
    int
        Exit code: 0 on success, 1 if the pipeline could not produce output.
    """
    # Imported here so that video-test mode does not depend on the
    # algorithm modules.
    from signal_processor import filter_and_plot
    from respiration_estimator import estimate_respiration_rate
    from anomaly_detector import detect_apnea_like_anomaly
    from stress_calculator import calculate_stress_score_from_signal
    from json_formatter import format_output, write_json_file
    from config import (
        LOW_CUT_HZ, HIGH_CUT_HZ, BUTTERWORTH_ORDER, MIN_SAMPLES_FOR_RATE,
        MIN_DURATION_SECONDS_FOR_ANOMALY, RATIO_TO_BASELINE,
        CONSECUTIVE_WINDOWS_REQUIRED, WINDOW_SECONDS,
        PERIODICITY_MIN_CORRELATION, LOW_AMPLITUDE_REFERENCE,
        STRESS_MIN_SAMPLES, STRESS_REFERENCE_AMPLITUDE, STRESS_REFERENCE_VARIABILITY,
        STRESS_SCORE_MIN, STRESS_SCORE_MAX,
        STRESS_WEIGHT_MOTION_VARIABILITY, STRESS_WEIGHT_MOTION_AMPLITUDE,
        STRESS_WEIGHT_MOTION_IRREGULARITY, STRESS_WEIGHT_ANOMALY,
    )

    extraction = extract_frames(video_path)
    if not extraction["success"]:
        print(f"[ERROR] Frame extraction failed: {extraction['error']}")
        write_json_file(format_output(), output_path)
        print(f"[INFO] Wrote null-output JSON to: {output_path}")
        return 1

    frames = extraction["frames"]
    fps = extraction["fps"]

    # Chest ROI extraction. A manual ROI is required because automatic
    # detection is intentionally not implemented.
    roi_frames = []
    if roi_bbox is not None:
        roi_result = extract_roi_from_frames(frames, roi_bbox)
        if not roi_result["success"]:
            print(f"[ERROR] ROI extraction failed: {roi_result['error']}")
            write_json_file(format_output(), output_path)
            print(f"[INFO] Wrote null-output JSON to: {output_path}")
            return 1
        roi_frames = roi_result["frames"]
    else:
        # Automatic chest detection is intentionally not implemented; no
        # pretrained model is used. Without a manual ROI there are no frames.
        for frame in frames:
            detected = detect_chest_roi(frame)
            if detected is None:
                continue
            roi = extract_roi_frame(frame, detected)
            if roi is not None:
                roi_frames.append(roi)

    if len(roi_frames) < 2:
        print("[WARNING] Insufficient chest ROI frames for motion extraction.")
        print(
            "[INFO] Chest ROI auto-detection is not implemented yet. "
            "Use --roi x,y,width,height to test the pipeline."
        )
        write_json_file(format_output(), output_path)
        print(f"[INFO] Wrote null-output JSON to: {output_path}")
        return 1

    # Extract motion signal from ROI frames and save visualizations.
    motion_result = extract_motion_signal_from_roi_frames(
        roi_frames, method="frame_difference"
    )
    if not motion_result["success"]:
        print(f"[WARNING] Motion signal could not be extracted: "
              f"{motion_result['error']}")
        # Still write null JSON so the integration test succeeds.
        write_json_file(format_output(), output_path)
        print(f"[INFO] Wrote null-output JSON to: {output_path}")
        return 1

    motion_signal = motion_result["signal"]
    print(f"[OK] Motion signal extracted: {motion_result['signal_length']} entries")

    # Optional: save visualizations are already inside
    # extract_motion_signal_from_roi_frames; they appear in outputs/.

    # Apply the Butterworth bandpass filter and regenerate the raw/filtered
    # signal plots on every full pipeline run. filter_and_plot() uses the same
    # filtering function and returns a result dictionary, so no input is
    # fabricated when the video has no valid FPS.
    filter_result = filter_and_plot(
        motion_signal,
        output_dir=OUTPUT_DIR,
        lowcut=LOW_CUT_HZ,
        highcut=HIGH_CUT_HZ,
        fs=fps,
        order=BUTTERWORTH_ORDER,
    )
    if filter_result["success"]:
        filtered_signal = filter_result["filtered_signal"]
        print(f"[OK] Filtered signal : {len(filtered_signal)} entries")
    else:
        print(f"[WARNING] Bandpass filtering failed: {filter_result['error']}")
        filtered_signal = None

    for plot_key in ("raw_plot", "filtered_plot"):
        plot_path = filter_result.get(plot_key)
        if plot_path:
            print(f"[OK] Saved {plot_key}: {plot_path}")
        else:
            print(f"[WARNING] {plot_key} was not saved.")

    respiration_rate = None
    if filtered_signal is not None:
        respiration_rate = estimate_respiration_rate(
            filtered_signal,
            fs=fps,
            min_samples=MIN_SAMPLES_FOR_RATE,
            lowcut_hz=LOW_CUT_HZ,
            highcut_hz=HIGH_CUT_HZ,
        )

    anomaly_detected = None
    if fps is not None:
        signal_to_check = (
            filtered_signal if filtered_signal is not None else motion_signal
        )
        anomaly_detected = detect_apnea_like_anomaly(
            signal_to_check,
            fs=fps,
            min_duration_seconds=MIN_DURATION_SECONDS_FOR_ANOMALY,
            ratio_to_baseline=RATIO_TO_BASELINE,
            consecutive_windows_required=CONSECUTIVE_WINDOWS_REQUIRED,
            window_seconds=WINDOW_SECONDS,
            periodicity_min_correlation=PERIODICITY_MIN_CORRELATION,
            low_amplitude_reference=LOW_AMPLITUDE_REFERENCE,
        )

    stress_score = calculate_stress_score_from_signal(
        motion_signal,
        anomaly_detected=anomaly_detected,
        min_samples=STRESS_MIN_SAMPLES,
        reference_amplitude=STRESS_REFERENCE_AMPLITUDE,
        reference_variability=STRESS_REFERENCE_VARIABILITY,
        score_min=STRESS_SCORE_MIN,
        score_max=STRESS_SCORE_MAX,
        weight_variability=STRESS_WEIGHT_MOTION_VARIABILITY,
        weight_amplitude=STRESS_WEIGHT_MOTION_AMPLITUDE,
        weight_irregularity=STRESS_WEIGHT_MOTION_IRREGULARITY,
        weight_anomaly=STRESS_WEIGHT_ANOMALY,
    )

    output = format_output(
        respiration_rate=respiration_rate,
        stress_score=stress_score,
        anomaly_detected=anomaly_detected,
    )
    write_json_file(output, output_path)
    print(f"[INFO] Wrote JSON output to: {output_path}")
    print(output)
    return 0


def main() -> int:
    """
    Run the video-processing test and optional chest ROI extraction.

    Returns
    -------
    int
        Exit code: 0 on success, 1 on input or processing errors.
    """
    args = parse_args()

    if not args.video:
        print_usage_instructions()
        return 1

    if not os.path.exists(args.video):
        print("=" * 64)
        print(" Video Processing Test")
        print("=" * 64)
        print(f"[ERROR] Video file not found: {args.video}")
        print("")
        print(" Please check the path and try again, for example:")
        print("   python main.py --video data/your_video.mp4")
        print("=" * 64)
        return 1

    # Parse and validate the manual ROI format early for a clear message.
    roi_bbox = parse_roi_string(args.roi)
    if args.roi and roi_bbox is None:
        print("=" * 64)
        print(" Video Processing Test")
        print("=" * 64)
        print(f"[ERROR] Invalid --roi value: {args.roi}")
        print("        Expected format: x,y,width,height (four numbers).")
        print("=" * 64)
        return 1

    if args.roi and args.select_roi:
        print("[INFO] Both --roi and --select-roi were provided; using --roi.")

    output_dir = args.output_dir or OUTPUT_DIR
    exit_code, resolved_roi = run_video_test(
        args.video,
        output_dir,
        args.num_samples,
        roi_bbox=roi_bbox,
        select_roi=args.select_roi,
        display=args.display,
    )

    if args.pipeline:
        print("")
        print("=" * 64)
        print(" Step 5: Running full pipeline")
        print("=" * 64)
        output_path = args.output or os.path.join(OUTPUT_DIR, OUTPUT_JSON_FILE)
        pipeline_code = run_full_pipeline(args.video, output_path, resolved_roi)
        if pipeline_code != 0 and exit_code == 0:
            exit_code = pipeline_code

    return exit_code


if __name__ == "__main__":
    sys.exit(main())
