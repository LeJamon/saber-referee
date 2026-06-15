"""Scoring-box signal ingestion."""

from __future__ import annotations

from pathlib import Path

from saberref.io.box import BoxSignal, load_box_signal
from saberref.types import EventKind

SAMPLE = Path(__file__).parent / "fixtures" / "box" / "sample_box.json"


def test_load_box_signal():
    events = load_box_signal(SAMPLE)
    assert len(events) == 2
    assert all(e.kind is EventKind.TOUCH for e in events)
    assert all(e.data["source"] == "box" and e.confidence == 1.0 for e in events)


def test_box_default_target_is_valid():
    ev = BoxSignal.model_validate({"hits": [{"t": 0.1, "side": "left"}]}).to_events()[0]
    assert ev.data["target"] == "valid"
