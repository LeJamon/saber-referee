"""CLI `judge` subcommand (the no-video path)."""

from __future__ import annotations

import json
from pathlib import Path

from saberref.cli import main, run_judge

FIX = Path(__file__).parent / "fixtures"


def test_run_judge_on_fixture():
    call = run_judge(str(FIX / "05_parry_riposte.json"))
    assert call.point.value == "left"


def test_run_judge_with_box_double(tmp_path):
    # A bare attack timeline + a box double → left attacked first, keeps priority.
    tl = tmp_path / "attack_only.json"
    tl.write_text(json.dumps({"events": [{"t": 0.0, "kind": "attack_start", "side": "left"}]}))
    call = run_judge(str(tl), box_path=str(FIX / "box" / "sample_box.json"))
    assert call.point.value == "left"
    assert call.confidence == 1.0


def test_main_prints_json(capsys):
    rc = main(["judge", str(FIX / "12_stophit_on_simple_attack.json")])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["point"] == "right"
    assert "carries no priority" in out["explanation"]
    assert "timeline" not in out  # excluded by default


def test_ingest_warns_on_low_fps(monkeypatch, capsys):
    import saberref.cli as cli

    monkeypatch.setattr(
        cli, "run_ingest", lambda url, out: {"path": out, "fps": 30, "width": 1920, "height": 1080}
    )
    rc = cli.main(["ingest", "http://example/x", "--fps-warn", "100"])
    assert rc == 0
    cap = capsys.readouterr()
    assert json.loads(cap.out)["fps"] == 30
    assert "below" in cap.err and "blade tracking" in cap.err


def test_ingest_no_warn_when_high_fps(monkeypatch, capsys):
    import saberref.cli as cli

    monkeypatch.setattr(cli, "run_ingest", lambda url, out: {"path": out, "fps": 240})
    rc = cli.main(["ingest", "http://example/x"])
    assert rc == 0
    assert capsys.readouterr().err == ""


def test_priority_on_timeline_json(tmp_path):
    from saberref.cli import run_priority

    phrase = tmp_path / "phrase.json"
    phrase.write_text(
        json.dumps(
            {
                "events": [
                    {"t": 0.0, "kind": "attack_start", "side": "right"},
                    {"t": 0.2, "kind": "parry", "side": "left"},
                ]
            }
        )
    )
    assert run_priority(str(phrase)).priority.value == "left"


def test_main_priority_prints_json(tmp_path, capsys):
    from saberref.cli import main

    phrase = tmp_path / "ph.json"
    phrase.write_text(json.dumps({"events": [{"t": 0.0, "kind": "attack_start", "side": "left"}]}))
    rc = main(["priority", str(phrase)])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["priority"] == "left"
    assert "timeline" not in out


def test_analyze_missing_clip_fails_fast():
    # Must raise before importing the CV stack / downloading models.
    import pytest

    from saberref.cli import run_analyze

    with pytest.raises(FileNotFoundError):
        run_analyze("does_not_exist.mp4")


def test_main_analyze_missing_clip_exits(capsys):
    import pytest

    from saberref.cli import main

    with pytest.raises(SystemExit) as exc:
        main(["analyze", "does_not_exist.mp4"])
    assert exc.value.code == 2
    assert "clip not found" in capsys.readouterr().err
