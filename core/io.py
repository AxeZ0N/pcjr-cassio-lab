import logging, threading, time
from contextlib import contextmanager
from pathlib import Path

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

    capture.events.append((capture.pi.get_current_tick(), capture.pi.read(capture.pin)))
    events = capture.events
    if not events: 
        logger.info(f"No events recorded in buffer!")

    logger.info(f"Captured {len(events)} events.")
    events_fmt = '\n'.join([f"{t},{l}" for t,l in events])

    return events_fmt


def to_bits(timestamps, **kwargs):
    events = timestamps
    logging.info(f"Len events: {len(events)}")

    i = 3
    bit_reg = ''
    edge_count = 0
    bits = ''

    thresh = 9e99
    while i <= len(events) - 1:

        diff = int(events[i][0]) - int(events[i-1][0])
        #if '\n' in bits: print(f"diff: {diff}, {events[i-1][1]} -> {events[i][1]}, line: {i}")
        if diff > 30000:
            bits += '1\n'
            logger.info(f"Bit reg: {bit_reg}, line: {i}, diff: {diff}, bits: {len(bits)}")
            input()
            bit_reg = ''
            edge_count = 0
            i += 1
            first_bits = len(bits)
            assert len(bits) % 8 == 0, f"First half not div/8! {len(bits)}"
        elif diff > 150 and diff < 350:
            bit_reg += '0'
        elif diff > 400 and diff < 600:
            bit_reg += '1'

        if len(bit_reg) == 2:
            if edge_count % 2 == 0:
                #logger.warning(f"Bit flush: {bit_reg}")
                if bit_reg == '11':
                    bits+='1'
                    bit_reg=''
                elif bit_reg == '00':
                    bits+='0'
                    bit_reg=''
                else:
                    logger.error(f"Bit reg mismatch!, Line: {i}, diff: {diff}")
                    logger.info(f"diff: {diff}, {events[i-1][1]} -> {events[i][1]}, line: {i}")
                    logger.info(f"Edge count: {edge_count}")
                    logger.info(f"Bit reg: {bit_reg}")
                    logger.info(f"Bits: {len(bits)-first_bits}")
                    exit()
            else:
                logger.warning(f"Can't shift!, Line: {i}")
                logger.info(f"diff: {diff}, {events[i-1][1]} -> {events[i][1]}, line: {i}")
                logger.info(f"Edge count: {edge_count}")
                logger.info(f"Bit reg: {bit_reg}")
                raise DecodeError("Shift register mismatch")
            #if '\n' in bits: print(f"Bits: {bits}")

        #input()
        if i > thresh:
            logger.info(f"diff: {diff}, {events[i-1][1]} -> {events[i][1]}, line: {i}")
            logger.info(f"Edge count: {edge_count}")
            logger.info(f"Bit reg: {bit_reg}")
            input()
        i+=1
        #if '\n' in bits: input()

    bits+='11'

    head, data =  bits.split('\n')
    logger.info(f"Head 0: {head.index('0')}")
    logger.info(f"Data 0: {data.index('0')}")
    logger.info(f"Head footer: {head[-32:]}")
    logger.info(f"Head footer: {len(head[-32:])}")
    logger.info(f"Data footer: {data[-32:]}")
    logger.info(f"Data footer: {len(data[-32:])}")
    logger.info(f"Len header: {len(head[2048:-32])}")
    logger.info(f"Len data: {len(data[2048:-32])}")
    head = head[2048:-32]
    data = data[2048:-32]

    logger.info(f"Head sync: {head[0],head[1:9]}")
    logger.info(f"Data sync: {data[0],data[1:9]}")

    h_crc, d_crc = hex(int(head[-16:],2)), hex(int(data[-16:],2))
    head = head[9:]
    data = data[9:]

    rem = 0xFFFF
    for i in range(0,len(head), 8):
        rem = update_crc(rem, int(head[i:i+8]))
    logger.info(f"Head CRC: {hex(rem)}")

    rem = 0xFFFF
    for i in range(0,len(data), 8):
        rem = update_crc(rem, int(data[i:i+8]))
    logger.info(f"Data CRC: {hex(rem)}")

    return bits


def _trim_header(header_block):
    """
    Parses header block exclusive info
    Input:
        header_block: list - Header data in bytes
    Output:
        ret: dict - Parsed data
    Raises:
        DecodeError - if a step fails
    """

    full_header_block = header_block.copy()

    file_encodings = {
            "0x00":"Raw",
            "0x20":"Protected",
            "0x40":"ASCII",
            "0x80":"Tokenized",
            }

    file_types = {
            "0xa5":"Text",
            }


    file_id = full_header_block.pop(0)
    typ = file_types[file_id]
    logger.debug(f"File type: {typ}")

    if file_id != "0xa5":
        raise DecodeError(f"Unknown file ID: {file_id}! f"
                          f"Cannot decode this file type!")

    file_name_bytes = [full_header_block.pop(0) for _ in range(8)]
    fn_chars = [chr(int(b,16)) for b in file_name_bytes]
    fn = ''.join(fn_chars).strip()
    logger.debug(f"File name: {fn}")

    encoding = full_header_block.pop(0)
    enc = file_encodings[encoding]
    logger.debug(f"Encoding: {encoding} => {enc}")

    file_size = [full_header_block.pop(0) for _ in range(2)]
    fs = ''.join([b.removeprefix('0x') for b in file_size])
    load_offset = [full_header_block.pop(0) for _ in range(2)]


    load_seg = [full_header_block.pop(0) for _ in range(2)]
    reserved = full_header_block.pop(0)

    ret = {
            'file_encoding': enc,
            'load_offset': load_offset,
            'load_seg': load_seg,
            'reserved': reserved,
            'file_name': fn,
            'file_size': file_size,
            'file_type': typ,
            }

    return ret


def decode_data_bytes(block):
    """
    Decodes text and calculates CRC
    Input:
        block: list - Data bytes
    Output:
        ret: dict - Data bytes, Final CRC, CRC-Pass/Fail
    """
    bytes_out = ''
    crc = block[-2]
    
    rem = 0xFFFF
    for byte in block:
        byte = int(byte,16)
        if 31 < byte < 128:
            bytes_out += chr(byte)
        rem = update_crc(rem, byte)

    ret = {
            'data_bytes': bytes_out,
            'crc': hex(rem),
            'crc_pass': hex(rem) == '0x1d0f',
            }

    if block[0] != '0xa5':
            ret['data_size'] = block[0]

    return ret


def update_crc(rem_in: int, byte_in: int) -> int:
    """
    Do some bit math to calculate running CRC
    Input:
        rem_in: int - Previous remainder
        byte_in: int - Byte to treat
    Output:
        rem_out: int - Updated remainder
        
    """
    m = ((rem_in >> 8) ^ byte_in) & 0xFF
    m ^= m >> 4
    rem_out = ((rem_in << 8) ^ (m << 12) ^ (m << 5) ^ m) & 0xFFFF
    return rem_out


def trim_block(block):
    """
    Strips header and footer, also checks sync byte
    Input:
        block: str - Data block in **bit** form
    Output:
        block: list - Data block in **bytes** form
            with header, footer, and sync byte stripped
    Raises:
        DecodeError - if sync step fails
    """
    logger.info(f"First '0': {block.index('0')}")
    first_0 = block.index('0')
    header, block = block[:first_0], block[first_0:]
    if block[0] != '0':
        raise DecodeError("sync bit was 1!")
    block = block[1:]

    if len(header) < 2048:
        logger.warning(f"Short header: {len(header)}. Data may be lost!")
    logger.debug(f"Len of block -header: {len(block)}")

    bytes_block = []
    for i in range(0, len(block), 8):
        bits = block[i:i+8]
        byte = hex(int(bits,2))
        bytes_block.append(byte)

    sync_byte = bytes_block.pop(0)
    if sync_byte != "0x16":
        raise DecodeError(
                f"Sync byte failed: {sync_byte}!"
                f" Cannot decode w/o sync byte!")

    footer, bytes_block = bytes_block[-4:], bytes_block[:-4]
    for byte in footer:
        if byte != '0xff':
            logger.warning(
                    f"Footer not solid!"
                    f"Further data may be corrupted! Footer: {footer} ")
    return bytes_block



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
