"""
Chest Region of Interest (ROI) extraction from infant video.

This module supports manual chest ROI selection and cropping using OpenCV
only. No pretrained models or automatic detectors are used.

Typical flow
------------
1. Extract frames with ``video_processor.extract_frames()``.
2. Pick an ROI from the first frame, either interactively with the mouse or
   by passing explicit ``x, y, width, height`` coordinates.
3. Apply the same ROI to every frame with :func:`extract_roi_from_frames`.
4. Save sample cropped frames for visual inspection.
"""

from __future__ import annotations

import os
from typing import Any, Dict, List, Optional, Sequence, Tuple

import cv2
import numpy as np


# ROI is (x, y, width, height) in pixels.
Roi = Tuple[int, int, int, int]


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------
def validate_roi(
    bbox: Optional[Sequence[Any]],
    frame_shape: Sequence[int],
) -> Tuple[Optional[Roi], Optional[str]]:
    """
    Validate an ROI against a frame shape.

    Parameters
    ----------
    bbox : Optional[Sequence[Any]]
        Candidate ROI as ``(x, y, width, height)``. Values may be integers or
        numbers that can be converted to integers.
    frame_shape : Sequence[int]
        Frame shape as returned by ``frame.shape``, i.e.
        ``(height, width, channels)``.

    Returns
    -------
    Tuple[Optional[Roi], Optional[str]]
        ``(roi, error)``. ``roi`` is a validated integer tuple
        ``(x, y, width, height)`` on success. On failure ``roi`` is ``None``
        and ``error`` explains the problem.
    """
    if bbox is None:
        return None, "No ROI was provided."

    if not isinstance(bbox, (tuple, list)) or len(bbox) != 4:
        return None, "ROI must contain exactly four values: x, y, width, height."

    try:
        x, y, w, h = (int(round(float(value))) for value in bbox)
    except (TypeError, ValueError):
        return None, "ROI values must be numeric."

    if frame_shape is None or len(frame_shape) < 2:
        return None, "Frame shape is invalid."

    frame_height, frame_width = int(frame_shape[0]), int(frame_shape[1])

    if w <= 0 or h <= 0:
        return None, f"ROI width and height must be positive (got {w}x{h})."
    if x < 0 or y < 0:
        return None, f"ROI origin must be non-negative (got x={x}, y={y})."
    if x + w > frame_width or y + h > frame_height:
        return None, (
            f"ROI ({x},{y},{w},{h}) extends outside the "
            f"{frame_width}x{frame_height} frame."
        )

    return (x, y, w, h), None


# ---------------------------------------------------------------------------
# ROI selection
# ---------------------------------------------------------------------------
def select_roi_interactive(
    frame: np.ndarray,
    window_name: str = "Select chest ROI",
) -> Tuple[Optional[Roi], Optional[str]]:
    """
    Let the user draw the chest ROI on a frame with the mouse.

    The user drags a rectangle and presses SPACE or ENTER to confirm, or
    presses 'c' or ESC to cancel (standard OpenCV behaviour). The selection
    is validated before being returned.

    Parameters
    ----------
    frame : np.ndarray
        The frame to select the ROI on (normally the first video frame).
    window_name : str
        Title of the OpenCV selection window.

    Returns
    -------
    Tuple[Optional[Roi], Optional[str]]
        ``(roi, error)``. ``roi`` is ``None`` if the selection was cancelled,
        empty, or the GUI is unavailable.
    """
    if frame is None or getattr(frame, "size", 0) == 0:
        return None, "Cannot select an ROI from an empty frame."

    if not hasattr(cv2, "selectROI"):
        return None, (
            "This OpenCV build does not support interactive ROI selection. "
            "Use --roi x,y,width,height instead."
        )

    try:
        selected = cv2.selectROI(
            window_name,
            frame,
            showCrosshair=True,
            fromCenter=False,
        )
    except cv2.error as exc:
        return None, (
            "Interactive ROI selection is unavailable in this environment "
            f"({exc}). Use --roi x,y,width,height instead."
        )
    finally:
        try:
            cv2.destroyWindow(window_name)
        except cv2.error:
            pass

    if not selected or len(selected) != 4:
        return None, "ROI selection returned no usable rectangle."

    x, y, w, h = (int(value) for value in selected)
    if w <= 0 or h <= 0:
        return None, "ROI selection was cancelled or empty."

    return validate_roi((x, y, w, h), frame.shape)


def detect_chest_roi(
    frame: np.ndarray,
    bbox: Optional[Sequence[Any]] = None,
) -> Optional[Roi]:
    """
    Return a validated manual ROI for a frame.

    Automatic chest detection is intentionally not implemented: this project
    does not use YOLO or pretrained models. If ``bbox`` is supplied it is
    validated; otherwise ``None`` is returned so callers know that no ROI is
    available.

    Parameters
    ----------
    frame : np.ndarray
        Input video frame in BGR format.
    bbox : Optional[Sequence[Any]]
        Manual chest bounding box as ``(x, y, width, height)``.

    Returns
    -------
    Optional[Roi]
        Validated ``(x, y, width, height)`` or ``None``.
    """
    if frame is None or getattr(frame, "size", 0) == 0:
        return None
    if bbox is None:
        return None

    roi, _ = validate_roi(bbox, frame.shape)
    return roi


# ---------------------------------------------------------------------------
# ROI cropping
# ---------------------------------------------------------------------------
def extract_roi_frame(
    frame: np.ndarray,
    bbox: Sequence[Any],
) -> Optional[np.ndarray]:
    """
    Crop the chest ROI from a single frame.

    Parameters
    ----------
    frame : np.ndarray
        Input video frame.
    bbox : Sequence[Any]
        Chest ROI as ``(x, y, width, height)``.

    Returns
    -------
    Optional[np.ndarray]
        Cropped chest region, or ``None`` if the frame or ROI is invalid.
    """
    if frame is None or getattr(frame, "size", 0) == 0:
        return None

    roi, _ = validate_roi(bbox, frame.shape)
    if roi is None:
        return None

    x, y, w, h = roi
    return frame[y : y + h, x : x + w]


def extract_roi_from_frames(
    frames: Sequence[np.ndarray],
    bbox: Sequence[Any],
) -> Dict[str, Any]:
    """
    Apply the same ROI coordinates to every frame.

    Parameters
    ----------
    frames : Sequence[np.ndarray]
        Extracted video frames.
    bbox : Sequence[Any]
        Chest ROI as ``(x, y, width, height)``, chosen from the first frame.

    Returns
    -------
    Dict[str, Any]
        Result dictionary with:

        ``success`` : bool
            True if at least one frame was cropped.
        ``error`` : Optional[str]
            Error message when ``success`` is False.
        ``roi`` : Optional[Roi]
            The validated ROI that was applied.
        ``frames`` : List[np.ndarray]
            Cropped ROI frames.
        ``indices`` : List[int]
            Source-frame indices that were successfully cropped. Useful for
            aligning ROI frames with their timestamps.
    """
    result: Dict[str, Any] = {
        "success": False,
        "error": None,
        "roi": None,
        "frames": [],
        "indices": [],
    }

    if not frames:
        result["error"] = "No frames were provided."
        return result

    # Find the first non-empty frame to validate the ROI against.
    reference = None
    for frame in frames:
        if frame is not None and getattr(frame, "size", 0) > 0:
            reference = frame
            break

    if reference is None:
        result["error"] = "All provided frames are empty."
        return result

    roi, error = validate_roi(bbox, reference.shape)
    if roi is None:
        result["error"] = error
        return result

    cropped_frames: List[np.ndarray] = []
    indices: List[int] = []

    for index, frame in enumerate(frames):
        if frame is None or getattr(frame, "size", 0) == 0:
            continue

        # Validate against each frame too, in case frames differ in size.
        frame_roi, _ = validate_roi(roi, frame.shape)
        if frame_roi is None:
            continue

        x, y, w, h = frame_roi
        cropped_frames.append(frame[y : y + h, x : x + w])
        indices.append(index)

    if not cropped_frames:
        result["error"] = "The ROI could not be applied to any frame."
        return result

    result.update(
        {
            "success": True,
            "roi": roi,
            "frames": cropped_frames,
            "indices": indices,
        }
    )
    return result


# ---------------------------------------------------------------------------
# Visualization and saving
# ---------------------------------------------------------------------------
def draw_roi(
    frame: np.ndarray,
    bbox: Sequence[Any],
    color: Tuple[int, int, int] = (0, 255, 0),
    thickness: int = 2,
) -> Optional[np.ndarray]:
    """
    Return a copy of the frame with the ROI rectangle drawn.

    Parameters
    ----------
    frame : np.ndarray
        Input frame.
    bbox : Sequence[Any]
        ROI as ``(x, y, width, height)``.
    color : Tuple[int, int, int]
        BGR rectangle colour.
    thickness : int
        Rectangle line thickness.

    Returns
    -------
    Optional[np.ndarray]
        Annotated copy, or ``None`` if inputs are invalid.
    """
    if frame is None or getattr(frame, "size", 0) == 0:
        return None

    roi, _ = validate_roi(bbox, frame.shape)
    if roi is None:
        return None

    x, y, w, h = roi
    annotated = frame.copy()
    cv2.rectangle(annotated, (x, y), (x + w, y + h), color, thickness)
    return annotated


def save_roi_samples(
    roi_frames: Sequence[np.ndarray],
    output_dir: str = "outputs",
    num_samples: int = 3,
    prefix: str = "chest_roi",
) -> List[str]:
    """
    Save a few evenly spaced cropped ROI frames as PNG files.

    Parameters
    ----------
    roi_frames : Sequence[np.ndarray]
        Cropped chest ROI frames.
    output_dir : str
        Destination directory. Created if it does not exist.
    num_samples : int
        Maximum number of frames to save. Values <= 0 save nothing.
    prefix : str
        File name prefix.

    Returns
    -------
    List[str]
        Paths of the saved PNG files.
    """
    if not roi_frames or num_samples <= 0:
        return []

    output_dir = output_dir or "outputs"
    os.makedirs(output_dir, exist_ok=True)

    count = min(num_samples, len(roi_frames))
    if count == 1:
        indices = [0]
    else:
        step = (len(roi_frames) - 1) / (count - 1)
        indices = [int(round(i * step)) for i in range(count)]

    saved_paths: List[str] = []
    for order, index in enumerate(indices):
        frame = roi_frames[index]
        if frame is None or getattr(frame, "size", 0) == 0:
            continue

        file_path = os.path.join(
            output_dir, f"{prefix}_{order:02d}_frame{index:04d}.png"
        )
        if cv2.imwrite(file_path, frame):
            saved_paths.append(file_path)

    return saved_paths


def save_roi_overlay(
    frame: np.ndarray,
    bbox: Sequence[Any],
    output_dir: str = "outputs",
    filename: str = "chest_roi_overlay.png",
) -> Optional[str]:
    """
    Save a copy of a frame with the ROI rectangle drawn on it.

    Parameters
    ----------
    frame : np.ndarray
        Frame to annotate (normally the first video frame).
    bbox : Sequence[Any]
        ROI as ``(x, y, width, height)``.
    output_dir : str
        Destination directory.
    filename : str
        Output file name.

    Returns
    -------
    Optional[str]
        Saved path, or ``None`` if the overlay could not be created.
    """
    annotated = draw_roi(frame, bbox)
    if annotated is None:
        return None

    output_dir = output_dir or "outputs"
    os.makedirs(output_dir, exist_ok=True)
    file_path = os.path.join(output_dir, filename)
    if cv2.imwrite(file_path, annotated):
        return file_path
    return None


def display_roi_frames(
    images: Sequence[np.ndarray],
    window_name: str = "Chest ROI",
    wait_ms: int = 0,
) -> bool:
    """
    Display images in OpenCV windows.

    Parameters
    ----------
    images : Sequence[np.ndarray]
        Images to display.
    window_name : str
        Base window title.
    wait_ms : int
        Milliseconds to wait for a key press. ``0`` waits indefinitely
        (press any key to close).

    Returns
    -------
    bool
        True if the windows were displayed, False if the GUI is unavailable
        or there were no images. Saved files remain available either way.
    """
    valid_images = [
        image
        for image in images
        if image is not None and getattr(image, "size", 0) > 0
    ]
    if not valid_images:
        return False

    if not hasattr(cv2, "imshow"):
        return False

    try:
        for index, image in enumerate(valid_images):
            cv2.imshow(f"{window_name} - {index + 1}", image)
        cv2.waitKey(wait_ms)
        cv2.destroyAllWindows()
        return True
    except cv2.error:
        return False
