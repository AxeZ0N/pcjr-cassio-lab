# Roadmap

## Status

Done:
- [x] Golden path: `hi.raw -> hi.txt -> hi.hex` byte-identical; `./test_roundtrip.sh` green.
- [x] Encode core: CRC, `Header`, `Block`, `parse_container`, `encode_blocks`, CLI `encode`.
- [x] Load core: `PigpioTransport`, `FakeTransport`, CLI `load`; strict setup/wave/CRC/header gates.
- [x] Live hardware validation: `hi.hex` loads on the PCjr through `cassio`.

Next:
- [ ] **A**: decode `hi.raw` in `cassio`; lock the golden output.
- [ ] Capture fresh fixtures: `empty`, `ascii`, `token`, `full`, `full+1`, `multi`.
- [ ] Decode/capture core: `.raw` I/O, block splitting, bits, `Block` de/encoding, `render_container`, CLI `decode`.
- [ ] Capture/CLI: `PigpioTransport.capture`, `save`, `inspect`.
- [ ] Multi-block chaining and binary-safe `.cas`.
- [ ] Format spec.

## Next

Prime reference: root `hi.raw`, `hi.txt`, `hi.hex`. Immutable.

**A (now):** implement `cassio` decode for `hi.raw`. Output must match `hi.txt` byte-for-byte. Keep the legacy decoder in `test_roundtrip.sh` as the oracle until the new path is locked.

**Then:** capture one fixture at a time. Minimum pass first, then lock its gates and reject everything else.

| Fixture | Definition | Capture command |
|---|---|---|
| `empty` | zero data bytes | `SAVE "CAS1:EMPTY", A` |
| `ascii` | fresh ASCII reference | `SAVE "CAS1:ASCII", A` |
| `token` | tokenized BASIC, opaque bytes | `SAVE "CAS1:TOKEN"` |
| `full` | max one-block capacity: 256 data bytes | `SAVE "CAS1:FULL", A` |
| `full+1` | max + 1: 257 data bytes, first overflow | `SAVE "CAS1:FULL1", A` |
| `multi` | larger than one block | `SAVE "CAS1:MULTI", A` |

Each capture produces `.raw`, `.txt`, and `.hex` under `fixtures/<name>/`, plus a manifest row with the exact PCjr command and source program. `save.py` is the golden capture reference; its capture behavior is frozen.

## Principles

- Golden is the oracle. Freeze `hi.*`; keep the round trip byte-identical.
- One fixture at a time: minimum pass, then lock.
- Core carries `bytes`; hardware sees edges and blocks, not files.
- `blocks.py` owns block de/encoding; `timing.py` owns bits/durations; `container.py` owns logical containers.
- One behavior change per commit. Unproven behavior fails loudly.

## Formats

`golden` = hardware/golden evidence. `proposed` = shape agreed, not implemented. `blocked` = waits on fixture evidence.

### `.raw` — golden
- Text; one edge per line: `tick_us,level`.
- `tick_us`: absolute integer microseconds, non-decreasing, file order.
- `level`: GPIO level at transition, `0` or `1`.
- Contains both edges. No header. Producer: `save.py`.

### `.txt` — golden
- LF-only ASCII text.
- Header section, blank line, payload.
- Header tokens: marker, 8 name bytes, type, size LE16, load segment LE16, offset LE16, reserved, header CRC16. Rendered as the 8-line `hi.txt` layout.
- Payload: ASCII; LF becomes CR before block encoding.
- Current slice: exactly one header and one record.

### `.hex` — golden
- One block per line; N lines = N blocks.
- Tokens: `0`, `0x16`, 256 data bytes, 2 CRC bytes.
- CRC-16-CCITT over the 256 data bytes, init `0xFFFF`, complemented, big-endian.
- `Block` owns block de/encoding and rejects wrong shape or CRC.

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

One row per acceptance gate. `status`: `locked`, `next`, `open`, `blocked`, `retired`.
`min_fixture` selects the next target; `retire_when` removes the gate.

| id | area | gate | min_fixture | status | retire_when |
|---|---|---|---|---|---|
| RAW-01 | capture | `tick_us,level`; integer ticks, level 0/1, non-decreasing | `hi.raw` | next | new capture format |
| RAW-02 | capture | split on inter-edge gap >= 450 ms | `hi.raw` | next | `multi.raw` gap evidence |
| DEC-01 | decode | leader exactly 2048 one-bits | `hi.raw` | next | format disproved |
| DEC-02 | decode | sync bit `0`, sync byte `0x16` | `hi.raw` | next | format disproved |
| DEC-03 | decode | CRC residue `0x1d0f` | `hi.raw` | next | format disproved |
| DEC-04 | decode | trailer >= 30 one-bits | `hi.raw` | next | capture evidence |
| DEC-05 | decode | render matches `hi.txt` byte-for-byte | `hi.raw` | next | format change |
| DEC-06 | decode | `UNKNOWN` / unexpected `IDLE` is fatal | `hi.raw` | next | dirty-capture evidence |
| HDR-01 | header | marker `0xa5` | `hi.raw` | locked | `0xa5` meaning disproved |
| HDR-02 | header | exactly 17 bytes | `hi.raw` | locked | new header variant |
| HDR-03 | header | type is a known `FileType` | `hi.raw` | locked | new type byte |
| HDR-04 | header | `size == payload length` | `hi.raw` | locked | `full` / `full+1` evidence |
| HDR-05 | header | header CRC tokens verified or declared informational | `hi.txt` | open | `hi.txt` decision |
| BLK-01 | block | 256 data + 2 CRC + sync `0x16` | `hi.hex` | locked | format disproved |
| BLK-02 | block | block CRC verified on construction | `hi.hex` | locked | format disproved |
| ENC-01 | encode | one record, 1–254 bytes, `last=True` | `hi.txt` | locked | `full` / `full+1` |
| FIX-01 | fixtures | `empty` decoded and re-encoded | `empty.raw` | open | empty semantics proven |
| FIX-02 | fixtures | `full` uses max one-block capacity | `full.raw` | open | capacity proven |
| FIX-03 | fixtures | `full+1` spans two blocks | `full+1.raw` | open | overflow rule proven |
| FIX-04 | fixtures | `multi` chaining/255 rule | `multi.raw` | open | chaining proven |
| CAS-01 | container | `.cas` binary layout | none | blocked | `full+1` / `multi` evidence |
