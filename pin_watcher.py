import threading, time, argparse, logging, csv
from contextlib import contextmanager

logging.basicConfig(
        level=logging.DEBUG,
        format="%(asctime)s - %(levelname)s - %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        )

logger = logging.getLogger(__name__)

CASS_O_PIN = 3

ONE_MARGIN = range(490,510)
ZERO_MARGIN = range(240,260)

class PinCapture:
    def __init__(self):
        self.events = []
        self._state = "syncing"
        self._error = None
        self._done = threading.Event()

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

    def wait(self, timeout=30.0):
        if not self._done.wait(timeout=timeout):
            raise TimeoutError(
                    f"Capture timed out while {self._state} after " + 
                    f"{len(self.events)} events"
                    )
        if self._error:
            raise RuntimeError(self._error)


@contextmanager
def watch_pin(pin, idle_ms=10, glitch_us=40):
    import pigpio
    logger.debug(f"Pin: {pin}, Idle: {idle_ms}, Glitch: {glitch_us}")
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


def pcjr_write(payload):
    from pycjr import PCjrEmulator
    logger.info("Starting write")
    try:
        emu = PCjrEmulator()
        emu.connect()
        emu.send_text(payload)
    finally:
        emu.close()


def do_capture(idle_ms=10, glitch_us=40):
    logger.info("Starting capture")
    with watch_pin(CASS_O_PIN, idle_ms=idle_ms, glitch_us=glitch_us) as capture:
        time.sleep(1)
        pcjr_write('\nsave"T"\n')
        capture.wait()

    return capture.events


def calculate_offsets(data):
    import pigpio
    t0 = data[0][0]
    offsets = [(pigpio.tickDiff(t0, tick), level) for tick, level in data]
    return offsets


def save_capture(data, filename=None):
    if filename is None:
        filename = "wave.txt.raw"
    logger.info(f"Saving to: {filename}")

    with open(filename, "w") as f:
        for tick, level in data:
            f.write(f"{tick},{level}\n")
    logger.info(f"File written")


def parse_to_bits(inpt=None, filename=None):
    if filename is None:
        filename = "bits.txt.raw"

    if inpt is None:
        raise RuntimeError("No inpt specified!")

    logger.info(f"Parsing: {inpt} to: {filename}")

    with open(inpt, "r") as f:
        events = [tuple(map(int, line.strip().split(sep=","))) for line in f]

    pulses = []
    for i in range(1,len(events),2):
        pt, pl = events[i-1]
        nt, nl = events[i]
        diff = nt-pt
        if diff in ONE_MARGIN:
            print(f"{diff} in {ONE_MARGIN}")
            bit = 1
        elif diff in ZERO_MARGIN:
            print(f"{diff} in {ZERO_MARGIN}")
            bit = 0
        else:
            bit = None
        pulses.append((diff, bit))


    for i in range(0,len(pulses),50):
        print(pulses[i:i+50])
        input()

if __name__ == "__main__":
    """Control center for cassio-lab"""
    parser = argparse.ArgumentParser()
    parser.add_argument("--write", type=str, 
                        help="Write text payload to PCjr")

    # Flargs for save command
    parser.add_argument("--save", action="store_true",
                        help="Execute dummy 'SAVE' command and capture waveform")
    parser.add_argument("--file", type=str, default=None,
                        help="Save to file named <file>")
    parser.add_argument("--idle_ms", type=int, default=10,
                        help="Timeout on quiet")
    parser.add_argument("--glitch_us", type=int, default=40,
                        help="Ignore edges faster than <int> microseconds")
    parser.add_argument("--raw", action="store_true",
                        help="Output in raw format")

    # Flargs for parsing
    parser.add_argument("--to_bits", action="store_true",
                        help="Translates a tick,level file to bits and durations")
    parser.add_argument("--inpt", type=str,
                        help="Translates a tick,level file to bits and durations")

    args = parser.parse_args()

    logger.debug(f"Args: {args}")
    if args.save:
        events = do_capture(idle_ms=args.idle_ms, glitch_us=args.glitch_us)
        if not args.raw:
            events = calculate_offsets(events)
        save_capture(events, args.file)

    elif args.write:
        pcjr_write(args.write)

    elif args.to_bits:
        parse_to_bits(inpt=args.inpt, filename=args.file)

    else:
        logger.info("Unknown command!")
