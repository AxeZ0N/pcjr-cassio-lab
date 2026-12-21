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
from itertools import islice, pairwise
from typing import TextIO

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

from .framing import (
    BLOCK_BITS,
    BLOCK_GAP_US,
    MIN_HALF_US,
    DecodeError,
)


def read_raw(stream: TextIO) -> list[int]:
    """Read ``tick_us,level`` lines into captured edge ticks."""
    ticks: list[int] = []

    for line in stream:
        fields = line.rstrip("\r\n").split(",")
        if len(fields) != 2:
            raise ValueError(f"invalid raw line: {line!r}")

        tick_text, level_text = fields
        if not tick_text.isascii() or not tick_text.isdecimal():
            raise ValueError(f"invalid raw tick: {tick_text!r}")
        if level_text not in ("0", "1"):
            raise ValueError(f"invalid raw level: {level_text!r}")

        tick = int(tick_text)
        if ticks and tick <= ticks[-1]:
            raise ValueError("raw ticks must strictly increase")
        ticks.append(tick)

    return ticks


def write_raw(ticks: Iterable[int], stream: TextIO) -> None:
    """Write captured edge ticks as ``tick_us,level`` lines."""
    for i, tick in enumerate(ticks):
        stream.write(f"{tick},{i % 2}\n")


def durations_from_ticks(ticks: Sequence[int]) -> list[int]:
    """Drop baseline, prune narrow glitches, return edge-to-edge durations."""
    kept: list[int] = []

    for tick in ticks[1:]:
        kept.append(tick)
        while len(kept) >= 2 and kept[-1] - kept[-2] < MIN_HALF_US:
            del kept[-2:]

    return [b - a for a, b in pairwise(kept)]


# Legacy helpers retained for decoder.py and the pre-migration CLI.
@dataclass(frozen=True)
class Edge:
    """Legacy captured edge; raw moves to tick-only I/O in the raw step."""

    tick_us: int
    level: int


def half_bits_to_bits(half_bits: list[int]) -> str:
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
