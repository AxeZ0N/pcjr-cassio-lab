import argparse
import time
import pigpio
from pycjr import PCjrEmulator


def my_save():
    PIN = 3
    MIN_PULSE = 68
    events = []

    def edge_callback(gpio, level, tick):
        if level in (0, 1):
            events.append((tick, level))

    pi = pigpio.pi()
    pi.set_mode(PIN, pigpio.INPUT)
    pi.set_glitch_filter(PIN, MIN_PULSE)

    emu = PCjrEmulator()
    emu.connect()

    cb = pi.callback(PIN, pigpio.EITHER_EDGE, edge_callback)
    events.append((pi.get_current_tick(), pi.read(PIN)))  # Seed pre-save silence

    time.sleep(1)
    emu.send_text('\nsave "T"\n')
    time.sleep(9)

    cb.cancel()
    events.append((pi.get_current_tick(), None))  # Flush post-save silence
    pi.stop()

    for i in range(1, len(events)):
        prev_tick, prev_level = events[i - 1]
        curr_tick, _ = events[i]
        duration_us = pigpio.tickDiff(prev_tick, curr_tick)
        print(f"Level {prev_level} for {duration_us} us")

    with open("wave.txt.raw","w") as f:
        for e in events:
            f.write(f"{e}\n")

def my_show(filename, out_png="wave.png"):
    import matplotlib
    matplotlib.use("Agg")  # Headless rendering — no X11/Tk required
    import matplotlib.pyplot as plt

    with open(filename, "r") as f:
        rows = [line.strip().split() for line in f if line.strip()]

    events = []
    for r in rows:
        if "Level" not in r or "for" not in r: continue
        lvl_idx = r.index("Level") + 1
        dur_idx = r.index("for") + 1
        lvl, dur = int(r[lvl_idx]), int(r[dur_idx])
        if dur > 20:
            events.append((lvl, dur))

    total = len(events)
    count = sum(lvl for lvl, _ in events)
    print(f"Hi count: {count}")
    print(f"Lo count: {total - count}")

    t_ms = [0.0]
    levels = [events[0][0]]
    for lvl, dur_us in events:
        t_ms.append(t_ms[-1] + dur_us / 1000.0)
        levels.append(lvl)

    # Locate first and second ~250 us (0-bit) bursts (header sync & data sync)
    bursts = [t_ms[i] for i, (_, dur) in enumerate(events) if 180 <= dur <= 320]
    z1 = bursts[0] if bursts else t_ms[-1] * 0.25
    z2 = next((t for t in bursts if t > z1 + 500), t_ms[-1] * 0.65)

    fig, (ax1, ax2, ax3) = plt.subplots(3, 1, figsize=(14, 8), dpi=150)

    # Panel 1: Full timeline (verifies leading/trailing Level 1 idle brackets)
    ax1.step(t_ms, levels, where="post", linewidth=0.5)
    ax1.set_title("Full Capture Timeline (Idle -> Header -> Data -> Idle)")
    ax1.set_ylabel("Level")
    ax1.set_ylim(-0.2, 1.2)
    ax1.set_yticks([0, 1])
    ax1.grid(True, alpha=0.3)

    # Panel 2: Zoom around Header Sync burst
    ax2.step(t_ms, levels, where="post", linewidth=1.2)
    ax2.set_title(f"Zoom 1: Header Sync Burst (~{z1:.1f} ms)")
    ax2.set_ylabel("Level")
    ax2.set_xlim(max(0, z1 - 8), min(t_ms[-1], z1 + 17))
    ax2.set_ylim(-0.2, 1.2)
    ax2.set_yticks([0, 1])
    ax2.grid(True, alpha=0.3)

    # Panel 3: Zoom around Data Sync burst
    ax3.step(t_ms, levels, where="post", linewidth=1.2)
    ax3.set_title(f"Zoom 2: Data Sync Burst (~{z2:.1f} ms)")
    ax3.set_xlabel("Time (ms)")
    ax3.set_ylabel("Level")
    ax3.set_xlim(max(0, z2 - 8), min(t_ms[-1], z2 + 17))
    ax3.set_ylim(-0.2, 1.2)
    ax3.set_yticks([0, 1])
    ax3.grid(True, alpha=0.3)

    plt.tight_layout()
    plt.savefig(out_png)
    print(f"Saved waveform plot to {out_png}")



if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--show", help="--show <file> to parse wave", type=str, default=None)
    args = parser.parse_args()

    if args.show is not None:
        print(args.show)
        my_show(args.show)
    else:
        print("save!")
        my_save()

