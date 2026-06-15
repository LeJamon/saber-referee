# CLAUDE.md

Guidance for Claude Code working in this repository.

## What this is

A vision-based **saber fencing referee assistant**. It watches a *phrase d'armes*
and outputs **who has right-of-way (priority)** with a plain-language, FIE-grounded
explanation. Full design in **[SPEC.md](SPEC.md)**.

**v1 is priority-only.** The fencers read the lights themselves (one light = trivial,
two lights = ask the AI); the AI answers only the hard question — priority. There is
no touch detection in the v1 path.

## Core principles

- **The FIE Technical Rules are the oracle.** The convention is codified from
  `doc/fie_technical_rules.pdf`, sabre articles **t.96–t.106**. Match its semantics;
  cite the article in explanations where it aids clarity. A conflict between the code
  and that text is a bug in the code.
- **Perception vs. reasoning are split, and the `Timeline` is the contract.** Everything
  in `reasoning/` is pure deterministic logic over a `Timeline` of events — no ML, no CV,
  no I/O. ML/CV lives only in `perception/`. This is why the whole convention engine is
  testable from hand-authored JSON timelines, no video required.
- **Priority is time-indexed.** Right-of-way changes hands through a phrase (attack →
  parried → riposte), so the verdict is *who holds it at instant `t`* — the touch time.
  `decide_priority(timeline, cfg, at=t)`. Not a clip-global label.
- **Abstain, never fake.** Low-confidence evidence → `UNCLEAR` ("referee review"). That
  is a feature; surface it.
- **Simplicity first; production quality; no laziness.** Find root causes.

## Layout

```
src/saberref/
  types.py            data contracts (Event, Timeline, Call, PriorityCall, …) — the §5 contract
  config.py           config.yaml loader (pydantic); the tunables ARE the rulebook
  pipeline.py         analyze() / analyze_priority(): frames → Call / PriorityCall
  cli.py              `saberref` CLI: serve | priority | analyze | judge | ingest
  reasoning/          PURE logic over a Timeline (no CV):
    engine.py           judge()          — touch-based right-of-way (apparatus mode)
    priority.py         decide_priority()— v1 priority-only, time-indexed (at=t)
    queries.py          timeline query helpers
  perception/         ML/CV (the `cv` extra):
    geometry.py, events.py (FrameState→Timeline), smoothing.py   ← CV-free, base-testable
    pose.py (rtmlib Body/Wholebody), pose_blade.py, blade.py, clip.py, video.py,
    overlay.py (annotated video/GIF), stream.py (live `serve`)
  io/box.py (scoring-box ingest), io/ingest.py (yt-dlp clip download)
tests/                pytest; fixtures/ = one phrase per right-of-way branch
docs/streaming.md     live/RTSP + DGX Spark deployment
config.yaml           default config; config.spark.yaml = GPU live profile
```

## Build & test

`uv` + a `justfile`. CV deps are an optional extra so the reasoning layer stays light.

```bash
uv sync                 # base + dev (no heavy CV libs)
uv sync --extra cv      # OpenCV, onnxruntime, rtmlib, supervision
uv sync --extra ingest  # yt-dlp (clip download)

just test               # reasoning + logic suite; CV tests auto-skip
just test-cv            # full suite incl. perception (== uv run --extra cv pytest)
just lint               # ruff check
just fmt                # ruff format
```

- CV-dependent tests guard with `pytest.importorskip("rtmlib"/"cv2")`. Run them with
  `--extra cv` (and `--extra ingest` for the ingest test). `rtmlib` downloads ONNX models
  on first use (network) and caches them in `~/.cache/rtmlib`.
- CV-free tests (reasoning, events, geometry, smoothing, pose_blade, config) run in the
  base env — keep them that way; don't import cv2/rtmlib at module scope in those paths.

## Conventions

- Reasoning code is pure and side-effect-free; never import CV there.
- Config (`config.yaml`) is the rulebook — tune knobs, don't retrain. Add new tunables to
  `PerceptionConfig`/`JudgeConfig` with defaults so fixtures can omit them.
- Comments only when they earn their place; document behaviour, not the obvious.
- Keep `SPEC.md` in step with non-trivial design changes.

## Gotchas (hard-won)

- **OpenCV `mp4v` renders green in QuickTime** (colorspace bug). Output **GIF** (`--overlay
  out.gif`, loops, renders everywhere) or play the mp4 in **VLC**. `render_overlay` writes a
  GIF when the path ends `.gif`.
- **OpenCV Hershey fonts are ASCII-only** — an em-dash shows as `???`; `_ascii()` sanitises
  banner text.
- **Blade is pose-derived.** `blade_source: pose` (default) projects the ray from the hand:
  forearm direction for `pose_model: body` (COCO-17, fast), or the hand long axis
  (wrist→knuckles) for `pose_model: wholebody` (133 kpts, heavier, accurate — needs the
  hands large in frame). `image` = the LSD tracker (needs a visible blade, high fps).
- **Frame rate / footage.** Low-fps broadcast + small fencers = poor blade. Want close,
  side-on, high-fps or slow-motion. The reasoning is robust regardless.
- **`lockout_window`** numeric value is **not** in the Technical Rules (it's in the Material
  Rules / apparatus) — still unpinned.
- **Live / Spark:** `saberref serve` + `config.spark.yaml` (`pose_device: cuda`,
  `pose_model: wholebody`) + `--codec h264_nvenc`. See `docs/streaming.md`. Same code as
  replay — only endpoints/codec/EP change.

## Status

Reasoning engine (t.96–t.106) + priority-at-`t`, event extraction, pose backbone, pose-blade
(forearm + wholebody hand-axis), smoothing, overlay (animated banner, fort/foible blade),
box ingest, clip ingest, and live `serve` are implemented. Tests green. Open follow-ups:
phrase segmentation/reset for continuous streams; blade-contact fort/foible classification
(t.104 beat events); threading/NVDEC for the Spark.
