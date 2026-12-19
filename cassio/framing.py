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

from collections.abc import Iterable, Iterator
from enum import IntEnum
from functools import wraps
import time

from .blocks import PaddedBlock, WIRE_BYTES


class DecodeError(Exception):
    """Malformed duration or timing stream."""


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
    raise NotImplementedError("framing.bits_to_durations")


def durations_to_bits(durations: Iterable[int]) -> list[int]:
    """
    Input: edge-to-edge durations in capture order.
    Output: bit values, pairing two identical symbols per bit.
    """
    bits = [classify(d) for d in durations][1:]
    if 3 in bits or 2 in bits:
        raise NotImplementedError("framing.durations_to_bits")
    return bits


def unframe(durations: Iterable[int]) -> Iterator[PaddedBlock]:
    """Decode normalized edge-to-edge durations into wire blocks."""
    debug = not False

    state = None
    state = "PILOT"
    my_bytes = []
    my_blocks = []
    bits = b''
    bit_reg = ''
    byte_reg = ''
    trail = 0
    pilot = 0

    for d in durations:
        if BIT_0_RANGE[0] <= d <= BIT_0_RANGE[1]:
            if state == "SYNC_BIT_START": state = "DATA"
            elif state == "DATA": bit_reg += '0'
            elif state == "PILOT": 
                if pilot >= 2048 * 2:
                    state = "SYNC_BIT_START"
                else:
                    raise DecodeError(state)
            elif state == "TRAIL": raise DecodeError(state)

        elif BIT_1_RANGE[0] <= d <= BIT_1_RANGE[1]:
            #if state is None: state = "PILOT"
            if state == "PILOT": pilot += 1
            elif state == "SYNC_BIT_START": raise DecodeError(state)
            elif state == "DATA": bit_reg += '1'
            elif state == "TRAIL": trail += 1

        elif d >= BLOCK_GAP_US:
            if state not in ("TRAIL","PILOT"): raise DecodeError(state)
            elif state == "TRAIL":
                state = "PILOT"

        if trail >= 60 and state in ("TRAIL","PILOT"):
            state = "PILOT"
            my_blocks += [PaddedBlock(bytes(my_bytes))]
            byte_reg = ''
            bit_reg = ''
            bits = ''
            my_bytes = []
            trail = 0

        if len(bit_reg) == 2:
            if bit_reg in ('00','11'): byte_reg += bit_reg[0]
            else: raise DecodeError(bit_reg)
            bit_reg = ''

        if len(byte_reg) == 8:
            my_bytes.append(int(byte_reg,2))
            byte_reg = ''

        if len(my_bytes) >= WIRE_BYTES: state = "TRAIL"

        if debug:
            print(d)
            print(f"Bytes: {my_bytes}")
            print(f"Bits: {bits}")
            print(f"Bit Reg: {bit_reg}")
            print(f"Byte Reg: {byte_reg}")
            print(f"State: {state}")
            print(f"Trail: {trail}")


    if state not in ("PILOT"):
        raise DecodeError("Final state not PILOT")

    return my_blocks
