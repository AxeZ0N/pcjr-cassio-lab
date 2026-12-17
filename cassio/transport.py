"""
transport.py
Hardware boundary for cassio.

The base class defines the operations the CLI needs. Only
PigpioTransport knows about pigpio and the PCjr keyboard emulator; those
imports stay inside its methods so ``import cassio`` works without pigpio.
"""

from __future__ import annotations

from collections.abc import Sequence
from contextlib import contextmanager
import threading

import time

from .blocks import Block
from .capture import Edge
from .timing import (
    BIT_0_US,
    BIT_1_US,
    BLOCK_GAP_S,
    BLOCK_GAP_US,
    PILOT_BITS,
    TRAILER_BITS,
)

class Transport:
    """Hardware-independent interface for cassette I/O."""
    # Needs kwargs to set glitch/idle/block times

    def __init__(self, send_pin: int = 4, capture_pin: int = 3) -> None:
        self.send_pin = send_pin
        self.capture_pin = capture_pin
        # Send duration in seconds. expected_s is set by send(); actual_s is
        # only set by transports that can measure it, so None means "not
        # measured" (FakeTransport always leaves it None).
        self.expected_s: float | None = None
        self.actual_s: float | None = None


    def send(self, blocks: Sequence[Block]) -> None:
        """Play blocks to the PCjr cassette input."""
        if not blocks:
            raise ValueError("no blocks to send")
        self.expected_s = self.estimate(blocks)
        return self._send(blocks)

    def capture(self, name: str, mode: str = "A") -> list[Edge]:
        """Ask the PCjr to SAVE and return the captured edges."""
        return self._capture(name, mode)

    def _capture(self, name: str, mode: str = "A") -> list[Edge]:
        raise NotImplementedError("transport.capture")

    def make_loop(self, wid: int, count: int) -> list[int]:
        return [255, 0, wid, 255, 1, *count.to_bytes(2, 'little')]

    def _send(self, blocks: Sequence[Block]) -> None:
        raise NotImplementedError("transport.send")

    def estimate(self, blocks: Sequence[Block]) -> float:
        """Expected playback time in seconds, excluding keystrokes and pre-roll."""
        pilot_us = BIT_1_US * 2 * PILOT_BITS
        tail_us = BIT_1_US * 2 * TRAILER_BITS
        total_us = 0

        for i, block in enumerate(blocks):
            bits = block.to_bits()
            total_us += pilot_us + tail_us
            total_us += bits.count('1') * BIT_1_US * 2
            total_us += bits.count('0') * BIT_0_US * 2
            if i < len(blocks)-1:
                total_us += BLOCK_GAP_US

        return total_us / 1e6


class PigpioTransport(Transport):
    """Transport backed by pigpiod and the PCjr IR keyboard emulator."""

    def _send(self, blocks: Sequence[Block]) -> None:
        import pigpio
        pi = pigpio.pi()
        if not pi.connected:
            raise RuntimeError("pigpiod not running; run: sudo pigpiod")

        try:
            rc = pi.set_mode(self.send_pin, pigpio.OUTPUT)
            if rc != 0:
                raise RuntimeError(
                        f"set_mode(GPIO{self.send_pin}, OUTPUT) failed: {rc}"
                        )

            # PCjrIRSender uses the same wave engine and clears all waves, so
            # audio waves must be created after the LOAD keystrokes.
            self._write('LOAD "CAS1:"\n')
            time.sleep(0.5)

            rc = pi.wave_clear()
            if rc != 0:
                raise RuntimeError(f"wave_clear failed: {rc}")
            waves = self._init_waves(pi)

            start = time.monotonic()

            for i,block in enumerate(blocks):
                pulses = [
                        p
                        for bit in block.to_bits()
                        for p in waves['bits'][bit]
                        ]
                added = pi.wave_add_generic(pulses)
                if added != len(pulses):
                    raise RuntimeError(
                            f"wave_add_generic added {added} of {len(pulses)} pulses"
                            )

                tx = pi.wave_create()
                if tx < 0:
                    raise RuntimeError(f"wave_create failed: {tx}")

                chain = [*waves['pilot'], tx, *waves['trail']]
                rc = pi.wave_chain(chain)
                if rc != 0:
                    raise RuntimeError(f"wave_chain failed: {rc}")

                while pi.wave_tx_busy(): time.sleep(0.01)

                if i < len(blocks)-1: time.sleep(BLOCK_GAP_S)

                rc = pi.wave_delete(tx)
                if rc != 0:
                    raise RuntimeError(f"wave_delete({tx}) failed: {rc}")

            self.actual_s = time.monotonic() - start
        finally:
            try:
                pi.wave_clear()
            finally:
                pi.stop()

    def _init_waves(self, pi):
        """
        Creates the composition waves for use later.

        The returned dict has two value shapes:
            'bits': {'0'|'1': list[pigpio.pulse]}  per-bit pulse lists
            'pilot', 'trail': list[int]            wave-chain commands
        """
        import pigpio
        mask = 1 << self.send_pin
        def bit(half_us):
            return [
                    pigpio.pulse(mask, 0, half_us),
                    pigpio.pulse(0, mask, half_us),
                    ]

        one_pulses = bit(BIT_1_US)
        added = pi.wave_add_generic(one_pulses)
        if added != len(one_pulses):
            raise RuntimeError(
                    f"wave_add_generic added {added} of {len(one_pulses)} pulses"
                    )

        one_bit = pi.wave_create()
        if one_bit < 0:
            raise RuntimeError(f"wave_create failed: {one_bit}")

        return {
            'bits': {'1': bit(BIT_1_US), '0': bit(BIT_0_US)},
            'pilot': self.make_loop(one_bit, PILOT_BITS),
            'trail': self.make_loop(one_bit, TRAILER_BITS),
        }

    def _write(self, payload: str) -> None:
        from pycjr import PCjrEmulator
        emu = None
        try:
            emu = PCjrEmulator()
            emu.connect()
            emu.send_text(payload)
        finally:
            if emu is not None:
                emu.close()
    
    def _capture(self, name: str, mode: str = "A") -> list[Edge]:
        io = CassIO(pin=self.capture_pin)

        with io.setup() as capture:
            self._write(f'SAVE "{name}", {mode}\n')
            time.sleep(0.5)
            print("started recording")
            capture.wait()

        events = capture.events
        print(len(events))
        if not len(events):
            raise RuntimeError("No events captured!")
        return events


class CassIO:
    def __init__(self, **kwargs):
        self.events = []
        self._state = "syncing"
        self._error = None
        self._done = threading.Event()
        self.pin = kwargs.get('pin',3)
        self.glitch_us = kwargs.get('glitch_us', 40)
        self.idle_ms = kwargs.get('idle_ms', 500)

    def record(self, gpio, level, tick):
        import pigpio
        is_timeout = (level == pigpio.TIMEOUT)

        if self._state == "syncing":
            # Hard failure on missing start sync
            if is_timeout:
                self._state = "armed"
            else:
                self._error = "Stray signal detected before idle baseline"
                self._state = "done"
                self._done.set()

        elif self._state == "armed":
            if not is_timeout:
                self.events.append((tick, level))
                self._state = "recording"

        elif self._state == "recording":
            if is_timeout:
                # Don't append the stop signal, no error implies clean exit
                self._state = "done"
                self._done.set()
            else:
                self.events.append((tick, level))

    def wait(self, timeout=10.0):
        if not self._done.wait(timeout=timeout):
            raise TimeoutError(
                    f"Capture timed out while {self._state} after " + 
                    f"{len(self.events)} events"
                    )
        if self._error:
            raise RuntimeError(self._error)

    @contextmanager
    def setup(self):
        import pigpio
        pi = pigpio.pi()
        self.pi = pi
        if not pi.connected:
            raise RuntimeError("Run 'sudo pigpiod' first!")

        print(f"Pin: {self.pin}, "
                     f"Idle: {self.idle_ms}, "
                     f"Glitch: {self.glitch_us}"
                     )

        try:
            self.pi.set_mode(self.pin, pigpio.INPUT)
            self.pi.set_glitch_filter(self.pin, self.glitch_us)
            self.pi.set_watchdog(self.pin, self.idle_ms)
            self.events.append((pi.get_current_tick(), pi.read(self.pin)))
            self.pi.callback(self.pin, pigpio.EITHER_EDGE, self.record)
            yield self

        finally:
            self.pi.set_watchdog(self.pin, 0)
            self.pi.set_glitch_filter(self.pin, 0)
            self.pi.stop()


class FakeTransport(Transport):
    """In-memory transport for tests, implemented without hardware."""
    def __init__(self, edges: Sequence[Edge] = ()) -> None:
        super().__init__()
        self.sent: list[list[Block]] = []
        self.capture_calls: list[tuple[str, str]] = []
        self.edges = list(edges)

    def _send(self, blocks: Sequence[Block]) -> None:
        self.sent.append(list(blocks))

    def capture(self, name: str, mode: str = "A") -> list[Edge]:
        self.capture_calls.append((name, mode))
        return list(self.edges)
