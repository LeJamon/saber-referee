"""Pose-derived blade estimate — pure geometry, no CV deps."""

from __future__ import annotations

from saberref.config import PerceptionConfig
from saberref.perception.pose_blade import blade_from_pose
from saberref.types import FencerPose, Side


def _pose(wrist, elbow, conf=1.0):
    return FencerPose(
        side=Side.LEFT,
        joints={"wrist": (*wrist, conf), "elbow": (*elbow, conf)},
    )


def test_blade_points_along_forearm():
    ray = blade_from_pose(_pose((100, 100), (60, 100)), PerceptionConfig(blade_len_scale=3.0))
    assert ray is not None
    assert ray.direction[0] > 0.99 and abs(ray.direction[1]) < 0.01
    # forearm length 40 * scale 3 = 120 → tip at x = 100 + 120
    assert abs(ray.tip[0] - 220) < 1e-6 and abs(ray.tip[1] - 100) < 1e-6


def test_missing_elbow_returns_none():
    pose = FencerPose(side=Side.LEFT, joints={"wrist": (100, 100, 1.0)})
    assert blade_from_pose(pose) is None


def test_confidence_from_joints():
    ray = blade_from_pose(_pose((100, 100), (60, 100), conf=0.5))
    assert ray is not None and ray.confidence == 0.5


def test_hand_axis_overrides_forearm():
    # Forearm points +x, but the hand (knuckles) points up → blade follows the hand.
    pose = FencerPose(
        side=Side.LEFT,
        joints={
            "wrist": (100.0, 100.0, 1.0),
            "elbow": (60.0, 100.0, 1.0),  # forearm = +x
            "knuckles": (100.0, 60.0, 1.0),  # up from the wrist
        },
    )
    ray = blade_from_pose(pose)
    assert ray is not None
    assert ray.direction[1] < -0.9 and abs(ray.direction[0]) < 0.2
