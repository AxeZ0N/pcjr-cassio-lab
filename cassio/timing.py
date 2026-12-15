"""
timing.py
PCjr cassette pulse-width constants and classification.
"""

from enum import IntEnum


class Symbol(IntEnum):
    BIT_0 = 0
    BIT_1 = 1
    IDLE = 2
    UNKNOWN = 3


# Nominal pulse durations in microseconds (full cycle / single-edge period).
# Note: Halve these values (250 / 500 us) if capturing on BOTH rising and falling edges.
BIT_0_US = 250
BIT_1_US = 500
IDLE_MIN_US = 500_000

# Tolerance bounds for classifying noisy tape captures
BIT_0_RANGE = (150, 350)
BIT_1_RANGE = (400, 600)


def classify(us: int) -> Symbol:
    """Classifies a single edge duration (in microseconds) into 0, 1, IDLE, or UNKNOWN."""
    if us >= IDLE_MIN_US:
        return Symbol.IDLE
    if BIT_0_RANGE[0] <= us <= BIT_0_RANGE[1]:
        return Symbol.BIT_0
    if BIT_1_RANGE[0] <= us <= BIT_1_RANGE[1]:
        return Symbol.BIT_1
    return Symbol.UNKNOWN


def symbol_to_us(sym: Symbol) -> int:
    """Returns the nominal duration in microseconds for a given symbol."""
    if sym == Symbol.BIT_0:
        return BIT_0_US
    if sym == Symbol.BIT_1:
        return BIT_1_US
    if sym == Symbol.UNKNOWN:
        return None
    if sym == Symbol.IDLE:
        return IDLE_MIN_US
