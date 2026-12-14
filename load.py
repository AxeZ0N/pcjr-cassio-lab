import pigpio
import logging
import time
from pycjr import PCjrEmulator

logging.basicConfig(
    level=logging.DEBUG,
    format="%(asctime)s - %(levelname)s - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)

logger = logging.getLogger(__name__)

import pigpio

pin = 4
one_len = 500
zero_len = 250

def bit_pulses(half_us):
    mask = 1 << pin
    return [pigpio.pulse(mask, 0, half_us), pigpio.pulse(0, mask, half_us)]

def create_wave(pi, pulses, name="wave"):
    pi.wave_add_generic(pulses)
    wid = pi.wave_create()
    logger.debug(
        "%s (WID %d): %d pulses, %d us",
        name, wid, pi.wave_get_pulses(), pi.wave_get_micros()
    )
    return wid


def make_loop(wid, count):
    return [255, 0, wid, 255, 1, *count.to_bytes(2, 'little')]


def build_wave(data):
    pulses = {'1': bit_pulses(one_len), '0': bit_pulses(zero_len)}
    wave = []
    for byte in data:
        bits = '0' if byte == '0' else f'{int(byte, 16):08b}'
        for bit in bits:
            wave += pulses[bit]
    return wave


def block_chain(b_wid, one_wid, idle_wid, has_idle):
    leader = make_loop(one_wid, 256 * 8)
    trailer = make_loop(one_wid, 3 * 8)
    return ([idle_wid] if has_idle else []) + [*leader, b_wid, *trailer]


def stream_blocks(pi, blocks, idle_us=450_000):
    pi.wave_clear()
    one_wid = create_wave(pi, bit_pulses(one_len), "one")
    idle_wid = create_wave(pi, [pigpio.pulse(0, 1 << pin, idle_us)], "idle")

    queued = []
    for i, block in enumerate(blocks):
        while len(queued) >= 2:
            if pi.wave_tx_at() == queued[1]:  # DMA has moved on to block 2
                pi.wave_delete(queued.pop(0))
            time.sleep(0.05)

        b_wid = create_wave(pi, build_wave(block), f"block_{i}")
        pi.wave_chain(block_chain(b_wid, one_wid, idle_wid, has_idle=(i > 0)))
        queued.append(b_wid)

    while pi.wave_tx_busy():
        time.sleep(0.05)
    pi.wave_clear()  # Deletes all remaining waves in one call instead of looping wave_delete()


def start_load(filename):
    emu = PCjrEmulator()
    emu.connect()
    emu.send_text(f'LOAD "CAS1:"\n')
    emu.close()


if __name__ == "__main__":
    import sys
    file = sys.argv[1]
    operation = None
    if len(sys.argv) > 2:
        operation = sys.argv[2]

    with open(file, "r") as f:
        lines = f.read().strip()

    header, data = lines.split('\n')
    header = header.split(' ')
    data = data.split(' ')

    pi = pigpio.pi()
    start_load(file)
		stream_blocks(pi, [header, data],]
