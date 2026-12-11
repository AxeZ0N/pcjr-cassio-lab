
from __future__ import annotations

import logging
import threading
import time
from contextlib import contextmanager

from .config import GpioConfig

logger = logging.getLogger(__name__)


class CassIO:
    """Captures GPIO edge-timing ticks from a Raspberry Pi using pigpio."""

    def __init__(self, cfg: GpioConfig | None = None):
        self.cfg = cfg or GpioConfig()
        self.pin = self.cfg.pin
        self.glitch_us = self.cfg.glitch_us
        self.idle_ms = self.cfg.idle_ms
        self.pi = None
        self.events: list[tuple[int, int]] = []
        self._state = "syncing"
        self._error: str | None = None
        self._done = threading.Event()

    def _reset_state(self) -> None:
        self.events = []
        self._state = "syncing"
        self._error = None
        self._done.clear()

    def record(self, gpio: int, level: int, tick: int) -> None:
        import pigpio

        is_timeout = level == pigpio.TIMEOUT

        if self._state == "syncing":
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
                # Don't append the stop signal; no error implies clean exit
                self._state = "done"
                self._done.set()
            else:
                self.events.append((tick, level))

    def wait(self, timeout: float | None = None) -> None:
        effective_timeout = self.cfg.capture_timeout if timeout is None else timeout
        if not self._done.wait(timeout=effective_timeout):
            raise TimeoutError(
                f"Capture timed out while {self._state} after {len(self.events)} events"
            )
        if self._error:
            raise RuntimeError(self._error)

    @contextmanager
    def setup(self):
        import pigpio

        self._reset_state()

        pi = pigpio.pi()
        self.pi = pi
        if not pi.connected:
            raise RuntimeError("Run 'sudo pigpiod' first!")

        logger.debug(
            f"Pin: {self.pin}, Idle: {self.idle_ms}, Glitch: {self.glitch_us}"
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


def write(text: str, emu, cfg: GpioConfig | None = None) -> None:
    """Send keystrokes to the PCjr via an emulator context manager."""
    _ = cfg or GpioConfig()
    if not emu:
        raise RuntimeError("No PCjr connection provided!")

    with emu() as pcjr:
        pcjr.send_text(text)


def save_capture(
    pcjr_filename: str, emu, cfg: GpioConfig | None = None
) -> list[tuple[int, int]]:
    """Trigger SAVE on the PCjr and return raw (tick, level) events."""
    gpio_cfg = cfg or GpioConfig()
    if not emu:
        raise RuntimeError("No PCjr connection provided!")

    import pigpio

    payload = f'SAVE "{pcjr_filename}", A\n'
    io = CassIO(gpio_cfg)

    logger.info("Writing command")
    with io.setup() as capture:
        time.sleep(gpio_cfg.pre_command_delay)
        write(payload, emu=emu, cfg=gpio_cfg)
        time.sleep(gpio_cfg.post_command_delay)
        logger.info("Started recording")
        capture.wait(timeout=gpio_cfg.capture_timeout)

        final_tick = capture.pi.get_current_tick()
        final_level = capture.pi.read(gpio_cfg.pin)
        capture.events.append((final_tick, final_level))
        events = list(capture.events)

    if len(events) <= 1:
        logger.info("No events recorded in buffer!")

    logger.info(f"Captured {len(events)} events.")
    return events


def format_events_csv(events: list[tuple[int, int]]) -> str:
    """Format (tick, level) tuples into CSV lines."""
    return "\n".join(f"{tick},{level}" for tick, level in events)


def parse_events_csv(text: str) -> list[tuple[int, int]]:
    """Parse tick,level CSV text into a list of (tick, level) integer tuples."""
    events: list[tuple[int, int]] = []
    for line_no, raw_line in enumerate(text.splitlines(), start=1):
        line = raw_line.strip()
        if not line:
            continue
        parts = [part.strip() for part in line.split(",")]
        if len(parts) != 2:
            raise ValueError(f"Invalid CSV row on line {line_no}: {raw_line!r}")
        events.append((int(parts[0]), int(parts[1])))
    return events
