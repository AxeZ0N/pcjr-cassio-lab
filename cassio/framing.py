"""
framing.py
PCjr cassette pulse-width constants and classification.

A bit is transmitted as two equal edge-to-edge half-periods: a one bit is
two 500 us segments and a zero bit is two 250 us segments. Captures record
edge timestamps only; GPIO polarity carries no meaning. Decoding must pair
two identical half-periods before emitting a bit. Do not halve these
constants for a both-edge capture.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Sequence
from enum import IntEnum
from itertools import chain, islice

# Python 3.11 compatibility: the Pi runs 3.11, before itertools.batched.
try:
    from itertools import batched
except ImportError:
    def batched(iterable, n):
        if n < 1:
            raise ValueError("n must be at least one")
        iterator = iter(iterable)
        while batch := tuple(islice(iterator, n)):
            yield batch

from .blocks import PaddedBlock, WIRE_BYTES


class DecodeError(Exception):
    """Malformed duration or timing stream."""


def _require(condition: bool, message: str) -> None:
    """Raise DecodeError with message unless condition holds."""
    if not condition:
        raise DecodeError(message)


class Symbol(IntEnum):
    BIT_0 = 0
    BIT_1 = 1
    IDLE = 2
    UNKNOWN = 3


# Edge-to-edge half-period durations in microseconds.
BIT_0_US = 250
BIT_1_US = 500

# Framing: the leader and trailer are runs of one bits.
PILOT_BITS = 256 * 8
TRAILER_BITS = 4 * 8
BLOCK_BITS = 259 * 8

# Minimum leader and trailer runs, counted in half-periods, not bits.
MIN_LEADER_HALVES = 2048  # 1024 one-bits
MIN_TRAILER_HALVES = 60  # 30 one-bits; captures carry 60 halves

# Each bit is two half-periods; a wire byte is eight bits.
HALVES_PER_BIT = 2
BITS_PER_BYTE = 8
HALVES_PER_BYTE = HALVES_PER_BIT * BITS_PER_BYTE

# Minimum inter-block gap in captures, and the matching playback delay.
BLOCK_GAP_US = 450_000
BLOCK_GAP_S = BLOCK_GAP_US / 1_000_000

# Idle / end-of-transmission threshold: 10 ms.
IDLE_MIN_US = 10_000
IDLE_MIN_S = IDLE_MIN_US / 1_000_000

# Tolerance bounds for classifying noisy tape captures.
MIN_HALF_US = 150
BIT_0_RANGE = (MIN_HALF_US, 350)
BIT_1_RANGE = (400, 600)
BIT_THRESH = 375 # Identical to PCjr actual READ_BYTE ROM code


def classify(us: int) -> Symbol:
    """Classifies a single edge duration (in microseconds) into 0, 1, IDLE, or UNKNOWN."""
    if us >= IDLE_MIN_US:
        return Symbol.IDLE
    if BIT_0_RANGE[0] <= us <= BIT_0_RANGE[1]:
        return Symbol.BIT_0
    if BIT_1_RANGE[0] <= us <= BIT_1_RANGE[1]:
        return Symbol.BIT_1
    return Symbol.UNKNOWN


def symbol_to_us(sym: Symbol) -> int | None:
    """Returns the nominal edge-to-edge duration for a symbol."""
    if sym == Symbol.BIT_0:
        return BIT_0_US
    if sym == Symbol.BIT_1:
        return BIT_1_US
    if sym == Symbol.UNKNOWN:
        return None
    if sym == Symbol.IDLE:
        return IDLE_MIN_US


def bits_to_durations(bits: Iterable[int]) -> list[int]:
    """
    Input: bit values, one 0 or 1 per bit.
    Output: edge-to-edge durations, two equal half-periods per bit.
    """
    durations: list[int] = []
    for bit in bits:
        if bit == 0:
            half_us = BIT_0_US
        elif bit == 1:
            half_us = BIT_1_US
        else:
            raise ValueError(f"bit must be 0 or 1, got {bit!r}")
        durations.extend((half_us, half_us))
    return durations


def leader_durations() -> list[int]:
    """Canonical leader: PILOT_BITS one-bits as edge-to-edge half-periods."""
    return [BIT_1_US] * (PILOT_BITS * HALVES_PER_BIT)


def sync_durations() -> list[int]:
    """Sync bit: one zero-bit as two equal half-periods."""
    return bits_to_durations((0,))


def wire_durations(wire: bytes) -> list[int]:
    """259 wire bytes, most significant bit first, as edge-to-edge halves."""
    bits = (
        (byte >> shift) & 1
        for byte in wire
        for shift in range(BITS_PER_BYTE - 1, -1, -1)
    )
    return bits_to_durations(bits)


def block_body_durations(block: PaddedBlock) -> list[int]:
    """Sync bit plus wire bytes, without leader, trailer, or gap."""
    return sync_durations() + wire_durations(block.wire)


def trailer_durations() -> list[int]:
    """Canonical trailer: TRAILER_BITS one-bits as edge-to-edge halves."""
    return [BIT_1_US] * (TRAILER_BITS * HALVES_PER_BIT)


def block_gap_us() -> int:
    """Minimum inter-block gap duration in microseconds."""
    return BLOCK_GAP_US


def frame(blocks: Iterable[PaddedBlock]) -> Iterator[int]:
    """Encode wire blocks into canonical edge-to-edge duration halves."""
    for index, block in enumerate(blocks):
        if index:
            yield block_gap_us()
        yield from leader_durations()
        yield from block_body_durations(block)
        yield from trailer_durations()


def durations_to_bits(durations: Iterable[int]) -> list[int]:
    """
    Input: edge-to-edge durations in capture order.
    Output: bit values, pairing two identical symbols per bit.
    """
    bits = [classify(d) for d in durations][1:]
    if 3 in bits or 2 in bits:
        raise NotImplementedError("framing.durations_to_bits")
    return bits


def _classify_half(duration: int) -> int:
    """Classify one half-period duration as a zero half or a one half."""
    if BIT_0_RANGE[0] <= duration <= BIT_0_RANGE[1]:
        return 0
    if BIT_1_RANGE[0] <= duration <= BIT_1_RANGE[1]:
        return 1
    raise DecodeError(f"unknown half-period: {duration} us")


def _split_leader(halves: Iterator[int]) -> tuple[int, Iterator[int]]:
    """Count leading one-halves; leave the first zero-half in the stream."""
    leader = 0
    for half in halves:
        if half == 0:
            return leader, chain((half,), halves)
        leader += 1
    return leader, halves


def _wire_bytes(halves: Sequence[int]) -> bytes:
    """Decode WIRE_BYTES bytes from paired halves, most significant bit first."""
    pairs = list(batched(halves, HALVES_PER_BIT))
    _require(all(high == low for high, low in pairs), "mixed half-period pair")

    bits = (high for high, _ in pairs)
    wire = bytearray()
    for byte_bits in batched(bits, BITS_PER_BYTE):
        byte = 0
        for bit in byte_bits:
            byte = (byte << 1) | bit
        wire.append(byte)
    return bytes(wire)


def _decode_block(durations: Sequence[int]) -> PaddedBlock:
    """Decode one gap-delimited leader/sync/data/trailer segment."""
    leader, halves = _split_leader(map(_classify_half, durations))

    # Read every field first; validate them together below.
    sync = list(islice(halves, HALVES_PER_BIT))
    data_size = HALVES_PER_BYTE * WIRE_BYTES
    data = list(islice(halves, data_size))
    trailer = list(halves)

    _require(leader >= MIN_LEADER_HALVES, f"leader too short: {leader} halves")
    _require(sync == [0, 0], "invalid sync bit")
    _require(len(data) == data_size, "truncated block")
    _require(all(half == 1 for half in trailer), "non-one half in trailer")
    _require(
        len(trailer) >= MIN_TRAILER_HALVES,
        f"trailer too short: {len(trailer)} halves",
    )

    return PaddedBlock(_wire_bytes(data))


def _segments(durations: Iterable[int]) -> Iterator[list[int]]:
    """Split the duration stream on inter-block gaps."""
    segment: list[int] = []
    for duration in durations:
        if duration >= BLOCK_GAP_US:
            if segment:
                yield segment
                segment = []
        else:
            segment.append(duration)
    if segment:
        yield segment


def unframe(durations: Iterable[int]) -> Iterator[PaddedBlock]:
    """Decode normalized edge-to-edge durations into wire blocks."""
    for segment in _segments(durations):
        yield _decode_block(segment)
