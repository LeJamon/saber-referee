"""Perception tests that need the `cv` extra. Run with: just test-cv

Video decode and the classical blade tracker are verified on synthetic inputs.
The pose adapter and the full clip→Call wiring are exercised on generated clips
(pose *accuracy* still needs real fencing footage; this proves the call path).
"""

from __future__ import annotations

import numpy as np
import pytest

cv2 = pytest.importorskip("cv2")

from saberref.perception.blade import BladeTracker  # noqa: E402
from saberref.perception.pose import _to_pose  # noqa: E402
from saberref.perception.video import read_frames  # noqa: E402
from saberref.types import Call, FencerPose, Side  # noqa: E402


def _make_clip(path, n=8, fps=30.0, size=(320, 240)):
    w, h = size
    vw = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))
    for i in range(n):
        f = np.zeros((h, w, 3), np.uint8)
        cv2.rectangle(f, (10 + i * 20, 80), (40 + i * 20, 160), (255, 255, 255), -1)
        vw.write(f)
    vw.release()


def test_video_decode_uniform_timestamps(tmp_path):
    clip = tmp_path / "c.mp4"
    _make_clip(clip, n=8, fps=30.0)
    frames = list(read_frames(str(clip)))
    assert len(frames) >= 6
    ts = [t for t, _ in frames]
    assert ts[0] == 0.0
    diffs = [ts[i + 1] - ts[i] for i in range(len(ts) - 1)]
    assert max(diffs) - min(diffs) < 1e-6  # constant-fps spacing


def test_blade_tracker_on_synthetic_line():
    img = np.zeros((300, 400, 3), np.uint8)
    cv2.line(img, (100, 150), (260, 150), (255, 255, 255), 3)
    pose = FencerPose(side=Side.LEFT, joints={"wrist": (100, 150, 1.0), "elbow": (60, 150, 1.0)})
    ray = BladeTracker().update(img, pose)
    assert ray is not None
    assert ray.direction[0] > 0.85 and abs(ray.direction[1]) < 0.3
    assert 200 <= ray.tip[0] <= 300 and abs(ray.tip[1] - 150) < 25


def test_pose_weapon_arm_selection():
    kp = np.zeros((17, 2))
    sc = np.ones(17)
    kp[9] = (40, 100)  # left wrist
    kp[10] = (80, 100)  # right wrist (more forward for a LEFT fencer)
    pose = _to_pose(Side.LEFT, kp, sc)
    assert pose.joints["wrist"][0] == 80.0


def test_pose_wholebody_adds_knuckles():
    kp = np.zeros((133, 2))
    sc = np.ones(133)
    kp[9] = (40, 100)  # left wrist
    kp[10] = (80, 100)  # right wrist forward → weapon = right arm → right hand (base 112)
    for off in (5, 9, 13, 17):  # right-hand MCPs
        kp[112 + off] = (90, 60)
    pose = _to_pose(Side.LEFT, kp, sc)
    assert "knuckles" in pose.joints
    assert pose.joints["knuckles"][0] == 90.0 and pose.joints["knuckles"][1] == 60.0


def test_pose_estimator_runs_on_frame():
    pytest.importorskip("rtmlib")
    from saberref.perception.pose import PoseEstimator

    est = PoseEstimator(mode="lightweight")
    out = est.estimate(np.zeros((256, 192, 3), np.uint8))
    assert isinstance(out, dict)


def test_analyze_clip_end_to_end(tmp_path):
    pytest.importorskip("rtmlib")
    from saberref import analyze
    from saberref.config import PerceptionConfig
    from saberref.perception.clip import frames_from_clip

    clip = tmp_path / "c.mp4"
    _make_clip(clip)
    cfg = PerceptionConfig(pose_mode="lightweight")
    call = analyze(frames_from_clip(str(clip), perception_cfg=cfg), perception_cfg=cfg)
    assert isinstance(call, Call)


def test_overlay_writes_file(tmp_path):
    pytest.importorskip("rtmlib")
    from saberref.config import PerceptionConfig
    from saberref.perception.overlay import render_overlay

    clip = tmp_path / "c.mp4"
    _make_clip(clip)
    out = tmp_path / "out.mp4"
    render_overlay(str(clip), str(out), perception_cfg=PerceptionConfig(pose_mode="lightweight"))
    assert out.exists() and out.stat().st_size > 0


def test_live_processor_runs():
    pytest.importorskip("rtmlib")
    from saberref.config import PerceptionConfig
    from saberref.perception.stream import LiveProcessor
    from saberref.types import PriorityCall

    proc = LiveProcessor(PerceptionConfig(pose_mode="lightweight"))
    canvas, call = proc.process(0.0, np.zeros((240, 320, 3), np.uint8))
    assert canvas.shape == (240, 320, 3)
    assert isinstance(call, PriorityCall)


def test_serve_file_to_file(tmp_path):
    pytest.importorskip("rtmlib")
    from saberref.config import PerceptionConfig
    from saberref.perception.stream import serve
    from saberref.types import PriorityCall

    clip = tmp_path / "c.mp4"
    _make_clip(clip)
    out = tmp_path / "annotated.mp4"
    last = serve(
        str(clip), str(out), perception_cfg=PerceptionConfig(pose_mode="lightweight"), max_frames=6
    )
    assert out.exists() and out.stat().st_size > 0
    assert isinstance(last, PriorityCall)


def test_priority_clip_end_to_end(tmp_path):
    pytest.importorskip("rtmlib")
    from saberref.config import PerceptionConfig
    from saberref.perception.clip import frames_from_clip
    from saberref.pipeline import analyze_priority
    from saberref.types import PriorityCall

    clip = tmp_path / "c.mp4"
    _make_clip(clip)
    cfg = PerceptionConfig(pose_mode="lightweight")  # blade_source defaults to "pose"
    result = analyze_priority(frames_from_clip(str(clip), perception_cfg=cfg), perception_cfg=cfg)
    assert isinstance(result, PriorityCall)
