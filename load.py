import pigpio

pin = 4
one_len = 500
zero_len = 250

def build_wave(data):
    mask = 1 << pin
    one = [pigpio.pulse(mask, 0, one_len), pigpio.pulse(0, mask, one_len)]
    zero = [pigpio.pulse(mask, 0, zero_len), pigpio.pulse(0, mask, zero_len)]

    wave = []
    for byte in data:
        bits = bin(int(byte,16))[2:]
        for bit in bits:
            if bit == '1': wave += one
            else: wave += zero

    return wave

def start_load(filename):
    emu = PCjrEmulator()
    emu.connect()
    emu.send_text(f'LOAD "CAS1:"')
    emu.close()

def send_wave(*waves, pi=None):

    pi.wave_clear()
    idle_pulse = [pigpio.pulse(mask, 0, 450_000), pigpio.pulse(0, mask, 450_000)]
    pi.wave_add_generic(idle_pulse)
    idle = pi.wave_create()


    wids = []
    for wave in waves:
        for w in wave:
            pi.wave_add_generic(w)
        wids += [pi.wave_create()]

    chain = []
    for wid in wids:
        chain += [wid, idle]

    print(chain)
    pi.wave_chain(chain)
    start = time.monotonic()
    while pi.wave_tx_busy(): time.sleep(0.001)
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
    send_wave([header_wave, data_wave], pi=pi)
