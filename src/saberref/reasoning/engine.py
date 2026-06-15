"""Saber right-of-way engine (FIE t.r. t.96-t.106; see SPEC.md §2/§7).

`judge()` is a pure function `Timeline -> Call`: deterministic, no I/O, no ML.
Every branch appends to a trace, and the trace becomes the explanation — the
verdict justifies itself.

The decision encodes the t.106 judging table: with no interval of fencing time
between the hits, the attacker scores (t.106.3) unless the defender parried with
an immediate riposte (t.105), stop-hit *in time* against a compound attack
(t.106.4.e), or held a point in line the attacker failed to deflect (t.106.4.a).
"""

from __future__ import annotations

from ..config import JudgeConfig
from ..types import Call, Event, EventKind, Target, Timeline, Verdict
from .queries import (
    attack_by,
    min_confidence,
    other,
    parry_by,
    surviving_attacks,
    touch_events,
    touch_of,
)


def judge(timeline: Timeline, cfg: JudgeConfig) -> Call:
    return _apply_abstention(_decide(timeline, cfg), cfg)


def _decide(timeline: Timeline, cfg: JudgeConfig) -> Call:
    events = timeline.ordered()
    trace: list[str] = []

    touches = touch_events(events)
    if not touches:
        trace.append("No touch detected.")
        return _mk(Verdict.NONE, trace, 1.0, timeline)

    first_t = min(e.t for e in touches)
    landed = [e for e in touches if e.t - first_t <= cfg.lockout_window]
    valid = [e for e in landed if e.data.get("target") == Target.VALID.value]

    if not valid:
        trace.append("Touch(es) landed off valid target — no point.")
        return _mk(Verdict.NONE, trace, min_confidence(landed), timeline)

    if len(valid) == 1:
        s = valid[0].side
        trace.append(f"Only {s.value} landed a valid touch within lockout.")
        return _mk(Verdict(s.value), trace, min_confidence(valid), timeline)

    # Both landed valid within lockout — the t.106 convention decides.
    trace.append("Both fencers landed valid touches within lockout.")
    last_valid_t = max(e.t for e in valid)
    survivors = surviving_attacks(events, until_t=last_valid_t)

    if not survivors:
        trace.append("Neither fencer established a proper attack — simultaneous action, no point.")
        return _mk(Verdict.NONE, trace, min_confidence(valid), timeline)

    a = min(survivors.values(), key=lambda e: e.t)
    attacker, defender = a.side, other(a.side)
    in_line = a.kind is EventKind.POINT_IN_LINE
    if in_line:
        trace.append(f"{attacker.value} held the point in line first (t={a.t:.3f}).")
    else:
        trace.append(f"{attacker.value} began a proper attack first (t={a.t:.3f}).")

    # Simultaneous conception and execution of two attacks (t.106.1).
    d_atk = survivors.get(defender)
    if d_atk is not None and not in_line and (d_atk.t - a.t) <= cfg.simul_window:
        trace.append(
            f"{defender.value}'s attack began within {cfg.simul_window * 1000:.0f} ms"
            " — simultaneous action, no point."
        )
        return _mk(Verdict.NONE, trace, min_confidence(valid), timeline)

    # Parry → riposte, but only if the riposte is immediate (t.105.1, t.106.3.c/4.f).
    parry = parry_by(events, defender, after=a.t)
    if parry is not None:
        def_touch = touch_of(valid, defender)
        if def_touch is not None and (def_touch.t - parry.t) <= cfg.riposte_window:
            trace.append(f"{defender.value} parried (t={parry.t:.3f}) and riposted immediately.")
            return _mk(Verdict(defender.value), trace, min_confidence([*valid, parry]), timeline)
        trace.append(
            f"{defender.value} parried (t={parry.t:.3f}) but the riposte was delayed"
            f" — {attacker.value} renewed (remise) and keeps the hit."
        )
        return _mk(Verdict(attacker.value), trace, min_confidence([*valid, parry]), timeline)

    # Stop-hit / counter-attack (t.102, t.104, t.106.3.a/4.e).
    counter = attack_by(events, defender, after=a.t)
    if counter is not None:
        if in_line:
            trace.append(
                f"{defender.value} attacked into the line without deflecting the blade"
                " — the line keeps priority (t.106.4.a)."
            )
            return _mk(Verdict(attacker.value), trace, min_confidence(valid), timeline)

        atk_touch, def_touch = touch_of(valid, attacker), touch_of(valid, defender)
        compound = bool(a.data.get("compound", False))
        in_time = (
            def_touch is not None
            and atk_touch is not None
            and def_touch.t + cfg.stophit_lead < atk_touch.t
        )
        if compound and in_time:
            trace.append(f"{defender.value}'s stop-hit landed in time against the compound attack.")
            return _mk(Verdict(defender.value), trace, min_confidence([*valid, counter]), timeline)
        if compound:
            trace.append(
                f"{defender.value}'s stop-hit was not in time against the compound attack"
                " — attack keeps priority."
            )
        else:
            trace.append(
                f"{defender.value}'s counter-attack against a simple attack carries no priority"
                " — attack keeps priority (t.106.3.a)."
            )
        return _mk(Verdict(attacker.value), trace, min_confidence(valid), timeline)

    # Defender neither parried nor stop-hit (tried to avoid and failed, t.106.3.b).
    trace.append(f"{defender.value} neither parried nor stop-hit in time — attack keeps priority.")
    return _mk(Verdict(attacker.value), trace, min_confidence(valid), timeline)


def _apply_abstention(call: Call, cfg: JudgeConfig) -> Call:
    if call.point is Verdict.ABSTAIN or call.confidence >= cfg.abstain_threshold:
        return call
    note = (
        f"Low-confidence evidence ({call.confidence:.2f} < "
        f"{cfg.abstain_threshold:.2f}) — referee review. "
    )
    return call.model_copy(
        update={
            "point": Verdict.ABSTAIN,
            "explanation": note + call.explanation,
            "trace": [*call.trace, "Abstained: evidence below confidence threshold."],
        }
    )


def _mk(point: Verdict, trace: list[str], confidence: float, timeline: Timeline) -> Call:
    return Call(
        point=point,
        explanation=" ".join(trace),
        trace=list(trace),
        confidence=confidence,
        timeline=timeline,
    )


# Re-exported for callers that build events programmatically.
__all__ = ["judge", "Event"]
