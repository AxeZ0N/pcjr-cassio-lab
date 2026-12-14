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


def build_wave(data):
    mask = 1 << pin
    one = [pigpio.pulse(mask, 0, one_len), pigpio.pulse(0, mask, one_len)]
    zero = [pigpio.pulse(mask, 0, zero_len), pigpio.pulse(0, mask, zero_len)]

    wave = []
    for byte in data:
        bits = '0' if byte == '0' else f"{int(byte, 16):08b}"
        for bit in bits:
            wave += one if bit == '1' else zero

    return wave


def start_load(filename):
    emu = PCjrEmulator()
    emu.connect()
    emu.send_text(f'LOAD "CAS1:"\n')
    emu.close()


def send_wave(*waves, pi=None):

    pi.wave_clear()
    mask = 1 << pin
    idle_pulse = [pigpio.pulse(mask, 0, 450_000),
                  pigpio.pulse(0, mask, 450_000)]
    pi.wave_add_generic(idle_pulse)
    idle = pi.wave_create()

    wids = []
    for wave in waves:
        pi.wave_add_generic(wave)
        wids += [pi.wave_create()]

    pi.wave_send_once(wids[0])
    logger.debug(f"Len WID 0: {pi.wave_get_micros()}")
    logger.debug(f"Len WID 0: {pi.wave_get_pulses()}")
    exit()
    logger.debug(
        f"WID Idle: {idle}, WID Header: {wids[0]}, WID Data: {wids[1]}")

    chain = []
    for wid in wids:
        chain += [wid, idle]

    pi.wave_chain(chain)

    start = time.monotonic()
    while pi.wave_tx_busy():
        time.sleep(0.001)
    end = time.monotonic()
    logger.info(f"Done transmitting")
    logger.info(f"Duration: {end-start}")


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

    header_wave = build_wave(header)
    data_wave = build_wave(data)

    pi = pigpio.pi()
    start_load(file)
    send_wave(header_wave, data_wave, pi=pi)
