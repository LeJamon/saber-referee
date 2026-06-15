"""Annotated-replay overlay (SPEC.md §8): draw bounding boxes, pose skeletons,
blade rays AND the verdict on the clip, and write an annotated video — the primary
debugging tool ("what the system saw").

Two passes so the phrase-level verdict can be shown on every frame: pass 1 runs
pose+blade once (caching the small per-frame states) and decides; pass 2 re-decodes
the raw video (cheap — no pose) and redraws with a persistent verdict banner.
Returns the `Call` / `PriorityCall`.
"""

from __future__ import annotations

from collections.abc import Callable

import cv2

from ..config import JudgeConfig, PerceptionConfig
from ..reasoning.engine import judge
from ..types import Call, Event, EventKind, FrameState, PriorityCall, Timeline
from .clip import states_and_images
from .events import EventExtractor
from .video import read_frames

_SKELETON = [("shoulder", "elbow"), ("elbow", "wrist"), ("shoulder", "hip"), ("hip", "foot")]
_COLOR = {"left": (60, 60, 230), "right": (80, 200, 80)}  # BGR: left=red, right=green
_FORT = (255, 255, 0)  # BGR cyan — strong third near the guard
_FOIBLE = (0, 255, 255)  # BGR yellow — middle + weak (rest of the blade)
_FONT = cv2.FONT_HERSHEY_SIMPLEX


def _probe_fps(clip_path: str, fallback: float = 25.0) -> float:
    cap = cv2.VideoCapture(str(clip_path))
    fps = cap.get(cv2.CAP_PROP_FPS) or 0.0
    cap.release()
    return fps if fps > 0 else fallback


def _draw(image, state: FrameState, fort_fraction: float = 0.33):
    canvas = image.copy()
    for side, pose in state.poses.items():
        color = _COLOR[side.value]
        if pose.bbox:
            x1, y1, x2, y2 = (int(v) for v in pose.bbox)
            cv2.rectangle(canvas, (x1, y1), (x2, y2), color, 2)
            cv2.putText(canvas, side.value.upper(), (x1, max(56, y1 - 8)), _FONT, 0.6, color, 2)
        for a, b in _SKELETON:
            ja, jb = pose.joints.get(a), pose.joints.get(b)
            if ja and jb:
                cv2.line(canvas, (int(ja[0]), int(ja[1])), (int(jb[0]), int(jb[1])), color, 2)
        blade = state.blades.get(side)
        if blade:
            o, d, length, tip = blade.origin, blade.direction, blade.length, blade.tip
            mid = (o[0] + d[0] * length * fort_fraction, o[1] + d[1] * length * fort_fraction)
            cv2.line(canvas, (int(o[0]), int(o[1])), (int(mid[0]), int(mid[1])), _FORT, 4)
            cv2.line(canvas, (int(mid[0]), int(mid[1])), (int(tip[0]), int(tip[1])), _FOIBLE, 2)
    return canvas


def _verdict(result: Call | PriorityCall) -> tuple[str, str]:
    if isinstance(result, PriorityCall):
        return f"PRIORITY: {result.priority.value.upper()}", result.explanation
    return f"CALL: {result.point.value.upper()}", result.explanation


def _ascii(s: str) -> str:
    # OpenCV's Hershey fonts are ASCII-only (an em-dash renders as "???").
    return s.replace("—", "-").encode("ascii", "ignore").decode()


def _draw_banner(canvas, result: Call | PriorityCall) -> None:
    label, reason = _verdict(result)
    h, w = canvas.shape[:2]
    cv2.rectangle(canvas, (0, 0), (w, 44), (0, 0, 0), -1)
    cv2.putText(canvas, _ascii(label), (10, 32), _FONT, 1.0, (0, 255, 255), 2)
    cv2.rectangle(canvas, (0, h - 28), (w, h), (0, 0, 0), -1)
    cv2.putText(canvas, _ascii(reason)[:95], (10, h - 9), _FONT, 0.5, (255, 255, 255), 1)


def _write_gif(out_path: str, frames_bgr: list, fps: float) -> None:
    # GIFs render correctly everywhere (Preview/QuickTime/browser) and loop —
    # sidesteps the OpenCV-mp4v green-tint bug in QuickTime.
    from PIL import Image

    imgs = [Image.fromarray(cv2.cvtColor(c, cv2.COLOR_BGR2RGB)) for c in frames_bgr]
    imgs[0].save(
        out_path,
        save_all=True,
        append_images=imgs[1:],
        duration=int(1000 / max(fps, 1.0)),
        loop=0,
    )


def render_overlay(
    clip_path: str,
    out_path: str,
    perception_cfg: PerceptionConfig | None = None,
    judge_cfg: JudgeConfig | None = None,
    box_events: list[Event] | None = None,
    max_frames: int | None = None,
    max_seconds: float | None = None,
    decide: Callable[[Timeline, JudgeConfig], Call | PriorityCall] = judge,
    decide_at: Callable[[Timeline, JudgeConfig, float], Call | PriorityCall] | None = None,
    out_fps: float | None = None,
) -> Call | PriorityCall:
    # Pass 1: perceive once (the expensive part), cache states, decide the phrase.
    extractor = EventExtractor(perception_cfg)
    states: list[FrameState] = []
    events: list[Event] = []
    for i, (state, _image) in enumerate(states_and_images(clip_path, perception_cfg)):
        if max_frames is not None and i >= max_frames:
            break
        if max_seconds is not None and state.t >= max_seconds:
            break
        states.append(state)
        events += extractor.step(state)
    if box_events is not None:
        events = [e for e in events if e.kind is not EventKind.TOUCH] + list(box_events)
    timeline = Timeline(events=events)
    cfg = judge_cfg or JudgeConfig()
    result = decide(timeline, cfg)

    # Pass 2: re-decode the raw frames (cheap) and redraw with the verdict banner.
    # With decide_at the banner is recomputed per frame at that frame's time, so
    # priority visibly changes through the phrase (attack -> parried -> riposte).
    fps = _probe_fps(clip_path)
    fort = (perception_cfg or PerceptionConfig()).blade_fort_fraction
    is_gif = str(out_path).lower().endswith(".gif")
    writer = None
    gif_frames: list = []
    for state, (_t, image) in zip(states, read_frames(clip_path), strict=False):
        canvas = _draw(image, state, fort)
        _draw_banner(canvas, decide_at(timeline, cfg, state.t) if decide_at else result)
        if is_gif:
            gif_frames.append(canvas)
        else:
            if writer is None:
                h, w = canvas.shape[:2]
                writer = cv2.VideoWriter(
                    out_path, cv2.VideoWriter_fourcc(*"mp4v"), out_fps or fps, (w, h)
                )
            writer.write(canvas)
    if writer is not None:
        writer.release()
    if is_gif and gif_frames:
        _write_gif(out_path, gif_frames, out_fps or fps)
    return result
