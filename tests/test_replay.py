from __future__ import annotations

from pathlib import Path

import pytest

import pcjr_tape.replay as replay_mod
from pcjr_tape.config import DecodeError
from pcjr_tape.decoder import decode_events, to_diffs
from pcjr_tape.encoder import pulses_to_events
from pcjr_tape.hardware import parse_events_csv
from pcjr_tape.replay import plan_capture_replay, plan_raw_replay


def _fixture_events() -> list[tuple[int, int]]:
    fixture = Path(__file__).parent / "fixtures" / "hi_hello.raw"
    return parse_events_csv(fixture.read_text(encoding="utf-8"))


def test_plan_capture_replay_fixture() -> None:
    plan = plan_capture_replay(_fixture_events())

    assert plan.block_count == 2
    assert plan.start_level == 0
    assert plan.pulses
    assert all(pulse > 0 for pulse in plan.pulses)
    assert 6.0 < plan.total_seconds < 8.0

    events = pulses_to_events(plan.pulses, start_level=plan.start_level)
    _, decoded_text = decode_events(events)
    assert decoded_text == '1 PRINT("Hello!")\r'


def test_plan_raw_replay_is_the_captured_timing() -> None:
    events = _fixture_events()
    plan = plan_raw_replay(events)

    assert plan.block_count == 2
    assert plan.pulses == to_diffs(events)


def test_plan_capture_replay_rejects_bad_crc(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail_crc(*args: object, **kwargs: object) -> None:
        raise DecodeError("CRC failed for test")

    monkeypatch.setattr(replay_mod, "footer_crc", fail_crc)

    with pytest.raises(DecodeError, match="CRC failed"):
        plan_capture_replay(_fixture_events())
