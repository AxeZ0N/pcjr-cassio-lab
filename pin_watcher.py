import threading, time, argparse, logging, csv
from contextlib import contextmanager

logging.basicConfig(
        level=logging.DEBUG,
        format="%(asctime)s - %(levelname)s - %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        )

logger = logging.getLogger(__name__)

CASS_O_PIN = 3
ONE_TICKS = 1000
ZERO_TICKS = 500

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

    total = len(capture.events)
    logger.info(f"Counted {total} events, ~{total//2} bits, ~{total//2//8} bytes")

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
    for i in range(1,len(events)):
        pt, pl = events[i-1]
        nt, nl = events[i]
        diff = nt-pt
        pulses.append((diff, nt))

    from itertools import pairwise

    bot1,top1 = 980,1020
    bot0,top0 = 480,520

    bits = []
    extra = []

    # align to the first rising edge (level == 1) so pairs always frame full bits:
    offset = 0 if events[0][1] == 1 else 1
    aligned = pulses[offset:]

    rising = [t for t, lvl in events if lvl == 1]

    i = 0
    for t0, t1 in zip(rising, rising[1:]):
        i += 2
        total = t1 - t0  # ~992 us for 1, ~496 us for 0
        if total in range(bot1,top1):
            bit = '1'
        elif total in range(bot0,top0):
            bit = '0'
        elif total > 10000:
            bit ='1\n'
        else:
            bit = None
            extra.append((t0,t1, i))

        bits.append(bit)
    bits = ''.join(bits)+'1'

    logger.info(f"Counted {len(bits)} bits")

    return bits


class DecodeError(Exception): pass


def decode_edges(timestamps, debug=False):
    # Artifacts
    diffs = []
    bit_register = ''
    bits = ''

    # Idle low, TX starts with LOW -> HIGH
    if timestamps[0] != '1': timestamps = timestamps[1:]

    line_no = 0
    # The last bit gets cut off, it's always a 1
    # Don't need to read the final timestamp
    while len(timestamps) > 1:
        # Pop first value
        t0, l0 = timestamps.pop(0) 

        # Compare to next edge
        t1, l1 = timestamps[0]
        line_no += 1

        # Categorize half bit by duration
        edge_duration = t1-t0

        packet = {
            "t0":(t0,l0),
            "t1":(t1,l1),
            "line":line_no, 
            "edge_duration":edge_duration,
            }

        diffs.append(edge_duration)
        
        # Nominal half bit 1 = 500 uS
        if 400 < edge_duration < 600:
            if len(bit_register) < 2: bit_register += '1'
            else: raise DecodeError(
                    f"Bit register did not get flushed (1)! {packet}"
                )

        # Nominal half bit 0 = 250 uS
        elif 150 < edge_duration < 350:
            if len(bit_register) < 2: bit_register += '0'
            else: raise DecodeError(
                    f"Bit register did not get flushed (0)! {packet}"
                )

        # Tape header break = ~40 mS
        elif edge_duration > 10000:
            bits += '\n'
            bit_register = '1'

        # Once the register fills, try to flush
        # Fails if parity does not match
        if len(bit_register) == 2:
            if '11' in bit_register:
                bits += '1'
                bit_register = ''

            elif '00' in bit_register:
                bits += '0'
                bit_register = ''

            else:
                if debug:
                    logger.debug(f"Last 10 diffs: {diffs[-10:]}")
                    logger.debug(f"Last 5 bits: {bits[-5:]}")
                    logger.debug(f"Bit register: {bit_register}")
                raise DecodeError(f"Mismatched half bits! {packet}")


        if debug:
            logger.debug(f"t0: {t0}, l0: {l0}")
            logger.debug(f"t1: {t1}, l1: {l1}")
            logger.debug(f"Edge duration: {edge_duration}")
            logger.debug(f"Len bits: {len(bits)}")

    return bits

def decode_bits(bits):
    block_1, block_2 = bits.split('\n')
    header, block_1 = block_1.split('000010110',1)
    # Check the 16 bits immediately around your split point (around index 2048)
    print("Around sync:", bits[2045:2065])

    # Check the last 16 bits of Block 1 (before Block 2's '1's begin)
    print("End of Block 1:", bits[4140:4165])

if __name__ == "__main__":
    """Control center for cassio-lab"""
    parser = argparse.ArgumentParser()
    parser.add_argument("--write", type=str, 
                        help="Write text payload to PCjr")

    parser.add_argument("--debug", action="store_true",
                        help="Verbose logging")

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
                        help="File to read events from")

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
        with open(args.inpt, "r") as f:
            events = [tuple(map(int, line.strip().split(sep=","))) for line in f]
        bits = decode_edges(events, debug=args.debug)
        print(f"Total bits read: {len(bits)}")
        if args.file is not None:
            with open(args.file, "w") as f:
                f.write(''.join([str(x) for x in bits]))
            logger.info(f"Wrote {len(bits)} bits to {args.file}")
    else:
        logger.info("Unknown command!")
