# PCjr cassette I/O — source directory

Compiled 2026-11-22 for the cassette-io lab. This is an **index**, not an
analysis: every entry says where something is, and one line on why it is
relevant. The derived model lives in `cassette-io-report.md`; this file is
the map back to the sources.

If you only read three things:

1. `techref` §2-39–§2-41, pp.65–67 — hardware, connector, motor relay.
2. `techref` §5-47–§5-51, pp.383–387 — BIOS cassette logic and tape format.
3. BIOS listing lines 10359–10850 — the actual read/write routines.

---

## Corpus and citation conventions

| doc id | document | citation form |
|---|---|---|
| `techref` | IBM PCjr Technical Reference (Nov 1983) | printed section + PDF page, e.g. §2-39 p.65 |
| `handbook` | IBM PC BASIC Handbook | printed section + PDF page |
| `basic` | IBM PC BASIC Reference (May 1984) | PDF page (entries are alphabetical) |
| BIOS | pin-verified ROM listing `refs/ibm_pcjr-bios.lst` | line numbers; labels via `bios`/`listing` |

- Search-result `anchor` is the **printed section number** (`5-49`); `pages`
  is the **PDF page** (385). Cite both to avoid ambiguity.
- `search` accepts `doc:` values `techref`, `handbook`, `basic` only. The BIOS
  dump is **not** in the RAG index; use `bios(query)` and `listing(target)`.
- `listing` takes a **label**, a `start-end` line range, or a bare line
  number — not a search term.
- Glossary lookup: use `anchor_prefix: "Glossary"` (the server has no
  `glossary` flag; see §9).

---

## 0. Lookup by operation

| You need… | Go to |
|---|---|
| Connector pinout / signal names | `techref` §2-41 p.67, figure *Cassette Connector Specifications* |
| Adapter-cable wiring to a real recorder | `techref` §3-91 p.257 + §3-92 p.258 |
| Write path and output levels | `techref` §2-40 p.66, *Cassette-Interface Write-Hardware Block Diagram* |
| Read path and input shaping | `techref` §2-40 p.66, *Cassette-Interface Read-Hardware Block Diagram* |
| Motor relay / dry-contact switch | `techref` §2-41 p.67, *Cassette-Motor Control Block Diagram*; §2-32 p.58 |
| Port addresses and bit meanings | `techref` §2-29 p.55 (I/O map), §2-30 p.56, §2-32 p.58, §2-34 p.60 |
| Bit encoding and timing | `techref` §5-48 p.384 and §5-49 p.385 figure; BIOS `WRITE_BIT` 10774–10810 |
| BIOS entry point and API | `techref` §5-47 p.383; BIOS `CASSETTE_IO` 10359–10367 |
| Block layout (leader/sync/data/CRC) | `techref` §5-50 p.386 figure + §5-51 p.387 table |
| CRC algorithm | `techref` §5-51 p.387; BIOS `CRC_GEN` 10812–10836 |
| Read algorithm | `techref` §5-49–§5-50 pp.385–386; BIOS `READ_BLOCK` 10415–10560 |
| Write algorithm | `techref` §5-48–§5-50 pp.384–386; BIOS `WRITE_BLOCK` 10665–10745 |
| Power-on wrap/self-test | BIOS 1667–1738 |
| Route cassette audio to the speaker/audio out | `techref` §2-39 p.65; §2-87–§2-89 pp.113–115 |
| BASIC `SAVE`/`LOAD` to cassette | `basic` p.325 / p.184; `handbook` p.90 |
| On-tape BASIC header (`A5h`, name, type, size, seg, offset) | **not in the corpus**; `cassette-io-report.md` §9.2 |
| BASIC motor control | `basic` p.210 (`MOTOR`) |
| BASIC port read/write | `basic` p.146 (`INP`), p.251 (`OUT`) |
| BASIC file I/O on `CAS1:` | `basic` p.239–240 (`OPEN`), p.150 (`INPUT#`), p.394 (`WRITE#`) |
| Gate-level schematic | `techref` Appendix B, pp.501–517 (images, not text-indexed) |

---

## 1. Tech Reference — hardware and electrical

| § / page | Kind | What is there | Relevance |
|---|---|---|---|
| §2-29 p.55 | table | I/O map: 8253-5 at 40–47h, 8255-5 at 60–67h | Locate timer 2 (`42h/43h`) and PPI ports (`61h/62h`) |
| §2-30 p.56 | table | 8255 bit assignments for ports A/B/C | Master bit map behind the cassette bits |
| §2-32 p.58 | table | Port B: PB3 = cassette motor off, PB4 = disable beeper + motor relay | The two bits that gate the relay |
| §2-34 p.60 | table | Port C: PC4 = cassette data in, PC5 = timer 2 output | The input bit and the timer tap |
| §2-39 p.65 | body | Cassette interface overview: 8253 timer out, PC4 in, PB3/PB4 motor, wrap feature | Best single prose description of the circuit |
| §2-40 p.66 | 2 figures | Write path (74LS125, resistor network, mic level) and read path (LM358 op-amp, diode, earphone jack) | Component-level view of both directions |
| §2-41 p.67 | 2 figures | Motor-control block diagram (SN75475, relay coil, 74LS04) + connector table | Relay drive and pinout in one place |
| §2-85 p.111 | body + figure | Beeper path uses PB1 (timer 2 gate) and PB4 (disable); PB4 also gates the cassette motor relay | Disambiguates the shared port bits |
| §2-87 p.113 | body | Sound subsystem analog multiplexer | Cassette input can be monitored through audio |
| §2-88 p.114 | table | Sound-source select, PB5/PB6 | Selects cassette audio as a monitor source |
| §2-89 p.115 | figure | Sound block diagram | Shows where cassette audio enters the audio path |
| §2-9 p.35 | figure | System board block diagram | Cassette connector in context |
| §1-6 p.24 | figure | System block diagram (sheet 1) | Cassette connector in context |

## 2. Tech Reference — BIOS cassette logic (Section 5)

| § / page | Kind | What is there | Relevance |
|---|---|---|---|
| §5-47 p.383 | body + table | `INT 15h` cassette entry; AH=0/1/2/3; DS:BX, CX, DX conventions | The software contract for every operation |
| §5-48 p.384 | table | AH status codes: 00 none, 01 CRC, 02 no transitions, 04 no leader, 80 invalid command; carry on error | Decode BIOS return values |
| §5-48 p.384 | body | WRITE-BLOCK: 256-byte leader, sync bit, sync byte `16h`, 256-byte data blocks, CRC per block | Write-side framing |
| §5-48 p.384 | body | Bit periods: 1.0 ms for `1`, 0.5 ms for `0` | Encoding rate |
| §5-49 p.385 | body + figure | Timer 2 mode 3 square wave; half-bit/bit waveform figure | How the waveform is generated and sampled |
| §5-49 p.385 | body | READ-BLOCK: motor on, delay, leader search (all 1s) | Read-side acquisition |
| §5-50 p.386 | body | Sync-byte check (`16h`), CRC compare, interrupts disabled during read | Read-side validation and timing constraints |
| §5-50 p.386 | body + figure | Data Record Architecture; *Cassette Write-Block Format* figure | Visual block layout |
| §5-51 p.387 | table | Data Record Components: leader, sync bit, sync byte, data blocks, CRC | One-row-per-field summary |
| §5-51 p.387 | body | Error detection; CRC polynomial `G(x) = x^16 + x^12 + x^5 + 1` | CRC implementation detail |

## 3. Tech Reference — connector and cable

| § / page | Kind | What is there | Relevance |
|---|---|---|---|
| §3-91 p.257 | body + group | Adapter cable for cassette; recorder plug types (Belden style) | Physical cable option |
| §3-92 p.258 | 2 figures | System-end and recorder-end pin mapping (Aux/Ear/Remote) | Maps PCjr pins to recorder plugs |
| p.37–38 | tables | System-board connector key; letter `C` = Cassette | Locate the connector on the board |
| §2-41 p.67 | figure | Cassette connector specifications (A01–B04) | Authoritative pinout; cleaner OCR than §3-92 |

## 4. Tech Reference — supporting material

| § / page | Kind | What is there | Relevance |
|---|---|---|---|
| §2-9 p.35 | figure | System board block diagram | Cassette block in system context |
| §1-6 p.24 | figure | System block diagram | Same, higher level |
| Appendix B pp.501–517 | figures | System board logic diagrams, sheets 1–17 | Gate-level trace of cassette/audio/PPI circuitry; images only |
| Glossary pp.565–581 | body | Definitions: block-check character (p.567), CRC (p.569), baud (p.566), BIOS (p.566) | Terminology, not PCjr-specific detail |

## 5. ROM BIOS listing (`refs/ibm_pcjr-bios.lst`)

| Lines | Label / region | What is there | Relevance |
|---|---|---|---|
| 227–231 | cassette data area | `EDGE_CNT` (0067h), `CRC_REG` (0069h), `LAST_VAL` (006Bh) | RAM variables used by the routines |
| 457 | `CASS_ERR` | Start of the cassette error-message text | POST error text |
| 1667–1738 | POST cassette test | Motor-off wrap test; writes a bit, times the read; error 2300h / 23FFh | Concrete wrap-mode behavior and expected timing |
| 10359–10367 | `CASSETTE_IO` | `INT 15h` far entry; calls `W1` | BIOS entry point (`F000:F859`) |
| 10369–10393 | `W1` | AH decode: 0 motor on, 1 motor off, 2 read block, 3 write block; 80h invalid | Dispatch table in code |
| 10395–10405 | `MOTOR_ON` | Port B read-modify-write to close the relay | Exact PB bit manipulation |
| 10406–10414 | `MOTOR_OFF` | Port B read-modify-write to open the relay | Same, off direction |
| 10415–10560 | `READ_BLOCK` | Leader search (10439+), sync bit (10453), sync byte `16h` (10478–10479), 256-byte blocks and CRC (10499–10519), motor off (10554) | Full read algorithm |
| 10570–10618 | `READ_BYTE` | Reads 8 bits, each from two half-bit pulses | Bit-level read loop |
| 10630–10650 | `READ_HALF_BIT` | Timer/edge measurement | Half-bit timing primitive |
| 10665–10745 | `WRITE_BLOCK` | Timer mode 3 (10672), `BEGIN_OP` (10674), 1184 count (10675), 0800h leader (10677), sync `16h` (10688), CRC init (10701), CRC write (10719–10727), 32-bit trailer (10732), motor off (10742) | Full write algorithm |
| 10753–10772 | `WRITE_BYTE` | Shifts out 8 bits MSB-first, updates CRC | Byte-level write loop |
| 10774–10810 | `WRITE_BIT` | Timing comments (10782–10787); loads 1184 for `1`, 592 for `0` (10790–10793) | Exact timer counts per bit |
| 10812–10836 | `CRC_GEN` | CRC update per bit | CRC primitive |
| 10841–10850 | `BEGIN_OP` | Starts motor and delays | Read/write preamble |
| 11298 | vector table | `DW OFFSET CASSETTE_IO ; INTERRUPT 15H` | Confirms `INT 15h` binding |

Resolve any of these without line numbers:

```text
bios("INT 15H")        -> CASSETTE_IO  F000:F859  span 10359-10367
listing("READ_BLOCK")  -> 10415-10560
listing("WRITE_BLOCK") -> 10665-10745
```

## 6. BASIC Reference — cassette surface

| Page | Entry | What is there | Relevance |
|---|---|---|---|
| p.30–31 | `BLOAD` | Loads a memory image; Ctrl-Break note | Raw memory transfer from `CAS1:` |
| p.32–33 | `BSAVE` | Saves a memory image; p.33 note that `CAS1:` turns the motor on | Raw memory transfer to `CAS1:` |
| p.104 | `EOF` | End-of-file for sequential files | Cassette file termination |
| p.146 | `INP` | Reads a byte from an I/O port | Direct PPI/timer inspection |
| p.150 | `INPUT#` | Reads data from a sequential file/device | Cassette file input |
| p.182–183 | `LIST` | Lists program lines; examples use screen and printer | Program listing (not cassette-specific on this page) |
| p.184–186 | `LOAD` | Loads a program; p.185 default device and Ctrl-Break | Program load from tape |
| p.201–202 | `MERGE` | Merges ASCII program; p.202 `CAS1:` note | ASCII program merge from tape |
| p.210 | `MOTOR` | Turns cassette player on/off/toggle | Manual motor control |
| p.237–240 | `OPEN` | Opens a file/device; p.240 `CAS1:` default filename | Cassette file setup |
| p.251–252 | `OUT` | Writes a byte to an I/O port | Direct PPI/timer control |
| p.325–326 | `SAVE` | Saves a program; p.326 `,A` ASCII option | Program save to tape |
| p.394 | `WRITE#` | Writes to a sequential file | Cassette file output |

There is **no** dedicated cassette chapter in the BASIC Reference; cassette
appears only through the `CAS1:` device and the statements above.

## 6A. The on-tape container — resolved outside the corpus

The header that `SAVE "CAS1:NAME"` writes is **not** in the Technical
Reference, the BASIC Reference, or the BASIC Handbook. Do not spend another
search on it. The layout is in `cassette-io-report.md` §9.2.

Why the books miss it: the BIOS writes blocks, not files. `WRITE_BLOCK`
(BIOS 10665–10745) takes `CX` bytes from `DS:BX` and adds leader, sync, and
CRC; it never sees a filename. The filename, type byte, size, segment, and
offset sit in a 256-byte block that BASIC fills in before the call, so the
BIOS contract and the `SAVE` entry both stop short of it.

Where it is documented instead:

| Source | What it gives |
|---|---|
| *Just Solve the File Format Problem*, "IBM PC data cassette" | the field table, citing 5150 TR pp.5-106–5-107 |
| `github.com/ShreksHellraiser/ibm-cassette-maker` | a working implementation of the same bytes |
| `brutman.com/Cassette_Waveforms` | waveform-level walkthrough, 5150 and PCjr |

Proven on the 5150; **not** yet on the PCjr. Close it with a capture (§9.3 of
the report) or a ROM disassembly.

## 7. BASIC Handbook — Cassette BASIC and device names

| § / page | Kind | What is there | Relevance |
|---|---|---|---|
| §1-3–1-4 pp.16–17 | body + figure | Three BASIC versions; Cassette BASIC is the ROM version; cassette is its only storage | Establishes which BASIC is in ROM |
| §2-3 p.22 | body | How to start Cassette BASIC (no diskette, Ctrl-Alt-Del) | Boot path for cassette-only use |
| §3-35–3-36 pp.86–87 | body | Files, file numbers, cassette filename rules (≤8 chars, no colons) | Naming files on tape |
| §3-38 p.89 | body | Device-name syntax | How `CAS1:` is formed |
| §3-39 p.90 | group | Device table: `CAS1:` = cassette tape player, input and output, all versions | Canonical device-name entry (OCR prints `CASI:`) |
| §3-40 p.91 | body | Device names end with a colon | Syntax detail |
| §3-44 p.95 | group | Device-name restrictions | Edge cases |
| §3-1–3-2 pp.52–53 | table | Chapter 3 contents | Fast route to file/device sections |

## 8. Probably not your cassette (false friends)

These keywords retrieve confidently but point elsewhere:

| Term | Actually about |
|---|---|
| "baud", "1500 baud", "baud rate generator" | 8250 serial port, §2-132–2-133 pp.158–159 |
| "bit cell", "biphase" | Keyboard serial link, §2-103 p.129 |
| "frequency shift", "MFM" | Sound generator / diskette encoding |
| "motor", "motor start", "drive select" in §3-15/§3-19/§3-22 | Diskette drive |
| "Data Transfer Rate 1000 cps" §3-112 p.278 | Parallel interface |
| "voltage interface is a serial interface" §2-129 p.155 | Serial/voltage interface option |
| `CSAVE` / `CLOAD` | Commodore BASIC names; not IBM BASIC. IBM uses `SAVE`/`LOAD` with `CAS1:` |
| `CAS` | Column address strobe in the glossary, not cassette |
| `055H` / `0AAH` / `0CBH` header table, §2-112 p.138 | **Cartridge ROM header**, not the cassette header. It reuses the same `0FFH`/`0FEH` protected-BASIC idea, so it looks like a near-miss. |

## 9. Maybe — OCR and retrieval anomalies

1. **`glossary=True` is not a parameter.** The RAG server has no glossary
   switch; extra keys are silently ignored. The working equivalent is
   `anchor_prefix: "Glossary"` (or read pp.565–581 directly).
2. **`doc: "bios"` returns zero hits** for every cassette query. The BIOS
   listing is outside the RAG index; use `bios`/`listing`.
3. **`listing("cassette")`, `listing("motor")`, `listing("INT 15H")` return
   empty.** `listing` expects a label, a `start-end` range, or a line number.
4. **`CSAVE` / `CLOAD` are absent** from both BASIC books. Searches return
   `CS`/`CLS`/`CHDIR` noise. Do not infer a missing IBM command.
5. **§3-92 p.258 is badly OCR'd** (pin table fragments). Prefer §2-41 p.67 for
   the system-end pinout; use §3-92 only for the recorder-plug mapping.
6. **§2-40 p.66 figures are OCR-garbled** ("0.S78Vt o", resistor values run
   together). The topology is legible; exact values need the PDF image.
7. **§5-47 p.383 table rows merge** in OCR: AH=0/1/2 share one cell. The BIOS
   `W1` decode (10369–10393) is the clean cross-check.
8. **`CAS1:` is OCR'd as `CASI:`** in the handbook device table (p.90). Search
   both spellings.
9. **No "cassette" entry in the glossary.** Only adjacent terms (BCC, CRC,
   baud) are defined.
10. **Appendix B logic diagrams are images.** Text search cannot find
    "cassette" on pp.501–517; scan the sheets with the 8255/8253/audio
    circuitry visually.
11. **The "wrap" feature is described only in prose** (§2-39 p.65) and
    exercised in the POST test (BIOS 1667–1738). There is no separate wrap
    section or timing table.
12. **No explicit cassette baud figure.** Only bit periods (1.0/0.5 ms) are
    stated. "1500 baud" hits are serial-port text.
13. **The 75 mV / 150 Ω write level appears only inside the §2-40 figure**,
    not in prose. It is OCR'd as "0.075V to 150 Ohm MIC Input".

## 10. Dead-end queries (don't re-run)

| Query | Result |
|---|---|
| `doc:"bios"` + `cassette` (and motor/read/write/sync/CRC/8253) | 0 hits |
| `listing("cassette" / "motor" / "INT 15H" / "CAS")` | 0 rows |
| `CSAVE`, `CLOAD` (any doc) | no relevant hits |
| `1500 baud` | serial port only |
| `frequency shift` | sound/diskette only |
| `bit cell` | keyboard/diskette only |
| `INT 15 cassette` | no direct hit; `BIOS cassette logic` works |
| `wrap cassette` | generic ranking; §2-39 is the only real hit |
| `cassette data rate` | no statement; block figure only |
| `75 mV`, `150 ohm` | figure OCR only, no prose spec |
| `glossary=True` | accepted but no behavioral change |
| `A5H`, `header block`, `file name field`, `program header`, `55 AA` (any doc) | no hit in the corpus. The on-tape header is a BASIC-layer convention; see `cassette-io-report.md` §9.2 |
| `cassette file format`, `first record`, `header record` | §5-50 p.386 "Data Record Architecture" is the **BIOS block** only — no filename, no `A5h` |

## 11. Search recipes that work

```text
search({queries:["BIOS cassette logic"], doc:"techref"})
search({queries:["AH Request Types"], doc:"techref"})
search({queries:["cassette motor"], doc:"techref"})
search({queries:["Cassette Connector Specifications"], doc:"techref"})
search({queries:["CAS1:"], doc:"basic"})
search({queries:["device name"], doc:"handbook"})
search({queries:["block","cyclic redundancy check"], anchor_prefix:"Glossary"})
bios({query:"INT 15H"})
listing({target:"READ_BLOCK"})
listing({target:"10665-10745"})
read({doc:"techref", page:65, after:2})
read({doc:"techref", anchor:"5-50"})
```

## 12. Chunk-id seeds

Useful when you want the exact record without another search:

```text
techref:000194:body    §2-39 p.65   cassette interface overview
techref:000198:figure  §2-40 p.66   read-hardware block diagram
techref:000199:figure  §2-40 p.66   write-hardware block diagram
techref:000201:figure  §2-41 p.67   motor-control block diagram
techref:000202:figure  §2-41 p.67   connector specifications
techref:000176:table   §2-32 p.58   PB3 / PB4 motor bits
techref:000179:table   §2-34 p.60   PC4 / PC5
techref:001569:table   §5-47 p.383  AH request types
techref:001570:table   §5-48 p.384  AH status codes
techref:001586:table   §5-51 p.387  data record components
techref:000522:table   §2-112 p.138 CARTRIDGE header — not cassette (near-miss)
techref:001064:figure  §3-92 p.258  recorder-end pin mapping
```
