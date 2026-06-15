"""M0: the Timeline contract must round-trip to JSON losslessly."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from saberref.types import Timeline

FIXTURES = sorted((Path(__file__).parent / "fixtures").glob("*.json"))


@pytest.mark.parametrize("path", FIXTURES, ids=lambda p: p.stem)
def test_timeline_json_roundtrip(path: Path) -> None:
    raw = json.loads(path.read_text())["timeline"]
    timeline = Timeline.model_validate(raw)
    again = Timeline.model_validate_json(timeline.model_dump_json())
    assert again == timeline
