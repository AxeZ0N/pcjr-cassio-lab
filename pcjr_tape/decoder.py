from __future__ import annotations

import itertools
import logging

from .config import DecodeError, DecoderConfig

logger = logging.getLogger(__name__)


def to_diffs(ts: list[tuple[int, int]] | tuple[tuple[int, int], ...]) -> list[int]:
    """Compute 32-bit microsecond deltas between consecutive (tick, level) samples."""
    return [(nxt[0] - last[0]) & 0xFFFFFFFF for last, nxt in itertools.pairwise(ts)]


def classify(pulse_us: int, cfg: DecoderConfig | None = None) -> str:
    """Classify a pulse duration in microseconds into '0', '1', '-1', or raise DecodeError."""
    dcfg = cfg or DecoderConfig()
    if pulse_us <= dcfg.min_pulse_us:
        raise DecodeError(f"Pulse width below minimum ({pulse_us} us <= {dcfg.min_pulse_us} us)")
    if dcfg.one_min_us < pulse_us < dcfg.one_max_us:
        return "1"
    if dcfg.zero_min_us < pulse_us < dcfg.zero_max_us:
        return "0"
    if pulse_us > dcfg.long_gap_us:
        return "-1"
    raise DecodeError(f"Unclassified pulse width: {pulse_us} us")


def shift(bit_reg: str, bits: str) -> tuple[str, str]:
    """Shift pairs of half-bit classifications into decoded bits."""
    if bit_reg in ("11", "00"):
        return "", bits + bit_reg[0]
    if len(bit_reg) < 2:
        return bit_reg, bits
    raise DecodeError(f"Bit reg mismatch: {bit_reg}")


def decode(diffs: list[int], cfg: DecoderConfig | None = None) -> str:
    """Decode a list of pulse widths into a bit string without mutating `diffs`."""
    dcfg = cfg or DecoderConfig()
    bit_reg = ""
    bits = ""
    for pulse_us in diffs:
        bit_reg += classify(pulse_us, dcfg)
        bit_reg, bits = shift(bit_reg, bits)
    return bits


def split_blocks_with_gaps(
    diffs: list[int], cfg: DecoderConfig | None = None
) -> tuple[list[list[int]], list[int]]:
    """Split pulse widths into non-empty blocks and retained inter-block gaps."""
    dcfg = cfg or DecoderConfig()
    blocks: list[list[int]] = []
    gaps: list[int] = []
    start = 0
    pending_gap: int | None = None

    for idx, pulse_us in enumerate(diffs):
        if pulse_us < dcfg.gap_threshold_us:
            continue

        block = diffs[start:idx]
        if block:
            blocks.append(block)
            if len(blocks) > 1 and pending_gap is not None:
                gaps.append(pending_gap)
            pending_gap = pulse_us
        elif pending_gap is not None:
            pending_gap += pulse_us
        start = idx + 1

    if start < len(diffs):
        block = diffs[start:]
        if block:
            blocks.append(block)
            if len(blocks) > 1 and pending_gap is not None:
                gaps.append(pending_gap)

    return blocks, gaps


def split_blocks(diffs: list[int], cfg: DecoderConfig | None = None) -> list[list[int]]:
    """Split pulse widths into blocks delimited by `gap_threshold_us` without mutating `diffs`."""
    return split_blocks_with_gaps(diffs, cfg)[0]


def sync_header(diffs: list[int], cfg: DecoderConfig | None = None) -> list[int]:
    """Extract and validate the leader and sync framing, returning payload pulses without mutating `diffs`."""
    dcfg = cfg or DecoderConfig()
    idx = 0
    while idx < len(diffs) and diffs[idx] > dcfg.zero_max_us:
        idx += 1

    header_pulses = diffs[:idx]
    remainder = diffs[idx:]

    header_bits = decode(header_pulses[::-1], dcfg)
    valid_leader = (
        dcfg.min_leader_bits <= len(header_bits) <= dcfg.max_leader_bits
        and set(header_bits) == {"1"}
    )
    if not valid_leader:
        msg = f"Invalid leader (len={len(header_bits)}, bits={header_bits[:32]!r}...)"
        if dcfg.lenient:
            logger.warning(msg)
        else:
            raise DecodeError(msg)

    if len(remainder) < 18:
        raise DecodeError(f"Insufficient pulses for sync framing: {len(remainder)}")

    sync_bit = decode(remainder[:2], dcfg)
    if sync_bit != "0":
        raise DecodeError(f"Sync bit not '0'! Got {sync_bit!r}")

    sync_byte = decode(remainder[2:18], dcfg)
    if sync_byte != dcfg.sync_byte:
        raise DecodeError(
            f"Sync byte mismatch! Expected {dcfg.sync_byte!r}, got {sync_byte!r}"
        )

    return remainder[18:]


def to_bytes(block: list[int], cfg: DecoderConfig | None = None) -> list[str]:
    """Decode a block of pulses into 8-bit binary strings."""
    dcfg = cfg or DecoderConfig()
    bit_stream = decode(block, dcfg)
    return [bit_stream[i : i + 8] for i in range(0, len(bit_stream), 8)]


def parse_header_bytes(block: list[str]) -> dict[str, str | list[str]]:
    """Parse PCjr cassette header byte fields without mutating the caller's list."""
    fields = {
        "file_encoding": 1,
        "file_name": 8,
        "file_type": 1,
        "file_size": 2,
        "load_seg": 2,
        "load_offset": 2,
        "reserved": 1,
    }

    parsed: dict[str, str | list[str]] = {}
    cursor = 0
    for key, length in fields.items():
        parsed[key] = block[cursor : cursor + length]
        cursor += length

    for multi_byte_key in ("file_size", "load_seg", "load_offset"):
        raw_bytes = parsed[multi_byte_key]
        if isinstance(raw_bytes, list):
            # Header multi-byte fields are little-endian (low byte first).
            # Each byte is already an MSB-first bit string, so only the byte
            # order needs reversing; reversing bits within a byte is wrong.
            parsed[multi_byte_key] = "".join(reversed(raw_bytes))

    return parsed


def update_crc(rem_in: int, byte_in: int) -> int:
    """Update running 16-bit CRC remainder for one byte."""
    m = ((rem_in >> 8) ^ byte_in) & 0xFF
    m ^= m >> 4
    rem_out = ((rem_in << 8) ^ (m << 12) ^ (m << 5) ^ m) & 0xFFFF
    return rem_out


def footer_crc(bytes_block: list[str], cfg: DecoderConfig | None = None) -> None:
    """Validate running CRC and minimum footer bit length."""
    dcfg = cfg or DecoderConfig()
    footer, payload_bytes = bytes_block[-4:], bytes_block[:-4]

    rem = 0xFFFF
    for bits in payload_bytes:
        rem = update_crc(rem, int(bits, 2))

    if rem != dcfg.expected_crc:
        msg = f"CRC failed! Expected {hex(dcfg.expected_crc)}, got {hex(rem)}"
        if dcfg.lenient:
            logger.warning(msg)
        else:
            raise DecodeError(msg)

    footer_bits = "".join(footer)
    trailing_ones = 0
    for bit in reversed(footer_bits):
        if bit == "1":
            trailing_ones += 1
        else:
            break

    if trailing_ones < dcfg.min_footer_bits:
        raise DecodeError(
            f"Short footer! Found {trailing_ones} trailing '1' bits, "
            f"expected at least {dcfg.min_footer_bits}"
        )


def decode_events(
    events: list[tuple[int, int]] | tuple[tuple[int, int], ...],
    cfg: DecoderConfig | None = None,
) -> tuple[dict[str, str | list[str]], str]:
    """Decode raw (tick, level) capture events into `(header_info, decoded_text)`."""
    dcfg = cfg or DecoderConfig()
    diffs = to_diffs(events)

    blocks = split_blocks(diffs, dcfg)
    if len(blocks) < 2:
        raise DecodeError(f"Expected header and data blocks, found {len(blocks)}")

    header_block, *data_blocks = blocks
    header_payload = sync_header(header_block, dcfg)
    synced_data_blocks = [sync_header(b, dcfg) for b in data_blocks]

    header_bytes = to_bytes(header_payload, dcfg)
    data_byte_blocks = [to_bytes(b, dcfg) for b in synced_data_blocks]

    footer_crc(header_bytes, dcfg)
    header_info = parse_header_bytes(header_bytes)

    chunks: list[str] = []
    for byte_block in data_byte_blocks:
        footer_crc(byte_block, dcfg)
        if not byte_block:
            continue
        size_d = int(byte_block[0], 2)
        payload = byte_block[1:]
        chars = [chr(int(x, 2)) for x in payload]
        chunks.append("".join(chars[: max(0, size_d - 1)]))

    return header_info, "".join(chunks)
