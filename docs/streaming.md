# Live streaming (`saberref serve`)

Stream a live source through the pipeline and republish the **annotated** stream —
boxes, two-tone blade, and the priority banner, updated per frame. The reasoning,
smoothing, events and priority-at-`t` are the same code as replay; only the
endpoints (and, on a GPU box, the codec and execution provider) change.

```
camera/phone ──RTSP/RTMP/WebRTC──▶ MediaMTX ──▶ saberref serve ──▶ MediaMTX ──RTSP/WebRTC──▶ viewer
                                 (.../live)                       (.../annotated)
```

## The command

```bash
saberref serve --in <SRC> --out <DST> [--config C] [--codec C] [--max-frames N]
```

- `--in` — an `rtsp://` / `rtmp://` / `http://` URL, a **video file**, or a **webcam index** (`0`).
- `--out` — an `rtsp://` / `rtmp://` URL (pushed via ffmpeg), a video **file**, or omit for **headless**.
- `--codec` — output encoder. `libx264` (CPU, default) or **`h264_nvenc`** (NVIDIA hardware).
- Priority transitions are printed to stderr live; the final call prints as JSON.

## Local test (no GPU, no streaming server)

```bash
uv run --extra cv saberref serve --in clip.mp4 --out annotated.mp4 --max-frames 90
```

Reads the file, runs the live pipeline, writes an annotated mp4, and logs the
priority as it changes. This is the exact code path the Spark runs — only the
source/sink/codec differ.

## DGX Spark (GB10) deployment

On Blackwell the heavy model (`wholebody`, hand-axis blade) runs live, so you get
accurate blade tracking **and** real time. Use **[`config.spark.yaml`](../config.spark.yaml)**
(`pose_model: wholebody`, `pose_device: cuda`, `pose_mode: performance`).

1. **Ingest/republish server — [MediaMTX](https://github.com/bluenviron/mediamtx)** (one Go binary). Run it on the Spark; it accepts the camera in and serves the annotated stream out (RTSP/RTMP/SRT/WebRTC/HLS).

2. **Push the camera in.** An IP camera exposes its own `rtsp://camera/...` (pull it directly), or a phone app (Larix, etc.) pushes RTMP/SRT to MediaMTX at `rtsp://spark:8554/live`.

3. **Run the pipeline:**
   ```bash
   saberref serve \
     --in  rtsp://localhost:8554/live \
     --out rtsp://localhost:8554/annotated \
     --codec h264_nvenc \
     --config config.spark.yaml
   ```

4. **Watch.** Pull `rtsp://spark:8554/annotated`, or open MediaMTX's **WebRTC**/HLS URL in a browser (lowest latency for a courtside display).

### GPU notes
- `pose_device: cuda` routes RTMPose through the onnxruntime **CUDA EP**. For maximum throughput, export the model to a **TensorRT** engine (onnxruntime TensorRT EP).
- `--codec h264_nvenc` encodes on **NVENC** (hardware), so encoding doesn't compete with inference.
- **Input decode** currently uses `cv2.VideoCapture` (CPU ffmpeg). Moving the decode to **NVDEC** (a GStreamer pipeline or PyAV with CUDA) is a drop-in optimization — no logic change — and worth it once everything else is on-GPU.
- The Spark is **ARM64 + CUDA**: install the ARM64+CUDA builds of `onnxruntime-gpu`, OpenCV, and ffmpeg/PyAV (with NVENC/NVDEC).

### Expected latency
With NVDEC + GB10 inference + NVENC + WebRTC, end-to-end ~100–300 ms — fine for a
live display. The verdict is anchored to the touch time `t` regardless of display
lag (see priority-at-`t`).

## Known follow-ups
- **Threading.** The loop is currently serial (capture → infer → encode). Splitting these across threads (onnxruntime releases the GIL during inference) is the next latency win.
- **Phrase segmentation.** Live priority uses a rolling 6 s event window as a stopgap; detecting phrase start/halt to reset cleanly is future work.
- **NVDEC input** as above.
