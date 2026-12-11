from __future__ import annotations

import pytest

import pcjr_tape.decoder as decoder_mod
from pcjr_tape.config import DecoderConfig
from pcjr_tape.decoder import decode_events
from pcjr_tape.hardware import parse_events_csv
from pathlib import Path


def test_decode_events_real_raw_fixture() -> None:
    fixture_path = Path(__file__).parent / "fixtures" / "hi_hello.raw"
    events = parse_events_csv(fixture_path.read_text(encoding="utf-8"))

    header_info, decoded_text = decode_events(events, DecoderConfig())

    expected_header = {
        "file_encoding": ["10100101"],
        "file_name": [
            "01101000",
            "01101001",
            "00100000",
            "00100000",
            "00100000",
            "00100000",
            "00100000",
            "00100000",
        ],
        "file_size": "0000000000000010",
        "file_type": ["00000000"],
        "load_offset": "0000000000000000",
        "load_seg": "0000000000000000",
        "reserved": ["00000000"],
    }

    assert header_info == expected_header
    assert decoded_text == '1 PRINT("Hello!")\r'

def test_decode_events_assembles_payload_and_returns_tuple(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    cfg = DecoderConfig()
    dummy_events = [(100, 0), (200, 1)]
    fake_header_info = {"file_name": ["01000001"] * 8}

    # Block 0 = header block, Block 1 = one data block
    monkeypatch.setattr(decoder_mod, "to_diffs", lambda ts: [10, 20, 30])
    monkeypatch.setattr(decoder_mod, "split_blocks", lambda diffs, c: [[10], [20]])
    monkeypatch.setattr(decoder_mod, "sync_header", lambda block, c: block)

    # First data byte is size_d (e.g., 4 -> size_d - 1 = 3 chars: "ABC", followed by trailing byte + 4 footer bytes)
    byte_blocks_iter = iter(
        [
            ["00000001"] * 21,  # 17 header bytes + 4 footer bytes
            [
                "00000100",  # size_d = 4 -> take first 3 decoded chars ("ABC")
                "01000001",  # 'A'
                "01000010",  # 'B'
                "01000011",  # 'C'
                "01000100",  # 'D' (should be clipped by size_d - 1 = 3)
                "00000000",  # footer byte 1
                "00000000",  # footer byte 2
                "00000000",  # footer byte 3
                "00000000",  # footer byte 4
            ],
        ]
    )
    monkeypatch.setattr(decoder_mod, "to_bytes", lambda block, c: next(byte_blocks_iter))
    monkeypatch.setattr(decoder_mod, "footer_crc", lambda b_block, c: None)
    monkeypatch.setattr(decoder_mod, "parse_header_bytes", lambda h_bytes: fake_header_info)

    header_info, decoded_text = decode_events(dummy_events, cfg)
    captured = capsys.readouterr()

    assert header_info == fake_header_info
    assert decoded_text == "ABC"
    assert captured.out == ""
