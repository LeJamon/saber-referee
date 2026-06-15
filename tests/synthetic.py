"""Synthetic FrameState builders for tests — no video required.

Image coords: x grows right, y grows down. LEFT fencer faces +x, RIGHT faces -x.
"""

from __future__ import annotations

from saberref.perception import geometry as g
from saberref.types import BladeRay, FencerPose, FrameState, Side


def fencer(side: Side, x: float, arm: str, tip: tuple[float, float]):
    face = 1.0 if side is Side.LEFT else -1.0
    shoulder = (x, 100.0)
    if arm == "straight":
        elbow, wrist = (x + 25 * face, 100.0), (x + 50 * face, 100.0)
    else:  # en garde (bent)
        elbow, wrist = (x + 25 * face, 100.0), (x + 5 * face, 125.0)
    pts = {
        "shoulder": shoulder,
        "elbow": elbow,
        "wrist": wrist,
        "hip": (x, 150.0),
        "foot": (x, 200.0),
    }
    pose = FencerPose(side=side, joints={k: (p[0], p[1], 1.0) for k, p in pts.items()})
    blade = BladeRay(origin=wrist, direction=(face, 0.0), length=g.dist(wrist, tip), tip=tip)
    return pose, blade


def frame(t, left, right):
    return FrameState(
        t=t,
        poses={Side.LEFT: left[0], Side.RIGHT: right[0]},
        blades={Side.LEFT: left[1], Side.RIGHT: right[1]},
    )


def left_attack_frames():
    return [
        frame(
            0.0,
            fencer(Side.LEFT, 100, "bent", (110, 120)),
            fencer(Side.RIGHT, 400, "bent", (430, 100)),
        ),
        frame(
            0.1,
            fencer(Side.LEFT, 210, "straight", (280, 100)),
            fencer(Side.RIGHT, 400, "bent", (430, 100)),
        ),
        frame(
            0.2,
            fencer(Side.LEFT, 320, "straight", (390, 110)),
            fencer(Side.RIGHT, 400, "bent", (430, 100)),
        ),
    ]


def right_attack_frames():
    return [
        frame(
            0.0,
            fencer(Side.LEFT, 100, "bent", (70, 100)),
            fencer(Side.RIGHT, 400, "bent", (390, 120)),
        ),
        frame(
            0.1,
            fencer(Side.LEFT, 100, "bent", (70, 100)),
            fencer(Side.RIGHT, 290, "straight", (220, 100)),
        ),
        frame(
            0.2,
            fencer(Side.LEFT, 100, "bent", (70, 100)),
            fencer(Side.RIGHT, 180, "straight", (110, 110)),
        ),
    ]


def idle_frames():
    return [
        frame(
            t,
            fencer(Side.LEFT, 100, "bent", (110, 120)),
            fencer(Side.RIGHT, 400, "bent", (430, 100)),
        )
        for t in (0.0, 0.1, 0.2)
    ]
