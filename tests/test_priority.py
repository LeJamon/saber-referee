"""Priority-only decision (v1) — proven from action timelines with NO touch events."""

from __future__ import annotations

from saberref.config import JudgeConfig
from saberref.reasoning.priority import decide_priority
from saberref.types import Event, EventKind, Priority, Side, Timeline

A, P, PIL = EventKind.ATTACK_START, EventKind.PARRY, EventKind.POINT_IN_LINE
L, R = Side.LEFT, Side.RIGHT
CFG = JudgeConfig()


def _tl(*events):
    return Timeline(events=list(events))


def _ev(t, kind, side, conf=1.0):
    return Event(t=t, kind=kind, side=side, confidence=conf)


def test_attack_only_gives_attacker_priority():
    assert decide_priority(_tl(_ev(0.0, A, L)), CFG).priority is Priority.LEFT


def test_parry_gives_defender_priority():
    assert decide_priority(_tl(_ev(0.0, A, R), _ev(0.2, P, L)), CFG).priority is Priority.LEFT


def test_both_attack_together_is_simultaneous():
    out = decide_priority(_tl(_ev(0.0, A, L), _ev(0.03, A, R)), CFG)
    assert out.priority is Priority.SIMULTANEOUS


def test_counter_attack_yields_to_first_attack():
    out = decide_priority(_tl(_ev(0.0, A, L), _ev(0.2, A, R)), CFG)
    assert out.priority is Priority.LEFT


def test_point_in_line_holds_priority():
    assert decide_priority(_tl(_ev(0.0, PIL, L), _ev(0.3, A, R)), CFG).priority is Priority.LEFT


def test_low_confidence_parry_is_unclear():
    out = decide_priority(_tl(_ev(0.0, A, R), _ev(0.2, P, L, conf=0.4)), CFG)
    assert out.priority is Priority.UNCLEAR
    assert "referee review" in out.explanation


def test_no_action_is_unclear():
    assert decide_priority(_tl(), CFG).priority is Priority.UNCLEAR


def test_attack_then_recovery_keeps_priority():
    # Regression: after the hit the attacker recovers (arm bends → attack_dies).
    # Priority must stay with the attacker, not collapse to SIMULTANEOUS.
    tl = _tl(
        _ev(0.0, A, L),
        _ev(0.3, EventKind.LUNGE, L),
        _ev(0.9, EventKind.ATTACK_DIES, L),  # recovery, after the exchange
    )
    assert decide_priority(tl, CFG).priority is Priority.LEFT


def test_priority_is_time_dependent():
    # Right attacks (t=0), left parries (t=0.3). The holder depends on WHEN you ask.
    tl = _tl(_ev(0.0, A, R), _ev(0.3, P, L))
    assert decide_priority(tl, CFG, at=0.2).priority is Priority.RIGHT  # before the parry
    assert decide_priority(tl, CFG, at=0.5).priority is Priority.LEFT  # after the parry


def test_both_recover_resolves_by_first_attack():
    # Right attacks first, left counter-attacks; both recover afterwards.
    tl = _tl(
        _ev(0.0, A, R),
        _ev(0.3, EventKind.LUNGE, R),
        _ev(0.5, A, L),
        _ev(0.7, EventKind.LUNGE, L),
        _ev(1.0, EventKind.ATTACK_DIES, R),
        _ev(1.1, EventKind.ATTACK_DIES, L),
    )
    assert decide_priority(tl, CFG).priority is Priority.RIGHT
