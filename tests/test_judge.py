"""Right-of-way engine, driven entirely by hand-authored timelines (SPEC.md §11.1).

Each fixture embeds its own JudgeConfig so the expected verdict is independent
of config.yaml tuning.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from saberref.config import JudgeConfig
from saberref.reasoning.engine import judge
from saberref.types import Timeline, Verdict

FIXTURES = sorted((Path(__file__).parent / "fixtures").glob("*.json"))


@pytest.mark.parametrize("path", FIXTURES, ids=lambda p: p.stem)
def test_judge_fixture(path: Path) -> None:
    fx = json.loads(path.read_text())
    cfg = JudgeConfig(**fx.get("config", {}))
    timeline = Timeline.model_validate(fx["timeline"])

    call = judge(timeline, cfg)

    assert call.point == Verdict(fx["expected"]["point"]), call.explanation
    reason = fx["expected"].get("reason_contains")
    if reason:
        assert reason.lower() in call.explanation.lower(), call.explanation


def test_every_verdict_is_covered() -> None:
    seen = set()
    for path in FIXTURES:
        seen.add(json.loads(path.read_text())["expected"]["point"])
    assert seen == {"left", "right", "none", "abstain"}
