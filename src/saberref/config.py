"""Configuration — the tunables that ARE the rulebook (SPEC.md §10)."""

from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import BaseModel

DEFAULT_CONFIG_PATH = Path(__file__).resolve().parents[2] / "config.yaml"


class JudgeConfig(BaseModel):
    # Defaults mirror config.yaml so fixtures can omit the knobs they don't tune.
    lockout_window: float = 0.170
    simul_window: float = 0.050
    stophit_lead: float = 0.080
    riposte_window: float = 0.250
    abstain_threshold: float = 0.600


class PerceptionConfig(BaseModel):
    # Defaults mirror config.yaml; calibrate on real footage.
    arm_straight: float = 160.0
    arm_bent: float = 100.0
    lunge_v: float = 800.0
    inline_speed_max: float = 150.0
    contact_v: float = 300.0
    target_margin: float = 40.0
    cone_half: float = 0.50
    guard_tol: float = 25.0
    motion_min: float = 0.30
    max_blade_len: float = 400.0
    # Blade source: "pose" derives the ray from the hand (blur-immune, low-fps
    # friendly); "image" uses the LSD tracker (needs the blade visible, high fps).
    blade_source: str = "pose"
    blade_len_scale: float = 3.0  # blade length as a multiple of the forearm length
    blade_fort_fraction: float = 0.33  # fraction nearest the guard counted as the fort (t.104)
    pose_smoothing: float = 0.5  # temporal EMA weight on history (0=raw, →1=very smooth)
    # Pose backend (rtmlib). model: "body" (COCO-17, fast) or "wholebody"
    # (133 kpts incl. hands → blade direction from the hand axis, t.104-ready).
    pose_model: str = "body"
    pose_mode: str = "balanced"
    pose_backend: str = "onnxruntime"
    pose_device: str = "cpu"


class Config(BaseModel):
    judge: JudgeConfig
    perception: PerceptionConfig


def load_config(path: str | Path = DEFAULT_CONFIG_PATH) -> Config:
    data = yaml.safe_load(Path(path).read_text())
    return Config.model_validate(data)
