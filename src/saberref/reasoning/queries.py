"""Pure timeline queries used by the right-of-way engine (SPEC.md §7.2)."""

from __future__ import annotations

from ..types import Event, EventKind, Side

# Actions that establish priority for their side.
_PRIORITY_START = (EventKind.ATTACK_START, EventKind.POINT_IN_LINE)


def other(side: Side) -> Side:
    return Side.RIGHT if side is Side.LEFT else Side.LEFT


def touch_events(events: list[Event]) -> list[Event]:
    return [e for e in events if e.kind is EventKind.TOUCH]


def surviving_attacks(events: list[Event], until_t: float) -> dict[Side, Event]:
    """Per side, the priority-establishing action still live at `until_t`.

    A side's priority is (re)established by ATTACK_START / POINT_IN_LINE and
    ended by ATTACK_DIES (the fencer withdrawing the threat). Being parried is
    handled separately by the engine, not here.
    """
    ordered = sorted(events, key=lambda e: e.t)
    result: dict[Side, Event] = {}
    for side in (Side.LEFT, Side.RIGHT):
        live: Event | None = None
        for e in ordered:
            if e.t > until_t:
                break
            if e.side is not side:
                continue
            if e.kind in _PRIORITY_START:
                live = e
            elif e.kind is EventKind.ATTACK_DIES:
                live = None
        if live is not None:
            result[side] = live
    return result


def parry_by(events: list[Event], side: Side, after: float) -> Event | None:
    return next(
        (e for e in events if e.kind is EventKind.PARRY and e.side is side and e.t > after),
        None,
    )


def attack_by(events: list[Event], side: Side, after: float) -> Event | None:
    ordered = sorted(events, key=lambda e: e.t)
    return next(
        (e for e in ordered if e.kind is EventKind.ATTACK_START and e.side is side and e.t > after),
        None,
    )


def touch_of(touches: list[Event], side: Side) -> Event | None:
    return next((e for e in touches if e.side is side), None)


def min_confidence(events: list[Event]) -> float:
    confs = [e.confidence for e in events]
    return min(confs) if confs else 1.0
