"""
raw.py
Raw edge-capture I/O and normalization.

The ``.raw`` evidence format has one ``tick_us,level`` line per edge. The GPIO
level carries no cassette meaning: it is checked for file shape and then
discarded. In memory raw data is a sequence of edge timestamps (ticks). This
module owns raw file I/O, baseline removal, glitch pruning, and conversion to
edge-to-edge durations. Framing consumes durations; block decoding lives
elsewhere.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import TextIO

from .framing import (
    BLOCK_BITS,
    BLOCK_GAP_US,
    PILOT_BITS,
    TRAILER_BITS,
    DecodeError,
)


@dataclass(frozen=True)
class Edge:
    """Legacy captured edge; raw moves to tick-only I/O in the raw step."""

    tick_us: int
    level: int


def read_raw(stream: TextIO) -> list[int]:
    """Read ``tick_us,level`` lines into captured edge ticks."""
    raise NotImplementedError("raw.read_raw")


def write_raw(ticks: Iterable[int], stream: TextIO) -> None:
    """Write captured edge ticks as ``tick_us,level`` lines."""
    raise NotImplementedError("raw.write_raw")


def durations_from_ticks(ticks: Sequence[int]) -> list[int]:
    """Drop baseline, prune narrow glitches, return edge-to-edge durations."""
    raise NotImplementedError("raw.durations_from_ticks")


def half_bits_to_bits(half_bits: list[int]) -> str:
    from itertools import batched

    pairs = [''.join(p) for p in batched(map(str, half_bits), 2)]

    if any(p not in ('00', '11') for p in pairs):
        raise DecodeError("Invalid bit pair or odd length")

    bits = ''.join(p[0] for p in pairs)

    return bits


def sync_block(bit_string: str):
    sb = bit_string.index('0')
    header, rest = bit_string[:sb], bit_string[sb+1:]
    data, footer = rest[:BLOCK_BITS], rest[BLOCK_BITS]
    return header, data, footer


def split_blocks(
    edges: Sequence[int], gap_us: int = BLOCK_GAP_US
) -> list[list[int]]:
    """
    Input: captured edges and the minimum inter-block idle gap.
    Output: edge groups, split wherever consecutive ticks differ by at
    least ``gap_us``.
    """
    i = 0
    while i < len(edges):
        if edges[i] > BLOCK_GAP_US: return edges[:i], edges[i+1:]
        i += 1
    raise NotImplementedError("raw.split_blocks")
