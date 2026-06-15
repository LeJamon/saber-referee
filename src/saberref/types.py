"""The data contracts (SPEC.md §5).

The `Timeline` is the boundary between perception (ML/CV) and reasoning
(the deterministic right-of-way engine). Everything here round-trips to JSON so
the reasoning layer can be driven entirely from hand-authored fixtures.
"""

from __future__ import annotations

import math
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field

Vec2 = tuple[float, float]


class Side(StrEnum):
    LEFT = "left"
    RIGHT = "right"


class Target(StrEnum):
    VALID = "valid"
    INVALID = "invalid"
    OFF = "off"


class EventKind(StrEnum):
    ATTACK_START = "attack_start"
    ATTACK_DIES = "attack_dies"
    LUNGE = "lunge"
    ADVANCE = "advance"
    RETREAT = "retreat"
    POINT_IN_LINE = "point_in_line"
    BLADE_CONTACT = "blade_contact"
    PARRY = "parry"
    TOUCH = "touch"


class Verdict(StrEnum):
    LEFT = "left"
    RIGHT = "right"
    NONE = "none"
    ABSTAIN = "abstain"


class Priority(StrEnum):
    """Who holds right-of-way for the phrase (v1 output — independent of touches).

    The fencers supply the lights: with two lights the priority holder scores;
    SIMULTANEOUS means replay; UNCLEAR means the AI defers ("check it yourselves").
    """

    LEFT = "left"
    RIGHT = "right"
    SIMULTANEOUS = "simultaneous"
    UNCLEAR = "unclear"


class FencerPose(BaseModel):
    side: Side
    joints: dict[str, tuple[float, float, float]] = Field(default_factory=dict)
    bbox: tuple[float, float, float, float] | None = None  # x1, y1, x2, y2

    @property
    def arm_angle(self) -> float | None:
        """Shoulder-elbow-wrist interior angle in degrees; ~180 = straight."""
        try:
            sh, el, wr = self.joints["shoulder"], self.joints["elbow"], self.joints["wrist"]
        except KeyError:
            return None
        a = (sh[0] - el[0], sh[1] - el[1])
        b = (wr[0] - el[0], wr[1] - el[1])
        na, nb = math.hypot(*a), math.hypot(*b)
        if na == 0 or nb == 0:
            return None
        cos = max(-1.0, min(1.0, (a[0] * b[0] + a[1] * b[1]) / (na * nb)))
        return math.degrees(math.acos(cos))


class BladeRay(BaseModel):
    origin: Vec2
    direction: Vec2
    length: float
    tip: Vec2
    confidence: float = 1.0


class FrameState(BaseModel):
    t: float
    poses: dict[Side, FencerPose] = Field(default_factory=dict)
    blades: dict[Side, BladeRay] = Field(default_factory=dict)


class Event(BaseModel):
    t: float
    kind: EventKind
    side: Side
    data: dict[str, Any] = Field(default_factory=dict)
    confidence: float = 1.0


class Timeline(BaseModel):
    events: list[Event] = Field(default_factory=list)

    def ordered(self) -> list[Event]:
        return sorted(self.events, key=lambda e: e.t)


class Call(BaseModel):
    point: Verdict
    explanation: str
    trace: list[str] = Field(default_factory=list)
    confidence: float = 1.0
    timeline: Timeline | None = None


class PriorityCall(BaseModel):
    priority: Priority
    explanation: str
    trace: list[str] = Field(default_factory=list)
    confidence: float = 1.0
    timeline: Timeline | None = None
