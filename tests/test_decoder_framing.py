from __future__ import annotations

import pytest

from pcjr_tape.config import DecodeError, DecoderConfig
from pcjr_tape.decoder import sync_header, to_bytes


def _bit_to_pulses(bit: str, pulse_us: int) -> list[int]:
    """Each bit is encoded as two identical half-bit pulses."""
    _ = bit
    return [pulse_us, pulse_us]


def _bits_to_pulses(bits: str, cfg: DecoderConfig) -> list[int]:
    pulses: list[int] = []
    one_us = (cfg.one_min_us + cfg.one_max_us) // 2
    zero_us = (cfg.zero_min_us + cfg.zero_max_us) // 2
    for ch in bits:
        if ch == "1":
            pulses.extend(_bit_to_pulses("1", one_us))
        elif ch == "0":
            pulses.extend(_bit_to_pulses("0", zero_us))
        else:
            raise ValueError(f"Unexpected bit: {ch!r}")
    return pulses


def test_sync_header_leader_bounds_and_lenient_mode() -> None:
    cfg = DecoderConfig(min_leader_bits=4, max_leader_bits=8, lenient=False)
    # Leader of 6 ones + sync bit '0' + sync byte '00010110' + payload '10'
    stream_bits = "1" * 6 + "0" + cfg.sync_byte + "10"
    pulses = _bits_to_pulses(stream_bits, cfg)
    snapshot = list(pulses)

    payload_pulses = sync_header(pulses, cfg)
    assert pulses == snapshot
    assert payload_pulses == _bits_to_pulses("10", cfg)

    # Short leader (2 ones < min_leader_bits=4) fails strictly, warns in lenient mode
    short_bits = "11" + "0" + cfg.sync_byte + "10"
    short_pulses = _bits_to_pulses(short_bits, cfg)

    with pytest.raises(DecodeError):
        sync_header(short_pulses, cfg)

    lenient_cfg = DecoderConfig(min_leader_bits=4, max_leader_bits=8, lenient=True)
    assert sync_header(short_pulses, lenient_cfg) == _bits_to_pulses("10", lenient_cfg)


def test_to_bytes_groups_octets_without_mutating() -> None:
    cfg = DecoderConfig()
    # Two bytes: '01010101' (0x55) and '11001100' (0xCC)
    pulses = _bits_to_pulses("0101010111001100", cfg)
    snapshot = list(pulses)

    octets = to_bytes(pulses, cfg)
    assert pulses == snapshot
    assert octets == ["01010101", "11001100"]
from pcjr_tape.decoder import footer_crc, parse_header_bytes, update_crc

def test_parse_header_bytes_exact_fields_and_little_endian() -> None:
    # 1 + 8 + 1 + 2 + 2 + 2 + 1 = 17 distinct 8-bit strings
    header_bytes = [f"{i:08b}" for i in range(1, 18)]
    snapshot = list(header_bytes)

    parsed = parse_header_bytes(header_bytes)

    assert header_bytes == snapshot
    assert parsed["file_encoding"] == ["00000001"]
    assert parsed["file_name"] == [f"{i:08b}" for i in range(2, 10)]
    assert parsed["file_type"] == [header_bytes[9]]
    # Header multi-byte fields are little-endian: low byte first on tape.
    # Each byte string is MSB-first, so decode as high byte + low byte.
    assert parsed["file_size"] == header_bytes[11] + header_bytes[10]
    assert parsed["load_seg"] == header_bytes[13] + header_bytes[12]
    assert parsed["load_offset"] == header_bytes[15] + header_bytes[14]
    assert parsed["reserved"] == [header_bytes[16]]


def test_parse_header_bytes_real_hi_header() -> None:
    # First 17 bytes of the PCjr SAVE "HI",A header in artifacts/hi.raw.
    header_bytes = [
        "10100101",  # A5
        "01001000", "01001001", "00100000", "00100000",
        "00100000", "00100000", "00100000", "00100000",  # "HI      "
        "01000000",  # 0x40 = ASCII
        "00010001", "00000000",  # length 0x0011 = 17
        "01100000", "00000000",  # load segment 0x0060
        "11111100", "00010010",  # load offset 0x12FC
        "00000000",  # reserved
    ]

    parsed = parse_header_bytes(header_bytes)

    assert int(parsed["file_size"], 2) == 17
    assert int(parsed["load_seg"], 2) == 0x0060
    assert int(parsed["load_offset"], 2) == 0x12FC


def _find_bytes_for_crc(target_crc: int, max_len: int = 4) -> list[str]:
    """Find a short byte sequence whose running CRC from 0xFFFF equals target_crc."""
    # BFS over byte values 0..255 up to max_len bytes
    from collections import deque

    queue: deque[tuple[int, list[int]]] = deque([(0xFFFF, [])])
    while queue:
        rem, seq = queue.popleft()
        if seq and rem == target_crc:
            return [f"{val:08b}" for val in seq]
        if len(seq) >= max_len:
            continue
        for val in range(256):
            nxt_rem = update_crc(rem, val)
            queue.append((nxt_rem, seq + [val]))
    raise AssertionError(f"Could not find sequence for CRC {target_crc:#x} within {max_len} bytes")


def test_footer_crc_checks_0x1d0f_and_lenient() -> None:
    good_payload = _find_bytes_for_crc(0x1D0F)
    footer_32_ones = ["11111111"] * 4  # 32 '1' bits >= min_footer_bits (30)

    # Verify the helper actually produces 0x1D0F before calling footer_crc
    check_rem = 0xFFFF
    for b in good_payload:
        check_rem = update_crc(check_rem, int(b, 2))
    assert check_rem == 0x1D0F

    strict_default = DecoderConfig()  # expected_crc == 0x1D0F, lenient == False
    footer_crc(good_payload + footer_32_ones, strict_default)

    # Flip one bit in the first payload byte so CRC no longer equals 0x1D0F
    flipped_val = int(good_payload[0], 2) ^ 0x01
    bad_payload = [f"{flipped_val:08b}"] + good_payload[1:]

    with pytest.raises(DecodeError, match="CRC failed"):
        footer_crc(bad_payload + footer_32_ones, strict_default)

    non_one_footer_cfg = DecoderConfig(expected_crc=0xFFFF, min_footer_bits=30, lenient=False)
    
    msg = "Short footer! Found 25 trailing '1' bits, expected at least 30"
    with pytest.raises(DecodeError, match=msg):
        footer_crc(["11111101", "11111111", "11111111", "11111111"], non_one_footer_cfg)

    lenient_cfg = DecoderConfig(lenient=True)
    footer_crc(bad_payload + footer_32_ones, lenient_cfg)

    # Empty payload_bytes (from 3-element list sliced by [:-4]) has CRC == 0xFFFF,
    # while the 3-byte footer has 24 bits (< min_footer_bits=30).
    short_footer_cfg = DecoderConfig(expected_crc=0xFFFF, min_footer_bits=30, lenient=False)
    with pytest.raises(DecodeError, match="Short footer"):
        footer_crc(["11111111"] * 3, short_footer_cfg)
