import logging, sys, threading, time
from contextlib import contextmanager
from pycjr import PCjrEmulator

class DecodeError(Exception): pass

logging.basicConfig(
        level=logging.DEBUG,
        format="%(asctime)s - %(levelname)s - %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        )

logger = logging.getLogger(__name__)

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

        logger.debug(f"Pin: {self.pin}, "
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

if __name__ == "__main__":
    if len(sys.argv) != 2 or not sys.argv[1].strip():
        raise SystemExit("usage: save.py NAME > capture.raw")

    # Name is used verbatim, so pass "HI" or "CAS1:HI".
    payload = f'SAVE "{sys.argv[1]}", A\n'

    emu = PCjrEmulator()
    emu.connect()

    io = CassIO()

    events = None
    logger.info(f"Writing command")
    with io.setup() as capture:
        time.sleep(0.5)
        emu.send_text(payload)
        time.sleep(0.5)
        logger.info(f"Started recording")
        capture.wait()

    capture.events.append((capture.pi.get_current_tick(), capture.pi.read(capture.pin)))
    events = capture.events
    if not events: 
        logger.info(f"No events recorded in buffer!")

    logger.info(f"Captured {len(events)} events.")
    events_fmt = '\n'.join([f"{t},{l}" for t,l in events])
    print(events_fmt)
