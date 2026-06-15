"""Pose-derived blade estimate (SPEC.md §6.2).

The blade is a rigid extension of the hand, so instead of detecting blade pixels
(which motion-blur to nothing at club frame rates) we project the ray from the
weapon hand along the forearm direction (the best hand-orientation proxy in
COCO-17, which has only the wrist). Length is scaled to the forearm so it tracks
the fencer's apparent size. Pure geometry — no image, no CV deps.

A whole-body model (hand keypoints → hand long axis) would refine the direction;
that's the Phase-2 upgrade. This is blur-immune and works today.
"""

from __future__ import annotations

from ..config import PerceptionConfig
from ..types import BladeRay, FencerPose
from . import geometry as g


def _xy(pose: FencerPose, name: str) -> g.Vec2 | None:
    j = pose.joints.get(name)
    return (j[0], j[1]) if j else None


def blade_from_pose(pose: FencerPose, cfg: PerceptionConfig | None = None) -> BladeRay | None:
    cfg = cfg or PerceptionConfig()
    guard, elbow = _xy(pose, "wrist"), _xy(pose, "elbow")
    if guard is None or elbow is None:
        return None
    forearm = g.sub(guard, elbow)
    # Prefer the hand's long axis (wrist→knuckles) when available — it follows the
    # blade far better than the forearm; fall back to the forearm otherwise.
    knuckles = _xy(pose, "knuckles")
    confs = [pose.joints["wrist"][2], pose.joints["elbow"][2]]
    if knuckles is not None:
        direction = g.unit(g.sub(knuckles, guard))
        confs.append(pose.joints["knuckles"][2])
    else:
        direction = g.unit(forearm)
    if direction == (0.0, 0.0):
        return None
    length = cfg.blade_len_scale * g.norm(forearm)
    tip = (guard[0] + direction[0] * length, guard[1] + direction[1] * length)
    return BladeRay(
        origin=guard,
        direction=direction,
        length=length,
        tip=tip,
        confidence=min(confs),
    )
