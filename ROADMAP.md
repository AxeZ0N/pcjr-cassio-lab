# Roadmap

Current state: one-block ASCII files round trip. `hi.raw` decodes to `hi.txt`,
and `hi.txt` re-encodes to `hi.hex` byte-for-byte. `./test_roundtrip.sh` locks
that down.

Next: multi-block files and other PCjr file types (tokenized BASIC, protected,
memory dumps) without destabilizing the working path.

## Principles

1. **Capture fixtures before refactoring.** `save.py` already emits raw edge
   timings, so the fixture matrix can be collected before any downstream
   feature exists. Replaying a real capture is more reliable than guessing
   the format.
2. **Freeze what works.** The current round trip stays byte-identical. Every
   change below is checked against `hi.raw` first.
3. **Bytes, not `str`.** The core should carry `bytes`. `str` and `chr()` are
   fine for the ASCII view and the `.txt` container; they break the moment a
   payload is tokenized or binary.
4. **Hardware sees edges and blocks, not files.** `load.py` and `save.py`
   should not know about headers, BASIC, or `.txt` files.
5. **Extensions name the format.** One suffix, one format, no ambiguity.
6. **One behavior change per commit.** Keep the golden test green at each
   step.

## Extension convention

| Suffix | Layer | Contains | Produced by | Consumed by |
|---|---|---|---|---|
| `.raw` | edges | `tick,level` per line | `save.py` | `decoder.py` |
| `.txt` | logical, text | header lines + blank line + ASCII payload | `decoder.py` (ASCII) | `encoder.py` |
| `.hex` | blocks | one line per 256-byte block, `0x..` tokens | `encoder.py` | `load.py` |
| `.bits` | bits | `0`/`1` bitstring, debug view | future decoder mode | humans |
| `.cas` | logical, binary | header + records, binary-safe | future | future |
| `.bin` | payload | bare bytes, no header | future | future |
| `.tok` | content hint | tokenized BASIC bytes | capture | `.cas` / `.bin` |
| `.bas` | source | plain BASIC text | editor | PCjr / manual |

Rule of thumb: the suffix says how the bytes are stored, not what program
produced them. Content type belongs in the header (it is already the type
byte). Use a second suffix only when the content type matters to a tool:
`hi.tok.cas`, `hi.binary.cas`, `hi.basic.txt`.

### Thoughts on `.cas`

A binary-safe container is needed, and `.cas` is a good name for it. The one
decision to make explicit is whether `.cas` includes the cassette header.

Recommended: **`.cas` is a logical cassette file** — the header (name, type,
size, load segment, offset) plus one or more records of raw payload bytes.
Then:

- `.cas` can be loaded, inspected, and re-encoded without a sidecar.
- `.bin` stays available for bare payload bytes when the header is supplied
  on the command line or not needed.
- `.txt` is the same logical file with an ASCII payload, for hand editing.

The alternative — `.cas` as "any list of bytes with no format expectation" —
works too, but then the header has to live in a second file or be re-typed at
every step. If a generic byte dump is what is wanted, call it `.bin` and keep
`.cas` for structured cassette files.

## Fixture matrix

Capture these with the current hardware path before changing the codec. The
only change needed first is making the `SAVE` clause selectable in `save.py`
(today it hardcodes `, A`).

| Fixture | PCjr command | Why |
|---|---|---|
| `text.raw` | `SAVE "CAS1:TEXT", A` | ASCII baseline; `hi.raw` already covers this |
| `token.raw` | `SAVE "CAS1:TOKEN"` | tokenized type (`0x80`), no text assumptions |
| `secret.raw` | `SAVE "CAS1:SECRET", P` | protected type (`0x20`); confirm it is only a flag |
| `binary.raw` | `BSAVE` / memory save | type `0x01`, load segment and offset |
| `multi.raw` | program larger than one record | record chaining rules |
| `empty.raw` | zero-length file | size and record edge cases |
| `dirty.raw` | truncated copy of `text.raw` | error-path tests |

Keep captures in a dedicated branch or directory so they can be regenerated
or mutated without touching the golden `hi.*` files on `main`.

## Target layout

```text
cassio/
  crc.py          # CRC-16-CCITT only
  timing.py       # bit periods, classify, bits <-> edges
  blocks.py       # Block, 256-byte records, block CRC
  container.py    # Header, FileType, Record, CasFile
  capture.py      # Edge, CSV read/write, block splitting
  transport.py    # pigpio send/capture + FakeTransport
  cli.py          # encode/decode/load/save/inspect
```

Internal contracts:

```python
parse_container(text: str) -> CasFile
render_container(file: CasFile) -> str
encode_blocks(file: CasFile) -> list[Block]
decode_blocks(blocks: list[Block]) -> CasFile
encode_edges(blocks: list[Block]) -> list[Edge]
decode_edges(edges: list[Edge]) -> list[Block]
```

`load.py` becomes "read blocks, send blocks". `save.py` becomes "capture
edges, print edges".

## Data model

Move to bytes and dataclasses before adding types:

```python
class FileType(IntEnum):
    DATA = 0x00
    MEMORY = 0x01
    PROTECTED = 0x20
    ASCII = 0x40
    BASIC = 0x80

@dataclass(frozen=True)
class Header:
    name: str
    kind: FileType
    size: int
    load_seg: int
    load_offset: int
    reserved: int = 0

@dataclass(frozen=True)
class Record:
    data: bytes
    last: bool

@dataclass(frozen=True)
class CasFile:
    header: Header
    records: tuple[Record, ...]
```

This is the place for computed size, filename validation, type-byte mapping,
segment/offset defaults, and record chaining. Today `parse_header_bytes()`
returns hex strings and `decoder.py` uses `chr()`, which only works for ASCII.

## Multi-block

Make multi-block the normal case:

- `.hex` becomes N lines, one block per line.
- `encoder.py` chunks the payload into records.
- `decoder.py` decodes every block and concatenates records; stop taking
  `[to_bytes(*b) for b in other_blocks][0]`, which silently drops extras.
- `load.py` loops over all blocks instead of unpacking exactly two lines.
- `split_blocks()` becomes a pure function with a configurable gap threshold
  (`decoder.py capture.raw blocks --gap-us 10000`).
- Errors report context: `block 2, edge 1834, duration 410us`.

Do not guess the record length byte when the count is 255. The last-record
marker currently shares the byte that holds `count + 1`; lock the real rule
against `multi.raw` before implementing it.

## File types

- **ASCII** — current text payload.
- **Tokenized BASIC** — opaque tokenized bytes; do not parse tokens in the
  cassette layer.
- **Protected** — treat as opaque bytes with a different type byte until a
  capture proves otherwise.
- **Binary / memory** — raw bytes with explicit `load_seg`, `load_offset`,
  and `size`.
- **Data** — raw or text records.

Add `--payload-encoding text|hex` as an intermediate step, then a canonical
`.cas` binary container. If BASIC line editing is wanted later, put it in a
separate `basic.py`; keep it out of `container.py`.

## Hardware and CLI

- Remove the duplicate `pin` / `one_len` / `zero_len` / logger definitions in
  `load.py`.
- Add `argparse` to `load.py` and `save.py`: `--pin`, `--glitch-us`,
  `--idle-ms`, `--cps`, `--dry-run`, `--yes`.
- Let `save.py` take the `SAVE` clause or a full command so tokenized,
  protected, and binary captures need no script edits.
- Keep data on stdout and logs on stderr.
- Use `/dev/tty` for the Enter prompt when stdin is piped.
- Add a `FakeTransport` so `load` / `save` are testable without a Pi.
- Add `inspect`:

  ```text
  block 0: header, name=HI, type=ascii, size=17, crc=0x318e
  block 1: data, 17 bytes, last, crc=0x64bb
  ```

## Tests

`./test_roundtrip.sh` is the smoke test now. As the core moves out of the
scripts, add:

- decode → encode reproduces `hi.hex` (already covered).
- CRC residue test: decoded block ends at `0x1d0f`.
- Header parse/render round trip.
- ASCII payload round trip.
- Synthetic multi-block round trip.
- Malformed capture errors.
- CLI stdout/stderr behavior.

Use `unittest` to stay dependency-free, or `pytest` for better failure
output. The pure core runs anywhere; only transport tests need a Pi.

## Milestones

1. **Selectable save command** — `save.py` can emit `SAVE ... , A`,
   tokenized, protected, and binary/memory captures. Capture the fixture
   matrix.
2. **Golden fixtures** — extend the smoke test to run every capture.
3. **Extract pure core** — CRC, header, block primitives, capture parsing.
4. **Multi-block** — N-line `.hex`, chain rules locked by `multi.raw`.
5. **Binary-safe files** — `FileType`, bytes payloads, `.cas` container.
6. **Transport and CLI cleanup** — argparse, `FakeTransport`, `inspect`.
7. **Format spec** — document the cassette layout and container formats.

## Open questions

- What are the exact record-chaining rules for payloads over one block,
  especially the 255-byte length?
- Does the header `size` field count payload bytes, records, or something
  else for binary files?
- Is protected type really just a type flag on otherwise identical bytes?
- Does `.cas` include the header, or is it a bare byte list? (Recommended:
  include the header; use `.bin` for bare bytes.)
- Do tokenized BASIC files ever need token-level editing, or is opaque bytes
  enough?
