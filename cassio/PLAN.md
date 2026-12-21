# cassio ground-floor plan

## Locked decisions

- Save/load boundary is the wire block (`PaddedBlock`), not logical blocks.
- Module names:
  - `timing.py` -> `framing.py`
  - `capture.py` -> `raw.py`
  - `container.py` -> `casfile.py`
  - `blocks.py`, `crc.py`, `transport.py`, `cli.py` stay.
- Legacy text output is frozen as `golden/hi.legacy.txt`; `golden/hi.txt` is regenerated clean.
- `golden/hi.raw` and `golden/hi.hex` stay byte-identical.
- Internal representation is bytes. No `Edge`, `Symbol`, bit-string pipeline, or
  `FramedBlock` wrapper is added to the new paths. Legacy `Edge`, `Symbol`,
  `Block`, and old raw/CLI helpers remain only until CLI composition deletes
  them.
- Raw in-memory data is edge timestamps (ticks) and durations only. GPIO level
  carries no cassette meaning: it is discarded at `.raw` parse and generated on
  write.
- Capture and playback meet the wire at `PaddedBlock`; framing yields plain
  duration streams and phase-duration helpers, with no wrapper type.
- Every file format has a reader/writer pair, and commands are named for the
  boundary they cross:
  - `encode` / `decode`: `.txt` <-> `.hex`
  - `frame` / `unframe`: `.hex` <-> `.raw`
  - `save` / `load`: `.hex` <-> PCjr hardware
  - `inspect`: human-readable view; not a codec.
- Exactness: `decode(encode(txt)) == txt` for canonical clean `.txt`;
  `unframe(frame(blocks))` is block-equivalent; `save`/`load` are wire-block
  equivalent. Captured `.raw` timing is not reproduced byte-for-byte.
- `.txt` is the byte-faithful logical container; `inspect` is the translated
  human view.
- One owner per conversion; derived values (CRC, padding, length prefix) are
  computed at their boundary.

## Final check against the capture evidence

`golden/hi.raw` confirms:

- First interval (466 us) is baseline, not a symbol; raw normalization drops it
  when deriving durations. File read/write preserves the tick evidence.
- Block 0 leader is 4096 one-halves; block 1 leader is 4097 one-halves.
  Leader is never paired; odd counts are harmless.
- Both trailers are 60 halves (30 bits); TX keeps 32 bits.
- Gap is 479181 us; EOF after the final 460 us half terminates the last block.
- Strict unframe yields two blocks with sync `0x16` and CRCs `318e`, `64bb`.

Fresh capture `golden/test.raw.test` confirms one issue that must be handled at the
capture boundary:

- It has two 60 us pulses at block ends (one before the gap, one at EOF).
- A strict decoder rejects them as unknown durations.
- Resolution: in `raw.py`, prune any pulse narrower than `MIN_HALF_US` (150 us)
  by removing both bounding ticks and merging the surrounding intervals; repeat
  until stable. Preserve the initial baseline tick. Apply the same rule to
  hardware capture before durations/blocks are produced.
- `golden/hi.raw` has no sub-150 us pulses, so its read/write roundtrip is unchanged.
- The fresh capture's header size field is 0; the existing `CasFile` header-size
  gate correctly rejects it as a file even though framing decodes. Do not weaken
  that gate without fixture evidence.

## Fresh fixture expectations

These are the predictions to check against each capture before locking its
gate. They are hypotheses until the hardware capture confirms them.

`save --raw` boundary check: `save_py` writes captured ticks to `<name>.raw`
before calling `unframe`, and writes `<name>.hex` only if `unframe` succeeds.
The writer handles nested fixture paths (including `full+1`) as long as the
fixture directory already exists. Every fixture below should therefore leave
usable `.raw` evidence even when `unframe` or later `decode`/`encode` fails.

Common expectations:

- `.raw` preserves the captured ticks unchanged: baseline, edges, and closing
  idle tick; levels are canonical alternating `0/1`. Normalization drops the
  baseline interval, prunes pulses <150 us, and retains a trailing >=450 ms
  idle gap harmlessly.
- `unframe` yields one `PaddedBlock` per wire block (sync `0x16`, 256 padded
  bytes, valid CRC). `save --raw` writes `.hex` if and only if this succeeds.
- `decode` unpads block 0 as a header and every later block as data, then calls
  `CasFile.from_blocks` and `CasFile.to_txt`.
- `encode` calls `CasFile.from_txt`, `CasFile.to_blocks` (which constructs
  `DataBlock`s), and pads.
- `inspect` on `.hex` calls `unpad_header` for block 0 and `unpad_data` for each
  data block, so it hits the same length/padding failures as `decode`.

### `empty` — zero data bytes

- **Expect:** header `name='EMPTY'`, type ASCII `0x40`, size `0x0000`; then
  either one data block with length byte `0x01` and 255 zero padding bytes, or
  no data block at all (capture decides whether BASIC emits an empty record).
- **Failure modes:**
  - Two blocks: `unpad_data` yields an empty `DataBlock`, then
    `CasFile.from_blocks` raises `DataBlock cannot be empty`.
  - One block (header only): `CasFile.from_blocks` raises
    `CasFile must contain exactly 2 blocks`.
  - Length byte `0x00`: `unpad_data` raises
    `data length byte must be at least 1`.
  - Re-encoding an empty `.txt`: `CasFile.from_txt` raises
    `payload must not be empty`; `CasFile.to_txt` also rejects empty payloads.
- **Gate:** FIX-01 needs a decision on whether an empty payload is a valid
  record and how (or whether) `.txt` represents it.

### `ascii` — fresh ASCII reference

- **Expect:** header `name='ASCII'`, type ASCII `0x40`, size equal to payload
  length, padding `0x01`; one data block with length byte `len+1`, ASCII
  payload with CR line endings, and `0x00` padding. Two blocks total when the
  payload fits one record.
- **Failure modes:** none expected; this is the control fixture. If it fails,
  likely causes are header size mismatch (`header size does not match
  payload`), nonzero data padding (`data padding must be all 0x00`), payload
  ending errors (`record data must be ASCII`, `record data must use CR line
  endings`, `record data must end with CR`), or a capture/framing problem
  (`DecodeError`).
- **Expected gates:** clean `.txt` decodes, `encode` reproduces `.hex`, and
  `frame`/`unframe` round-trips.

### `token` — tokenized BASIC, opaque bytes

- **Expect:** header `name='TOKEN'`, type BASIC `0x80`, size equal to tokenized
  payload length, padding `0x01`; one data block with length byte `len+1`,
  opaque tokenized bytes, `0x00` padding. Binary files are header plus one
  data record.
- **Failure modes:**
  - `save --raw`, `unframe`, and `.hex` work and preserve bytes verbatim.
  - `decode` to `.txt` fails in `CasFile.to_txt` with
    `record data must be ASCII` when the token stream contains non-ASCII bytes
    (or the CR-ending errors if it happens to decode as ASCII). `.txt` is not a
    binary container; token needs `.cas`/`.bin` or an opaque artifact instead.
  - `inspect .hex` works if `unpad_data` accepts the length/padding and prints
    the payload bytes; `inspect .txt` does not apply.
- **Note:** the fixture harness currently expects `<name>.txt` for every
  fixture; token's `.txt` slice does not apply and should be exempted or
  represented by a binary artifact.

### `full` — max one-block capacity: 256 data bytes

- **Expect:** header `name='FULL'`, type ASCII `0x40`, size `0x0100` (256),
  padding `0x01`; one data block carrying 256 payload bytes. The decisive
  evidence is padded byte 0: current `len+1` needs 257, which does not fit in
  one byte, so the PCjr must either use a special count value (`0x00`/wrapped
  `0x01`) or split the payload. Record which outcome the capture shows.
- **Failure modes:**
  - `save --raw` writes `.raw` and `.hex` regardless; `unframe` does not parse
    the length byte.
  - `decode`:
    - byte 0 `0x00` -> `unpad_data` raises
      `data length byte must be at least 1`;
    - byte 0 `0x01` -> payload size 0 and the remaining payload bytes are
      treated as padding -> `data padding must be all 0x00` unless they are
      zero;
    - byte 0 `0xff` -> payload 254; the 256th payload byte is treated as
      padding, giving `data padding must be all 0x00` or
      `header size does not match payload`;
    - two data blocks -> `CasFile.from_blocks` raises
      `CasFile must contain exactly 2 blocks` once `unpad_data` accepts them.
  - `encode`: a 256-byte `.txt` payload passes `CasFile.from_txt` but
    `CasFile.to_blocks` constructs `DataBlock` and raises
    `data payload is 256 bytes, max is 254`.
  - `inspect .hex` hits the same `unpad_data` failure.
- **Gates:** FIX-02, HDR-04, ENC-01; `MAX_DATA_BYTES = 254` and the `len+1`
  rule are disproved or need a 256-byte special case.

### `full+1` — 257 data bytes, first overflow

- **Expect:** header `name='FULL1'`, type ASCII `0x40`, size `0x0101` (257);
  two data blocks separated by a gap >=450 ms: first holds 256 bytes (non-final
  record marker likely `0x00`), second holds 1 byte with length byte `0x02`.
  Three wire blocks total and one gap in `.raw`.
- **Failure modes:**
  - `save --raw`: writes `.raw` and 3-line `.hex` when the gap splits. If the
    actual gap is below 450 ms, `_segments` fails to split and `unframe` raises
    `DecodeError` (mixed pair / truncated / unknown half / trailer); `.raw` is
    still saved, `.hex` is not.
  - `decode`: the first data block's `0x00` byte raises
    `data length byte must be at least 1`; if both blocks pass `unpad_data`,
    `CasFile.from_blocks` raises `CasFile must contain exactly 2 blocks` or
    `header size does not match payload`.
  - `encode`: 257-byte `.txt` payload raises
    `data payload is 257 bytes, max is 254`; `.txt` has no syntax for chained
    records.
  - `inspect .hex` hits the same `unpad_data` failure.
- **Gates:** FIX-03, HDR-04, ENC-01, CAS-01.

### `multi` — larger than one block

- **Expect:** header `name='MULTI'`, type ASCII `0x40`, size equal to total
  payload (>257); N data blocks, each 256 bytes except the final remainder;
  non-final records carry byte 0 `0x00` ("more follows"), final record carries
  remainder+1; `0x00` padding; a >=450 ms gap between every adjacent pair.
  `.raw` shows N-1 gaps.
- **Failure modes:**
  - `save --raw`/`unframe`: if any gap is below 450000 us, segmentation fails
    and `unframe` raises `DecodeError` (no `.hex`; `.raw` still saved). This is
    the RAW-02 gap evidence.
  - `decode`: first non-final data block byte `0x00` raises
    `data length byte must be at least 1`; otherwise
    `CasFile.from_blocks` raises `CasFile must contain exactly 2 blocks`, and
    the header size covers all records so single-record comparison raises
    `header size does not match payload`.
  - `encode`: `CasFile` is single-record and `.txt` has one payload section;
    chaining is unrepresentable, and >254 bytes hits the `DataBlock` limit.
  - `inspect .hex` hits the same `unpad_data` failure.
- **Gates:** FIX-04, RAW-02, CAS-01.

## Module layout

```text
cassio/
  crc.py        # crc16; CRC math only
  blocks.py     # HeaderBlock, DataBlock, PaddedBlock; pad/unpad; .hex
  framing.py    # timing classification; frame/unframe; leader/sync/trailer/gap
  raw.py        # .raw tick evidence I/O; baseline drop; glitch pruning; durations
  casfile.py    # Header, Record, FileType, CasFile; logical block mapping; .txt
  transport.py  # pigpio/Fake send and capture; capture returns ticks; no timing math
  inspect.py    # human-readable views of .raw/.hex/.txt; not a codec
  cli.py        # encode, decode, frame, unframe, save, load, inspect; file serialization
  __init__.py   # public API
  __main__.py   # unchanged
```

Dependencies are acyclic:

- `crc.py`: no imports.
- `blocks.py`: imports `crc`.
- `framing.py`: imports `blocks` for wire size; owns timing/framing constants.
- `raw.py`: imports `framing` for `MIN_HALF_US`; no block logic.
- `casfile.py`: imports `blocks`.
- `transport.py`: imports `blocks`, `framing`; no `raw` normalization or timing
  constants.
- `inspect.py`: imports `casfile`, `framing`, `raw`, `blocks`; renders views only.
- `cli.py`: composes all of the above.

## Contracts

### Blocks

```text
HeaderBlock.data   exactly 17 bytes
DataBlock.data     payload 0..254 bytes
PaddedBlock.wire   exactly 259 bytes: 0x16 + padded[256] + crc[2]
```

- `HeaderBlock.pad()`: 17 bytes + `0x01` padding to 256.
- `DataBlock.pad()`: length byte (`len+1`) + payload + `0x00` padding to 256.
- `PaddedBlock.unpad_header()`: validates all header padding is `0x01`.
- `PaddedBlock.unpad_data()`: validates length byte and all trailing `0x00`.
- `PaddedBlock` validates length, sync byte `0x16`, and CRC over the 256 padded
  data bytes.
- `PaddedBlock.from_hex()` / `.to_hex()`: exact `0 0x16 ...` form; `golden/hi.hex`
  roundtrips byte-identically.
- `crc16(data[256]) -> bytes[2]`, complemented big-endian.
- Empty payload is representable at block layer; `CasFile` gates until proven.
- Max one-block payload is 254 until `full` proves otherwise.

### Raw

- `.raw` evidence syntax is golden: one `tick_us,level` line per edge. `tick_us`
  is an absolute integer microsecond timestamp, strictly increasing; `level` is
  `0` or `1` for file-shape validation only and is otherwise ignored.
- `read_raw(stream) -> list[int]`: validate lines and return edge ticks in file
  order, preserving exactly the samples present (baseline and closing idle
  samples when captured). `write_raw` emits exactly the ticks given.
- `golden/hi.raw` is a legacy golden with a baseline sample and edges, but no separate
  closing idle sample; EOF terminates its final block. Fresh
  `PigpioTransport.capture` results include both baseline and closing samples.
- `write_raw(ticks, stream) -> None`: emit `tick,level` lines with levels
  alternating from `0`. `write_raw(read_raw(golden/hi.raw))` reproduces `golden/hi.raw`
  byte-for-byte; actual captures normalize polarity only, never ticks.
- `durations_from_ticks(ticks) -> list[int]`: drop the baseline-to-first-edge
  interval, prune any pulse narrower than `MIN_HALF_US` by removing both
  bounding ticks and merging the neighboring intervals until stable, then return
  edge-to-edge durations. A closing idle interval >= `BLOCK_GAP_US` is retained
  as the terminal gap and is harmless to `unframe`.
- The same normalization applies to hardware capture before unframe/blocks are
  produced.
- `PigpioTransport.capture` also enables pigpio's `set_glitch_filter` as a
  capture-time pruning layer. It is an optimization, not a replacement:
  software normalization still runs on every `.raw` input and is idempotent on
  already-filtered ticks. Legacy `archive/save.py` uses a 40 us filter, which is why
  `golden/test.raw.test` still contains 60 us pulses.
- `Transport.capture()` returns actual captured ticks (`list[int]`), including
  baseline and closing idle samples for hardware captures. GPIO levels are used
  only to recognize timeout events and are otherwise discarded.
- No new level or edge wrapper is added in framing, blocks, or transport.
  Legacy `Edge`, `Symbol`, `Block`, and old raw helpers have been removed by
  CLI composition.
- Captured evidence `.raw` (`save --raw`) and canonical `.raw` (`frame`) share
  the same writer and syntax; they differ only in origin.

### Framing

- Phase helpers return plain duration lists (no wrapper type):
  - `leader_durations() -> list[int]`: 2048 one-bits = 4096 x 500 us halves.
  - `sync_durations() -> list[int]`: sync bit = two 250 us zero-halves.
  - `wire_durations(wire: bytes) -> list[int]`: 259 wire bytes = 2072 bits =
    4144 halves, most-significant bit first, each bit two equal halves.
  - `block_body_durations(block: PaddedBlock) -> list[int]`: sync bit plus wire
    bytes = 4146 halves; no leader/trailer/gap.
  - `trailer_durations() -> list[int]`: 32 one-bits = 64 x 500 us halves.
  - `block_gap_us() -> int`: 450000 us between blocks.
- `bits_to_durations(bits) -> list[int]`: each `0`/`1` bit becomes two equal
  250/500 us halves; any other value raises `ValueError`.
- `frame(Iterable[PaddedBlock]) -> Iterator[int]`: yields, per block, leader,
  body, trailer, with one `block_gap_us()` duration before each block after the
  first; empty input yields nothing. Re-framing always emits canonical counts
  (4096 leader halves, 64 trailer halves) even if a capture decoded with an odd
  leader or 60-half trailer.
- `unframe(Iterable[int]) -> Iterator[PaddedBlock]`:
  - leader = run of one-halves until first zero-half; require minimum
    (e.g. 1024 bits); odd counts are irrelevant because leader is never paired.
  - first zero-half plus next = sync bit.
  - exactly 259 bytes accumulated through a shift register; mixed pairs fatal.
  - trailer = one-halves until gap or EOF; require >= 60 halves (30 bits).
  - gap threshold = 450000 us; EOF terminates the final block.
- `unframe(frame(blocks)) == blocks` block-for-block. `unframe` also accepts
  actual capture shapes (odd leader >= minimum, trailer >= 60 halves, trailing
  gap or EOF termination).
- `DecodeError` for malformed duration streams; `ValueError` for
  block/sync/CRC/padding/length violations.
- CLI `frame`/`unframe` conversion is implemented in the CLI. `frame` writes
  synthetic `.raw` ticks that normalize back to the exact yielded durations:
  baseline tick `0`, a 1 us placeholder first-edge tick, then cumulative frame
  durations (the 0 -> 1 baseline interval is ignored by normalization). CLI
  `unframe` reads `.raw` ticks and normalizes them to durations before calling
  `unframe`.

### CasFile and `.txt`

- `CasFile.to_blocks() -> list[HeaderBlock | DataBlock]`: header then data.
- `CasFile.from_blocks(blocks) -> CasFile`: logical blocks back to `Header` and
  `Record`s; validates header size and record shape.
- `CasFile.to_txt() -> str`: 17 header bytes in 7 lines, blank line, LF-only
  payload. No header CRC line.
- `CasFile.from_txt(text) -> CasFile`: validates LF-only, 7 header lines, header
  size, and payload LF -> CR translation.
- Clean `golden/hi.txt` is generated from `golden/hi.hex` via `PaddedBlock` -> unpad ->
  `CasFile`, then independently confirmed from `golden/hi.raw`.
- Current `golden/hi.txt` is copied to `golden/hi.legacy.txt` before regeneration.
- Clean `.txt` is canonical ASCII line-ending text, not a general binary
  container; tokenized/binary storage waits for `.cas`/`.bin` evidence.
- `.txt` is the byte-faithful logical container; `inspect` is the translated
  human view.

### Transport and top-level paths

```text
encode:   .txt -> CasFile -> logical blocks -> pad -> PaddedBlocks -> .hex
decode:   .hex -> PaddedBlocks -> unpad -> CasFile -> .txt
frame:    .hex -> PaddedBlocks -> frame -> durations -> canonical .raw ticks
unframe:  .raw -> ticks -> normalized durations -> unframe -> PaddedBlocks -> .hex
save:     capture -> ticks -> [--raw evidence] -> normalized durations
          -> unframe -> PaddedBlocks -> .hex
load:     .hex -> PaddedBlocks -> send (send frames internally)
inspect:  .raw/.hex/.txt -> human-readable view (not a codec)
estimate: PaddedBlocks -> frame -> sum(durations) / 1e6
```

- The CLI owns file serialization. Library functions return blocks, ticks, or
  durations; no command returns internal objects as its result.
- `save --raw` writes captured evidence ticks before unframing; `.hex` is written
  only if unframe succeeds.
- Base `Transport(send_pin=4, capture_pin=3)` owns public wrappers and shared
  timing fields:
  - `send(blocks: Sequence[PaddedBlock])`: reject empty input with
    `ValueError`, set `expected_s = estimate(blocks)`, then call `_send`.
  - `capture(name, mode="A") -> list[int]`: call `_capture`.
  - `estimate(blocks) -> float`: `sum(frame(blocks)) / 1e6`, including gaps;
    empty input is `0.0`.
  - Subclasses implement private `_send`/`_capture` hooks. Hardware sets
    `actual_s`; `FakeTransport` leaves it `None`.
- `FakeTransport(ticks=())` records sent `PaddedBlock` lists and capture
  `(name, mode)` calls, returns `list[int]` ticks, and performs no hardware I/O.
- `PigpioTransport(send_pin=4, capture_pin=3, glitch_us=40, idle_ms=5000,
  timeout_s=10.0)` owns all hardware behavior; pigpio/pycjr imports stay inside
  its methods and `transport.py` imports no framing constants or timing math.
- Send contract:
  - Connect/check daemon, check `set_mode(OUTPUT)` rc, write `LOAD "CAS1:"\n`,
    sleep 0.5 s, then `wave_clear`.
  - Build one looped one-bit pilot wave from the leader phase helper and one
    looped one-bit trailer wave from the trailer phase helper.
  - Per block, build the tx wave from `block_body_durations(block)` as
    alternating `pigpio.pulse` high/low halves (sync bit + 259 wire bytes only),
    check `wave_add_generic`/`wave_create`/`wave_chain`/`wave_delete` rcs,
    `wave_chain(pilot_loop, tx, trailer_loop)`, wait until not busy, sleep
    `block_gap_us() / 1_000_000` before the next block, then delete tx.
  - On every path clear waves and stop the pigpio client; `actual_s` excludes
    keystroke pre-roll and is only set on success.
- Capture contract:
  - Connect/check daemon, check `set_mode(INPUT)`, set glitch filter
    (`glitch_us`), set watchdog (`idle_ms`), record baseline tick, then register
    an `EITHER_EDGE` callback. Setup calls check nonzero rcs, and teardown
    always disables watchdog/filter and stops the client.
  - Arming sequence mirrors `archive/save.py`: setup -> sleep 0.5 s -> arm
    explicitly after the quiet pre-roll -> write `SAVE "<name>", <mode>\n` ->
    sleep 0.5 s -> wait up to `timeout_s` of inactivity (edges reset the wait,
    so multi-block saves are not cut off by total wall-clock time). If the
    watchdog is set long, do not wait for its first timeout before arming;
    SAVE edges can begin before it fires.
  - Callback state machine: `syncing` rejects any pre-arm edge as a stray and
    ignores watchdog timeouts; `arm()` enters `armed`. `armed` accepts the
    first edge and enters `recording`, ignoring repeated watchdog timeouts
    while waiting for the first edge; `recording` appends edges until watchdog
    timeout -> `done` (timeout event itself is not an edge). `wait` raises
    `TimeoutError` on inactivity timeout or `RuntimeError` on stray signal; a
    completed capture with zero edge ticks is also `RuntimeError`.
  - On success append one closing idle tick via `get_current_tick()` before
    teardown and return ticks only: baseline, captured edges, closing sample.
    With the 5000 ms watchdog, the closing interval normalizes to a terminal gap
    before teardown. The longer idle window also outlasts PCjr inter-record
    pauses that exceed the 500 ms legacy value. Debug prints are omitted.
- `frame` produces canonical synthetic `.raw`; `save --raw` preserves actual
  capture ticks. `cli.load_py` parses `PaddedBlock`s and uses the transport; the
  full CLI command matrix is wired, and old `Edge`/`Symbol`/`Block`/legacy raw
  helpers are deleted.

## Commit order

1. **Rename only.** Move `timing.py -> framing.py`, `capture.py -> raw.py`,
   `container.py -> casfile.py`; update imports, `__init__.py`, README; carry
   this plan file. Keep `test_roundtrip.sh` green.
2. **CRC + blocks.** Implement `crc16`, block types, pad/unpad, `.hex`; assert
   `golden/hi.hex` parses/renders byte-identically. Add `cassio/tests/test_crc.py`,
   `cassio/tests/test_blocks.py`.
3. **CasFile + clean `.txt`.** Freeze `golden/hi.legacy.txt`; regenerate clean
   `golden/hi.txt` from `golden/hi.hex`; update `test_roundtrip.sh`; add
   `cassio/tests/test_casfile.py`.
4. **Raw + unframe.** Implement tick-only `.raw` I/O, normalization (glitch
   pruning and baseline drop), and `framing.unframe`; assert `golden/hi.raw` yields the
   two `PaddedBlock`s matching `golden/hi.hex`; add `cassio/tests/test_raw.py`,
   `cassio/tests/test_framing.py`.
5. **Frame + transport.** Implement framing phase helpers, `bits_to_durations`,
   and `frame`; rework `Transport`/`PigpioTransport` send and `estimate` around
   `PaddedBlock`/`frame`; implement hardware capture state machine returning
   ticks (baseline + edges + closing sample), `FakeTransport`; minimally migrate
   `cli.load_py` to `PaddedBlock`. Add canonical frame/roundtrip tests,
   `cassio/tests/test_transport.py` (estimate, fake send/capture, pulses/waves,
   capture state/failures/cleanup), shell evidence, and FRM/TX gate rows.
6. **Fresh fixtures.** With the validated transport/raw path, capture `empty`,
   `ascii`, `token`, `full`, `full+1`, `multi` one at a time; record `.raw`,
   clean `.txt`, `.hex`, and manifest rows; lock each fixture's gates before
   moving to the next.
7. **CLI composition.** Wire `encode`, `decode`, `frame`, `unframe`, `save`,
   `load`, `inspect`; implement `save --raw` and frame/unframe tick conversion;
   delete legacy `Edge`, `Symbol`, `Block`, and old raw/decoder helpers; add
   `cassio/tests/test_cli.py` covering the command matrix and the
   `.txt -> .hex -> .txt` loop.
8. **Docs and gates.** Update README/ROADMAP formats and remaining gates after
   the implementation lands.

Each commit must keep the suite green. The shell golden test plus focused
`unittest` files are the verification baseline.
