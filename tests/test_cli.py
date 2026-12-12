from __future__ import annotations

import io
import shutil
from pathlib import Path

import pytest

from pcjr_tape import cli
from pcjr_tape.replay import ReplayPlan


def _fixture_raw_path() -> Path:
    return Path(__file__).parent / "fixtures" / "hi_hello.raw"


def test_cli_offline_decode_writes_output_with_force_overwrite(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    raw_input = tmp_path / "capture.raw"
    shutil.copyfile(_fixture_raw_path(), raw_input)

    out_file = tmp_path / "decoded.bas"
    out_file.write_text("stale content", encoding="utf-8", newline="")

    monkeypatch.chdir(tmp_path)

    exit_code = cli.main(["-i", str(raw_input), "-o", str(out_file), "-y"])

    assert exit_code == 0
    assert out_file.read_text(encoding="utf-8", newline="") == '1 PRINT("Hello!")\r'


def test_cli_offline_decode_skips_overwrite_without_force(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    raw_input = tmp_path / "capture.raw"
    shutil.copyfile(_fixture_raw_path(), raw_input)

    out_file = tmp_path / "decoded.bas"
    out_file.write_text("keep me", encoding="utf-8", newline="")

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("sys.stdin", io.StringIO("n\n"))

    exit_code = cli.main(["-i", str(raw_input), "-o", str(out_file)])

    assert exit_code == 0
    assert out_file.read_text(encoding="utf-8", newline="") == "keep me"


def test_cli_save_caches_raw_and_writes_decoded_output(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from pcjr_tape.hardware import parse_events_csv

    events = parse_events_csv(_fixture_raw_path().read_text(encoding="utf-8"))
    captured_calls: list[tuple[str, object]] = []

    def fake_emulator_factory() -> object:
        return object()

    def fake_save_capture(name: str, *, emu: object, cfg: object) -> list[tuple[int, int]]:
        captured_calls.append((name, emu))
        return events

    raw_cache = tmp_path / "cached_capture.csv"
    out_file = tmp_path / "saved_program.bas"

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(cli, "_load_emulator_factory", lambda: fake_emulator_factory)
    monkeypatch.setattr(cli, "save_capture", fake_save_capture)

    exit_code = cli.main([
        "--save", "HIHELLO",
        "--raw-out", str(raw_cache),
        "-o", str(out_file),
        "-y",
    ])

    assert exit_code == 0
    assert len(captured_calls) == 1
    assert captured_calls[0][0] == "HIHELLO"
    assert raw_cache.is_file()
    assert parse_events_csv(raw_cache.read_text(encoding="utf-8")) == events
    assert out_file.read_text(encoding="utf-8", newline="") == '1 PRINT("Hello!")\r'


def test_cli_replay_plans_and_plays(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    raw_input = tmp_path / "capture.raw"
    shutil.copyfile(_fixture_raw_path(), raw_input)

    plan = ReplayPlan(
        pulses=[496, 496, 248, 248],
        start_level=1,
        block_count=1,
        total_seconds=0.002,
    )
    calls: list[tuple[list[int], int]] = []

    def fake_planner(events, decoder_cfg, encoder_cfg):
        assert events
        return plan

    def fake_play(pulses, *, cfg, start_level):
        calls.append((list(pulses), start_level))
        return plan.total_seconds

    monkeypatch.setattr(cli, "plan_capture_replay", fake_planner)
    monkeypatch.setattr(cli, "play_pulses", fake_play)

    exit_code = cli.main(["--replay", str(raw_input)])

    assert exit_code == 0
    assert calls == [(plan.pulses, plan.start_level)]
