# Fixture manifest

Status is `pending` until the hardware capture is recorded, `raw` once only
`<name>.raw` exists, `captured` once its `.hex`/`.txt` artifacts exist, and
`locked` once its ROADMAP gate is verified. Source program means the PCjr
BASIC program used for the capture, stored alongside as `source.bas` (except
`multi`, which keeps its committed `multi.bas`).
Cassette names are at most 8 characters, so the directory name is descriptive
and the BASIC name in the header can be shorter (`protected` -> `PROTECT`).

| fixture | definition | PCjr command | source program | status | captured | notes |
|---|---|---|---|---|---|---|
| `empty` | zero data bytes | `SAVE "EMPTY", A` | `source.bas` (empty) | raw | 2026-12-21 | 2 wire blocks; final record length `0x01` -> 0 payload; fill `0x31`; header size 0 |
| `ascii` | fresh ASCII reference | `SAVE "ASCII", A` | `source.bas` | raw | 2026-12-21 | 25 B `10 PRINT("Hello world!")\r`; fill `0x49`; header size 0 |
| `token` | tokenized BASIC, opaque bytes | `SAVE "TOKEN"` | `source.bas` | raw | 2026-12-21 | type `0x80`, header size 23; length byte `0x11` does not delimit the readable tokenized line; fill `0x0a` |
| `protected` | protected BASIC, opaque bytes | `SAVE "PROTECT", P` | `source.bas` | raw | 2026-12-21 | file is `protect.raw`; type `0xa0` (not in `FileType`), header size 23, 189 B; fill `0x0a` |
| `full-2` | 254-byte single record | `SAVE "FULL-2", A` | `source.bas` (from capture) | raw | 2026-12-21 | 2 wire blocks; 254 B; fill `0x53` |
| `full-1` | 255-byte boundary | `SAVE "FULL-1", A` | `source.bas` | raw | 2026-12-21 | 3 wire blocks: 255 B + empty final; matches source; fill `0x31` |
| `full` | 256 data bytes | `SAVE "FULL", A` | `source.bas` | raw | 2026-12-21 | 3 wire blocks: 255 + 1; differs from source at offset 140; fill `0x30` |
| `full+1` | 257 data bytes | `SAVE "FULL+1", A` | `source.bas` | raw | 2026-12-21 | 3 wire blocks: 255 + 2; differs from source at offset 140; fill `0x20` |
| `multi` | 750 data bytes | `SAVE "MULTI", A` | `multi.bas` | raw | 2026-12-21 | 4 wire blocks: 255 + 255 + 240; matches source; fill `0x68` |
| `binary` | first 0x1000 bytes of the live screen buffer | `--payload $'def seg= &hb800\nbsave "BINARY", 0, &h1000'` | `source.bas` (capture snippet) | raw | 2026-12-21 | header `BINARY`, type `0x01`, size 4096; 16-chunk frame with all CRCs valid; unframe fails on multi-chunk framing; payload is screen contents, not fixed data |

`binary` reads screen memory directly: the color 16K buffer starts at `&HB800`
and the monochrome 4K buffer at `&HB000`. Its payload is a literal snapshot of
what is displayed at capture time, so bytes vary between captures; framing,
size, and CRC checks remain meaningful, but payload equality does not hold
unless the screen is prepared identically. The original `binary.raw` header
carries load segment `0xB806`; the corrected source and `binary-recheck.raw`
carry `0xB800`, matching `DEF SEG=&HB800`.

`.hex`/`.txt` artifacts are not generated yet. `full`/`full+1` need a recapture
or a source correction at offset 140. `token`/`protected` length and size
semantics are unresolved. `binary` needs multi-chunk framing support. The codec
suite is green at `38ac444` (177 tests OK, 4 fixture skips); see
`../cassio/PLAN.md` ("Current state — 2026-12-21") for the evidence and open
contract decisions.
