# Fixture manifest

Status is `pending` until the hardware capture is recorded, then `captured`
once its artifacts exist or `locked` once its ROADMAP gate is verified.
Source program means the exact PCjr BASIC program (stored alongside as
`source.bas`/`source.txt`) used for the capture.

| fixture | definition | PCjr command | source program | status | captured | notes |
|---|---|---|---|---|---|---|
| `empty` | zero data bytes | `SAVE "CAS1:EMPTY", A` | TBD | pending | — | — |
| `ascii` | fresh ASCII reference | `SAVE "CAS1:ASCII", A` | TBD | pending | — | — |
| `token` | tokenized BASIC, opaque bytes | `SAVE "CAS1:TOKEN"` | TBD | pending | — | — |
| `full` | max one-block capacity: 256 data bytes | `SAVE "CAS1:FULL", A` | `source.bas` | pending | — | — |
| `full+1` | max +1: 257 data bytes, first overflow | `SAVE "CAS1:FULL1", A` | `source.bas` | pending | — | — |
| `multi` | larger than one block | `SAVE "CAS1:MULTI", A` | TBD | pending | — | — |
