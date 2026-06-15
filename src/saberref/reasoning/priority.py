"""Priority-only decision (v1, SPEC.md §1/§7.3).

Determines who holds right-of-way from the *action sequence alone* — no touches.
The fencers read the lights themselves; the AI answers only the hard question:
who had priority. Returns LEFT / RIGHT / SIMULTANEOUS / UNCLEAR.

This drops the touch-time comparisons that `judge()` uses (riposte immediacy,
stop-hit "in time"), since v1 has no touch/timing input. A detected parry awards
the riposte; a counter-attack into a (simple) attack yields — both robust,
pose/blade-event-driven calls. Low-confidence evidence → UNCLEAR ("check it
yourselves"), which is exactly the in-doubt moment the tool is for.
"""

from __future__ import annotations

from ..config import JudgeConfig
from ..types import Event, EventKind, Priority, PriorityCall, Timeline
from .queries import attack_by, min_confidence, other, parry_by, surviving_attacks


def decide_priority(timeline: Timeline, cfg: JudgeConfig, at: float | None = None) -> PriorityCall:
    """Who holds right-of-way at the moment of the touch.

    Priority is time-indexed: it changes hands through a phrase (attack →
    parried → riposte), so the verdict is the holder at instant `at` — the touch
    time. Pass `at` when it's known (the fencers see the light); otherwise it's
    estimated as the climax of the exchange. Only events up to `at` are
    considered, so recovery, camera cuts and later phrases can't pollute the call.
    """
    events = timeline.ordered()
    t = at if at is not None else _exchange_time(events)
    upto = [e for e in events if e.t <= t]
    return _apply_unclear(_decide(upto, cfg, timeline), cfg)


def _decide(events: list[Event], cfg: JudgeConfig, timeline: Timeline) -> PriorityCall:
    trace: list[str] = []

    survivors = surviving_attacks(events, until_t=float("inf"))
    if not survivors:
        if not any(e.kind in _ACTIONS for e in events):
            return _mk(Priority.UNCLEAR, ["No attack detected — referee review."], 0.0, timeline)
        return _mk(
            Priority.SIMULTANEOUS,
            ["Neither fencer established a proper attack — no priority."],
            min_confidence(events),
            timeline,
        )

    a = min(survivors.values(), key=lambda e: e.t)
    attacker, defender = a.side, other(a.side)
    in_line = a.kind is EventKind.POINT_IN_LINE
    if in_line:
        trace.append(f"{attacker.value} held the point in line first (t={a.t:.3f}).")
    else:
        trace.append(f"{attacker.value} began a proper attack first (t={a.t:.3f}).")

    d_atk = survivors.get(defender)
    if d_atk is not None and not in_line and (d_atk.t - a.t) <= cfg.simul_window:
        trace.append(
            f"{defender.value}'s attack began within {cfg.simul_window * 1000:.0f} ms"
            " — simultaneous, no priority."
        )
        return _mk(Priority.SIMULTANEOUS, trace, min_confidence([a, d_atk]), timeline)

    parry = parry_by(events, defender, after=a.t)
    if parry is not None:
        trace.append(f"{defender.value} parried (t={parry.t:.3f}) — priority to the riposte.")
        return _mk(Priority(defender.value), trace, min_confidence([a, parry]), timeline)

    counter = attack_by(events, defender, after=a.t)
    if counter is not None:
        if in_line:
            trace.append(
                f"{defender.value} attacked into the line without deflecting — line keeps priority."
            )
        else:
            trace.append(
                f"{defender.value}'s counter-attack carries no priority against the attack."
            )
        return _mk(Priority(attacker.value), trace, min_confidence([a, counter]), timeline)

    trace.append(f"{defender.value} did not parry — the attack keeps priority.")
    return _mk(Priority(attacker.value), trace, min_confidence([a]), timeline)


def _apply_unclear(call: PriorityCall, cfg: JudgeConfig) -> PriorityCall:
    if call.priority in (Priority.UNCLEAR, Priority.SIMULTANEOUS):
        return call
    if call.confidence >= cfg.abstain_threshold:
        return call
    note = (
        f"Low-confidence evidence ({call.confidence:.2f} < "
        f"{cfg.abstain_threshold:.2f}) — referee review. "
    )
    return call.model_copy(
        update={
            "priority": Priority.UNCLEAR,
            "explanation": note + call.explanation,
            "trace": [*call.trace, "Unclear: evidence below confidence threshold."],
        }
    )


def _mk(
    priority: Priority, trace: list[str], confidence: float, timeline: Timeline
) -> PriorityCall:
    return PriorityCall(
        priority=priority,
        explanation=" ".join(trace),
        trace=list(trace),
        confidence=confidence,
        timeline=timeline,
    )


_ACTIONS = (
    EventKind.ATTACK_START,
    EventKind.POINT_IN_LINE,
    EventKind.LUNGE,
    EventKind.PARRY,
    EventKind.BLADE_CONTACT,
)
_COMMIT = (EventKind.LUNGE, EventKind.BLADE_CONTACT, EventKind.PARRY)
_INITIATE = (EventKind.ATTACK_START, EventKind.POINT_IN_LINE)


def _exchange_time(events: list[Event]) -> float:
    """The moment priority is decided — the climax of the exchange, not the end
    of the clip. Snapshotting here separates a withdrawal *before* the hit (which
    loses priority) from normal recovery *after* it (which must not erase it)."""
    commits = [e.t for e in events if e.kind in _COMMIT]
    if commits:
        return max(commits)
    inits = [e.t for e in events if e.kind in _INITIATE]
    return max(inits) if inits else float("inf")
