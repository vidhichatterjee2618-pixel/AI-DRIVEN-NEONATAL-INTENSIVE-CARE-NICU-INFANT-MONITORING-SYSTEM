"""
Chest movement extraction using frame differencing and optical flow.

This module converts consecutive chest ROI frames into a 1-D motion signal
that represents chest displacement over time. It supports both frame differencing
and Farneback optical flow, with visualization saving and noise handling.
"""

from __future__ import annotations

import math
import os
from typing import Any, Dict, List, Optional

import cv2
import numpy as np


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------
def _validate_frame(frame: Any) -> Optional[np.ndarray]:
    """Return a numpy array frame if valid, else None with a message."""
    if frame is None:
        return None
    if not isinstance(frame, np.ndarray):
        return None
    if getattr(frame, "size", 0) == 0:
        return None
    if len(frame.shape) < 2:
        return None
    return frame


# ---------------------------------------------------------------------------
# Frame differencing
# ---------------------------------------------------------------------------
def compute_frame_difference(
    frame_prev: np.ndarray,
    frame_curr: np.ndarray,
) -> Optional[np.ndarray]:
    """
    Compute the absolute difference between two consecutive frames.

    Parameters
    ----------
    frame_prev : np.ndarray
        Previous chest ROI frame.
    frame_curr : np.ndarray
        Current chest ROI frame.

    Returns
    -------
    Optional[np.ndarray]
        Absolute difference image (grayscale), or None if inputs are invalid.
    """
    prev = _validate_frame(frame_prev)
    curr = _validate_frame(frame_curr)
    if prev is None or curr is None:
        return None
    if prev.shape != curr.shape:
        return None

    gray_prev = cv2.cvtColor(prev, cv2.COLOR_BGR2GRAY)
    gray_curr = cv2.cvtColor(curr, cv2.COLOR_BGR2GRAY)
    return cv2.absdiff(gray_prev, gray_curr)


def motion_energy_from_difference(diff: np.ndarray) -> float:
    """
    Reduce a frame-difference image to a single scalar motion energy.

    Parameters
    ----------
    diff : np.ndarray
        Absolute difference image.

    Returns
    -------
    float
        Mean pixel intensity of the difference image.
    """
    if diff is None or diff.size == 0:
        return 0.0
    return float(np.mean(diff))


def motion_magnitude_from_flow(flow: np.ndarray) -> float:
    """
    Reduce an optical flow field to a single scalar motion magnitude.

    Parameters
    ----------
    flow : np.ndarray
        Optical flow field with shape (H, W, 2).

    Returns
    -------
    float
        Mean magnitude of the flow vectors.
    """
    if flow is None or flow.size == 0:
        return 0.0
    magnitude = np.sqrt(flow[..., 0] ** 2 + flow[..., 1] ** 2)
    return float(np.mean(magnitude))


def flow_to_color(flow: np.ndarray) -> Optional[np.ndarray]:
    """
    Convert an optical flow field to an HSV color image for visualization.

    Parameters
    ----------
    flow : np.ndarray
        Flow field with shape (H, W, 2).

    Returns
    -------
    Optional[np.ndarray]
        BGR color image representing the flow, or None if input is invalid.
    """
    if flow is None or flow.size == 0:
        return None

    h, w = flow.shape[:2]
    magnitude, angle = cv2.cartToPolar(flow[..., 0], flow[..., 1])

    # Normalize magnitude to 0-255
    mag_norm = cv2.normalize(magnitude, None, 0, 255, cv2.NORM_MINMAX)
    mag_uint8 = mag_norm.astype(np.uint8)

    # Hue encodes direction (0-180 in OpenCV)
    hsv = np.zeros((h, w, 3), dtype=np.uint8)
    hsv[..., 1] = 255  # full saturation
    hsv[..., 0] = (angle * 180 / math.pi / 2).astype(np.uint8)  # 0-180

    # Value encodes magnitude
    hsv[..., 2] = mag_uint8

    # Convert HSV to BGR
    bgr = cv2.cvtColor(hsv, cv2.COLOR_HSV2BGR)
    return bgr


def save_diff_image(
    diff: np.ndarray,
    output_dir: str = "outputs",
    prefix: str = "motion_diff",
    frame_index: int = 0,
) -> Optional[str]:
    """
    Save an absolute-difference image as a PNG for visual inspection.

    Parameters
    ----------
    diff : np.ndarray
        Absolute difference image (grayscale).
    output_dir : str
        Destination directory.
    prefix : str
        File name prefix.
    frame_index : int
        Frame index for the filename.

    Returns
    -------
    Optional[str]
        Saved path, or None if the image could not be written.
    """
    output_dir = output_dir or "outputs"
    os.makedirs(output_dir, exist_ok=True)
    file_path = os.path.join(
        output_dir, f"{prefix}_{frame_index:04d}.png"
    )
    if cv2.imwrite(file_path, diff):
        return file_path
    return None


# ---------------------------------------------------------------------------
# Farneback optical flow
# ---------------------------------------------------------------------------
def compute_optical_flow(
    frame_prev: np.ndarray,
    frame_curr: np.ndarray,
    method: str = "farneback",
) -> Optional[np.ndarray]:
    """
    Compute optical flow between two consecutive frames.

    Parameters
    ----------
    frame_prev : np.ndarray
        Previous chest ROI frame.
    frame_curr : np.ndarray
        Current chest ROI frame.
    method : str
        Optical flow algorithm ("farneback" or "lucas_kanade").

    Returns
    -------
    Optional[np.ndarray]
        Flow field with shape (H, W, 2), or None if inputs are invalid
        or the method is not yet implemented.
    """
    prev = _validate_frame(frame_prev)
    curr = _validate_frame(frame_curr)
    if prev is None or curr is None:
        return None
    if prev.shape != curr.shape:
        return None

    gray_prev = cv2.cvtColor(prev, cv2.COLOR_BGR2GRAY)
    gray_curr = cv2.cvtColor(curr, cv2.COLOR_BGR2GRAY)

    if method == "farneback":
        flow = cv2.calcOpticalFlowFarneback(
            gray_prev,
            gray_curr,
            None,
            pyr_scale=0.5,
            levels=3,
            winsize=15,
            iterations=3,
            poly_n=5,
            poly_sigma=1.1,
            flags=0,
        )
        return flow
    elif method == "lucas_kanade":
        # Placeholder: Lucas-Kanade sparse flow not yet implemented.
        return None
    else:
        raise ValueError(f"Unsupported optical flow method: {method}")


def save_flow_visualization(
    flow: np.ndarray,
    output_dir: str = "outputs",
    prefix: str = "motion_flow",
    frame_index: int = 0,
) -> Optional[str]:
    """
    Save an optical flow field as a color visualization image.

    Parameters
    ----------
    flow : np.ndarray
        Flow field with shape (H, W, 2).
    output_dir : str
        Destination directory.
    prefix : str
        File name prefix.
    frame_index : int
        Frame index for the filename.

    Returns
    -------
    Optional[str]
        Saved path, or None if the visualization could not be created.
    """
    color = flow_to_color(flow)
    if color is None:
        return None
    output_dir = output_dir or "outputs"
    os.makedirs(output_dir, exist_ok=True)
    file_path = os.path.join(
        output_dir, f"{prefix}_{frame_index:04d}.png"
    )
    if cv2.imwrite(file_path, color):
        return file_path
    return None


# ---------------------------------------------------------------------------
# Motion signal extraction
# ---------------------------------------------------------------------------
def extract_motion_signal(
    roi_frames: list,
    method: str = "frame_difference",
) -> Optional[np.ndarray]:
    """
    Extract a 1-D chest motion signal from a sequence of ROI frames.

    Parameters
    ----------
    roi_frames : list of np.ndarray
        Sequence of chest ROI frames.
    method : str
        Motion extraction method ("frame_difference" or "optical_flow").

    Returns
    -------
    Optional[np.ndarray]
        1-D motion signal, or None if insufficient data (fewer than 2 frames).
    """
    if not roi_frames or len(roi_frames) < 2:
        return None

    signal: List[float] = []
    for i in range(1, len(roi_frames)):
        if method == "frame_difference":
            diff = compute_frame_difference(roi_frames[i - 1], roi_frames[i])
            value = motion_energy_from_difference(diff) if diff is not None else 0.0
        elif method == "optical_flow":
            flow = compute_optical_flow(
                roi_frames[i - 1], roi_frames[i], method="farneback"
            )
            value = motion_magnitude_from_flow(flow) if flow is not None else 0.0
        else:
            raise ValueError(f"Unsupported motion method: {method}")
        signal.append(value)

    if len(signal) == 0:
        return None
    return np.array(signal, dtype=np.float64)


# ---------------------------------------------------------------------------
# Full pipeline: compute signal + save visualizations
# ---------------------------------------------------------------------------
def compute_motion_signal_with_visualizations(
    roi_frames: list,
    output_dir: str = "outputs",
    method: str = "frame_difference",
    max_pairs: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Compute the motion signal from ROI frames and save visualizations.

    Parameters
    ----------
    roi_frames : list of np.ndarray
        Sequence of chest ROI frames.
    output_dir : str
        Directory to save visualization images.
    method : str
        Motion extraction method ("frame_difference" or "optical_flow").
    max_pairs : Optional[int]
        Maximum number of consecutive frame pairs to process.
        Useful for long videos; processes from the start, stopping after this
        many pairs. If None, processes all pairs.

    Returns
    -------
    Dict[str, Any]
        Result dictionary with:

        ``success`` : bool
            True if the signal was computed.
        ``error`` : Optional[str]
            Error message when ``success`` is False.
        ``signal`` : Optional[np.ndarray]
            1-D motion signal (length = number of pairs processed).
        ``signal_length`` : int
            Number of signal entries.
        ``fps_estimated`` : Optional[float]
            Approximate effective FPS of the signal (pairs / total duration).
        ``visualizations`` : Dict[str, List[str]]
            Mapping from visualization type to list of saved file paths.
        ``fps_video`` : Optional[float]
            Original video FPS, if available.
        ``error`` : Optional[str]
            Error message if processing failed.
    """
    result: Dict[str, Any] = {
        "success": False,
        "error": None,
        "signal": None,
        "signal_length": 0,
        "visualizations": {"diff_images": [], "flow_visualizations": []},
        "fps_estimated": None,
        "fps_video": None,
    }

    if not roi_frames:
        result["error"] = "No ROI frames were provided."
        return result

    # Estimate video FPS from the first and last frame timestamps if available.
    # We don't have timestamps here, so we'll leave fps_video as None.
    result["fps_video"] = None

    # Limit the number of pairs if requested.
    frames_to_process = roi_frames
    if max_pairs is not None and max_pairs > 0 and len(frames_to_process) > max_pairs + 1:
        frames_to_process = frames_to_process[: max_pairs + 1]

    # Compute the motion signal.
    signal = extract_motion_signal(frames_to_process, method=method)
    if signal is None:
        result["error"] = "Could not compute a motion signal from the provided frames."
        return result

    result.update(
        {
            "success": True,
            "signal": signal,
            "signal_length": len(signal),
            "fps_estimated": len(signal) / max(len(frames_to_process) - 1, 1),
        }
    )

    # Save difference images (frame_difference only) or flow visualizations.
    viz_type = "diff_images" if method == "frame_difference" else "flow_visualizations"
    saved_paths: List[str] = []

    for i in range(1, len(frames_to_process)):
        if method == "frame_difference":
            diff = compute_frame_difference(frames_to_process[i - 1], frames_to_process[i])
            if diff is not None:
                saved = save_diff_image(diff, output_dir, prefix="diff", frame_index=i - 1)
                if saved:
                    saved_paths.append(saved)
        elif method == "optical_flow":
            flow = compute_optical_flow(frames_to_process[i - 1], frames_to_process[i], method="farneback")
            if flow is not None:
                saved = save_flow_visualization(flow, output_dir, prefix="flow", frame_index=i - 1)
                if saved:
                    saved_paths.append(saved)

    result["visualizations"][viz_type] = saved_paths

    return result


# ---------------------------------------------------------------------------
# ROI-frame-aware signal extraction (uses same ROI on each frame)
# ---------------------------------------------------------------------------
def extract_motion_signal_from_roi_frames(
    roi_frames: list,
    method: str = "frame_difference",
) -> Dict[str, Any]:
    """
    Extract a motion signal from already-extracted chest ROI frames and save
    visualizations.

    This is the preferred entry point when you already have ROI-cropped frames,
    so the motion extraction operates on the same region every time.

    Parameters
    ----------
    roi_frames : list of np.ndarray
        Chest ROI frames (cropped, same bbox applied to each).
    method : str
        Motion extraction method ("frame_difference" or "optical_flow").

    Returns
    -------
    Dict[str, Any]
        Result dictionary (same shape as ``compute_motion_signal_with_visualizations``
        but without the ``fps_video`` field, since we do not have the original
        video FPS here).
    """
    result: Dict[str, Any] = {
        "success": False,
        "error": None,
        "signal": None,
        "signal_length": 0,
        "visualizations": {"diff_images": [], "flow_visualizations": []},
    }

    if not roi_frames:
        result["error"] = "No ROI frames were provided."
        return result

    # Compute signal.
    signal = extract_motion_signal(roi_frames, method=method)
    if signal is None:
        result["error"] = "Could not compute a motion signal from the ROI frames."
        return result

    result.update(
        {
            "success": True,
            "signal": signal,
            "signal_length": len(signal),
        }
    )

    # Save visualizations.
    viz_type = "diff_images" if method == "frame_difference" else "flow_visualizations"
    for i in range(1, len(roi_frames)):
        if method == "frame_difference":
            diff = compute_frame_difference(roi_frames[i - 1], roi_frames[i])
            if diff is not None:
                saved = save_diff_image(diff, prefix="diff", frame_index=i - 1)
                if saved:
                    result["visualizations"][viz_type].append(saved)
        elif method == "optical_flow":
            flow = compute_optical_flow(roi_frames[i - 1], roi_frames[i], method="farneback")
            if flow is not None:
                saved = save_flow_visualization(flow, prefix="flow", frame_index=i - 1)
                if saved:
                    result["visualizations"][viz_type].append(saved)

    return result
