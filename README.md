# Saber Referee Assistant

Vision-based assistant that watches a saber *phrase d'armes* and produces the
referee's call — who gets the touch (or none) — with a plain-language,
convention-grounded explanation.

See **[SPEC.md](SPEC.md)** for the full design.

## Status — MVP pipeline complete

The whole post-hoc replay pipeline is implemented and runs end-to-end
(`clip → pose → blade → events → right-of-way → verdict`). 50 tests pass.

- **Reasoning** (right-of-way, FIE t.96–t.106): done + fully tested from JSON timelines.
- **Event extraction, box ingestion, orchestration, CLI**: done + tested on synthetic frames.
- **CV front-end** (OpenCV decode, RTMPose via rtmlib, hand-anchored blade tracker, overlay):
  implemented; wiring verified end-to-end; **perception *accuracy* still needs real
  fencing footage to calibrate** (thresholds in `config.yaml`).
- The numeric `lockout_window` must be sourced from the FIE *Material* Rules / apparatus.

## Quickstart

```bash
uv sync                 # base + dev deps (no heavy CV libs)
just test               # reasoning + logic suite (CV tests auto-skip)

uv sync --extra cv      # add the CV/ML stack (OpenCV, onnxruntime, rtmlib, supervision)
just test-cv            # full suite incl. perception

# Judge a hand-authored / recorded phrase timeline — no video:
uv run saberref judge tests/fixtures/05_parry_riposte.json

# Download a clip (e.g. YouTube) and check it's usable (warns if fps too low):
uv sync --extra ingest
uv run --extra ingest saberref ingest "<url>" -o clip.mp4

# Analyse a video clip (optionally with an apparatus signal):
uv run --extra cv saberref analyze clip.mp4 --box signal.json

# Live: stream a source through the pipeline, republish the annotated stream:
uv run --extra cv saberref serve --in clip.mp4 --out annotated.mp4 --max-frames 90
# (RTSP in/out + GPU deployment on a DGX Spark: see docs/streaming.md + config.spark.yaml)
```

> YouTube footage is good for validating pose and the right-of-way reasoning, and
> for building a labelled phrase set. It's usually **too low-fps / wrong-angle for
> blade tracking** — prefer side-on, single-angle, high-fps or slow-motion clips.
> `ingest` warns when a clip's fps is below the blade-tracking threshold.

## Layout

```
src/saberref/
  types.py            # the §5 data contracts (Event, Timeline, Call, …)
  config.py           # config.yaml loader (the §10 tunables)
  pipeline.py         # analyze(): frames (+box) -> Call
  cli.py              # `saberref judge|analyze`
  reasoning/          # judge(): Timeline -> Call (saber right-of-way, §7) + queries
  perception/         # geometry, events, video, pose (rtmlib), blade tracker, overlay
  io/box.py           # scoring-box signal ingestion
tests/                # 50 tests; fixtures/ = one phrase per right-of-way branch
```
