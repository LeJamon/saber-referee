"""Video decode (SPEC.md §4). OpenCV VideoCapture; timestamp = frame_index / fps.

Replay clips are constant-FPS, so index/fps is exact — and avoids bundling a
second ffmpeg (PyAV) alongside OpenCV.
"""

from __future__ import annotations

from collections.abc import Iterator

import cv2
import numpy as np

DEFAULT_FPS = 120.0


def read_frames(path: str, fps_override: float | None = None) -> Iterator[tuple[float, np.ndarray]]:
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        raise FileNotFoundError(f"cannot open video: {path}")
    fps = fps_override or cap.get(cv2.CAP_PROP_FPS) or 0.0
    if fps <= 0:
        fps = DEFAULT_FPS
    try:
        idx = 0
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            yield idx / fps, frame
            idx += 1
    finally:
        cap.release()
