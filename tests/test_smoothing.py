"""Temporal pose smoothing — pure math, no CV deps."""

from __future__ import annotations

from saberref.config import PerceptionConfig
from saberref.perception.smoothing import PoseSmoother
from saberref.types import FencerPose, Side


def _poses(x, conf=1.0):
    return {Side.LEFT: FencerPose(side=Side.LEFT, joints={"wrist": (x, 0.0, conf)})}


def test_first_frame_passes_through():
    sm = PoseSmoother(PerceptionConfig(pose_smoothing=0.5))
    out = sm.smooth(_poses(100.0))
    assert out[Side.LEFT].joints["wrist"][0] == 100.0


def test_second_frame_is_blended():
    sm = PoseSmoother(PerceptionConfig(pose_smoothing=0.5))
    sm.smooth(_poses(100.0))
    out = sm.smooth(_poses(200.0))
    assert out[Side.LEFT].joints["wrist"][0] == 150.0  # (1-.5)*200 + .5*100


def test_low_confidence_holds_previous():
    sm = PoseSmoother(PerceptionConfig(pose_smoothing=0.5))
    sm.smooth(_poses(100.0))
    out = sm.smooth(_poses(999.0, conf=0.1))  # weak detection
    assert out[Side.LEFT].joints["wrist"][0] == 100.0


def test_zero_smoothing_is_raw():
    sm = PoseSmoother(PerceptionConfig(pose_smoothing=0.0))
    sm.smooth(_poses(100.0))
    out = sm.smooth(_poses(200.0))
    assert out[Side.LEFT].joints["wrist"][0] == 200.0
