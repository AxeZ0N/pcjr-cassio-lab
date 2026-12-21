# Golden reference and capture evidence

Frozen fixtures used by `test_roundtrip.sh` and the unit suite.

| File | Role |
|---|---|
| `hi.raw` | Legacy edge capture; baseline and edges, EOF ends the final block. |
| `hi.hex` | Wire blocks of the golden `hi.txt` program; immutable. |
| `hi.txt` | Clean 7-line ASCII container for `1 PRINT "Hello!"`. |
| `hi.legacy.txt` | Frozen pre-clean legacy text output (with header CRC line). |
| `test.raw.test` | Fresh capture evidence containing 60 us pulses; used for the <150 us glitch rule and capture-state gate. |

These are the prime reference. Fresh PCjr fixtures belong under
`fixtures/<name>/`.
