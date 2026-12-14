Here is an expanded technical post-mortem covering the verified architecture, the full debugging chase, and every red herring along the way.

IBM PCjr Cassette Loader (pigpio) — Complete Debugging Post-Mortem


1. Final Working Architecture & Verified Specs

• Hardware Interface: Raspberry Pi GPIO 4 → 5.1 kΩ series / (5.1 kΩ || 5.1 kΩ) shunt divider → 1–10 µF AC-coupling capacitor → PCjr Rear Berg Pin A02 (CASS AUDIO IN), Ground → A01 (LOGIC GND), producing a crisp ~0.95 Vpp symmetric square wave centered around 0 V under load.
• Physical Encoding: Duration-only edge-to-edge FSK (polarity-independent): 1 bit = 1,000 µs (500 µs high / 500 µs low), 0 bit = 500 µs (250 µs high / 250 µs low), transmitted MSB-first.
• Exact Frame Layout (4,153 bits per block):
    • Leader: 256 bytes 0xFF (2,048 1-bits = 2.048 s).
    • Payload (2,073 bits = 4,146 pulses): 1 sync bit ('0') + 1 sync byte (0x16) + 256 data bytes + 2 big-endian CRC-16 bytes (poly = 0x1021, init = 0xFFFF, ~rem & 0xFFFF computed strictly over the 256 data bytes).
    • Trailer: 4 bytes 0xFF (32 1-bits = 0.032 s).
    • Inter-Block Gap: 0.500 s (idle_sec = 0.5) low idle between blocks (0.5 s - build_elapsed), matching the PCjr's inter-block processing window while BIOS INT 15h AH=02h keeps the motor relay closed continuously.

2. The Chase: How Every Layer Masked the Next

1. The 2.2905 s Duration Disguise (Truncated Bytes):
    • bin(int(byte, 16))[2:] stripped leading zeros from every byte < 0x80 (0x16 → 5 bits, 0x00 → 1 bit), shrinking each block from 4,146 pulses down to ~2,424 pulses (plus 2,424 leader/trailer pulses = 4,848 pulses / 2.2905 s).
    • Because 2.2905 s fell inside the valid duration window of a full 263-byte block (2.088–3.140 s), it masked a ~50% bit-truncation bug as a minor inter-block gap discrepancy (450 ms vs 483 ms).
2. Fixing Byte Padding Triggered ConnectionResetError:
    • Restoring 8-bit zero-padding (f"{int(b, 16):08b}") doubled the pulse count per block from ~4,848 to 8,306 pulses, pushing multi-block allocations past pigpiod's 12,000-pulse (PI_WAVE_MAX_PULSES) ceiling and 5,460-pulse (~65 KB) TCP socket packet limit.
    • Looping one_wid (2 pulses) via wave_chain() opcodes ([255, 0, one_wid, 255, 1, *count.to_bytes(2, 'little')]) cut each block wave in half to 4,146 pulses, and switching from async queuing (which doesn't exist in wave_chain(), as wave_chain() immediately overwrites active playback) to sequential wave_chain() + wave_delete() kept peak memory at 4,148 pulses for arbitrary file sizes.
3. The Chunking Trap (wave_add_generic() Merging at t = 0):
    • To avoid socket packet overflows, create_wave() split 4,146 pulses into 500-pulse wave_add_generic() chunks.
    • Because pigpio's wave_add_generic() always begins from t = 0 unless prefixed by [pigpio.pulse(0, 0, elapsed_us)], chunks 2–9 overlapped on top of t = 0..147 ms, stomping 0x16 and truncating every block to ~37 bytes (147,000 µs / 152,000 µs). Removing chunking (since 4,146 < 5,460) immediately restored all 4,146 pulses sequentially and yielded HI      .A Found → Ok → Hello!.

3. Red Herrings & False Leads Along the Way

• Signal Polarity on A02: Suspected inverted polarity might require regenerating waveforms; ruled out because the PCjr front end is AC-coupled into a zero-crossing comparator and BIOS READ_HALF_BIT times edge-to-edge transitions regardless of edge direction.
• ['0 0x16'] String Literal & CRC Hex Slicing: Looked like a parser/CRC crash, but ' '.join(...) serialized it cleanly into hi.hex (260 tokens/line), and diff -u against a real PCjr SAVE capture proved the bitstream and CRC bytes (0x31 0x8e, 0x64 0xbb) were bit-for-bit identical.
• Loaded Voltage Drop / Leaky RC Droop: Assumed the PCjr's A02 input impedance (~1 kΩ estimate) was dragging the 5.1k / (5.1k || 5.1k) divider down to ~0.4 Vpp or sagging during block_1's 238-byte 0x00 run; Tektronix 2337 scope verification proved A02 actually presents a much lighter load (~10 kΩ), delivering a flat-topped ~0.95 Vpp swing with zero droop.
• Missing 0x1A (Ctrl-Z) EOF on 0x40 ASCII Files: Suspected Cartridge BASIC was hanging after block_1 waiting for 0x1A; ruled out because the PCjr header (0x11 0x00 / 0x12) and block_1 length prefix (0x12 = 18 bytes) explicitly bound the ASCII payload without 0x1A.
• Two Relay Clicks (LOAD) vs. Four Relay Clicks (SAVE): Initially interpreted the relay staying closed through the 0.5 s gap as proof block_0 had succeeded; in reality, INT 15h AH=02h (LOAD) always leaves the motor running between blocks (unlike AH=03h SAVE, which stops the motor after every block), and block_0 was actually failing on its truncated 147 ms payload.
• INT 15h PEEK/POKE Wrapper: Attempted to inspect AH error codes (01h CRC, 02h timing, 03h no data) via BASIC POKEd machine code; abandoned as unnecessary once scope verification and wave_get_micros() logs isolated the t = 0 wave merge bug directly.
Whenever you're ready for the next phase, let me know if you want to:
Generalize encoder.py to chunk arbitrary multi-block .BAS / binary filesStream raw files directly in load.py without an intermediate .hex file

