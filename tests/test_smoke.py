from __future__ import annotations

import importlib
from pathlib import Path

import pytest

from pcjr_tape.config import AppConfig, DecodeError, DecoderConfig, GpioConfig
from pcjr_tape.decoder import classify, decode, shift, split_blocks, to_diffs
from pcjr_tape.hardware import CassIO, format_events_csv, parse_events_csv


@pytest.mark.parametrize(
    "module_name",
    [
        "pcjr_tape.config",
        "pcjr_tape.hardware",
        "pcjr_tape.decoder",
        "pcjr_tape.cli",
        "pcjr_tape.dev",
    ],
)
def test_modules_import_without_hardware_deps(module_name: str) -> None:
    mod = importlib.import_module(module_name)
    assert mod is not None


def test_config_defaults_and_isolation() -> None:
    cfg1 = AppConfig()
    cfg2 = AppConfig()

    assert isinstance(cfg1.gpio, GpioConfig)
    assert isinstance(cfg1.decoder, DecoderConfig)
    assert cfg1.dev_out_dir == Path(".dev_out")
    assert cfg1.decoder.expected_crc == 0x1D0F
    assert cfg1.decoder.sync_byte == "00010110"

    cfg1.gpio.pin = 99
    assert cfg2.gpio.pin == 3


def test_cassio_initial_state_and_reset() -> None:
    io = CassIO(GpioConfig(pin=17, glitch_us=25, idle_ms=250))
    assert io.pin == 17
    assert io.glitch_us == 25
    assert io.idle_ms == 250
    assert io.events == []
    assert io._state == "syncing"
    assert io._error is None
    assert not io._done.is_set()

    io.events.append((1234, 1))
    io._state = "done"
    io._error = "stale"
    io._done.set()

    io._reset_state()
    assert io.events == []
    assert io._state == "syncing"
    assert io._error is None
    assert not io._done.is_set()


def test_csv_roundtrip_and_invalid_row() -> None:
    sample = [(1000, 0), (1500, 1), (2000, 0)]
    csv_text = format_events_csv(sample)
    assert parse_events_csv(csv_text) == sample

    with pytest.raises(ValueError):
        parse_events_csv("1000,0\nbad_row\n")


def test_to_diffs_32bit_wraparound_and_non_mutation() -> None:
    # 0xFFFFFF00 -> 0x00000100 wraps around 2^32 and equals 0x200 (512)
    events = [(0xFFFFFF00, 0), (0x00000100, 1), (0x00000358, 0)]
    snapshot = list(events)

    diffs = to_diffs(events)
    assert events == snapshot
    assert diffs == [0x200, 0x258]


def test_classify_shift_decode_and_split_blocks_non_mutating() -> None:
    cfg = DecoderConfig()
    assert classify(250, cfg) == "0"
    assert classify(500, cfg) == "1"
    assert classify(50000, cfg) == "-1"

    with pytest.raises(DecodeError):
        classify(50, cfg)

    assert shift("1", "") == ("1", "")
    assert shift("11", "") == ("", "1")
    assert shift("00", "1") == ("", "10")

    bit_pulses = [500, 500, 250, 250, 500, 500]
    bit_pulses_copy = list(bit_pulses)
    assert decode(bit_pulses, cfg) == "101"
    assert bit_pulses == bit_pulses_copy

    pulses = [500, 500, 250, 250, 15000, 500, 500]
    pulses_copy = list(pulses)
    blocks = split_blocks(pulses, cfg)
    assert pulses == pulses_copy
    assert blocks == [[500, 500, 250, 250], [500, 500]]
