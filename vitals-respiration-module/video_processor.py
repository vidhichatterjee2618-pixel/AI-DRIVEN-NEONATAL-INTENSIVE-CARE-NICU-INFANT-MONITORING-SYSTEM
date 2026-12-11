"""
Video loading and frame extraction for the NICU respiration module.

This module opens pre-recorded infant videos (MP4 and other common formats),
validates them, reports metadata, and extracts frames together with their
timestamps. It does NOT perform chest ROI extraction or respiration
estimation; those live in their own modules.

Design principles
-----------------
* Never fabricate FPS, timestamps, or frame data. Unavailable values are
  reported as ``None``.
* Invalid paths, unsupported formats, corrupted videos, invalid FPS, empty
  videos, and missing frames are handled gracefully with meaningful messages
  instead of silent failures.
* All functions are reusable, so other modules can import them directly.
"""

from __future__ import annotations

import math
import os
from typing import Any, Dict, List, Optional, Tuple

import cv2
import numpy as np


# Video file extensions that this module accepts. OpenCV may still fail to
# decode a file with a listed extension if its codec is unsupported; that is
# detected separately when the file is opened.
SUPPORTED_VIDEO_EXTENSIONS = {
    ".mp4",
    ".m4v",
    ".avi",
    ".mov",
    ".mkv",
    ".webm",
    ".wmv",
    ".flv",
}


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------
def _as_finite_float(value: Any) -> Optional[float]:
    """
    Convert a value to a finite float, or return None.

    Used to guard against OpenCV returning NaN, infinity, or non-numeric
    property values for broken or unusual video files.
    """
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    return number


def _validate_video_path(video_path: str) -> Optional[str]:
    """
    Validate that a path exists, is a file, and has a supported extension.

    Parameters
    ----------
    video_path : str
        Candidate path to a video file.

    Returns
    -------
    Optional[str]
        ``None`` if the path is valid, otherwise a human-readable error
        message explaining what is wrong.
    """
    if not video_path or not isinstance(video_path, str):
        return "No video path was provided."

    if not os.path.exists(video_path):
        return f"Video file does not exist: {video_path}"

    if not os.path.isfile(video_path):
        return f"Path is not a file: {video_path}"

    extension = os.path.splitext(video_path)[1].lower()
    if extension not in SUPPORTED_VIDEO_EXTENSIONS:
        supported = ", ".join(sorted(SUPPORTED_VIDEO_EXTENSIONS))
        return (
            f"Unsupported video format '{extension or '(no extension)'}'. "
            f"Supported formats: {supported}"
        )

    return None


def _is_valid_fps(fps: Optional[float]) -> bool:
    """Return True only if ``fps`` is a positive, finite number."""
    return fps is not None and math.isfinite(fps) and fps > 0


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------
def load_video(
    video_path: str,
) -> Tuple[Optional[cv2.VideoCapture], Optional[str]]:
    """
    Open a video file and validate that it exists and can be read.

    Parameters
    ----------
    video_path : str
        Path to the input video file.

    Returns
    -------
    Tuple[Optional[cv2.VideoCapture], Optional[str]]
        ``(capture, error)``.

        * On success: ``capture`` is an open ``cv2.VideoCapture`` positioned
          at frame 0, and ``error`` is ``None``.
        * On failure: ``capture`` is ``None`` and ``error`` explains why
          (missing file, unsupported format, unreadable/corrupted video, or
          empty video).

    Notes
    -----
    The caller owns the returned capture and must release it with
    :func:`release_video` when finished.
    """
    error = _validate_video_path(video_path)
    if error is not None:
        return None, error

    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        cap.release()
        return None, (
            "OpenCV could not open the video. It may be corrupted, "
            f"unreadable, or use an unsupported codec: {video_path}"
        )

    # Probe readability. A grab attempt tells us whether the container
    # actually contains at least one decodable frame.
    grabbed = cap.grab()
    if not grabbed:
        cap.release()
        return None, (
            "The video opened but no frames could be read. "
            f"It may be empty or corrupted: {video_path}"
        )

    # Reopen so the caller always starts at frame 0. Reopening is more
    # reliable than seeking, which some backends do not support.
    cap.release()
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        cap.release()
        return None, f"Could not reopen the video after validation: {video_path}"

    return cap, None


def get_video_metadata(video_path: str) -> Dict[str, Any]:
    """
    Read metadata from a video file.

    Parameters
    ----------
    video_path : str
        Path to the input video file.

    Returns
    -------
    Dict[str, Any]
        Result dictionary with the following keys:

        ``success`` : bool
            True if metadata was read successfully.
        ``error`` : Optional[str]
            Error message when ``success`` is False, otherwise None.
        ``warnings`` : List[str]
            Non-fatal issues, such as an invalid FPS.
        ``path`` : Optional[str]
            The path that was inspected.
        ``fps`` : Optional[float]
            Frames per second. ``None`` if missing or invalid.
        ``frame_count`` : Optional[int]
            Total frame count reported by the container. ``None`` if
            missing, zero, or otherwise unusable.
        ``width`` : Optional[int]
        ``height`` : Optional[int]
        ``duration_seconds`` : Optional[float]
            ``frame_count / fps`` when both are valid, otherwise ``None``.

    Notes
    -----
    Values are never fabricated. If the container does not report a
    property (or reports an invalid one), the corresponding value is
    ``None`` and a warning is added.
    """
    result: Dict[str, Any] = {
        "success": False,
        "error": None,
        "warnings": [],
        "path": video_path if isinstance(video_path, str) else None,
        "fps": None,
        "frame_count": None,
        "width": None,
        "height": None,
        "duration_seconds": None,
    }

    cap, error = load_video(video_path)
    if cap is None:
        result["error"] = error
        return result

    try:
        raw_fps = _as_finite_float(cap.get(cv2.CAP_PROP_FPS))
        raw_frame_count = _as_finite_float(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        raw_width = _as_finite_float(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        raw_height = _as_finite_float(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

        # FPS: only accept a positive, finite value. Otherwise report None
        # instead of inventing a frame rate.
        if _is_valid_fps(raw_fps):
            fps = float(raw_fps)
        else:
            fps = None
            if raw_fps is None:
                result["warnings"].append(
                    "The video does not report a usable FPS. "
                    "Duration and timestamps cannot be computed."
                )
            else:
                result["warnings"].append(
                    f"The video reports an invalid FPS ({raw_fps}). "
                    "Duration and timestamps cannot be computed."
                )

        # Frame count: only accept a positive value.
        if raw_frame_count is not None and raw_frame_count > 0:
            frame_count = int(raw_frame_count)
        else:
            frame_count = None
            result["warnings"].append(
                "The video does not report a usable frame count. "
                "The actual number of readable frames will be counted "
                "during extraction."
            )

        width = int(raw_width) if raw_width is not None and raw_width > 0 else None
        height = int(raw_height) if raw_height is not None and raw_height > 0 else None
        if width is None or height is None:
            result["warnings"].append(
                "The video does not report a usable resolution."
            )

        duration = None
        if fps is not None and frame_count is not None:
            duration = frame_count / fps

        result.update(
            {
                "success": True,
                "fps": fps,
                "frame_count": frame_count,
                "width": width,
                "height": height,
                "duration_seconds": duration,
            }
        )
        return result

    except Exception as exc:  # noqa: BLE001 - report any backend-specific failure
        result["error"] = f"Failed to read video metadata: {exc}"
        return result
    finally:
        release_video(cap)


def extract_frames(video_path: str) -> Dict[str, Any]:
    """
    Extract all frames and their timestamps from a video file.

    Parameters
    ----------
    video_path : str
        Path to the input video file.

    Returns
    -------
    Dict[str, Any]
        Result dictionary with the following keys:

        ``success`` : bool
            True if frames were read.
        ``error`` : Optional[str]
            Error message when ``success`` is False, otherwise None.
        ``warnings`` : List[str]
            Non-fatal issues, such as an invalid FPS or fewer frames than
            the container advertised.
        ``frames`` : List[np.ndarray]
            Frames in BGR order, exactly as decoded by OpenCV.
        ``timestamps`` : List[Optional[float]]
            Timestamp of each frame in seconds, computed as
            ``frame_index / fps``. Entries are ``None`` when the FPS is
            invalid, because timestamps cannot be derived without it.
        ``fps`` : Optional[float]
            The FPS used for timestamp computation, or None.
        ``metadata`` : Dict[str, Any]
            The result of :func:`get_video_metadata`.
        ``frames_read`` : int
            Number of frames actually read.
        ``frames_expected`` : Optional[int]
            Frame count advertised by the container, or None.

    Notes
    -----
    Extraction stops at the first unreadable frame. If the number of frames
    read differs from the advertised frame count, a warning is added rather
    than inventing or duplicating missing frames.
    """
    result: Dict[str, Any] = {
        "success": False,
        "error": None,
        "warnings": [],
        "frames": [],
        "timestamps": [],
        "fps": None,
        "metadata": {},
        "frames_read": 0,
        "frames_expected": None,
    }

    metadata = get_video_metadata(video_path)
    result["metadata"] = metadata
    if not metadata["success"]:
        result["error"] = metadata["error"]
        return result

    cap, error = load_video(video_path)
    if cap is None:
        result["error"] = error
        return result

    fps = metadata["fps"]
    fps_valid = _is_valid_fps(fps)
    result["fps"] = fps
    result["frames_expected"] = metadata["frame_count"]

    frames: List[np.ndarray] = []
    timestamps: List[Optional[float]] = []

    try:
        frame_index = 0
        while True:
            ret, frame = cap.read()
            if not ret or frame is None:
                break
            frames.append(frame)
            # Derive the timestamp from the real frame index and real FPS.
            # If FPS is invalid we store None rather than a made-up value.
            timestamps.append(frame_index / fps if fps_valid else None)
            frame_index += 1
    except Exception as exc:  # noqa: BLE001 - report any backend-specific failure
        result["error"] = f"Failed while reading frames: {exc}"
        result["frames"] = frames
        result["timestamps"] = timestamps
        result["frames_read"] = len(frames)
        return result
    finally:
        release_video(cap)

    result["frames"] = frames
    result["timestamps"] = timestamps
    result["frames_read"] = len(frames)

    if len(frames) == 0:
        result["error"] = "No frames could be read from the video."
        return result

    if not fps_valid:
        result["warnings"].append(
            "Invalid or missing FPS. Timestamps are reported as None "
            "instead of being fabricated."
        )

    expected = metadata["frame_count"]
    if expected is not None and len(frames) < expected:
        result["warnings"].append(
            f"Only {len(frames)} of {expected} advertised frames were readable. "
            "The video may have missing or corrupted frames near the end."
        )

    result["success"] = True
    return result


def save_sample_frames(
    frames: List[np.ndarray],
    timestamps: Optional[List[Optional[float]]] = None,
    output_dir: str = "outputs",
    num_samples: int = 3,
    prefix: str = "sample_frame",
) -> List[str]:
    """
    Save a few evenly spaced frames to disk for visual inspection.

    Parameters
    ----------
    frames : List[np.ndarray]
        Extracted frames.
    timestamps : Optional[List[Optional[float]]]
        Timestamps aligned with ``frames``. When available they are included
        in the file name; otherwise the frame index is used.
    output_dir : str
        Directory to write PNG files into. Created if it does not exist.
    num_samples : int
        Maximum number of frames to save. Values <= 0 save nothing.
    prefix : str
        Prefix for the saved file names.

    Returns
    -------
    List[str]
        Paths of the images that were written. Empty if no frames were saved.
    """
    if not frames or num_samples <= 0:
        return []

    output_dir = output_dir or "outputs"
    os.makedirs(output_dir, exist_ok=True)

    count = min(num_samples, len(frames))
    if count == 1:
        indices = [0]
    else:
        step = (len(frames) - 1) / (count - 1)
        indices = [int(round(i * step)) for i in range(count)]

    # Remove any accidental duplicates while preserving order.
    unique_indices: List[int] = []
    for index in indices:
        if index not in unique_indices:
            unique_indices.append(index)

    saved_paths: List[str] = []
    for order, index in enumerate(unique_indices):
        frame = frames[index]
        if frame is None or getattr(frame, "size", 0) == 0:
            continue

        timestamp = None
        if timestamps is not None and 0 <= index < len(timestamps):
            timestamp = timestamps[index]

        if timestamp is not None:
            filename = f"{prefix}_{order:02d}_t{timestamp:.2f}s.png"
        else:
            filename = f"{prefix}_{order:02d}_frame{index:04d}.png"

        file_path = os.path.join(output_dir, filename)
        if cv2.imwrite(file_path, frame):
            saved_paths.append(file_path)

    return saved_paths


def display_video_info(video_path: str) -> bool:
    """
    Print video metadata in a human-readable format.

    Parameters
    ----------
    video_path : str
        Path to the input video file.

    Returns
    -------
    bool
        True if metadata was displayed successfully, False otherwise.
    """
    metadata = get_video_metadata(video_path)

    print("=" * 64)
    print(" Video Information")
    print("=" * 64)

    if not metadata["success"]:
        print(f" File path : {metadata.get('path')}")
        print(" Status    : ERROR")
        print(f" Reason    : {metadata['error']}")
        for warning in metadata["warnings"]:
            print(f" Warning   : {warning}")
        print("=" * 64)
        return False

    fps = metadata["fps"]
    frame_count = metadata["frame_count"]
    width = metadata["width"]
    height = metadata["height"]
    duration = metadata["duration_seconds"]

    fps_text = f"{fps:.2f}" if fps is not None else "unavailable (invalid or missing)"
    count_text = f"{frame_count}" if frame_count is not None else "unavailable"
    resolution_text = (
        f"{width} x {height}" if width is not None and height is not None else "unavailable"
    )
    duration_text = f"{duration:.2f} seconds" if duration is not None else "unavailable"

    print(f" File path      : {metadata['path']}")
    print(f" FPS            : {fps_text}")
    print(f" Total frames   : {count_text}")
    print(f" Resolution     : {resolution_text}")
    print(f" Duration       : {duration_text}")

    for warning in metadata["warnings"]:
        print(f" Warning        : {warning}")

    print("=" * 64)
    return True


def release_video(cap: Optional[cv2.VideoCapture]) -> None:
    """
    Release a video capture object safely.

    Parameters
    ----------
    cap : Optional[cv2.VideoCapture]
        Video capture object to release. Passing None is safe.
    """
    if cap is not None:
        cap.release()
