from __future__ import annotations

from pathlib import Path

import pytest

from pcjr_tape.config import DecoderConfig, EncoderConfig
from pcjr_tape.decoder import footer_crc, split_blocks, sync_header, to_bytes, to_diffs
from pcjr_tape.encoder import (
    bit_to_pulses,
    bits_to_pulses,
    byte_to_bits,
    crc_bytes,
    encode_block,
    encode_blocks,
    pulses_to_events,
)
from pcjr_tape.hardware import parse_events_csv


def _fixture_blocks() -> list[list[str]]:
    fixture = Path(__file__).parent / "fixtures" / "hi_hello.raw"
    events = parse_events_csv(fixture.read_text(encoding="utf-8"))
    dcfg = DecoderConfig()
    return [
        to_bytes(sync_header(block, dcfg), dcfg)
        for block in split_blocks(to_diffs(events), dcfg)
    ]


def test_encoder_uses_spec_timings_not_capture_means() -> None:
    cfg = EncoderConfig()
    assert cfg.one_half_us == 500
    assert cfg.zero_half_us == 250
    assert cfg.default_gap_us == 450_000


def test_bit_and_bit_string_encoding() -> None:
    cfg = EncoderConfig()
    assert bit_to_pulses("1", cfg) == [cfg.one_half_us, cfg.one_half_us]
    assert bit_to_pulses("0", cfg) == [cfg.zero_half_us, cfg.zero_half_us]
    assert bits_to_pulses("10", cfg) == [
        cfg.one_half_us,
        cfg.one_half_us,
        cfg.zero_half_us,
        cfg.zero_half_us,
    ]
    with pytest.raises(ValueError):
        bit_to_pulses("x", cfg)


def test_byte_is_msb_first() -> None:
    assert byte_to_bits(0x16) == "00010110"
    assert byte_to_bits(0xA5) == "10100101"
    with pytest.raises(ValueError):
        byte_to_bits(256)


def test_crc_bytes_match_capture() -> None:
    expected = [b"\xa3\xae", b"\xef\xbc"]
    for decoded, expected_crc in zip(_fixture_blocks(), expected):
        data = bytes(int(bits, 2) for bits in decoded[:-6])
        captured_crc = bytes(int(bits, 2) for bits in decoded[-6:-4])
        assert captured_crc == expected_crc
        assert crc_bytes(data) == captured_crc


def test_encode_block_roundtrips_through_decoder() -> None:
    cfg = DecoderConfig()
    payload = bytes(range(256))
    pulses = encode_block(payload)

    payload_pulses = sync_header(pulses, cfg)
    decoded = to_bytes(payload_pulses, cfg)
    footer_crc(decoded, cfg)

    assert bytes(int(bits, 2) for bits in decoded[:256]) == payload
    assert bytes(int(bits, 2) for bits in decoded[256:258]) == crc_bytes(payload)
    assert decoded[-4:] == ["11111111"] * 4


def test_encode_blocks_inserts_captured_gaps() -> None:
    gap_us = 450_000
    first = b"\x00" * 256
    second = b"\xff" * 256
    pulses = encode_blocks([first, second], gaps=[gap_us])

    events = pulses_to_events(pulses)
    diffs = to_diffs(events)
    assert gap_us in diffs
    assert len(split_blocks(diffs)) == 2


def test_pulses_to_events_roundtrip() -> None:
    pulses = [496, 496, 248, 248, 10_000]
    events = pulses_to_events(pulses, start_level=1, start_tick=100)

    assert events[0] == (100, 1)
    assert to_diffs(events) == pulses
    assert [level for _, level in events] == [1, 0, 1, 0, 1, 0]
