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

from .framing import MIN_HALF_US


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
