"""End-to-end orchestration on synthetic frames (+ optional box signal)."""

from __future__ import annotations

from synthetic import left_attack_frames

from saberref import analyze
from saberref.io.box import BoxSignal
from saberref.types import EventKind, Verdict


def test_camera_only_left_attack():
    assert analyze(left_attack_frames()).point is Verdict.LEFT


def test_box_overrides_camera_touches():
    # Camera sees left's attack (+ a camera touch). The box reports a DOUBLE,
    # both valid within lockout. Left attacked first, right neither parried nor
    # countered -> left keeps priority (t.106.3.b).
    box = BoxSignal.model_validate(
        {"hits": [{"t": 0.35, "side": "left"}, {"t": 0.38, "side": "right"}]}
    ).to_events()

    call = analyze(left_attack_frames(), box_events=box)

    assert call.point is Verdict.LEFT
    assert call.confidence == 1.0  # deciding touches came from the trusted box
    sources = {e.data.get("source") for e in call.timeline.events if e.kind is EventKind.TOUCH}
    assert sources == {"box"}  # camera touches were dropped
