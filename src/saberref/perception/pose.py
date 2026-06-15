"""Pose adapter: RTMPose (via rtmlib) → per-fencer `FencerPose` (SPEC.md §6.1).

Maps COCO-17 keypoints to the joints the convention layer needs, assigns the two
detections to LEFT/RIGHT by torso x, and picks each fencer's *weapon arm* as the
one extended toward the opponent.

Plumbing is exercised by tests; semantic accuracy needs real fencing footage.
"""

from __future__ import annotations

import numpy as np

from ..types import FencerPose, Side

# COCO-17 indices.
_L_SH, _R_SH = 5, 6
_L_EL, _R_EL = 7, 8
_L_WR, _R_WR = 9, 10
_L_HIP, _R_HIP = 11, 12
_L_ANK, _R_ANK = 15, 16
_LEFT_ARM = (_L_SH, _L_EL, _L_WR, _L_HIP, _L_ANK)
_RIGHT_ARM = (_R_SH, _R_EL, _R_WR, _R_HIP, _R_ANK)
# COCO-WholeBody hand keypoint base indices (21 per hand: 0=wrist, then 5/9/13/17 = MCPs).
_L_HAND, _R_HAND = 91, 112


def _centroid_x(kp: np.ndarray) -> float:
    return float(np.mean([kp[_L_SH][0], kp[_R_SH][0], kp[_L_HIP][0], kp[_R_HIP][0]]))


def _to_pose(side: Side, kp: np.ndarray, sc: np.ndarray) -> FencerPose:
    # Weapon arm = the arm whose wrist reaches toward the opponent.
    left_forward = kp[_L_WR][0] >= kp[_R_WR][0]
    if side is Side.LEFT:
        arm = _LEFT_ARM if left_forward else _RIGHT_ARM
    else:
        arm = _RIGHT_ARM if left_forward else _LEFT_ARM
    sh, el, wr, hip, ank = arm
    names = {"shoulder": sh, "elbow": el, "wrist": wr, "hip": hip, "foot": ank}
    joints = {n: (float(kp[i][0]), float(kp[i][1]), float(sc[i])) for n, i in names.items()}
    # Wholebody (133 kpts): add the weapon hand's knuckle centre so the blade
    # direction can follow the hand's long axis instead of the forearm.
    if len(sc) >= 133:
        base = _L_HAND if arm is _LEFT_ARM else _R_HAND
        mcps = [base + 5, base + 9, base + 13, base + 17]  # index/middle/ring/pinky MCPs
        joints["knuckles"] = (
            float(sum(kp[i][0] for i in mcps) / 4),
            float(sum(kp[i][1] for i in mcps) / 4),
            float(sum(sc[i] for i in mcps) / 4),
        )
    return FencerPose(side=side, joints=joints, bbox=_bbox(kp, sc))


def _bbox(
    kp: np.ndarray, sc: np.ndarray, thresh: float = 0.3
) -> tuple[float, float, float, float] | None:
    pts = [kp[i] for i in range(len(sc)) if sc[i] > thresh]
    if not pts:
        return None
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return (float(min(xs)), float(min(ys)), float(max(xs)), float(max(ys)))


class PoseEstimator:
    def __init__(
        self,
        mode: str = "balanced",
        backend: str = "onnxruntime",
        device: str = "cpu",
        model: str = "body",
    ):
        import rtmlib

        cls = rtmlib.Wholebody if model == "wholebody" else rtmlib.Body
        self.model = cls(mode=mode, backend=backend, device=device)

    def estimate(self, image: np.ndarray) -> dict[Side, FencerPose]:
        keypoints, scores = self.model(image)
        people = list(zip(np.asarray(keypoints), np.asarray(scores), strict=False))
        if not people:
            return {}
        people.sort(key=lambda ks: _centroid_x(ks[0]))
        out: dict[Side, FencerPose] = {}
        for side, (kp, sc) in zip((Side.LEFT, Side.RIGHT), people[:2], strict=False):
            out[side] = _to_pose(side, kp, sc)
        return out
