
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


def play_pulses(
    pulses,
    cfg: GpioConfig | None = None,
    start_level: int = 0,
    timeout: float | None = None,
) -> float:
    """
    Transmits a sequence of paired 500/250 µs bit timings and arbitrary long idle gaps
    using pigpio wave_chain without exceeding DMA pulse or chain counter limits.
    """
    import time
    import pigpio

    pi = pigpio.pi()
    if not pi.connected:
        raise RuntimeError("Run 'sudo pigpiod' first!")

    gpio_cfg = cfg or GpioConfig()
    pin = gpio_cfg.playback_pin
    mask = 1 << pin
    high_first = (start_level == 0)

    pi.set_mode(pin, pigpio.OUTPUT)
    pi.write(pin, start_level)
    pi.wave_clear()

    def make_cycle(us: int):
        first = pigpio.pulse(mask, 0, us) if high_first else pigpio.pulse(0, mask, us)
        second = pigpio.pulse(0, mask, us) if high_first else pigpio.pulse(mask, 0, us)
        return [first, second]

    pi.wave_add_generic(make_cycle(500))
    wid_500 = pi.wave_create()

    pi.wave_add_generic(make_cycle(250))
    wid_250 = pi.wave_create()

    gap_wids: dict[int, int] = {}

    def get_gap_wid(duration_us: int) -> int:
        if duration_us not in gap_wids:
            pulse = (
                pigpio.pulse(mask, 0, duration_us)
                if start_level
                else pigpio.pulse(0, mask, duration_us)
            )
            pi.wave_add_generic([pulse])
            wid = pi.wave_create()
            if wid < 0:
                raise RuntimeError(f"pigpio wave_create failed ({wid}) for gap {duration_us} µs")
            gap_wids[duration_us] = wid
        return gap_wids[duration_us]

    t0 = time.monotonic()
    try:
        # 1. Convert raw timings to wave IDs
        wids = []
        i = 0
        n = len(pulses)
        while i < n:
            t = int(pulses[i])
            if t == 500 and i + 1 < n and int(pulses[i + 1]) == 500:
                wids.append(wid_500)
                i += 2
            elif t == 250 and i + 1 < n and int(pulses[i + 1]) == 250:
                wids.append(wid_250)
                i += 2
            elif t > 500:
                wids.append(get_gap_wid(t))
                i += 1
            else:
                raise ValueError(f"Unpaired or invalid timing at index {i}: {t}")

        # 2. Run-length encode runs >= 8 to preserve the 20-counter budget
        chain = []
        i = 0
        while i < len(wids):
            wid = wids[i]
            count = 1
            while i + count < len(wids) and wids[i + count] == wid and count < 65535:
                count += 1
            if count >= 8:
                chain.extend([255, 0, wid, 255, 1, count & 0xFF, (count >> 8) & 0xFF])
            else:
                chain.extend([wid] * count)
            i += count

        # 3. Transmit in <= 580-byte AND <= 20-loop blocks
        idx = 0
        while idx < len(chain):
            end = idx
            loops = 0
            while end < len(chain):
                is_loop = (chain[end] == 255)
                step = 7 if is_loop else 1
                if (end - idx) + step > 580 or (is_loop and loops + 1 > 20):
                    break
                if is_loop:
                    loops += 1
                end += step

            pi.wave_chain(chain[idx:end])
            while pi.wave_tx_busy():
                if timeout is not None and (time.monotonic() - t0) > timeout:
                    pi.wave_tx_stop()
                    raise TimeoutError("Playback timed out")
                time.sleep(0.005)
            idx = end

        return time.monotonic() - t0
    finally:
        pi.wave_clear()
        pi.stop()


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
            raise ValueError(
                f"Invalid CSV row on line {line_no}: {raw_line!r}")
        events.append((int(parts[0]), int(parts[1])))
    return events
