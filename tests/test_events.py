"""Event extraction proven on synthetic FrameState streams, then run end-to-end
through the right-of-way engine. No video required.
"""

from __future__ import annotations

from synthetic import idle_frames, left_attack_frames, right_attack_frames

from saberref import judge
from saberref.config import JudgeConfig
from saberref.perception.events import EventExtractor
from saberref.types import EventKind, Side, Verdict


def _kinds(tl):
    return {(e.kind, e.side) for e in tl.events}


def test_left_attack_lands():
    tl = EventExtractor().feed(left_attack_frames())
    kinds = _kinds(tl)
    assert (EventKind.ATTACK_START, Side.LEFT) in kinds
    assert (EventKind.LUNGE, Side.LEFT) in kinds
    touches = [e for e in tl.events if e.kind is EventKind.TOUCH]
    assert any(e.side is Side.LEFT and e.data["target"] == "valid" for e in touches)
    assert not any(e.side is Side.RIGHT for e in touches)
    assert judge(tl, JudgeConfig()).point is Verdict.LEFT


def test_right_attack_lands():
    tl = EventExtractor().feed(right_attack_frames())
    assert (EventKind.ATTACK_START, Side.RIGHT) in _kinds(tl)
    assert judge(tl, JudgeConfig()).point is Verdict.RIGHT


def test_idle_produces_no_call():
    tl = EventExtractor().feed(idle_frames())
    assert not any(e.kind is EventKind.ATTACK_START for e in tl.events)
    assert not any(e.kind is EventKind.TOUCH for e in tl.events)
    assert judge(tl, JudgeConfig()).point is Verdict.NONE
