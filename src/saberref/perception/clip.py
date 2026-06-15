"""Assemble a video clip into a `FrameState` stream: video → pose + blade per frame."""

from __future__ import annotations

from collections.abc import Iterator

import numpy as np

from ..config import PerceptionConfig
from ..types import FrameState, Side
from .blade import BladeTracker
from .pose import PoseEstimator
from .pose_blade import blade_from_pose
from .smoothing import PoseSmoother
from .video import read_frames


def states_and_images(
    path: str, perception_cfg: PerceptionConfig | None = None
) -> Iterator[tuple[FrameState, np.ndarray]]:
    cfg = perception_cfg or PerceptionConfig()
    pose_est = PoseEstimator(
        mode=cfg.pose_mode,
        backend=cfg.pose_backend,
        device=cfg.pose_device,
        model=cfg.pose_model,
    )
    smoother = PoseSmoother(cfg)
    use_image = cfg.blade_source == "image"
    trackers = {Side.LEFT: BladeTracker(cfg), Side.RIGHT: BladeTracker(cfg)} if use_image else {}
    for t, image in read_frames(path):
        poses = smoother.smooth(pose_est.estimate(image))
        blades = {}
        for side, pose in poses.items():
            ray = trackers[side].update(image, pose) if use_image else blade_from_pose(pose, cfg)
            if ray is not None:
                blades[side] = ray
        yield FrameState(t=t, poses=poses, blades=blades), image


def frames_from_clip(
    path: str, perception_cfg: PerceptionConfig | None = None
) -> Iterator[FrameState]:
    for state, _ in states_and_images(path, perception_cfg):
        yield state
