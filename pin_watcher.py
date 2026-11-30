import pigpio
import time
from pycjr import PCjrEmulator


def my_save():
    PIN = 3
    MIN_PULSE = 68
    events = []

    def edge_callback(gpio, level, tick):
        # level: 0 = falling, 1 = rising, 2 = watchdog timeout
        if level in (0, 1):
            events.append((tick, level))

    pi = pigpio.pi()
    pi.set_mode(PIN, pigpio.INPUT)
    pi.set_glitch_filter(PIN, MIN_PULSE)

    emu = PCjrEmulator()
    emu.connect()
    emu.send_text("\nsave \"T\"\n")

    cb = pi.callback(PIN, pigpio.EITHER_EDGE, edge_callback)

    time.sleep(10)  # Record window

    cb.cancel()
    pi.stop()

    for i in range(1, len(events)):
        prev_tick, prev_level = events[i - 1]
        curr_tick, curr_level = events[i]
        duration_us = pigpio.tickDiff(prev_tick, curr_tick)
        print(f"Level {prev_level} for {duration_us} us")


def my_show(filename):
    with open(filename,"r") as f:
        events = [(line.strip().split()) for line in f]

    events = [(int(line[1]), int(line[-2])) for line in events]
    events = [line for line in events if line[1] > 20]

    total = len(events)
    count = sum([line[0] for line in events if line[0]])
    print(f"Hi count: {count}")
    print(f"Lo count: {total-count}")

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--show", help="--show <file> to parse wave",type=str, default=None)

    args = parser.parse_args()

    if args.show is not None:
        print(args.show)
        my_show(args.show)
    else:
        print("save!")
        my_save()
