"""Pipeline orchestrator: per-frame states (+ optional box signal) → Call.

Apparatus-optional (SPEC.md §6.3): when a box signal is supplied it is the
trusted touch source — camera TOUCH events are dropped in its favour; the camera
still supplies the priority events (attacks, parries, lines) that the box cannot.
"""

from __future__ import annotations

from collections.abc import Iterable

from .config import JudgeConfig, PerceptionConfig
from .perception.events import EventExtractor
from .reasoning.engine import judge
from .reasoning.priority import decide_priority
from .types import Call, Event, EventKind, FrameState, PriorityCall, Timeline


def build_timeline(
    frames: Iterable[FrameState],
    box_events: list[Event] | None = None,
    perception_cfg: PerceptionConfig | None = None,
) -> Timeline:
    timeline = EventExtractor(perception_cfg).feed(frames)
    if box_events is None:
        return timeline
    kept = [e for e in timeline.events if e.kind is not EventKind.TOUCH]
    return Timeline(events=kept + list(box_events))


def analyze(
    frames: Iterable[FrameState],
    box_events: list[Event] | None = None,
    judge_cfg: JudgeConfig | None = None,
    perception_cfg: PerceptionConfig | None = None,
) -> Call:
    timeline = build_timeline(frames, box_events, perception_cfg)
    return judge(timeline, judge_cfg or JudgeConfig())


def analyze_priority(
    frames: Iterable[FrameState],
    cfg: JudgeConfig | None = None,
    perception_cfg: PerceptionConfig | None = None,
    at: float | None = None,
) -> PriorityCall:
    """v1 path: frames → who has priority at the touch time `at` (auto if None)."""
    timeline = EventExtractor(perception_cfg).feed(frames)
    return decide_priority(timeline, cfg or JudgeConfig(), at=at)
