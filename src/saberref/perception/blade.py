"""Hand-anchored blade tracker (SPEC.md §6.2).

The blade leaves the weapon hand, so we never search the whole frame freely:
detect line segments, keep only those starting near the guard and lying within a
cone around the forearm, then smooth the chosen ray (angle, length) with a small
constant-velocity Kalman filter so blur/occlusion frames coast on the motion model.

The classical detection is verifiable on synthetic lines; real-footage robustness
(motion gating, two crossing blades) is the next calibration step.
"""

from __future__ import annotations

import math

import cv2
import numpy as np

from ..config import PerceptionConfig
from ..types import BladeRay, FencerPose
from . import geometry as g


class _Kalman:
    """4-state [angle, length, d_angle, d_length] constant-velocity filter."""

    def __init__(self) -> None:
        self.x: np.ndarray | None = None
        self.P = np.eye(4) * 1e3
        self.F = np.array([[1, 0, 1, 0], [0, 1, 0, 1], [0, 0, 1, 0], [0, 0, 0, 1]], float)
        self.H = np.array([[1, 0, 0, 0], [0, 1, 0, 0]], float)
        self.Q = np.eye(4) * 1e-2
        self.R = np.eye(2) * 1.0

    def predict(self) -> None:
        if self.x is None:
            return
        self.x = self.F @ self.x
        self.P = self.F @ self.P @ self.F.T + self.Q

    def correct(self, angle: float, length: float) -> None:
        if self.x is None:
            self.x = np.array([angle, length, 0.0, 0.0], float)
            return
        z = np.array([angle, length], float)
        y = z - self.H @ self.x
        s = self.H @ self.P @ self.H.T + self.R
        k = self.P @ self.H.T @ np.linalg.inv(s)
        self.x = self.x + k @ y
        self.P = (np.eye(4) - k @ self.H) @ self.P


def _xy(pose: FencerPose, name: str) -> g.Vec2 | None:
    j = pose.joints.get(name)
    return (j[0], j[1]) if j else None


class BladeTracker:
    def __init__(self, cfg: PerceptionConfig | None = None):
        self.cfg = cfg or PerceptionConfig()
        self.lsd = cv2.ximgproc.createFastLineDetector()
        self.kf = _Kalman()
        self.have_lock = False

    def update(self, image: np.ndarray, pose: FencerPose) -> BladeRay | None:
        guard, elbow = _xy(pose, "wrist"), _xy(pose, "elbow")
        if guard is None or elbow is None:
            return None
        forearm = g.unit(g.sub(guard, elbow))
        det = self._detect(image, guard, forearm)

        self.kf.predict()
        if det is not None:
            self.kf.correct(*det)
            self.have_lock = True
            conf = 1.0
        elif self.have_lock:
            conf = 0.4
        else:
            return None

        angle, length = float(self.kf.x[0]), float(self.kf.x[1])
        direction = (math.cos(angle), math.sin(angle))
        tip = (guard[0] + length * direction[0], guard[1] + length * direction[1])
        return BladeRay(origin=guard, direction=direction, length=length, tip=tip, confidence=conf)

    def _detect(
        self, image: np.ndarray, guard: g.Vec2, forearm: g.Vec2
    ) -> tuple[float, float] | None:
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if image.ndim == 3 else image
        lines = self.lsd.detect(gray)
        if lines is None:
            return None
        cfg = self.cfg
        best: tuple[float, float] | None = None
        best_len = -1.0
        for x1, y1, x2, y2 in lines.reshape(-1, 4):
            e1, e2 = (float(x1), float(y1)), (float(x2), float(y2))
            near, far = (e1, e2) if g.dist(e1, guard) <= g.dist(e2, guard) else (e2, e1)
            if g.dist(near, guard) > cfg.guard_tol:
                continue
            seg = g.sub(far, near)
            if g.angle_between(seg, forearm) > cfg.cone_half:
                continue
            length = g.norm(seg)
            if length > cfg.max_blade_len or length <= best_len:
                continue
            best_len = length
            best = (math.atan2(seg[1], seg[0]), length)
        return best
