"""
capture.py
Raw edge-capture CSV I/O and block splitting.

An Edge is one GPIO transition: ``tick_us`` is the absolute timestamp and
``level`` is the GPIO level at that transition. This module only deals with
capture data; bit classification and block decoding live elsewhere.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import TextIO
from .timing import BLOCK_GAP_US, PILOT_BITS, TRAILER_BITS, BLOCK_BITS

class DecodeError(Exception): pass

@dataclass(frozen=True)
class Edge:
    """One captured GPIO transition."""

    tick_us: int
    level: int


def read_raw(stream: TextIO) -> list[Edge]:
    """
    Input: a text stream of ``tick_us,level`` lines.
    Output: the captured edges in file order.
    """
    raise NotImplementedError("capture.read_raw")


def write_raw(edges: Iterable[Edge], stream: TextIO) -> None:
    """
    Input: captured edges and a writable text stream.
    Output: ``tick_us,level`` lines written to the stream.
    """
    raise NotImplementedError("capture.write_raw")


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
    raise NotImplementedError("capture.split_blocks")
