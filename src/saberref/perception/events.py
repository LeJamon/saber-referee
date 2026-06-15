"""Event extraction: a stream of per-frame `FrameState` → a `Timeline` (SPEC.md §6.4).

Pure logic over poses and blade rays — no CV here. State machines per fencer plus
cross-fencer blade-contact / touch detection. Testable with synthetic frames.

Compound-attack detection is left to a later milestone; attacks default to simple
(see SPEC.md §2.5). Touch geometry is approximate and only used on the camera-only
path; when an apparatus signal is present it is the trusted source (§6.3).
"""

from __future__ import annotations

from collections.abc import Iterable

from ..config import PerceptionConfig
from ..types import Event, EventKind, FencerPose, FrameState, Side, Target, Timeline
from . import geometry as g


def _other(side: Side) -> Side:
    return Side.RIGHT if side is Side.LEFT else Side.LEFT


def _xy(pose: FencerPose, name: str) -> g.Vec2 | None:
    j = pose.joints.get(name)
    return (j[0], j[1]) if j else None


def _torso_center(pose: FencerPose) -> g.Vec2 | None:
    sh, hp = _xy(pose, "shoulder"), _xy(pose, "hip")
    if sh and hp:
        return g.midpoint(sh, hp)
    return sh or hp


def _pose_conf(pose: FencerPose) -> float:
    confs = [j[2] for j in pose.joints.values()]
    return min(confs) if confs else 1.0


class EventExtractor:
    """Consumes `FrameState`s in time order and emits convention `Event`s."""

    def __init__(self, cfg: PerceptionConfig | None = None):
        self.cfg = cfg or PerceptionConfig()
        self.attacking = {Side.LEFT: False, Side.RIGHT: False}
        self.in_line = {Side.LEFT: False, Side.RIGHT: False}
        self.touched = {Side.LEFT: False, Side.RIGHT: False}
        self.prev: FrameState | None = None

    def feed(self, frames: Iterable[FrameState]) -> Timeline:
        events: list[Event] = []
        for fs in frames:
            events.extend(self.step(fs))
        return Timeline(events=events)

    def step(self, fs: FrameState) -> list[Event]:
        out: list[Event] = []
        for side in (Side.LEFT, Side.RIGHT):
            out.extend(self._per_fencer(side, fs))
        out.extend(self._blade_contact(fs))
        out.extend(self._touches(fs))
        self.prev = fs
        return out

    def _per_fencer(self, side: Side, fs: FrameState) -> list[Event]:
        pose = fs.poses.get(side)
        if pose is None:
            return []
        cfg, opp, out = self.cfg, _other(side), []
        conf = _pose_conf(pose)
        angle = pose.arm_angle
        straight = angle is not None and angle >= cfg.arm_straight
        bent = angle is not None and angle <= cfg.arm_bent
        v = self._forward_velocity(side, fs)
        approaching = self._approaching(side, fs)

        if (
            straight
            and abs(v) <= cfg.inline_speed_max
            and not self.attacking[opp]
            and not self.attacking[side]
            and not self.in_line[side]
        ):
            out.append(Event(t=fs.t, kind=EventKind.POINT_IN_LINE, side=side, confidence=conf))
            self.in_line[side] = True

        if straight and approaching and not self.attacking[side]:
            out.append(Event(t=fs.t, kind=EventKind.ATTACK_START, side=side, confidence=conf))
            self.attacking[side] = True
            self.in_line[side] = False

        if self.attacking[side] and bent:
            out.append(Event(t=fs.t, kind=EventKind.ATTACK_DIES, side=side, confidence=conf))
            self.attacking[side] = False

        if v >= cfg.lunge_v:
            out.append(Event(t=fs.t, kind=EventKind.LUNGE, side=side, confidence=conf))
        return out

    def _forward_velocity(self, side: Side, fs: FrameState) -> float:
        if self.prev is None:
            return 0.0
        pose, prev_pose = fs.poses.get(side), self.prev.poses.get(side)
        if pose is None or prev_pose is None:
            return 0.0
        now, was = _xy(pose, "hip"), _xy(prev_pose, "hip")
        dt = fs.t - self.prev.t
        if now is None or was is None or dt <= 0:
            return 0.0
        opp_pose = fs.poses.get(_other(side))
        opp_c = _torso_center(opp_pose) if opp_pose else None
        sign = 1.0 if (opp_c is None or opp_c[0] >= now[0]) else -1.0
        return sign * (now[0] - was[0]) / dt

    def _approaching(self, side: Side, fs: FrameState) -> bool:
        if self.prev is None:
            return False
        blade, prev_blade = fs.blades.get(side), self.prev.blades.get(side)
        opp, prev_opp = fs.poses.get(_other(side)), self.prev.poses.get(_other(side))
        if not (blade and prev_blade and opp and prev_opp):
            return False
        c, pc = _torso_center(opp), _torso_center(prev_opp)
        if c is None or pc is None:
            return False
        return g.dist(blade.tip, c) < g.dist(prev_blade.tip, pc)

    def _blade_contact(self, fs: FrameState) -> list[Event]:
        bl, br = fs.blades.get(Side.LEFT), fs.blades.get(Side.RIGHT)
        if not (bl and br and self.prev):
            return []
        if g.segments_intersect(bl.origin, bl.tip, br.origin, br.tip) is None:
            return []
        if self._rel_blade_speed(fs) < self.cfg.contact_v:
            return []
        conf = min(bl.confidence, br.confidence)
        parrier = self._classify_parry(fs)
        if parrier is not None:
            return [Event(t=fs.t, kind=EventKind.PARRY, side=parrier, confidence=conf)]
        return [Event(t=fs.t, kind=EventKind.BLADE_CONTACT, side=Side.LEFT, confidence=conf)]

    def _rel_blade_speed(self, fs: FrameState) -> float:
        if self.prev is None:
            return 0.0
        dt = fs.t - self.prev.t
        if dt <= 0:
            return 0.0
        speeds = []
        for side in (Side.LEFT, Side.RIGHT):
            b, pb = fs.blades.get(side), self.prev.blades.get(side)
            if b and pb:
                speeds.append(g.dist(b.tip, pb.tip) / dt)
        return sum(speeds) / len(speeds) if speeds else 0.0

    def _classify_parry(self, fs: FrameState) -> Side | None:
        """The non-attacking fencer whose blade tip moved most onto the contact."""
        if self.prev is None:
            return None
        best, best_disp = None, -1.0
        for side in (Side.LEFT, Side.RIGHT):
            b, pb = fs.blades.get(side), self.prev.blades.get(side)
            if not (b and pb):
                return None
            disp = g.dist(b.tip, pb.tip)
            if not self.attacking[side] and disp > best_disp:
                best, best_disp = side, disp
        return best

    def _touches(self, fs: FrameState) -> list[Event]:
        out = []
        for side in (Side.LEFT, Side.RIGHT):
            if self.touched[side]:
                continue
            blade, opp = fs.blades.get(side), fs.poses.get(_other(side))
            if not (blade and opp):
                continue
            target = self._target_hit(blade.tip, opp)
            if target is not None:
                out.append(
                    Event(
                        t=fs.t,
                        kind=EventKind.TOUCH,
                        side=side,
                        data={"target": target.value, "source": "camera"},
                        confidence=blade.confidence,
                    )
                )
                self.touched[side] = True
        return out

    def _target_hit(self, tip: g.Vec2, opp: FencerPose) -> Target | None:
        sh, hp = _xy(opp, "shoulder"), _xy(opp, "hip")
        if sh is None or hp is None:
            return None
        m = self.cfg.target_margin
        lo, hi = min(sh[0], hp[0]) - m, max(sh[0], hp[0]) + m
        if not (lo <= tip[0] <= hi):
            return None
        # Valid target is everything above the waist (image y grows downward).
        return Target.VALID if tip[1] <= hp[1] else Target.OFF
