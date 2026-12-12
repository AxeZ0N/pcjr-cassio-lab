from __future__ import annotations

from collections.abc import Iterable

from .config import EncoderConfig
from .decoder import update_crc


def bit_to_pulses(bit: str, cfg: EncoderConfig | None = None) -> list[int]:
    """Encode one bit as two identical half-bit pulses."""
    ecfg = cfg or EncoderConfig()
    if bit == "1":
        pulse_us = ecfg.one_half_us
    elif bit == "0":
        pulse_us = ecfg.zero_half_us
    else:
        raise ValueError(f"Unexpected bit: {bit!r}")
    return [pulse_us, pulse_us]


def bits_to_pulses(bits: str, cfg: EncoderConfig | None = None) -> list[int]:
    """Encode an MSB-first bit string as edge-to-edge half-bit pulses."""
    ecfg = cfg or EncoderConfig()
    pulses: list[int] = []
    for bit in bits:
        pulses.extend(bit_to_pulses(bit, ecfg))
    return pulses


def byte_to_bits(value: int) -> str:
    """Return one byte as an 8-character MSB-first bit string."""
    if not 0 <= value <= 0xFF:
        raise ValueError(f"Byte out of range: {value!r}")
    return f"{value:08b}"


def bytes_to_pulses(data: bytes, cfg: EncoderConfig | None = None) -> list[int]:
    """Encode bytes MSB first as half-bit pulses."""
    ecfg = cfg or EncoderConfig()
    return bits_to_pulses("".join(byte_to_bits(value) for value in data), ecfg)


def crc_bytes(data: bytes) -> bytes:
    """Return the transmitted CRC: one's complement, high byte then low byte."""
    rem = 0xFFFF
    for value in data:
        rem = update_crc(rem, value)
    complemented = rem ^ 0xFFFF
    return bytes((complemented >> 8, complemented & 0xFF))


def encode_block(
    data: bytes,
    crc: bytes | None = None,
    cfg: EncoderConfig | None = None,
) -> list[int]:
    """Encode one BIOS record as leader, sync, data, CRC, and trailer pulses."""
    ecfg = cfg or EncoderConfig()
    crc_bytes_value = crc_bytes(data) if crc is None else bytes(crc)
    if len(crc_bytes_value) != 2:
        raise ValueError(f"CRC must be exactly two bytes, got {len(crc_bytes_value)}")

    bits = (
        "1" * ecfg.leader_bits
        + ecfg.sync_bit
        + ecfg.sync_byte
        + "".join(byte_to_bits(value) for value in data)
        + "".join(byte_to_bits(value) for value in crc_bytes_value)
        + "1" * ecfg.trailer_bits
    )
    return bits_to_pulses(bits, ecfg)


def encode_blocks(
    blocks: Iterable[bytes],
    crcs: Iterable[bytes] | None = None,
    gaps: Iterable[int] | None = None,
    cfg: EncoderConfig | None = None,
) -> list[int]:
    """Encode records, inserting the supplied or default gap between records."""
    ecfg = cfg or EncoderConfig()
    block_list = list(blocks)
    if not block_list:
        return []

    crc_list = list(crcs) if crcs is not None else [None] * len(block_list)
    if len(crc_list) != len(block_list):
        raise ValueError(
            f"Expected {len(block_list)} CRCs, got {len(crc_list)}"
        )

    if gaps is None:
        gap_list = [ecfg.default_gap_us] * (len(block_list) - 1)
    else:
        gap_list = list(gaps)
        if len(gap_list) != len(block_list) - 1:
            raise ValueError(
                f"Expected {len(block_list) - 1} gaps, got {len(gap_list)}"
            )

    pulses: list[int] = []
    for idx, (block, block_crc) in enumerate(zip(block_list, crc_list)):
        if idx:
            pulses.append(gap_list[idx - 1])
        pulses.extend(encode_block(block, block_crc, ecfg))
    return pulses


def pulses_to_events(
    pulses: Iterable[int],
    start_level: int = 0,
    start_tick: int = 0,
) -> list[tuple[int, int]]:
    """Convert edge-to-edge pulse widths into alternating `(tick, level)` events."""
    if start_level not in (0, 1):
        raise ValueError(f"start_level must be 0 or 1, got {start_level!r}")

    events: list[tuple[int, int]] = []
    tick = start_tick
    level = start_level
    for pulse_us in pulses:
        if pulse_us <= 0:
            raise ValueError(f"Pulse width must be positive, got {pulse_us!r}")
        events.append((tick, level))
        tick += pulse_us
        level ^= 1
    events.append((tick, level))
    return events
