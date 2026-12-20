# cassio ground-floor plan

## Locked decisions

- Save/load boundary is the wire block (`PaddedBlock`), not logical blocks.
- Module names:
  - `timing.py` -> `framing.py`
  - `capture.py` -> `raw.py`
  - `container.py` -> `casfile.py`
  - `blocks.py`, `crc.py`, `transport.py`, `cli.py` stay.
- Legacy text output is frozen as `hi.legacy.txt`; `hi.txt` is regenerated clean.
- `hi.raw` and `hi.hex` stay byte-identical.
- Internal representation is bytes. No `Edge`, `Symbol`, bit-string pipeline, or
  `FramedBlock` wrapper.
- Raw in-memory data is edge timestamps (ticks) and durations only. GPIO level
  carries no cassette meaning: it is discarded at `.raw` parse and generated on
  write.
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

`hi.raw` confirms:

- First interval (466 us) is baseline, not a symbol; raw normalization drops it
  when deriving durations. File read/write preserves the tick evidence.
- Block 0 leader is 4096 one-halves; block 1 leader is 4097 one-halves.
  Leader is never paired; odd counts are harmless.
- Both trailers are 60 halves (30 bits); TX keeps 32 bits.
- Gap is 479181 us; EOF after the final 460 us half terminates the last block.
- Strict unframe yields two blocks with sync `0x16` and CRCs `318e`, `64bb`.

Fresh capture `test.raw.test` confirms one issue that must be handled at the
capture boundary:

- It has two 60 us pulses at block ends (one before the gap, one at EOF).
- A strict decoder rejects them as unknown durations.
- Resolution: in `raw.py`, prune any pulse narrower than `MIN_HALF_US` (150 us)
  by removing both bounding ticks and merging the surrounding intervals; repeat
  until stable. Preserve the initial baseline tick. Apply the same rule to
  hardware capture before durations/blocks are produced.
- `hi.raw` has no sub-150 us pulses, so its read/write roundtrip is unchanged.
- The fresh capture's header size field is 0; the existing `CasFile` header-size
  gate correctly rejects it as a file even though framing decodes. Do not weaken
  that gate without fixture evidence.

## Module layout

```text
cassio/
  crc.py        # crc16; CRC math only
  blocks.py     # HeaderBlock, DataBlock, PaddedBlock; pad/unpad; .hex
  framing.py    # timing classification; frame/unframe; leader/sync/trailer/gap
  raw.py        # .raw tick evidence I/O; baseline drop; glitch pruning; durations
  casfile.py    # Header, Record, FileType, CasFile; logical block mapping; .txt
  transport.py  # pigpio/Fake send and capture; capture returns ticks; no bit math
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
- `transport.py`: imports `blocks`, `framing`, `raw`.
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
- `PaddedBlock.from_hex()` / `.to_hex()`: exact `0 0x16 ...` form; `hi.hex`
  roundtrips byte-identically.
- `crc16(data[256]) -> bytes[2]`, complemented big-endian.
- Empty payload is representable at block layer; `CasFile` gates until proven.
- Max one-block payload is 254 until `full` proves otherwise.

### Raw

- `.raw` evidence syntax is golden: one `tick_us,level` line per edge. `tick_us`
  is an absolute integer microsecond timestamp, strictly increasing; `level` is
  `0` or `1` for file-shape validation only and is otherwise ignored.
- `read_raw(stream) -> list[int]`: validate lines and return edge ticks in file
  order, including baseline and closing idle samples.
- `write_raw(ticks, stream) -> None`: emit `tick,level` lines with levels
  alternating from `0`. `write_raw(read_raw(hi.raw))` reproduces `hi.raw`
  byte-for-byte; actual captures normalize polarity only, never ticks.
- `durations_from_ticks(ticks) -> list[int]`: drop the baseline-to-first-edge
  interval, prune any pulse narrower than `MIN_HALF_US` by removing both
  bounding ticks and merging the neighboring intervals until stable, then return
  edge-to-edge durations.
- The same normalization applies to hardware capture before unframe/blocks are
  produced.
- `PigpioTransport.capture` also enables pigpio's `set_glitch_filter` as a
  capture-time pruning layer. It is an optimization, not a replacement:
  software normalization still runs on every `.raw` input and is idempotent on
  already-filtered ticks. Legacy `save.py` uses a 40 us filter, which is why
  `test.raw.test` still contains 60 us pulses.
- `Transport.capture()` returns actual captured ticks (`list[int]`), including
  baseline and closing idle samples.
- `Edge` and `Symbol` are deleted. No level or edge wrapper in framing, blocks,
  or transport.
- Captured evidence `.raw` (`save --raw`) and canonical `.raw` (`frame`) share
  the same writer and syntax; they differ only in origin.

### Framing

- `frame(Iterable[PaddedBlock]) -> Iterator[int]`:
  - leader: 2048 one-bits = 4096 x 500 us halves
  - sync bit: two 250 us zero-halves
  - 259 wire bytes: 2072 bits = 4144 halves
  - trailer: 32 one-bits = 64 x 500 us halves
  - gap: 450000 us between blocks
- `unframe(Iterable[int]) -> Iterator[PaddedBlock]`:
  - leader = run of one-halves until first zero-half; require minimum
    (e.g. 1024 bits); odd counts are irrelevant because leader is never paired.
  - first zero-half plus next = sync bit.
  - exactly 259 bytes accumulated through a shift register; mixed pairs fatal.
  - trailer = one-halves until gap or EOF; require >= 60 halves (30 bits).
  - gap threshold = 450000 us; EOF terminates the final block.
- `DecodeError` for malformed duration streams; `ValueError` for
  block/sync/CRC/padding/length violations.
- CLI `frame` turns frame durations into ticks (baseline tick `0`, then
  cumulative) before writing canonical `.raw`; CLI `unframe` reads `.raw` ticks
  and normalizes them to durations before calling `unframe`.

### CasFile and `.txt`

- `CasFile.to_blocks() -> list[HeaderBlock | DataBlock]`: header then data.
- `CasFile.from_blocks(blocks) -> CasFile`: logical blocks back to `Header` and
  `Record`s; validates header size and record shape.
- `CasFile.to_txt() -> str`: 17 header bytes in 7 lines, blank line, LF-only
  payload. No header CRC line.
- `CasFile.from_txt(text) -> CasFile`: validates LF-only, 7 header lines, header
  size, and payload LF -> CR translation.
- Clean `hi.txt` is generated from `hi.hex` via `PaddedBlock` -> unpad ->
  `CasFile`, then independently confirmed from `hi.raw`.
- Current `hi.txt` is copied to `hi.legacy.txt` before regeneration.
- Clean `.txt` is canonical ASCII line-ending text, not a general binary
  container; tokenized/binary storage waits for `.cas`/`.bin` evidence.
- `.txt` is the byte-faithful logical container; `inspect` is the translated
  human view.

### Transport and top-level paths

```text
encode:   .txt -> CasFile -> logical blocks -> pad -> PaddedBlocks -> .hex
decode:   .hex -> PaddedBlocks -> unpad -> CasFile -> .txt
frame:    .hex -> PaddedBlocks -> frame -> durations -> canonical .raw
unframe:  .raw -> ticks -> normalized durations -> unframe -> PaddedBlocks -> .hex
save:     capture -> ticks -> [--raw evidence] -> normalized durations
          -> unframe -> PaddedBlocks -> .hex
load:     .hex -> PaddedBlocks -> frame -> send
inspect:  .raw/.hex/.txt -> human-readable view (not a codec)
estimate: PaddedBlocks -> frame -> sum(durations) / 1e6
```

- The CLI owns file serialization. Library functions return blocks, ticks, or
  durations; no command returns internal objects as its result.
- `save --raw` writes captured evidence ticks before unframing; `.hex` is written
  only if unframe succeeds.
- `Transport.send` and `Transport.estimate` accept `PaddedBlock`s.
  `Transport.capture` returns captured ticks. `PigpioTransport` uses the same
  `frame`/`unframe` boundary; no bit timing or framing constants in
  `transport.py`. Its capture path may set `pi.set_glitch_filter` to drop short
  pulses at the source, but that is an extra pruning layer, not a substitute for
  `raw.durations_from_ticks`.
- `frame` produces canonical synthetic `.raw`; `save --raw` preserves actual
  capture ticks.

## Commit order

1. **Rename only.** Move `timing.py -> framing.py`, `capture.py -> raw.py`,
   `container.py -> casfile.py`; update imports, `__init__.py`, README; carry
   this plan file. Keep `test_roundtrip.sh` green.
2. **CRC + blocks.** Implement `crc16`, block types, pad/unpad, `.hex`; assert
   `hi.hex` parses/renders byte-identically. Add `cassio/tests/test_crc.py`,
   `cassio/tests/test_blocks.py`.
3. **CasFile + clean `.txt`.** Freeze `hi.legacy.txt`; regenerate clean
   `hi.txt` from `hi.hex`; update `test_roundtrip.sh`; add
   `cassio/tests/test_casfile.py`.
4. **Raw + unframe.** Implement tick-only `.raw` I/O, normalization (glitch
   pruning and baseline drop), and `framing.unframe`; assert `hi.raw` yields the
   two `PaddedBlock`s matching `hi.hex`; add `cassio/tests/test_raw.py`,
   `cassio/tests/test_framing.py`.
5. **Frame + transport.** Implement `frame`, `PigpioTransport` send/capture
   (capture returns ticks), `FakeTransport`; test save/load with fake transport
   and estimate. Add `cassio/tests/test_transport.py`.
6. **CLI composition.** Wire `encode`, `decode`, `frame`, `unframe`, `save`,
   `load`, `inspect`; implement `save --raw`; add `cassio/tests/test_cli.py`
   covering the command matrix and the `.txt -> .hex -> .txt` loop.
7. **Docs and gates.** Update README/ROADMAP formats and gates after the
   implementation lands.

Each commit must keep the suite green. The shell golden test plus focused
`unittest` files are the verification baseline.
