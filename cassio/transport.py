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

import threading
import time
from collections.abc import Sequence

from . import framing
from .blocks import PaddedBlock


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

    def capture(self, name: str, mode: str = ", A", payload: str = None) -> list[int]:
        """Ask the PCjr to SAVE and return captured edge ticks."""
        return self._capture(name, mode, payload=payload)

    def _capture(self, name: str, mode: str = ", A", payload: str = None) -> list[int]:
        raise NotImplementedError("transport.capture")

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


def _wave_loop(wid: int, count: int) -> list[int]:
    """Build a pigpio wave-chain command that repeats wave ``wid``."""
    return [255, 0, wid, 255, 1, *count.to_bytes(2, "little")]


class _CaptureSession:
    """State machine and tick buffer for one hardware capture."""

    def __init__(self) -> None:
        self.ticks: list[int] = []
        self.edge_count = 0
        self.state = "syncing"
        self._error: str | None = None
        self._done = threading.Event()
        self._last_activity = time.monotonic()

    def add_baseline(self, tick: int) -> None:
        self.ticks.append(tick)

    def _finish(self) -> None:
        self.state = "done"
        self._done.set()

    def arm(self) -> None:
        if self.state == "syncing":
            self.state = "armed"

    def record(self, timed_out: bool, tick: int) -> None:
        if self.state == "syncing":
            if not timed_out:
                self._error = "Stray signal detected before idle baseline"
                self._finish()
        elif self.state == "armed":
            if not timed_out:
                self.ticks.append(tick)
                self.edge_count += 1
                self._last_activity = time.monotonic()
                self.state = "recording"
        elif self.state == "recording":
            if timed_out:
                self._finish()
            else:
                self.ticks.append(tick)
                self.edge_count += 1
                self._last_activity = time.monotonic()

    def wait(self, timeout: float) -> None:
        started = time.monotonic()
        last_activity = max(self._last_activity, started)
        while not self._done.is_set():
            now = time.monotonic()
            last_activity = max(last_activity, self._last_activity)
            remaining = last_activity + timeout - now
            if remaining <= 0:
                raise TimeoutError(
                    f"capture timed out while {self.state} "
                    f"after {self.edge_count} edges"
                )
            self._done.wait(timeout=remaining)
        if self._error is not None:
            raise RuntimeError(self._error)


class PigpioTransport(Transport):
    """Transport backed by pigpiod and the PCjr IR keyboard emulator."""

    def __init__(
        self,
        send_pin: int = 4,
        capture_pin: int = 3,
        glitch_us: int = 150,
        idle_ms: int = 5000,
        timeout_s: float = 15.0,
    ) -> None:
        super().__init__(send_pin=send_pin, capture_pin=capture_pin)
        self.glitch_us = glitch_us
        self.idle_ms = idle_ms
        self.timeout_s = timeout_s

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
        halves_per_bit = framing.HALVES_PER_BIT
        pilot = _add_wave(pi, mask, leader[:halves_per_bit])
        tail = _add_wave(pi, mask, trailer[:halves_per_bit])
        return (
            _wave_loop(pilot, len(leader) // halves_per_bit),
            _wave_loop(tail, len(trailer) // halves_per_bit),
        )

    def _capture(self, name: str, mode: str = ", A", payload: str = None) -> list[int]:
        import pigpio

        pi = pigpio.pi()
        if not pi.connected:
            raise RuntimeError("pigpiod not running; run: sudo pigpiod")

        session = _CaptureSession()
        failed = False
        try:
            rc = pi.set_mode(self.capture_pin, pigpio.INPUT)
            if rc != 0:
                raise RuntimeError(
                    f"set_mode(GPIO{self.capture_pin}, INPUT) failed: {rc}"
                )

            rc = pi.set_glitch_filter(self.capture_pin, self.glitch_us)
            if rc != 0:
                raise RuntimeError(
                    f"set_glitch_filter(GPIO{self.capture_pin}, "
                    f"{self.glitch_us}) failed: {rc}"
                )

            rc = pi.set_watchdog(self.capture_pin, self.idle_ms)
            if rc != 0:
                raise RuntimeError(
                    f"set_watchdog(GPIO{self.capture_pin}, "
                    f"{self.idle_ms}) failed: {rc}"
                )

            session.add_baseline(pi.get_current_tick())
            pi.callback(
                self.capture_pin,
                pigpio.EITHER_EDGE,
                lambda gpio, level, tick: session.record(
                    level == pigpio.TIMEOUT, tick
                ),
            )

            time.sleep(0.5)
            session.arm()
            if payload is not None:
                self._write(payload)
            else:
                self._write(f'SAVE "{name}"{mode}\n')
            time.sleep(0.5)

            session.wait(self.timeout_s)
            if session.edge_count == 0:
                raise RuntimeError("no capture events")

            ticks = list(session.ticks)
            ticks.append(pi.get_current_tick())
            return ticks
        except BaseException:
            failed = True
            raise
        finally:
            cleanup_errors = self._cleanup_capture(pi)
            if cleanup_errors and not failed:
                raise RuntimeError("; ".join(cleanup_errors))

    def _cleanup_capture(self, pi) -> list[str]:
        """Disable capture resources, stop the client, and return errors."""
        errors: list[str] = []
        calls = (
            ("set_watchdog", lambda: pi.set_watchdog(self.capture_pin, 0)),
            (
                "set_glitch_filter",
                lambda: pi.set_glitch_filter(self.capture_pin, 0),
            ),
        )
        for name, call in calls:
            label = f"{name}(GPIO{self.capture_pin}, 0)"
            try:
                rc = call()
            except Exception as exc:
                errors.append(f"{label} raised: {exc}")
            else:
                if rc != 0:
                    errors.append(f"{label} failed: {rc}")
        try:
            pi.stop()
        except Exception as exc:
            errors.append(f"stop raised: {exc}")
        return errors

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

    def __init__(self, ticks: Sequence[int] = ()) -> None:
        super().__init__()
        self.sent: list[list[PaddedBlock]] = []
        self.capture_calls: list[tuple[str, str]] = []
        self.ticks = list(ticks)

    def _send(self, blocks: Sequence[PaddedBlock]) -> None:
        self.sent.append(list(blocks))

    def _capture(self, name: str, mode: str = ", A", payload: str = None) -> list[int]:
        self.capture_calls.append((name, mode))
        return list(self.ticks)
