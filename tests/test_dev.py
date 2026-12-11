from __future__ import annotations

import json
import shutil
from dataclasses import replace
from pathlib import Path

import pytest

from pcjr_tape import cli, dev
from pcjr_tape.config import AppConfig


def _fixture_raw_path() -> Path:
    return Path(__file__).parent / "fixtures" / "hi_hello.raw"


def _patch_dev_out_dir(monkeypatch: pytest.MonkeyPatch, out_dir: Path) -> None:
    base_cfg = AppConfig()
    monkeypatch.setattr(
        cli,
        "AppConfig",
        lambda: replace(base_cfg, dev_out_dir=out_dir),
    )


def test_dev_stop_after_stages_write_expected_artifacts(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    raw_input = tmp_path / "capture.raw"
    shutil.copyfile(_fixture_raw_path(), raw_input)
    out_dir = tmp_path / ".dev_out"
    _patch_dev_out_dir(monkeypatch, out_dir)
    monkeypatch.chdir(tmp_path)

    # 1. diffs
    assert cli.main(["dev", "-i", str(raw_input), "--stop-after", "diffs"]) == 0
    diffs_file = out_dir / "diffs.txt"
    assert diffs_file.is_file()
    diff_lines = [line for line in diffs_file.read_text(encoding="utf-8").splitlines() if line]
    assert len(diff_lines) > 0
    assert all(line.lstrip("-").isdigit() for line in diff_lines)

    # 2. blocks
    assert cli.main(["dev", "-i", str(raw_input), "--stop-after", "blocks"]) == 0
    blocks_file = out_dir / "blocks.json"
    assert blocks_file.is_file()
    blocks_data = json.loads(blocks_file.read_text(encoding="utf-8"))
    assert blocks_data["block_count"] >= 2
    assert len(blocks_data["block_lengths"]) == blocks_data["block_count"]
    assert len(blocks_data["blocks"]) == blocks_data["block_count"]

    # 3. sync
    assert cli.main(["dev", "-i", str(raw_input), "--stop-after", "sync"]) == 0
    sync_file = out_dir / "synced.json"
    assert sync_file.is_file()
    sync_data = json.loads(sync_file.read_text(encoding="utf-8"))
    assert sync_data["header_pulse_count"] > 0
    assert sync_data["data_block_count"] >= 1
    assert len(sync_data["data_blocks"]) == sync_data["data_block_count"]

    # 4. bytes
    assert cli.main(["dev", "-i", str(raw_input), "--stop-after", "bytes"]) == 0
    header_file = out_dir / "header.json"
    hex_file = out_dir / "bytes_hex.txt"
    assert header_file.is_file()
    assert hex_file.is_file()
    header_info = json.loads(header_file.read_text(encoding="utf-8"))
    assert isinstance(header_info, dict)
    hex_text = hex_file.read_text(encoding="utf-8")
    assert "[header]" in hex_text
    assert "[data_0]" in hex_text

    # 5. data (default stage)
    assert cli.main(["dev", "-i", str(raw_input), "--stop-after", "data"]) == 0
    decoded_file = out_dir / "decoded.bas"
    assert decoded_file.is_file()
    assert '1 PRINT("Hello!")' in decoded_file.read_text(encoding="utf-8")


def test_dev_defaults_to_last_capture_in_dev_out_dir(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    out_dir = tmp_path / ".dev_out"
    out_dir.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(_fixture_raw_path(), out_dir / "last_capture.csv")
    _patch_dev_out_dir(monkeypatch, out_dir)
    monkeypatch.chdir(tmp_path)

    exit_code = cli.main(["dev", "--stop-after", "diffs"])

    assert exit_code == 0
    assert (out_dir / "diffs.txt").is_file()


def test_dev_decoder_overrides_and_lenient_flag(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    raw_input = tmp_path / "capture.raw"
    shutil.copyfile(_fixture_raw_path(), raw_input)
    out_dir = tmp_path / ".dev_out"
    monkeypatch.chdir(tmp_path)

    captured_cfgs = []
    orig_apply = dev._apply_decoder_overrides

    def spy_apply(base, args):
        cfg = orig_apply(base, args)
        captured_cfgs.append(cfg)
        return cfg

    monkeypatch.setattr(dev, "_apply_decoder_overrides", spy_apply)
    cfg = replace(AppConfig(), dev_out_dir=out_dir)

    exit_code = dev.run_dev_cli(
        [
            "-i",
            str(raw_input),
            "--stop-after",
            "blocks",
            "--min-pulse",
            "15",
            "--zero-min",
            "80",
            "--zero-max",
            "320",
            "--one-min",
            "350",
            "--one-max",
            "700",
            "--gap-threshold",
            "4000",
            "--min-leader",
            "100",
            "--lenient",
        ],
        cfg,
    )

    assert exit_code == 0
    assert len(captured_cfgs) == 1
    applied = captured_cfgs[0]
    assert applied.min_pulse_us == 15
    assert applied.zero_min_us == 80
    assert applied.zero_max_us == 320
    assert applied.one_min_us == 350
    assert applied.one_max_us == 700
    assert applied.gap_threshold_us == 4000
    assert applied.min_leader_bits == 100
    assert applied.lenient is True


def test_dev_missing_input_returns_nonzero_without_traceback(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    out_dir = tmp_path / ".dev_out"
    _patch_dev_out_dir(monkeypatch, out_dir)
    monkeypatch.chdir(tmp_path)

    missing_csv = tmp_path / "does_not_exist.csv"
    exit_code = cli.main(["dev", "-i", str(missing_csv)])

    assert exit_code == 1
