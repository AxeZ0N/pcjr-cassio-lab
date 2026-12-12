# PCjr cassette write path — v1 specification

**Status:** implementation spec for the first write-path version.
**Scope:** Pi → PCjr replay of a captured cassette recording. This is the
minimal milestone in `docs/cassette-io-report.md` §9.3: capture a real
`SAVE`, then replay it to A02 and `LOAD` it on the PCjr. Synthesizing a
CAS1/BASIC file from a `.BAS` text file is explicitly **not** part of v1
(report §9.2, final uncertainty note).

The read path is already implemented in `pcjr_tape/decoder.py`. The write
path must reuse its framing and CRC rules, not invent parallel ones.

---

## 1. What v1 must do

Given a read-path capture (`tick,level` CSV, same format `--save` caches
and `-i` reads), the write path must:

1. Decode the capture into BIOS records with the existing decoder.
2. Rebuild each record from its captured bytes, preserving:
   - the 256-byte data payload,
   - the two transmitted CRC bytes exactly as captured,
   - the inter-record gap measured in the capture.
3. Regenerate canonical framing around each record:
   - 2048 one bits of leader,
   - one `0` sync bit,
   - sync byte `16h`,
   - 256 data bytes + 2 CRC bytes,
   - 32 one bits of trailer.
4. Convert the resulting pulse-width list to a GPIO edge sequence and play
   it into the PCjr cassette input.

`--replay` is therefore a **decode → re-encode → play** command, not a raw
copy of edge timestamps. A `--raw-timing` escape hatch may replay the
captured `to_diffs()` list unchanged for debugging; it is not the default.

Why re-encode instead of raw replay:

- It exercises the same encoder that later synthesis needs.
- It drops capture artifacts (first partial pulse, short trailer, jitter).
- It guarantees a full 2048-bit leader.
- It preserves the captured CRC bytes, so the unknown header-CRC
  orientation in report §9.2 is not a dependency.
- It preserves the measured gap instead of inventing one.

The PCjr controls its own motor through A04/B03 (report §8.4). The Pi does
not drive the relay in v1.

---

## 2. Encoding model (normative)

All values are from `docs/cassette-io-report.md` §4 and §8.2.

### 2.1 Bits

A bit is two equal half-bit intervals. The encoder writes the documented
nominal waveform, not the capture average:

| bit | half-bit period | pulses |
|---|---|---|
| `1` | 500 µs | `[500, 500]` |
| `0` | 250 µs | `[250, 250]` |

The BIOS timer-derived half-periods are 496.4 µs and 248.2 µs, and the
captures average about 496/248 µs, but individual captured half-bits are
uneven (for example 455/535 µs) because of the read-side shifter. That is a
decoder tolerance problem, not a write target. The write path uses the clean
0.5 ms / 1.0 ms period from report §8.2; the capture statistics and the
cancellation of the edge skew are documented in report §12.1–12.3.

Pulses are edge-to-edge intervals, exactly the units `to_diffs()` returns.
The absolute level/polarity is irrelevant because the PCjr input is
AC-coupled (report §8.2). Use integers; the Pi timer is 1 µs.

### 2.2 Record framing

```text
leader:     2048 one bits
sync bit:   0
sync byte:  16h, MSB first
data:       256 bytes, MSB first
CRC:        2 bytes, transmitted one's complement, high byte then low,
            MSB first
trailer:    32 one bits
```

Report §4.4 and §5.3; BIOS `WRITE_BLOCK` 10665–10745. The leader is
2048 **bits** (4096 pulses), not 256 bits.

### 2.3 CRC

CRC-16-CCITT, polynomial `x^16 + x^12 + x^5 + 1`, initial value `FFFFh`,
data shifted in MSB first. The transmitted value is the one's complement
of the register, high byte first. Report §4.5.

The existing `decoder.update_crc()` is the reference implementation. The
encoder must call it; do not write a second CRC.

For replay, the two CRC bytes are **copied from the capture**. For future
synthesis, compute them with `crc_bytes()`.

### 2.4 Inter-record gap

The capture stores the gap as one long pulse between records. Preserve it
verbatim when re-encoding. The current fixtures measure:

| capture | gap |
|---|---|
| `tests/fixtures/hi_hello.raw` | 483,941 µs |
| `artifacts/blank.raw.txt` | 450,841 µs |
| `artifacts/hi.raw.txt` | 479,181 µs |
| `artifacts/FooBar.raw` | 471,602 µs |

The correct gap magnitude is ≈450,000 µs. Earlier “45,000 µs” and “5 ms”
values in the report were order-of-magnitude mistakes and have been
corrected there (report §12.4). For synthesized records with no capture, use
`EncoderConfig.default_gap_us = 450_000`.

---

## 3. Files and API

### 3.1 `pcjr_tape/config.py`

Add a dedicated encoder config so decode thresholds and write timings do
not get conflated:

```python
@dataclass(slots=True)
class EncoderConfig:
    """Write-path pulse widths and framing constants."""

    one_half_us: int = 500
    zero_half_us: int = 250
    leader_bits: int = 2048
    sync_bit: str = "0"
    sync_byte: str = "00010110"   # 16h
    trailer_bits: int = 32
    default_gap_us: int = 450_000
```

Add `encoder: EncoderConfig = field(default_factory=EncoderConfig)` to
`AppConfig`. Keep `DecoderConfig` untouched.

Add `playback_pin: int = 3` to `GpioConfig`; do not overload the capture
pin silently. It may equal `pin` by default.

### 3.2 `pcjr_tape/encoder.py` (new, pure)

No hardware imports. All functions take `EncoderConfig | None = None` and
fall back to `EncoderConfig()` like the decoder functions do.

```python
def bit_to_pulses(bit: str, cfg: EncoderConfig | None = None) -> list[int]
def bits_to_pulses(bits: str, cfg: EncoderConfig | None = None) -> list[int]
def byte_to_bits(value: int) -> str                  # 8 chars, MSB first
def bytes_to_pulses(data: bytes, cfg=None) -> list[int]
def crc_bytes(data: bytes) -> bytes                  # 2 bytes, high then low
def encode_block(data: bytes,
                 crc: bytes | None = None,
                 cfg: EncoderConfig | None = None) -> list[int]
def encode_blocks(blocks: Iterable[bytes],
                  crcs: Iterable[bytes] | None = None,
                  gaps: Iterable[int] | None = None,
                  cfg: EncoderConfig | None = None) -> list[int]
def pulses_to_events(pulses: Iterable[int],
                     start_level: int = 0,
                     start_tick: int = 0) -> list[tuple[int, int]]
```

Rules:

- `bit_to_pulses("1") == [one, one]`; `bit_to_pulses("0") == [zero, zero]`.
  Raise `ValueError` for anything else.
- `bytes_to_pulses` encodes each byte MSB first.
- `crc_bytes` calls `decoder.update_crc`, then complements and returns
  `bytes([high, low])`.
- `encode_block` emits leader + sync bit + sync byte + `data` + CRC +
  trailer. If `crc is None`, compute it from `data`; otherwise use the
  supplied two bytes verbatim. Reject a supplied `crc` that is not exactly
  2 bytes.
- `encode_blocks` inserts gap `i-1` between block `i-1` and block `i`.
  If `gaps` is `None`, use `cfg.default_gap_us` between every pair.
  If `crcs` is `None`, compute each block's CRC.
- `pulses_to_events` starts at `(start_tick, start_level)` and toggles after
  every pulse. It includes the final event at the end of the last pulse, so
  the event list has `len(pulses) + 1` entries and `to_diffs()` on it
  returns the input pulses.

### 3.3 `pcjr_tape/decoder.py` (small addition)

Add a gap-preserving splitter and make the existing one delegate, so the
read path keeps exactly its current behaviour:

```python
def split_blocks_with_gaps(diffs, cfg=None) -> tuple[list[list[int]], list[int]]:
    """Return non-empty blocks and the gap after each block except the last."""
```

Requirements:

- Same `gap_threshold_us` rule as `split_blocks`.
- Drop leading/trailing empty segments.
- `gaps[i]` is the gap between `blocks[i]` and `blocks[i + 1]`.
- `split_blocks(diffs, cfg)` becomes `return split_blocks_with_gaps(...)[0]`.

### 3.4 `pcjr_tape/hardware.py`

Keep the existing keystroke `write(text, emu, cfg)` unchanged. Add a
separate playback function:

```python
def play_pulses(pulses: Sequence[int],
                cfg: GpioConfig | None = None,
                start_level: int = 0,
                timeout: float | None = None) -> float:
    """Drive `pulses` out of the playback pin. Returns elapsed seconds."""
```

Implementation requirements:

- Import `pigpio` lazily, like `CassIO`.
- Use `cfg.playback_pin`.
- Validate every pulse is a positive integer before touching hardware.
- Build a `pigpio.pulse` list that alternates on/off masks per pulse:
  - level 1 interval: `pulse(1 << pin, 0, duration)`
  - level 0 interval: `pulse(0, 1 << pin, duration)`
- `wave_add_generic`, `wave_create`, `wave_send_once` (or
  `wave_send_using_mode(..., WAVE_MODE_ONE_SHOT_SYNC)`), then wait for
  `wave_tx_busy()` to clear.
- Timeout: `sum(pulses) / 1e6 + 5.0` seconds unless the caller supplies one.
- Always clean up: delete/clear the wave, drive the pin low, restore the
  pin to `INPUT`, and call `pi.stop()` in `finally`.
- If `wave_add_generic` returns a negative value, raise `RuntimeError`
  with the return code. If the pulse list is too large in practice, split
  into chunks at a multiple of 2 pulses (never split a bit between
  chunks) and chain the chunks; keep this as a fallback, not the first
  implementation.
- If no pulses are supplied, return 0.0 without touching hardware.

### 3.5 `pcjr_tape/replay.py` (new, pure orchestration)

Keep the decode→re-encode glue out of the CLI and hardware modules:

```python
@dataclass(slots=True)
class ReplayPlan:
    pulses: list[int]
    start_level: int
    block_count: int
    total_seconds: float

def plan_capture_replay(events, decoder_cfg=None, encoder_cfg=None) -> ReplayPlan
def plan_raw_replay(events, decoder_cfg=None, encoder_cfg=None) -> ReplayPlan
```

`plan_capture_replay`:

1. `diffs = to_diffs(events)`.
2. `blocks, gaps = split_blocks_with_gaps(diffs, decoder_cfg)`.
3. Require at least one block; raise `DecodeError` otherwise.
4. For every block:
   - `payload = sync_header(block, decoder_cfg)`.
   - `decoded = to_bytes(payload, decoder_cfg)`.
   - `footer_crc(decoded, decoder_cfg)` — do not replay a bad capture.
   - `data = bytes(int(b, 2) for b in decoded[:-6])`.
   - `crc = bytes(int(b, 2) for b in decoded[-6:-4])`.
   - `encode_block(data, crc=crc, cfg=encoder_cfg)`.
5. Insert captured gaps between records.
6. `start_level = events[0][1]` (or 0 if no events).
7. `total_seconds = sum(pulses) / 1e6`.

`plan_raw_replay` is the debug path: `pulses = to_diffs(events)`,
`start_level = events[0][1]`, no validation beyond `to_diffs`.

Both functions must be hardware-free so tests can call them on the
fixture.

### 3.6 `pcjr_tape/cli.py`

Add a mutually exclusive mode:

```text
--replay CAPTURE_CSV    Decode a capture, rebuild the records, and play to A02.
--raw-timing            With --replay, play the captured pulse widths unchanged.
```

Command flow:

```python
if args.replay is not None:
    events = parse_events_csv(args.replay.read_text(encoding="utf-8"))
    planner = plan_raw_replay if args.raw_timing else plan_capture_replay
    plan = planner(events, app_cfg.decoder, app_cfg.encoder)
    elapsed = play_pulses(plan.pulses, cfg=app_cfg.gpio,
                          start_level=plan.start_level)
    logger.info(f"Replayed {plan.block_count} records in {elapsed:.2f}s")
    return 0
```

Keep `--write` as the keystroke path. Do **not** reuse it for tape
playback. `--replay` does not take `-o`; it writes to the PCjr, not disk.

---

## 4. Test plan (write these before or with the implementation)

New file `tests/test_encoder.py`:

1. `test_bit_and_bit_string_encoding` — `1 -> [496, 496]`,
   `0 -> [248, 248]`, `"10" -> [496, 496, 248, 248]`, invalid bit raises.
2. `test_byte_msb_first` — `0x16 -> "00010110"`.
3. `test_crc_bytes_match_capture` — from `tests/fixtures/hi_hello.raw`,
   decode both blocks, and assert `crc_bytes(data)` equals the captured
   `decoded[-6:-4]` for each. Expected known values:
   - header data: CRC `a3 ae`
   - data record: CRC `ef bc`
4. `test_encode_block_roundtrips_through_decoder` — encode a 256-byte
   payload, then `sync_header`, `to_bytes`, `footer_crc`; assert the first
   256 bytes equal the payload, the CRC bytes equal `crc_bytes(payload)`,
   and the last four bytes decode as at least 30 trailing ones.
5. `test_encode_blocks_inserts_gaps` — two blocks with gap `450000`;
   `to_diffs(pulses_to_events(...))` splits into two blocks at
   `gap_threshold_us`.
6. `test_pulses_to_events_roundtrip` — `to_diffs(pulses_to_events(pulses)) == pulses`,
   and levels alternate.

New tests in `tests/test_replay.py`:

1. `test_plan_capture_replay_fixture` — plan the real fixture; assert two
   records, `start_level == 0`, all pulses positive, total duration roughly
   6.8 s (two ~3.2 s records + ~0.484 s gap), and the planned pulse list
   re-decodes to `'1 PRINT("Hello!")\r'` via `decode_events`.
2. `test_plan_capture_replay_rejects_bad_crc` — flip a bit in the fixture's
   decoded bytes (or monkeypatch `footer_crc` to raise) and assert
   `DecodeError`.

New test in `tests/test_cli.py`:

3. `test_cli_replay_plans_and_plays` — monkeypatch
   `cli.plan_capture_replay` and `cli.play_pulses`; assert `--replay`
   parses the CSV and calls them, and returns 0.

Run:

```bash
uv run pytest
```

Acceptance for v1:

- All existing read-path tests still pass unchanged.
- New encoder/replay/CLI tests pass.
- `pcjr-tape --replay tests/fixtures/hi_hello.raw` on the bench produces a
  waveform that the PCjr `LOAD`s as `1 PRINT("Hello!")`.
- `--raw-timing` exists only as a debugging fallback and is not the
  documented normal path.

---

## 5. Implementation order (if this session dies)

1. `config.py`: add `EncoderConfig`, `AppConfig.encoder`, `GpioConfig.playback_pin`.
2. `decoder.py`: add `split_blocks_with_gaps`; delegate `split_blocks`.
3. `encoder.py`: bit/byte/CRC/block/event functions.
4. `replay.py`: `ReplayPlan`, `plan_capture_replay`, `plan_raw_replay`.
5. `hardware.py`: `play_pulses` with pigpio waveform.
6. `cli.py`: `--replay`, `--raw-timing`.
7. Tests: `test_encoder.py`, `test_replay.py`, extend `test_cli.py`.
8. README: add a short “Replay a capture” section.
9. Run `uv run pytest`.

If only the pure layer can be finished, stop after step 4; the CLI and
hardware layer are thin and the spec above is sufficient to finish them.

---

## 6. Open questions gating implementation

These are the only decisions that could still change code shape. Defaults
are given so work can continue without an answer.

1. **Default replay policy.** Re-encode from decoded records (recommended,
   and what §9.3 describes) or replay raw captured intervals by default?
   Default: re-encode; `--raw-timing` for the literal copy.
2. **Playback pin name.** Reuse `GpioConfig.pin` (capture pin) or add a
   dedicated `playback_pin`? Default: add `playback_pin`, initially 3.
3. **CRC on replay.** Preserve the captured two CRC bytes (recommended,
   avoids the §9.2 orientation question) or recompute them from the
   payload? Default: preserve when replaying a capture; compute only for
   synthesized blocks.

Resolved in this revision, no longer open: the encoder uses the documented
500/250 µs half-bits (not capture means), and the inter-record gap is
≈450,000 µs.
