import threading, time
from contextlib import contextmanager
from pycjr import PCjrEmulator

def pcjr_write(payload):
    try:
        emu = PCjrEmulator()
        emu.connect()
        emu.send_text(payload)
    finally:
        emu.close()


class PinCapture:
    def __init__(self):
        self.events = []
        self._state = "syncing"
        self._error = None
        self._done = threading.Event()

    def record(self, gpio, level, tick):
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

    def wait(self, timeout=30.0):
        if not self._done.wait(timeout=timeout):
            raise TimeoutError(f"Capture timed out while {self._state}")
        if self._error:
            raise RuntimeError(self._error)


@contextmanager
def watch_pin(pin, glitch_us=40, idle_ms=5):
    pi = pigpio.pi()
    if not pi.connected:
        raise RuntimeError("Run 'sudo pigpiod' first!")

    capture = PinCapture()
    try:
        pi.set_mode(pin, pigpio.INPUT)
        pi.set_glitch_filter(pin, glitch_us)
        pi.set_watchdog(pin, idle_ms)
        pi.callback(pin, pigpio.EITHER_EDGE, capture.record)
        yield capture

    finally:
        pi.set_watchdog(pin, 0)
        pi.set_glitch_filter(pin, 0)
        pi.stop()


if __name__ == "__main__":
    """Control center for cassio-lab"""
    parser = argparse.ArgumentParser()
    parser.add_argument("--write", type=str, 
                        help="Write text payload to PCjr")
    parser.add_argument("--save", action="store_true",
                        help="Execute dummy 'SAVE' command and capture waveform")
    args = parser.parse_args()

    print(args)
    if args.save:
        print("save")
        #pcjr_write("\nsave\"T\"\n")
    elif args.write:
        print("write")
        #pcjr_write(args.write)
    else:
        print("Unknown arg!")
