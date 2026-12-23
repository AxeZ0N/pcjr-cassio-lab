# Roadmap

## Status

Done:
- [x] Legacy golden path and live hardware validation: `golden/hi.raw`, `golden/hi.txt`,
  `golden/hi.hex`; `archive/save.py` capture reference; load on the PCjr through `cassio`.
- [x] Ground-floor foundations: module renames, `crc16`, logical/wire block
  types, `.hex`, unit suite.
- [x] CasFile + clean `.txt`: `CasFile` blocks/text boundaries; `golden/hi.txt` frozen
  as `golden/hi.legacy.txt`; clean `golden/hi.txt` regenerated from `golden/hi.hex`.
- [x] Raw + unframe: tick-only `.raw` I/O, normalization/glitch rule, and
  `unframe`; `golden/hi.raw` yields the two `PaddedBlock`s in `golden/hi.hex`.
- [x] Frame + transport: framing phase helpers, `frame`, `estimate`,
  `PigpioTransport` send/capture returning ticks, `FakeTransport`, minimal
  `cli.load` migration; send and capture validated on real hardware.
- [x] CLI composition: `encode`, `decode`, `frame`, `unframe`, `save`,
  `load`, `inspect`; `save --raw`; legacy helpers removed. `inspect` lives in
  its own module with per-class raw pulse summaries; parser options are fully
  opt-in per command.

Next:
- [ ] Verify and lock the fresh fixtures: ten raw captures exist under
  `fixtures/` (all unframe except `binary`); `.hex`/`.txt`, the `full`/`full+1`
  content mismatch, and the gate decisions remain. See
  `cassio/PLAN.md` ("Current state — 2026-12-21").
- [ ] Multi-block chaining and binary-safe `.cas`.
- [ ] Format spec and final docs/gates.

## Next

Prime reference: `golden/hi.raw`, `golden/hi.legacy.txt`, clean `golden/hi.txt`, `golden/hi.hex`.
`golden/hi.raw` and `golden/hi.hex` are immutable; `golden/hi.legacy.txt` preserves the old legacy
decode output before clean regeneration.

**Now:** step 7 CLI composition is closed and the suite is green (198 tests OK,
4 fixture skips; `test_roundtrip.sh` passes). The data-block fill rule and record
chaining are resolved: `unpad_data` ignores trailing fill (length `0` = 255
bytes, `1` = empty, `n` = `n-1`), `pad` writes canonical `0x00`, and `CasFile`
chains 255-byte records with an empty final terminator on exact multiples.
The fixture batch remains open: ten raw captures exist, but decode is still
blocked on tokenized-length and binary multi-chunk questions recorded in
`cassio/PLAN.md`. The transport contract is aligned across code and tests to
`150/5000/15.0`, mode `", A"`, and `payload=`; confirm those values on the live
box before the next capture. Settle the contracts one at a time before locking
any fixture gate.

The preliminary path to green is complete (steps 1–4); the debugging WIP is
preserved at `/tmp/cassio-wip.patch`. Fixture semantics follow one contract at
a time.

| Fixture | Definition | Capture command |
|---|---|---|
| `empty` | zero data bytes | `SAVE "EMPTY", A` |
| `ascii` | fresh ASCII reference | `SAVE "ASCII", A` |
| `token` | tokenized BASIC, opaque bytes | `SAVE "TOKEN"` |
| `protected` | protected BASIC, opaque bytes | `SAVE "PROTECT", P` |
| `full-2` | 254-byte single record | `SAVE "FULL-2", A` |
| `full-1` | 255-byte boundary | `SAVE "FULL-1", A` |
| `full` | 256 data bytes | `SAVE "FULL", A` |
| `full+1` | 257 data bytes | `SAVE "FULL+1", A` |
| `multi` | 750 data bytes | `SAVE "MULTI", A` |
| `binary` | first 0x1000 bytes of the live screen buffer | `--payload $'def seg= &hb800\nbsave "BINARY", 0, &h1000'` |

`binary` reads screen memory directly: the color 16K buffer starts at `&HB800`
and the monochrome 4K buffer at `&HB000`. The captured payload is a literal
snapshot of what is on the screen at capture time, so its bytes can differ
between captures even when the command and framing are unchanged.

Each capture produces `.raw`, clean `.txt`, and `.hex` under
`fixtures/<name>/` as `<name>.{raw,txt,hex}`, plus a row in
`fixtures/MANIFEST.md` with the exact PCjr command and source program. Fresh fixtures use the validated transport/raw path: actual capture
ticks from `PigpioTransport.capture` (`archive/save.py` remains the frozen legacy
capture reference for actual `.raw` evidence), normalized and unframed; the
`cassio save` writes `.hex` by default and preserves actual `.raw` evidence
with `--raw`.

## Commands

Commands are named for the boundary they cross. Reversibility is exact only for
canonical text/hex; framing and hardware are semantic (block-equivalent).

| Command | Boundary |
|---|---|
| `encode` | `.txt` -> `.hex` |
| `decode` | `.hex` -> `.txt` |
| `frame` | `.hex` -> canonical `.raw` |
| `unframe` | `.raw` -> `.hex` |
| `save` | PCjr -> `.hex`; optional `--raw` evidence |
| `load` | `.hex` -> PCjr |
| `inspect` | `.raw`/`.hex`/`.txt` -> human-readable view |

`inspect` is a viewer, not a codec. A separate `read` convenience (`.raw` ->
`.txt` via unframe + decode) is not planned until the explicit pipeline proves
annoying.

## Principles

- Golden is the oracle. `golden/hi.raw` and `golden/hi.hex` are frozen; `golden/hi.legacy.txt`
  preserves legacy text output; clean `golden/hi.txt` is canonical and regenerated.
- One fixture at a time: minimum pass, then lock.
- Core carries ticks and bytes; hardware sees tick timestamps and wire blocks,
  not files. GPIO level carries no cassette meaning and is not in the model.
- File I/O is foundational: every format has a reversible reader/writer pair,
  commands name their boundary, and the CLI owns serialization.
- Module owners: `blocks.py` owns blocks and `.hex`; `framing.py` owns timing;
  `raw.py` owns `.raw` I/O and normalization; `casfile.py` owns logical
  containers and `.txt`; `transport.py` owns hardware; `inspect.py` owns
  human-readable views; `cli.py` composes them.
- One behavior change per commit. Unproven behavior fails loudly.

## Formats

`golden` = hardware/golden evidence. `proposed` = shape agreed, not implemented.
`blocked` = waits on fixture evidence.

### `.raw` — golden evidence
- Text; one edge per line: `tick_us,level`.
- `tick_us`: absolute integer microseconds, strictly increasing, file order.
- No header. Carries a baseline sample first. Actual hardware captures
  (`archive/save.py`, `PigpioTransport.capture`) also append a closing idle sample
  after watchdog completion; EOF or a trailing idle gap terminates the final
  block. Legacy `golden/hi.raw` has baseline and edges with EOF termination and no
  closing sample.
- `level` is redundant legacy file shape: `0` or `1`, ignored on read because
  cassette polarity has no meaning; written alternating from `0`. Ticks are the
  evidence.
- Producers: legacy `archive/save.py` (actual capture), `cassio save --raw` (actual
  ticks, canonical level), `cassio frame` (canonical synthetic).
- For decoding, raw normalization drops the baseline-to-first-edge interval and
  prunes any pulse `< 150 us` by removing both bounding ticks and merging the
  neighboring intervals until stable.
- `PigpioTransport.capture` can enable pigpio's `set_glitch_filter` as a
  capture-time pruning layer. Software normalization still runs on every `.raw`
  file and is idempotent; legacy `archive/save.py` uses a 40 us filter, so 60 us pulses
  remain in `golden/test.raw.test`.

### `.txt` — golden canonical logical text
- LF-only ASCII text.
- Header section: 7 lines, no header CRC line:
  marker; 8 name bytes; type; size LE16; load segment LE16; offset LE16;
  reserved.
- Blank line, then payload (may be empty).
- Payload: ASCII; LF becomes CR when building the logical payload; CR renders as
  LF. Not a general binary container.
- Records are derived at the `CasFile` boundary: non-final records are 255
  bytes, the final record is 0..254 bytes, and an empty final record follows
  payload lengths that are 0 or a multiple of 255.
- Header `size` is preserved metadata, not validated against payload length.
- Byte-faithful logical container: header fields stay in hex; translated
  metadata (name, type, size, load, reserved) belongs to `inspect`.
- Legacy 8-line text (with header CRC) is frozen as `golden/hi.legacy.txt` and rejected
  by the clean parser.

### `.hex` — golden primary wire format
- One block per line; N lines = N blocks.
- Tokens: `0`, `0x16`, 256 padded bytes, 2 CRC bytes.
- CRC-16-CCITT over the 256 padded bytes, init `0xFFFF`, complemented,
  big-endian.
- Data-block length byte: `0` = 255 payload bytes, `1` = empty, `n` = `n-1`
  bytes; trailing fill is ignored on read and written as canonical `0x00`.
- `PaddedBlock` owns block de/encoding and rejects wrong shape or CRC.
- Primary human-readable save output and interchange format:
  `encode`/`decode` are its exact inverse with `.txt`; `frame`/`unframe` and
  `load`/`save` meet it at the wire boundary.

### `.bits` — proposed
- ASCII `0`/`1`, one character per bit, optional trailing newline.
- Debug view only.

### `.cas` — blocked
- Logical binary: 17-byte header plus records.
- Record framing and chaining wait on `full`, `full+1`, and `multi`.

### `.bin` — proposed
- Bare payload bytes, no header.

### `.tok` / `.bas` — auxiliary
- `.tok`: tokenized BASIC bytes; opaque.
- `.bas`: plain BASIC source text.

## Gates

One row per acceptance gate. `status`: `locked`, `next`, `open`, `blocked`,
`retired`. `min_fixture` selects the next target; `retire_when` removes the gate.

| id | area | gate | min_fixture | status | retire_when |
|---|---|---|---|---|---|
| RAW-01 | capture | `tick_us,level`; integer ticks strictly increasing; level 0/1 syntax only, ignored | `golden/hi.raw` | locked | new capture format |
| RAW-02 | capture | split on inter-edge gap >= 450 ms | `golden/hi.raw` | locked | `multi.raw` gap evidence |
| RAW-03 | capture | pulses < 150 us pruned by removing both bounding ticks and merging neighbors; baseline tick preserved | `golden/test.raw.test` | locked | new glitch rule |
| FRM-01 | framing | `frame`: 4096 leader one-halves, 2 zero-halves sync, 4144 wire halves (259 bytes MSB-first), 64 trailer one-halves, one 450000 us gap between blocks; empty yields none | `golden/hi.hex` | locked | format disproved |
| FRM-02 | framing | `unframe(frame(blocks)) == blocks`; `bits_to_durations` maps each 0/1 bit to two equal 250/500 us halves | `golden/hi.hex` | locked | format change |
| DEC-01 | decode | leader is a run of one-halves before the first zero-half, minimum 1024 bits; odd counts harmless (2048 one-bits in `golden/hi.raw`) | `golden/hi.raw` | locked | format disproved |
| DEC-02 | decode | sync bit `0`, sync byte `0x16` | `golden/hi.raw` | locked | format disproved |
| DEC-03 | decode | CRC residue `0x1d0f` | `golden/hi.raw` | locked | format disproved |
| DEC-04 | decode | trailer >= 60 halves; first 60 must be one-halves; malformed tail durations ignored with RuntimeWarning | `golden/hi.raw` | locked | capture evidence |
| DEC-05 | decode | `golden/hi.raw` -> unframe -> decode matches clean `golden/hi.txt` byte-for-byte; `golden/hi.legacy.txt` frozen | `golden/hi.raw` | locked | format change |
| DEC-06 | decode | `UNKNOWN` / unexpected `IDLE` is fatal | `golden/hi.raw` | locked | dirty-capture evidence |
| HDR-01 | header | marker `0xa5` | `golden/hi.raw` | locked | `0xa5` meaning disproved |
| HDR-02 | header | exactly 17 bytes | `golden/hi.raw` | locked | new header variant |
| HDR-03 | header | type is a known `FileType` | `golden/hi.raw` | locked | new type byte |
| HDR-04 | header | `size == payload length` (disproved: fresh ASCII size 0; size is preserved metadata) | `golden/hi.raw` | retired | `full` / `full+1` evidence |
| HDR-05 | header | header CRC tokens verified or declared informational | `golden/hi.txt` | retired | clean `.txt` drops header CRC line; CRC is wire-only |
| BLK-01 | block | `PaddedBlock`: 259 wire bytes = sync `0x16` + 256 padded bytes + 2 CRC bytes | `golden/hi.hex` | locked | format disproved |
| BLK-02 | block | block CRC verified on construction | `golden/hi.hex` | locked | format disproved |
| ENC-01 | encode | chained records: non-final 255 bytes, final 0-254 bytes with empty terminator when needed; canonical `.txt` <-> `.hex` exact inverse | `golden/hi.txt` | locked | `full` / `full+1` |
| TX-01 | transport | `estimate == sum(frame(blocks)) / 1e6` including gaps; empty `send` raises; `FakeTransport` records `PaddedBlock`s and returns tick lists with `actual_s is None` | `golden/hi.hex` | locked | transport contract change |
| TX-02 | transport | Pigpio send chains framing-derived pilot loop + per-block body tx + trailer loop, sleeps `block_gap_us()`, checks rcs, cleans waves; half durations alternate high/low pulses | `golden/hi.hex` | locked | hardware send path change |
| TX-03 | transport | capture states `syncing -> armed -> recording -> done` with explicit arm after pre-roll; 150 us glitch, 5000 ms watchdog, 15 s inactivity timeout; stray/timeout/no-edge fail loudly; returns baseline + edges + closing tick; teardown always clears filter/watchdog and stops client | `golden/test.raw.test` | locked | hardware capture evidence change |
| CLI-01 | cli | encode/decode inverse on canonical `.txt`/`.hex`; frame/unframe and save/load semantically inverse; save writes `.hex`, never objects | `hi.*` | locked | format change |
| FIX-01 | fixtures | `empty` decoded and re-encoded | `empty.raw` | open | empty semantics proven |
| FIX-02 | fixtures | `full` uses max one-block capacity | `full.raw` | open | capacity proven |
| FIX-03 | fixtures | `full+1` spans two blocks | `full+1.raw` | open | overflow rule proven |
| FIX-04 | fixtures | `multi` chaining/255 rule | `multi.raw` | open | chaining proven |
| CAS-01 | container | `.cas` binary layout | none | blocked | `full+1` / `multi` evidence |

2026-12-21: raw evidence now exists for FIX-01..04, RAW-02, and the HDR-04 /
ENC-01 retire conditions, but no decode is accepted. The suite is green at
`38ac444` (177 tests OK, 4 fixture skips), and TX-03 records the committed
150 us / 5000 ms / 15.0 s contract. Live-box confirmation and fixture contract
decisions remain; see `cassio/PLAN.md` ("Current state — 2026-12-21") for the
evidence and open questions.
