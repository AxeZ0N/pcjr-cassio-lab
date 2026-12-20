"""
transport.py
Hardware boundary for cassio.

The base class defines the operations the CLI needs. Only
PigpioTransport knows about pigpio and the PCjr keyboard emulator; those
imports stay inside its methods so ``import cassio`` works without pigpio.
Capture returns actual edge timestamps (ticks); GPIO level is not part of the
transport contract.
"""

from __future__ import annotations

from collections.abc import Sequence

import time

from . import framing
from .blocks import PaddedBlock
from .raw import Edge

class Transport:
    """Hardware-independent interface for cassette I/O."""

    def __init__(self, send_pin: int = 4, capture_pin: int = 3) -> None:
        self.send_pin = send_pin
        self.capture_pin = capture_pin
        # Send duration in seconds. expected_s is set by send(); actual_s is
        # only set by transports that can measure it, so None means "not
        # measured" (FakeTransport always leaves it None).
        self.expected_s: float | None = None
        self.actual_s: float | None = None


    def send(self, blocks: Sequence[PaddedBlock]) -> None:
        """Play wire blocks to the PCjr cassette input."""
        if not blocks:
            raise ValueError("no blocks to send")
        self.expected_s = self.estimate(blocks)
        return self._send(blocks)

    def capture(self, name: str, mode: str = "A") -> list[Edge]:
        """Ask the PCjr to SAVE and return captured edge timestamps."""
        raise NotImplementedError("transport.capture")

    def make_loop(self, wid: int, count: int) -> list[int]:
        return [255, 0, wid, 255, 1, *count.to_bytes(2, 'little')]

    def _send(self, blocks: Sequence[PaddedBlock]) -> None:
        raise NotImplementedError("transport.send")

    def estimate(self, blocks: Sequence[PaddedBlock]) -> float:
        """Expected playback time in seconds, excluding keystrokes and pre-roll."""
        return sum(framing.frame(blocks)) / 1_000_000


def _pulse_specs(
    mask: int, durations: Sequence[int]
) -> list[tuple[int, int, int]]:
    """Convert half-period durations to alternating high/low pulse specs."""
    return [
        (mask, 0, duration) if index % 2 == 0 else (0, mask, duration)
        for index, duration in enumerate(durations)
    ]


def _add_wave(pi, mask: int, durations: Sequence[int]) -> int:
    """Add alternating pulses from durations and return the created wave id."""
    import pigpio

    pulses = [pigpio.pulse(*spec) for spec in _pulse_specs(mask, durations)]
    added = pi.wave_add_generic(pulses)
    if added != len(pulses):
        raise RuntimeError(
            f"wave_add_generic added {added} of {len(pulses)} pulses"
        )

    wid = pi.wave_create()
    if wid < 0:
        raise RuntimeError(f"wave_create failed: {wid}")
    return wid


class PigpioTransport(Transport):
    """Transport backed by pigpiod and the PCjr IR keyboard emulator."""

    def _send(self, blocks: Sequence[PaddedBlock]) -> None:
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
            pilot, trailer = self._init_waves(pi)
            mask = 1 << self.send_pin
            gap_s = framing.block_gap_us() / 1_000_000

            start = time.monotonic()

            for i, block in enumerate(blocks):
                tx = _add_wave(pi, mask, framing.block_body_durations(block))
                chain = [*pilot, tx, *trailer]
                rc = pi.wave_chain(chain)
                if rc != 0:
                    raise RuntimeError(f"wave_chain failed: {rc}")

                while pi.wave_tx_busy():
                    time.sleep(0.01)

                if i < len(blocks) - 1:
                    time.sleep(gap_s)

                rc = pi.wave_delete(tx)
                if rc != 0:
                    raise RuntimeError(f"wave_delete({tx}) failed: {rc}")

            self.actual_s = time.monotonic() - start
        finally:
            try:
                pi.wave_clear()
            finally:
                pi.stop()

    def _init_waves(self, pi) -> tuple[list[int], list[int]]:
        """Create looped one-bit pilot and trailer wave-chain commands."""
        mask = 1 << self.send_pin
        leader = framing.leader_durations()
        trailer = framing.trailer_durations()
        one_bit = _add_wave(pi, mask, leader[:2])
        return (
            self.make_loop(one_bit, len(leader) // 2),
            self.make_loop(one_bit, len(trailer) // 2),
        )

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
    

class FakeTransport(Transport):
    """In-memory transport for tests, implemented without hardware."""
    def __init__(self, edges: Sequence[Edge] = ()) -> None:
        super().__init__()
        self.sent: list[list[PaddedBlock]] = []
        self.capture_calls: list[tuple[str, str]] = []
        self.edges = list(edges)

    def _send(self, blocks: Sequence[PaddedBlock]) -> None:
        self.sent.append(list(blocks))

    def capture(self, name: str, mode: str = "A") -> list[Edge]:
        self.capture_calls.append((name, mode))
        return list(self.edges)
