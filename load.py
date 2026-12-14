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


pin = 4
one_len = 500
zero_len = 250


logger = logging.getLogger(__name__)

pin = 4
one_len = 500
zero_len = 250


def bit_pulses(half_us):
    mask = 1 << pin
    return [pigpio.pulse(mask, 0, half_us), pigpio.pulse(0, mask, half_us)]


def create_wave(pi, pulses, name="wave", chunk_size=500):
    for start in range(0, len(pulses), chunk_size):
        pi.wave_add_generic(pulses[start:start + chunk_size])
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


def stream_blocks(pi, blocks, idle_sec=0.483):
    pi.wave_clear()
    one_wid = create_wave(pi, bit_pulses(one_len), "one")
    leader = make_loop(one_wid, 256 * 8)
                                                                                                     trailer = make_loop(one_wid, 3 * 8)

    for i, block in enumerate(blocks):
        gap_start = time.perf_counter()
        b_wid = create_wave(pi, build_wave(block), f"block_{i}")
        build_elapsed = time.perf_counter() - gap_start

        if i > 0:
            remaining = idle_sec - build_elapsed
            if remaining < 0:
                raise RuntimeError(
                        f"Block {i} build took {build_elapsed:.3f}s (> {idle_sec:.3f}s)"
                        )
            time.sleep(remaining)

        pi.wave_chain([*leader, b_wid, *trailer])

        while pi.wave_tx_busy():
            time.sleep(0.01)

        pi.wave_delete(b_wid)

    pi.wave_clear()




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
    stream_blocks(pi, [header, data],)
