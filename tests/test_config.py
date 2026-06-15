"""M0: config.yaml loads and validates (SPEC.md §10)."""

from __future__ import annotations

from saberref.config import load_config


def test_config_loads() -> None:
    cfg = load_config()
    assert cfg.judge.lockout_window > 0
    assert cfg.judge.simul_window > 0
    assert 0 < cfg.judge.abstain_threshold <= 1
    assert cfg.perception.arm_straight > cfg.perception.arm_bent
