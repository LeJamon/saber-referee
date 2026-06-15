"""Live streaming: read a stream (RTSP / file / webcam), run the pipeline online,
republish the annotated stream (SPEC.md §13 — live mode).

Only the endpoints differ from replay: the reasoning, smoothing, events and the
priority-at-now banner are the same code, run one frame at a time. On a GPU box
(e.g. DGX Spark) the heavy lift — pose — accelerates via the onnxruntime CUDA/
TensorRT EP, and the sink codec becomes `h264_nvenc`; nothing here changes.
"""

from __future__ import annotations

import os
import time
from collections.abc import Iterator

import cv2
import numpy as np

from ..config import JudgeConfig, PerceptionConfig
from ..reasoning.priority import decide_priority
from ..types import FrameState, PriorityCall, Side, Timeline
from .events import EventExtractor
from .overlay import _draw, _draw_banner
from .pose import PoseEstimator
from .pose_blade import blade_from_pose


class StreamReader:
    """Frames + timestamps from an RTSP/RTMP/HTTP URL, a file, or a webcam index."""

    def __init__(self, source: str):
        src = int(source) if str(source).isdigit() else source
        self.cap = cv2.VideoCapture(src)
        if not self.cap.isOpened():
            raise FileNotFoundError(f"cannot open source: {source}")
        self.fps = self.cap.get(cv2.CAP_PROP_FPS) or 0.0
        self.is_file = os.path.isfile(str(source))

    def __iter__(self) -> Iterator[tuple[float, np.ndarray]]:
        start, idx = time.monotonic(), 0
        try:
            while True:
                ok, frame = self.cap.read()
                if not ok:
                    break
                # files → deterministic index/fps; live → wall-clock elapsed
                t = idx / self.fps if (self.is_file and self.fps > 0) else time.monotonic() - start
                yield t, frame
                idx += 1
        finally:
            self.cap.release()


class LiveProcessor:
    """One-frame-at-a-time pipeline: pose → smooth → blade → events → priority-at-now → draw.

    Keeps a rolling window of recent events so a continuous stream doesn't grow
    unbounded or let an old phrase pollute the call. (Proper phrase segmentation /
    state reset on halt is a follow-up.)
    """

    def __init__(
        self,
        perception_cfg: PerceptionConfig | None = None,
        judge_cfg: JudgeConfig | None = None,
        window_s: float = 6.0,
    ):
        from .blade import BladeTracker
        from .smoothing import PoseSmoother

        self.pcfg = perception_cfg or PerceptionConfig()
        self.jcfg = judge_cfg or JudgeConfig()
        self.pose = PoseEstimator(
            mode=self.pcfg.pose_mode,
            backend=self.pcfg.pose_backend,
            device=self.pcfg.pose_device,
            model=self.pcfg.pose_model,
        )
        self.smoother = PoseSmoother(self.pcfg)
        self.use_image = self.pcfg.blade_source == "image"
        self.trackers = (
            {Side.LEFT: BladeTracker(self.pcfg), Side.RIGHT: BladeTracker(self.pcfg)}
            if self.use_image
            else {}
        )
        self.extractor = EventExtractor(self.pcfg)
        self.window_s = window_s
        self.events: list = []

    def process(self, t: float, image) -> tuple[np.ndarray, PriorityCall]:
        poses = self.smoother.smooth(self.pose.estimate(image))
        blades = {}
        for side, pose in poses.items():
            ray = (
                self.trackers[side].update(image, pose)
                if self.use_image
                else blade_from_pose(pose, self.pcfg)
            )
            if ray is not None:
                blades[side] = ray
        state = FrameState(t=t, poses=poses, blades=blades)
        self.events += self.extractor.step(state)
        self.events = [e for e in self.events if e.t >= t - self.window_s]
        call = decide_priority(Timeline(events=self.events), self.jcfg, at=t)
        canvas = _draw(image, state, self.pcfg.blade_fort_fraction)
        _draw_banner(canvas, call)
        return canvas, call


def _make_sink(out: str, w: int, h: int, fps: float, codec: str):
    if str(out).startswith(("rtsp://", "rtmp://", "srt://", "udp://")):
        return _FfmpegSink(out, w, h, fps, codec)
    return _FileSink(out, w, h, fps)


class _FileSink:
    def __init__(self, path: str, w: int, h: int, fps: float):
        self.writer = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*"mp4v"), fps or 30.0, (w, h))

    def write(self, frame) -> None:
        self.writer.write(frame)

    def close(self) -> None:
        self.writer.release()


class _FfmpegSink:
    """Push annotated frames to an RTSP/RTMP server (e.g. MediaMTX) via ffmpeg.

    On the Spark, pass `--codec h264_nvenc` for hardware encoding.
    """

    def __init__(self, url: str, w: int, h: int, fps: float, codec: str):
        import shutil
        import subprocess

        if shutil.which("ffmpeg") is None:
            raise RuntimeError("ffmpeg not found on PATH — needed to push an RTSP/RTMP stream")
        proto = "rtsp" if url.startswith("rtsp") else "flv" if url.startswith("rtmp") else "mpegts"
        cmd = [
            "ffmpeg",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "bgr24",
            "-s",
            f"{w}x{h}",
            "-r",
            f"{fps or 30.0:.3f}",
            "-i",
            "-",
            "-c:v",
            codec,
            "-pix_fmt",
            "yuv420p",
            "-preset",
            "ultrafast",
            "-tune",
            "zerolatency",
            "-f",
            proto,
            url,
        ]
        self.proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)

    def write(self, frame) -> None:
        assert self.proc.stdin is not None
        self.proc.stdin.write(frame.tobytes())

    def close(self) -> None:
        if self.proc.stdin is not None:
            self.proc.stdin.close()
        self.proc.wait()


def serve(
    source: str,
    out: str | None = None,
    perception_cfg: PerceptionConfig | None = None,
    judge_cfg: JudgeConfig | None = None,
    codec: str = "libx264",
    max_frames: int | None = None,
    on_call=None,
) -> PriorityCall | None:
    """Read `source`, process each frame, write the annotated stream to `out`.

    `out`: an rtsp:// / rtmp:// URL (pushed via ffmpeg), a video file path, or None
    (headless). Returns the last priority call.
    """
    reader = StreamReader(source)
    proc = LiveProcessor(perception_cfg, judge_cfg)
    sink, last = None, None
    for n, (t, frame) in enumerate(reader):
        canvas, call = proc.process(t, frame)
        last = call
        if out is not None and sink is None:
            h, w = canvas.shape[:2]
            sink = _make_sink(out, w, h, reader.fps, codec)
        if sink is not None:
            sink.write(canvas)
        if on_call is not None:
            on_call(t, call)
        if max_frames is not None and n + 1 >= max_frames:
            break
    if sink is not None:
        sink.close()
    return last
