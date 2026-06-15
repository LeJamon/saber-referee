"""Temporal smoothing of pose keypoints (SPEC.md §6.1).

Per-frame pose is jittery (small/distant fencers, model noise), which makes boxes
wobble, the pose-derived blade flicker, and arm angles oscillate into spurious
attack/recovery events. An exponential moving average per joint steadies all of
that; a low-confidence detection holds the previous value instead of jumping.
Pure math — no CV deps.
"""

from __future__ import annotations

from ..config import PerceptionConfig
from ..types import FencerPose, Side

_CONF_FLOOR = 0.3


class PoseSmoother:
    def __init__(self, cfg: PerceptionConfig | None = None):
        self.s = max(0.0, min(0.95, (cfg or PerceptionConfig()).pose_smoothing))
        self.prev: dict[Side, FencerPose] = {}

    def smooth(self, poses: dict[Side, FencerPose]) -> dict[Side, FencerPose]:
        s, out = self.s, {}
        for side, pose in poses.items():
            prev = self.prev.get(side)
            joints = {}
            for name, (x, y, c) in pose.joints.items():
                pj = prev.joints.get(name) if prev else None
                if pj is None:
                    joints[name] = (x, y, c)
                elif c < _CONF_FLOOR:
                    joints[name] = pj  # weak detection → keep the last good position
                else:
                    joints[name] = ((1 - s) * x + s * pj[0], (1 - s) * y + s * pj[1], c)
            bbox = pose.bbox
            if prev is not None and prev.bbox is not None and bbox is not None:
                bbox = tuple((1 - s) * b + s * p for b, p in zip(bbox, prev.bbox, strict=False))
            smoothed = FencerPose(side=side, joints=joints, bbox=bbox)
            self.prev[side] = smoothed
            out[side] = smoothed
        return out
