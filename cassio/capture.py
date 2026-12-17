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
from .timing import BLOCK_GAP_US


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


def split_blocks(
    edges: Sequence[Edge], gap_us: int = BLOCK_GAP_US
) -> list[list[Edge]]:
    """
    Input: captured edges and the minimum inter-block idle gap.
    Output: edge groups, split wherever consecutive ticks differ by at
    least ``gap_us``.
    """
    raise NotImplementedError("capture.split_blocks")
