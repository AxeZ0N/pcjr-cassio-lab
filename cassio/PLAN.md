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
DataBlock.data     payload 0..255 bytes
PaddedBlock.wire   exactly 259 bytes: 0x16 + padded[256] + crc[2]
```

- `HeaderBlock.pad()`: 17 bytes + `0x01` padding to 256.
- `DataBlock.pad()`: length byte + payload + canonical `0x00` fill to 256.
  Length byte is `len+1`, or `0` for a full 255-byte block.
- Data length byte on read: `0` means 255 payload bytes, `1` means an empty
  payload, `2..255` means `length - 1` bytes. Trailing fill bytes are ignored;
  fixture captures use nonzero stale fill, so the reader does not validate them.
- `PaddedBlock.unpad_header()`: validates all header padding is `0x01`.
- `PaddedBlock.unpad_data()`: reads the length byte; ignores trailing fill.
- `PaddedBlock` validates length, sync byte `0x16`, and CRC over the 256 padded
  data bytes.
- `PaddedBlock.from_hex()` / `.to_hex()`: exact `0 0x16 ...` form; `golden/hi.hex`
  roundtrips byte-identically.
- `crc16(data[256]) -> bytes[2]`, complemented big-endian.
- Empty payload is representable at block layer; `CasFile` gates until proven.
- Max one-block payload is 255; a full block uses length byte `0` and no fill.
- Writer canonicalizes fill to `0x00`; captured nonzero fill is not preserved
  through `.txt`/`encode`.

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
  - trailer = remaining durations until gap or EOF; require >= 60 halves (30
    bits), and the first 60 halves must be one-halves (400..600 us). Durations
    after the first 60 are ignored; any non-one tail duration emits a
    `RuntimeWarning` naming the wire block, trailer half offset, and duration.
    (The fullb2 capture's trailing `505, 320` us pair warns at half 61 and
    decodes identically to clean captures; binary's unsegmented chunk data
    still fails the first-60 check.)
  - gap threshold = 450000 us; EOF terminates the final block.
- `unframe(frame(blocks)) == blocks` block-for-block. `unframe` also accepts
  actual capture shapes (odd leader >= minimum, trailer >= 60 valid leading
  halves with warning on malformed tail, trailing gap or EOF termination).
- `DecodeError` for malformed duration streams; `ValueError` for
  block/sync/CRC/padding/length violations.
- CLI `frame`/`unframe` conversion is implemented in the CLI. `frame` writes
  synthetic `.raw` ticks that normalize back to the exact yielded durations:
  baseline tick `0`, a 1 us placeholder first-edge tick, then cumulative frame
  durations (the 0 -> 1 baseline interval is ignored by normalization). CLI
  `unframe` reads `.raw` ticks and normalizes them to durations before calling
  `unframe`.

### CasFile and `.txt`

- Record chains mirror the physical data blocks: non-final records are full
  255-byte records (`last=False`); the final record is 0..254 bytes
  (`last=True`). At least one record is required.
- `CasFile.to_blocks() -> list[HeaderBlock | DataBlock]`: header then one
  `DataBlock` per record.
- `CasFile.from_blocks(blocks) -> CasFile`: header followed by at least one data
  block; maps blocks back to `Header` and `Record`s and validates the chain
  shape. It does not validate `header.size` against payload length.
- `CasFile.to_txt() -> str`: 17 header bytes in 7 lines, blank line, LF-only
  payload. No header CRC line. Multi-record payloads are concatenated; an empty
  payload renders as header plus blank line.
- `CasFile.from_txt(text) -> CasFile`: validates LF-only, 7 header lines, and
  payload LF -> CR translation. It splits the payload into 255-byte records and
  appends an empty final record when the payload length is 0 or a multiple of
  255. `header.size` is preserved metadata, not validated.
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

## Current state — 2026-12-21 (fresh fixture batch)

Dated snapshot, not a contract. It supersedes the "Fresh fixture expectations"
predictions above until each point is re-agreed and encoded in tests. The
running log is `../update.txt`; the handoff notes live outside the repo.

### Repo state

- `cassio-ground-floor` is at `38ac444`, five commits ahead of
  `origin/cassio-ground-floor` (`e6a7ba6`, `45a9510`, `eef977b`, `d7af0b6`,
  `38ac444`). Nothing from this batch is pushed.
- `38ac444` restored the suite to green: removed the uncommitted debug stubs
  (`exit()`, `print`, `H`, `debug`) and the `eef977b`/`d7af0b6` workarounds,
  restored `unpad_data` to strict zero-padding/`length >= 1`, and restored
  `CasFile` to the single-record contract. The WIP debugging patch is preserved
  at `/tmp/cassio-wip.patch`.
- Transport contract is aligned across code and tests: `glitch_us=150`,
  `idle_ms=5000`, `timeout_s=15.0`, mode `", A"`, verbatim `payload=`.
  `FakeTransport._capture` accepts `payload=` and a CLI `--payload` regression
  is covered.
- Working tree carries documentation updates only (plus untracked `Session.vim`
  and fixture `source.bas` files).

### Test state

`PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s cassio/tests -t .`
gives **177 run, 0 failures, 0 errors, 4 skipped**; `./test_roundtrip.sh` passes
with the 177-test count asserted and all golden comparisons byte-identical.
The four skips are the pending `FIX-01..04` fixture gates.

- The contract drift is resolved: transport/CLI tests assert the committed
  `150/5000/15.0`, `", A"`, and `payload=` contract.
- Debug stubs and the 254 -> 255 / multi-record workarounds were removed in
  `38ac444`; the suite is green.

### Captures and sources

Ten raw captures exist. All unframe except `binary`. `.hex`/`.txt` artifacts
do not exist for any fixture. Every fixture now has a `source.bas`: `full`,
`full+1`, `full-1`, and `multi` were already committed; `ascii` and `full-2`
were derived exactly from their captured payloads (CR -> LF); `token` and
`protected` use the BASIC source that tokenizes/protects to their payloads;
`empty` is an empty file; `binary` holds the capture snippet, not the payload;
`multi` keeps its committed `multi.bas`.
BASIC cassette names are at most 8 characters, so `protected` is saved as
`PROTECT`.

| fixture | blocks | payload | header (name/type/size/seg/off) | padding / notes |
|---|---|---|---|---|
| `ascii` | 2 | 25 B `10 PRINT("Hello world!")\r` | ASCII/0x40/0/0/0 | fill `0x49` |
| `empty` | 2 | 0 B (length byte `0x01`) | EMPTY/0x40/0/0/0 | fill `0x31`; empty final record |
| `full-2` | 2 | 254 B, ends `..."\r` | FULL-2/0x40/0/0/0 | fill `0x53`; source from capture |
| `full-1` | 3 | 255 B = `source.bas` | FULL-1/0x40/0/0/0 | 255-byte record + empty final (`0x01`); fill `0x31` |
| `full` | 3 | 255 + 1 (`\r`) = 256 | FULL/0x40/0/0/0 | fill `0x30`; differs from source at 140 (`5` vs `6`) |
| `full+1` | 3 | 255 + 2 (`"\r`) = 257 | FULL+1/0x40/0/0/0 | fill `0x20`; differs at 140 (`5` vs `7`) |
| `multi` | 4 | 255 + 255 + 240 = 750 = `multi.bas` | MULTI/0x40/0/0/0 | fill `0x68` |
| `token` | 2 | readable tokenized line runs past the `0x11` length byte | TOKEN/0x80/23/0x0060/0x12fc | fill `0x0a`; see below |
| `protected` (`protect.raw`) | 2 | 189 B (`0xbe`), opaque | PROTECT/0xa0/23/0x0060/0x12fc | fill `0x0a`; `0xa0` is not a `FileType` |
| `binary` | 1 header + 1 frame | header size 4096 | BINARY/0x01/4096/— | unframe fails: multi-chunk frame |

### Confirmed/disproved predictions

- ASCII record rule is `length byte = payload + 1`; `0x00` marks a full
  non-final record carrying 255 bytes, `0x01` is an empty final record.
  Max payload per record is **255**, not 254.
- A 255-byte payload is emitted as `255 + empty final` (3 wire blocks), so
  `full-1` is correctly 3 blocks; `full` = 255 + 1 and `full+1` = 255 + 2 are
  also 3 blocks. `full-2` is the 254-byte single-record case (2 blocks).
- Header `size` is **0 for every ASCII capture** and does not equal payload
  length. `token`/`protect` carry size 23 with `0x0060`/`0x12fc`; golden `hi`
  had size 17. HDR-04's `size == payload length` gate does not hold for ASCII
  mode.
- `ascii`/`empty`/`full*`/`multi` have load segment and offset 0. Only
  `token`/`protect` carry `0x0060`/`0x12fc`.
- Final-block fill is a repeated nonzero byte, not `0x00`: `0x49` `0x31`
  `0x53` `0x30` `0x20` `0x68` `0x64` `0x0a`. It looks like stale buffer
  content; no single fill rule fits. `PaddedBlock.unpad_data` now ignores
  trailing fill; `DataBlock.pad` still writes canonical `0x00` fill.
- `token` naive decode stops at 16 bytes (`...Hello worl`), but the bytes
  `64 21 22 00 00 00` complete `d!"` and the line terminator before the
  `0x0a` fill. The readable tokenized line plus terminators is 22 bytes and
  the header size is 23; the `0x11` length byte delimits none of those. Either
  the length rule differs for tokenized records or the trailing bytes are
  stale fill. Resolve before trusting token/protect.
- `protected` is type `0xa0`, which `FileType` does not define (it has
  `PROTECTED = 0x20`). `Header.from_bytes` raises `160 is not a valid
  FileType`. It was captured with `SAVE "PROTECT", P`; the filename is
  `protect.raw`, not `protected.raw`.
- `binary` is structurally clean but unsupported: header `BINARY` (MEMORY,
  size 4096), then one frame with a 4097-half leader, sync `0x16`, and 16
  consecutive `(256 data + 2 CRC)` chunks, all CRCs valid. `_decode_block`
  handles one chunk per frame and fails on the rest with
  `DecodeError: non-one half in trailer`. It came from
  `--payload $'def seg= &hb800\nbsave "BINARY", 0, &h1000'` (first 0x1000
  bytes of the live screen buffer). The color 16K screen buffer starts at
  `&HB800`; the monochrome 4K buffer starts at `&HB000`. The payload is a
  literal transcription of what is on screen at capture time, so byte content
  varies between captures; compare framing, size, and CRCs rather than payload
  equality. The original `binary.raw` header has load segment `0xB806` while
  the corrected source and `binary-recheck.raw` have `0xB800`; the old value's
  provenance remains unresolved. "Don't trust binary" means "format not
  understood", not "capture is dirty".
- `multi` payload is byte-identical to `multi.bas` (LF -> CR). `full` and
  `full+1` differ from their sources only at offset 140; `full-1` matches.
  `ascii` content is `10 PRINT("Hello world!")\r` (with parentheses), slightly
  different from the text recorded in `update.txt`.

### Encode and decode chaining

`DataBlock` supports 0..255-byte payloads (`0` length byte for a full 255-byte
block). `CasFile` splits `.txt` payloads into 255-byte records, appends an empty
final record when the payload length is 0 or a multiple of 255, and maps wire
blocks back to records; `.txt` remains one logical payload section. Header
`size` is preserved, not validated against payload length. `encode` can now
produce the `empty`/`full-1`/`full`/`full+1`/`multi` block shapes with canonical
`0x00` fill.

### Preliminary path to green

Completed through step 4 at `38ac444`; this restores the suite, it does not
lock fixtures.

1. **Done.** Preserved the WIP (`/tmp/cassio-wip.patch`) and removed the
   `exit()`/`print`/`H` stubs and the `debug` command.
2. **Done.** Kept the committed transport contract for now: `glitch_us=150`,
   `idle_ms=5000`, `timeout_s=15.0`, mode `", A"`, verbatim `payload=`.
   Updated the transport config/`SAVE` tests, gave `FakeTransport._capture`
   the `payload=` keyword, and added a `--payload` regression. Confirm the
   values on the live box before the next capture.
3. **Done.** Restored `CasFile.from_blocks` and the rest of `CasFile` to the
   single-record contract; the `eef977b`/`d7af0b6` workarounds also duplicated
   the last record. Multi-record support becomes its own change with tests.
4. **Done.** Re-ran the suite and `test_roundtrip.sh`: 177 green, 4 fixture
   skips (the added `--payload` regression accounts for 176 -> 177).
5. **Next.** Reopen fixtures one contract at a time (fill byte, header
   size/tokenized length, binary chunks), each with a test.

### Decisions still open (priority unchanged)

1. Live-box capture defaults: committed `150/5000/15.0` vs the larger values
   that produced clean captures (`idle_ms=10_000`, `timeout_s=30` mentioned);
   confirm from the box before retuning or trusting new captures.
2. Fill-byte rule — resolved 2026-12-22: `unpad_data` ignores trailing fill
   (`0` length = 255 bytes, `1` = empty, `n` = `n-1`); `pad` writes canonical
   `0x00` fill. Captured nonzero fill is not preserved through `.txt`/`encode`.
3. Record chaining — resolved 2026-12-22: `.txt` stays one payload section;
   `CasFile` splits it into 255-byte records with an empty final terminator for
   lengths that are 0 or a multiple of 255. Header `size` is opaque preserved
   metadata, not validated against payload length. Tokenized length semantics
   (`token` size 23 vs length byte `0x11`) remain open for step 6.
4. Binary multi-chunk framing: implement with tests or document as
   unsupported.
5. Fixture content and metadata: recapture `full`/`full+1` (offset 140),
   generate `.hex`/`.txt` only through validated `unframe`, then lock
   `FIX-*`, `HDR-04`, `ENC-01`, `TX-03`.
