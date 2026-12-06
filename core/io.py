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
    events_fmt = '\n'.join([f"{t},{l}" for t,l in events])
    print(events[:300])
    exit()

    return events

def to_bits(timestamps, **kwargs):
    # Artifacts
    diffs = []
    bit_register = ''
    bits = ''

    debug = kwargs.get('debug',False)

    # Idle low, TX starts with LOW -> HIGH
    if timestamps[0] != '1': timestamps = timestamps[1:]

    line_no = 0
    # The last bit gets cut off, it's always a 1
    # Don't need to read the final timestamp
    while len(timestamps) > 1:
        # Pop first value
        t0, l0 = timestamps.pop(0) 
        t0, l0 = int(t0), int(l0)

        # Compare to next edge
        t1, l1 = timestamps[0]
        t1, l1 = int(t1), int(l1)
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
            bits += '11\n'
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

    bits += '1'

    return bits


def to_text(block, debug=False):
    header, block = block.split('0',1)
    sync_byte, block = block[:8], block[8:]
    file_id, block = block[:8], block[:]
    footer, block = block[-32:], block[:-32]
    crc, block = block[-16:], block[:]

    bytes_out = ''

    def update_crc(rem_in: int, byte_in: int) -> int:
        m = ((rem_in >> 8) ^ byte_in) & 0xFF
        m ^= m >> 4
        return ((rem_in << 8) ^ (m << 12) ^ (m << 5) ^ m) & 0xFFFF

    
    rem = 0xFFFF
    for i in range(0, len(block), 8):
        byte = int(block[i:i+8],2)
        #if 1 < byte < 128:
        if i > 7 and i < 2032:
            bytes_out += chr(byte)
        #else: print('foo!')

            print(byte,end=":")
            print(repr(chr(byte)),end=", ")
            if i % (8*8) == 0: print()
        #input()

        rem = update_crc(rem, byte)

    print(flush=True)
    checksum = hex(rem)

    if debug:
        logger.debug(f"Sync:")
        logger.debug(f" sync byte == 0x16: {hex(int(sync_byte,2)) == '0x16'}")
        logger.debug(f" file id == 0xa5: {hex(int(file_id,2))}")
        logger.debug(f"Footer:")
        logger.debug(f" len = 32: {len(footer) == 32}")
        logger.debug(f" all 1s: {not ('0' in footer)}")
        logger.debug(f"CRC:")
        logger.debug(f" CRC == 0x1d0f: {checksum == '0x1d0f'}")

    return bytes_out[:-2]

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
