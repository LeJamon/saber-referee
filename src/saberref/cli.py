"""Command-line interface.

    saberref serve    --in SRC --out DST [--config C] [--codec C]
    saberref priority CLIP.mp4|PHRASE.json [--config C] [--overlay O] [--seconds N]
    saberref ingest   URL           [-o OUT.mp4] [--fps-warn N]
    saberref judge    TIMELINE.json [--box B] [--config C] [--full]
    saberref analyze  CLIP.mp4      [--box B] [--config C] [--full]

`serve` streams a live source (RTSP/file/webcam) through the pipeline and
republishes the annotated stream (needs the `cv` extra). `priority` is the v1
product: who has right-of-way (no touch input — the fencers read the lights).
`ingest` downloads a clip (needs the `ingest` extra). `judge` runs the
touch-based engine on a timeline JSON. `analyze` runs the full touch-based video
pipeline (needs the `cv` extra). All print JSON.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .config import JudgeConfig, load_config
from .io.box import load_box_signal
from .reasoning.engine import judge
from .types import Call, EventKind, PriorityCall, Timeline


def _merge_box(timeline: Timeline, box_events: list | None) -> Timeline:
    if not box_events:
        return timeline
    kept = [e for e in timeline.events if e.kind is not EventKind.TOUCH]
    return Timeline(events=kept + list(box_events))


def run_judge(
    timeline_path: str, box_path: str | None = None, config_path: str | None = None
) -> Call:
    data = json.loads(Path(timeline_path).read_text())
    if "timeline" in data:  # accept a fixture file or a bare timeline
        data = data["timeline"]
    timeline = Timeline.model_validate(data)
    box_events = load_box_signal(box_path) if box_path else None
    timeline = _merge_box(timeline, box_events)
    cfg = load_config(config_path).judge if config_path else JudgeConfig()
    return judge(timeline, cfg)


def run_analyze(
    clip_path: str,
    box_path: str | None = None,
    config_path: str | None = None,
    overlay_path: str | None = None,
    max_seconds: float | None = None,
) -> Call:
    # Fail fast before loading (and downloading) the pose models.
    if not Path(clip_path).is_file():
        raise FileNotFoundError(f"clip not found: {clip_path}")

    from .pipeline import analyze  # local import: needs the cv extra

    cfg = load_config(config_path) if config_path else None
    p_cfg = cfg.perception if cfg else None
    j_cfg = cfg.judge if cfg else None
    box_events = load_box_signal(box_path) if box_path else None

    if overlay_path:
        from .perception.overlay import render_overlay  # single pass: video + verdict

        return render_overlay(
            clip_path, overlay_path, p_cfg, j_cfg, box_events, max_seconds=max_seconds
        )

    from itertools import takewhile

    from .perception.clip import frames_from_clip

    frames = frames_from_clip(clip_path, perception_cfg=p_cfg)
    if max_seconds is not None:
        frames = takewhile(lambda fs: fs.t < max_seconds, frames)
    return analyze(frames, box_events=box_events, judge_cfg=j_cfg, perception_cfg=p_cfg)


def run_priority(
    path: str,
    config_path: str | None = None,
    overlay_path: str | None = None,
    max_seconds: float | None = None,
    at: float | None = None,
    play_fps: float | None = None,
) -> PriorityCall:
    from .reasoning.priority import decide_priority

    full = load_config(config_path) if config_path else None
    cfg = full.judge if full else JudgeConfig()

    if str(path).endswith(".json"):  # no-video debug path: judge a phrase timeline
        data = json.loads(Path(path).read_text())
        if "timeline" in data:
            data = data["timeline"]
        return decide_priority(Timeline.model_validate(data), cfg, at=at)

    if not Path(path).is_file():
        raise FileNotFoundError(f"clip not found: {path}")
    p_cfg = full.perception if full else None

    if overlay_path:
        from .perception.overlay import render_overlay

        return render_overlay(
            path,
            overlay_path,
            p_cfg,
            cfg,
            max_seconds=max_seconds,
            decide=lambda tl, c: decide_priority(tl, c, at=at),
            decide_at=decide_priority,  # banner animates: priority at each frame's time
            out_fps=play_fps,
        )

    from itertools import takewhile

    from .perception.clip import frames_from_clip
    from .pipeline import analyze_priority

    frames = frames_from_clip(path, perception_cfg=p_cfg)
    if max_seconds is not None:
        frames = takewhile(lambda fs: fs.t < max_seconds, frames)
    return analyze_priority(frames, cfg=cfg, perception_cfg=p_cfg, at=at)


def run_serve(
    source: str,
    out: str | None = None,
    config_path: str | None = None,
    codec: str = "libx264",
    max_frames: int | None = None,
) -> PriorityCall | None:
    from .perception.stream import serve

    full = load_config(config_path) if config_path else None
    state = {"last": None}

    def on_call(t: float, call: PriorityCall) -> None:
        if call.priority.value != state["last"]:
            state["last"] = call.priority.value
            print(
                f"[{t:7.2f}s] PRIORITY: {call.priority.value.upper()} ({call.confidence:.2f})",
                file=sys.stderr,
            )

    return serve(
        source,
        out,
        perception_cfg=full.perception if full else None,
        judge_cfg=full.judge if full else None,
        codec=codec,
        max_frames=max_frames,
        on_call=on_call,
    )


def run_ingest(url: str, out: str = "clip.mp4") -> dict:
    from .io.ingest import download_clip  # local import: needs the ingest extra

    return download_clip(url, out)


def _print_result(result: Call | PriorityCall, full: bool) -> None:
    exclude = set() if full else {"timeline"}
    print(json.dumps(result.model_dump(mode="json", exclude=exclude), indent=2))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="saberref", description="Saber referee assistant")
    sub = parser.add_subparsers(dest="cmd", required=True)
    parsers = {}
    for name, target in (("judge", "timeline"), ("analyze", "clip")):
        sp = sub.add_parser(name)
        sp.add_argument(target)
        sp.add_argument("--box")
        sp.add_argument("--config")
        sp.add_argument("--full", action="store_true", help="include the timeline in output")
        parsers[name] = sp
    parsers["analyze"].add_argument("--overlay", help="also write an annotated video to this path")
    parsers["analyze"].add_argument(
        "--seconds", type=float, help="only process the first N seconds of the clip"
    )

    pp = sub.add_parser("priority")
    pp.add_argument("clip", help="a video clip (needs cv extra) or a phrase timeline .json")
    pp.add_argument("--config")
    pp.add_argument("--overlay", help="also write an annotated video to this path")
    pp.add_argument("--seconds", type=float, help="only process the first N seconds")
    pp.add_argument(
        "--at", type=float, help="evaluate priority at this touch time (s); default auto"
    )
    pp.add_argument("--play-fps", type=float, help="output playback fps (lower = slow motion)")
    pp.add_argument("--full", action="store_true", help="include the timeline in output")

    ps = sub.add_parser("serve")
    ps.add_argument(
        "--in", dest="source", required=True, help="rtsp:// url, video file, or webcam index"
    )
    ps.add_argument(
        "--out", help="rtsp://|rtmp:// url (ffmpeg push) or a video file; omit = headless"
    )
    ps.add_argument("--config")
    ps.add_argument(
        "--codec", default="libx264", help="output encoder (e.g. h264_nvenc on the Spark)"
    )
    ps.add_argument("--max-frames", type=int)

    pi = sub.add_parser("ingest")
    pi.add_argument("url")
    pi.add_argument("-o", "--out", default="clip.mp4")
    pi.add_argument("--fps-warn", type=float, default=100.0)

    args = parser.parse_args(argv)

    if args.cmd == "ingest":
        try:
            info = run_ingest(args.url, args.out)
        except ImportError as exc:
            parser.error(f"'ingest' needs the ingest extra — run `uv sync --extra ingest` ({exc})")
        print(json.dumps(info, indent=2))
        fps = info.get("fps") or 0
        if fps and fps < args.fps_warn:
            print(
                f"\nwarning: {fps:g} fps is below {args.fps_warn:g} fps — blade tracking will be "
                "unreliable (the saber tip motion-blurs). Prefer side-on, single-angle, high-fps "
                "or slow-motion clips. Pose and right-of-way reasoning still work.",
                file=sys.stderr,
            )
        return 0

    if args.cmd == "serve":
        try:
            result = run_serve(args.source, args.out, args.config, args.codec, args.max_frames)
        except ImportError as exc:
            parser.error(f"'serve' needs the CV extra — run `uv sync --extra cv` ({exc})")
        except (FileNotFoundError, RuntimeError) as exc:
            parser.error(str(exc))
        if result is not None:
            _print_result(result, False)
        return 0

    if args.cmd == "priority":
        try:
            result = run_priority(
                args.clip, args.config, args.overlay, args.seconds, args.at, args.play_fps
            )
        except ImportError as exc:
            parser.error(f"'priority' on a video needs the CV extra — `uv sync --extra cv` ({exc})")
        except FileNotFoundError as exc:
            parser.error(str(exc))
        if args.overlay:
            print(f"wrote annotated video: {args.overlay}", file=sys.stderr)
        _print_result(result, args.full)
        return 0

    if args.cmd == "judge":
        try:
            result = run_judge(args.timeline, args.box, args.config)
        except FileNotFoundError as exc:
            parser.error(str(exc))
    else:
        try:
            result = run_analyze(args.clip, args.box, args.config, args.overlay, args.seconds)
        except ImportError as exc:
            parser.error(f"'analyze' needs the CV extra — run `uv sync --extra cv` ({exc})")
        except FileNotFoundError as exc:
            parser.error(str(exc))
        if args.overlay:
            print(f"wrote annotated video: {args.overlay}", file=sys.stderr)
    _print_result(result, args.full)
    return 0


if __name__ == "__main__":
    sys.exit(main())
