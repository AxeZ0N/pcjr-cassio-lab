import logging, threading, time
from contextlib import contextmanager
from pathlib import Path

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
        if not pi.connected:
            raise RuntimeError("Run 'sudo pigpiod' first!")

        logger.debug(f"Pin: {self.pin}, "
                     f"Idle: {self.idle_ms}, "
                     f"Glitch: {self.glitch_us}"
                     )

        try:
            pi.set_mode(self.pin, pigpio.INPUT)
            pi.set_glitch_filter(self.pin, self.glitch_us)
            pi.set_watchdog(self.pin, self.idle_ms)
            pi.callback(self.pin, pigpio.EITHER_EDGE, self.record)
            yield self

        finally:
            pi.set_watchdog(self.pin, 0)
            pi.set_glitch_filter(self.pin, 0)
            pi.stop()


def write(text: str, emu=None, **kwargs):
    """
    Input: 
        text: str - Keystrokes to send
        pcjr: Connected PCjrEmulator - pycjr.py object
    Output: 
        Keystrokes on PCjr: <text>
    """

    if not emu: 
        raise RuntimeError(f"No PCjr connection provided!")

    with emu() as pcjr:
        pcjr.send_text(text)


def save(file, emu=None, **kwargs):
    """
    Input: 
        file: str - File name
        emu: Connected PCjrEmulator - pycjr.py object
    Output:
        Keystrokes on PCjr: 'SAVE "<file>", A\n'
    """

    payload = f'SAVE "{file}", A\n'

    if not emu:
        raise RuntimeError(f"No PCjr connection provided!")

    io = CassIO()

    events = None
    logger.info(f"Writing command")
    with io.setup() as capture:
        time.sleep(0.5)
        write(payload, emu=emu)
        time.sleep(0.5)
        logger.info(f"Started recording")
        capture.wait()

    events = capture.events
    if not events: 
        logger.info(f"No events recorded in buffer!")

    logger.info(f"Captured {len(events)} events.")

    return events

def to_bits(raw_data):
    return bits

def _to_edges(raw_data):
    return edges

def _save_raw(file, events):
    """
    Formats and saves raw timestamp data
    Input:
        file: str - Path to file
        events: list - List of (timestamp, level) tuples
    Output:
        <file>.raw saved to disk
    """

    logger.debug("Formatting raw events")
    file_path = f"{file}.raw"
    to_write = '\n'.join([f"{t},{l}" for t,l in events])
    _save_to_file(file_path, to_write)


def _save_to_file(file_path, data):
    """
    Handles saving to file and prompts for overwrite
    Input:
        file_path: str - path to file
        data: str - data to be saved, verbatim
    Output:
        <file_path> saved to disk or abort
    """
    import pathlib
    path = Path(file_path)
    if path.is_file():
        msg = f"File: {file_path} exists! Overwrite? Y/n"
        inpt = input(msg)
        if inpt.lower() == 'n':
            print(f"File was not written!")
            return
    try:
        path.write_text(data, encoding="utf-8")
        logger.info(f"File saved.")
    except Exception as e:
        logger.info(f"Error! {e} - File may not have saved!")
    return
