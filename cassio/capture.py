"""
capture.py
Handles raw edge captures and playback generation for the PCjr cassette port.
NOTE: the 'level' param is actually unused, only an old capture artifact.
"""

from .timing import Symbol


def split_blocks(
    ticks: list[int], idle_threshold: int = 500_000
) -> list[list[int]]:
    """
    Splits a flat list of timestamps (in microseconds) into separate blocks
    whenever the gap between consecutive ticks exceeds idle_threshold.
    """
    raise NotImplementedError("capture slice")


def pack_symbols(symbols: list[Symbol]) -> bytes:
    """
    Finds the sync boundary in a stream of classified symbols (0, 1, IDLE, UNKNOWN)
    and packs valid data bits into bytes.
    """
    raise NotImplementedError("capture slice")


def read_raw(samples: list[tuple[int, int]]) -> list[bytes]:
    """
    Processes raw (tick, level) samples from pigpio:
      1. Strips logic levels to isolate timestamps
      2. Splits timestamps into blocks on idle gaps
      3. Computes edge durations and classifies them via timing.classify()
      4. Packs each block's bit stream into bytes
    """
    raise NotImplementedError("capture slice")


def write_raw(blocks: list[bytes]) -> list[tuple[int, int]]:
    """
    Converts packed data blocks back into raw (tick, level) transitions
    (including pilot tones, sync bits, and inter-block idle gaps) for playback.
    """
    raise NotImplementedError("capture slice")
