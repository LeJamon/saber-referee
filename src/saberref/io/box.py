"""Electronic scoring-box signal ingestion (SPEC.md §6.3).

When present, the box is the *trusted* source of valid-touch detection and
timing. Its hits become TOUCH events with `source="box"` and full confidence.
"""

from __future__ import annotations

import json
from pathlib import Path

from pydantic import BaseModel, Field

from ..types import Event, EventKind, Side, Target


class BoxHit(BaseModel):
    t: float
    side: Side
    target: Target = Target.VALID


class BoxSignal(BaseModel):
    hits: list[BoxHit] = Field(default_factory=list)

    def to_events(self) -> list[Event]:
        return [
            Event(
                t=h.t,
                kind=EventKind.TOUCH,
                side=h.side,
                data={"target": h.target.value, "source": "box"},
                confidence=1.0,
            )
            for h in self.hits
        ]


def load_box_signal(path: str | Path) -> list[Event]:
    data = json.loads(Path(path).read_text())
    return BoxSignal.model_validate(data).to_events()
