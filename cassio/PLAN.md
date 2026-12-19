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
- One owner per conversion; derived values (CRC, padding, length prefix) are
  computed at their boundary.

## Final check against the capture evidence

`hi.raw` confirms:

- First interval (466 us) is baseline, not a symbol; `read_raw` drops it.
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
  by removing both bounding edges and merging the surrounding intervals; repeat
  until stable. Preserve the initial baseline event. Apply the same rule to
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
  raw.py        # .raw text <-> durations; baseline drop; glitch pruning; event adapter
  casfile.py    # Header, Record, FileType, CasFile; logical block mapping; .txt
  transport.py  # pigpio/Fake send and capture; calls frame/unframe; no bit math
  cli.py        # save, load, decode, encode compositions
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

- `read_raw(stream) -> Iterator[int]`: parse `tick,level`, validate integer
  ticks, level `0/1`, strictly increasing ticks, alternating levels, prune
  sub-150 us glitches, drop baseline-to-first-edge interval, return durations.
- `write_raw(durations, stream, start_level=0)`: emit baseline `0,level`,
  cumulative ticks, toggling levels. `write_raw(read_raw(hi.raw))` reproduces
  `hi.raw` byte-for-byte.
- `durations_from_events(events)`: shared by `.raw` and hardware capture.
- `Edge` and `Symbol` are deleted.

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

### Transport and top-level paths

```text
save:     capture() -> durations -> unframe -> PaddedBlocks
load:     .hex -> PaddedBlocks -> frame -> send
decode:   .raw -> durations -> unframe -> unpad -> CasFile -> .txt
encode:   .txt -> CasFile -> logical blocks -> pad -> PaddedBlocks -> .hex
estimate: PaddedBlocks -> frame -> sum(durations) / 1e6
```

`Transport.send` and `Transport.estimate` accept `PaddedBlock`s. `Transport.capture`
returns durations. `PigpioTransport` uses the same `frame`/`unframe` boundary;
no bit timing or framing constants in `transport.py`.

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
4. **Raw + unframe.** Implement `raw.py` (including glitch pruning and raw
   roundtrip) and `framing.unframe`; assert `hi.raw` yields the two
   `PaddedBlock`s matching `hi.hex`; add `cassio/tests/test_raw.py`,
   `cassio/tests/test_framing.py`.
5. **Frame + transport.** Implement `frame`, `PigpioTransport` send/capture,
   `FakeTransport`; test save/load with fake transport and estimate. Add
   `cassio/tests/test_transport.py`.
6. **CLI composition.** Wire `save`, `load`, `decode`, `encode`; add
   `cassio/tests/test_cli.py`.
7. **Docs and gates.** Update README/ROADMAP formats and gates: `.raw` baseline
   row and glitch rule, `.txt` 17-byte header with no CRC line, structural
   leader rule, CRC 256-byte check, max payload 254 pending `full`.
8. **Inspect later.** It consumes blocks and formats hex/ascii/decimal; it does
   not shape the ground floor.

Each commit must keep the suite green. The shell golden test plus focused
`unittest` files are the verification baseline.
