# PCjr cassette I/O — engineering report

**Status:** research report plus one bench-built read front end (§10.1
R3a). Claims tagged [HW] have been observed on this lab's hardware; all
other quantitative claims are tagged as documented, code-derived,
derived arithmetic, inferred, or unverified. The bench appendix is a
plan, not a record of results.

**Scope:** how the IBM PCjr talks through its cassette connector (CAS1), in
enough electrical and software detail to attach a Raspberry Pi Zero W over
GPIO. The read direction (PCjr → Pi) is treated first; the write direction
(Pi → PCjr) is developed far enough to attempt one milestone: loading a
saved BASIC program.

**Non-goals and things this report does *not* claim:**

- Except for the read shifter tagged [HW] in §10.1, it does not claim any
  interface circuit has been tested.
- It does not claim the PCjr's on-tape CAS1/BASIC container has been confirmed on
  a PCjr. The header table in §9.2 is reconstructed from external sources and
  is proven on the IBM 5150, not on the PCjr; the `SAVE "name",A` record size
  byte and zeroed header fields are the parts confirmed on the PCjr (§9.2).
  The corpus documents the BIOS block transport but not the BASIC file header.
- It does not claim the exact wrap-switch topology. The manual describes the
  behaviour; the schematic shows the parts, but the contact mapping is not
  legible enough to assert.
- It does not claim the PCjr's boot-time PB4 state. The lab's empirical note
  and the BIOS listing disagree; both readings are presented and a direct
  measurement is specified.

---

## Confidence tags used throughout

| Tag | Meaning |
|---|---|
| **[DOC]** | Stated in a cited document (printed section + PDF page). |
| **[CODE]** | Visible directly in the pin-verified BIOS listing (`refs/ibm_pcjr-bios.lst`, line numbers). |
| **[DERIVED]** | Arithmetic from DOC/CODE values; the calculation is shown. |
| **[INFERRED]** | A conclusion from combining sources; the reasoning is shown and the claim is weaker than DOC/CODE. |
| **[EXT]** | Documented outside this corpus. The source is named and linked, but it is not a page of the three books. |
| **[HW]** | Observed on this lab's bench (built circuit or captured waveform); the claim identifies the circuit or capture. |
| **[UNVERIFIED]** | Not measured. Must be confirmed on the bench before being relied on. |

Citation forms:

- `TR §2-40 p.66` = *IBM PCjr Technical Reference* (Nov 1983), printed
  section 2-40, PDF page 66.
- `BIOS 10400–10404` = line range in `refs/ibm_pcjr-bios.lst`.
- `BR p.325` = *IBM PC BASIC Reference* (May 1984), PDF page 325.
- `BH p.87` = *IBM PC BASIC Handbook*, PDF page 87.
- `SCH B-11 / p.509` = Technical Reference Appendix B, system-board
  schematic sheet 9, printed page B-11, PDF page 509.

---

## 1. Executive summary

The PCjr cassette interface is a **software-timed direct-recording
interface**, not a modem and not an audio codec. The PCjr records a square
wave whose *period* carries the bit:

- a **1 bit** is a 1.0 ms period (500 µs high + 500 µs low);
- a **0 bit** is a 0.5 ms period (250 µs high + 250 µs low).

[DOC] TR §5-48 p.384, §5-49 p.385; [CODE] BIOS 10782–10787,
10790–10793. The period, not the absolute level, is the information. That
single fact makes the interface unusually easy for a modern microcontroller:
the Pi only has to measure or generate edges at a few hundred microseconds,
which is thousands of times slower than its timer resolution.

The signal chain is:

```text
WRITE (PCjr → recorder)
  8253 timer 2, mode 3  →  74LS125 gate  →  divider 3.9k/4.7k/1.2k/150
      →  B02 AUX DATA OUT   (0 … 0.678 V)
      →  A03 MIKE AUDIO OUT (0 … 0.075 V)

READ (recorder → PCjr)
  A02 CASS AUDIO IN  →  0.047 µF  →  18k  →  LM358 comparator
      (1 MΩ positive feedback, 18k to ground, +5 V / −6 V rails)
      →  18k R56  →  diode clamp  →  8255 PC4
```

[DOC] TR §2-40 p.66 (block diagrams), §2-39 p.65; [CODE] BIOS 10439–10441
(PC4 read), 10635–10636 (PC4 mask); [SCH] B-11/p.509 for the actual
component values (R29 3.9k, R30 4.7k, R31 1.2k, R32 150 Ω; R51 1 MΩ,
R53/R54/R55 18 kΩ, R56 18 kΩ, C31 0.047 µF).

The BIOS transport is a block record:

```text
leader (2048 one bits) | sync bit (0) | sync byte 16h |
  [ 256 data bytes | 2 CRC bytes ] × N | trailer (32 one bits)
```

[DOC] TR §5-48 p.384, §5-50 p.386, §5-51 p.387; [CODE] BIOS 10677–10689,
10701–10727, 10732–10736. The CRC is CRC-16-CCITT (polynomial
`x^16 + x^12 + x^5 + 1`), initial value `FFFFh`, transmitted as the one's
complement, MSB first. [DOC] TR §5-51 p.387; [CODE] BIOS 10701,
10720–10727, 10812–10836. The read routine's expected residue is `1D0Fh`
[CODE] BIOS 10519; [DERIVED] verified by calculation (see §5.6).

For a Pi interface, the important consequences are:

1. **Read side:** tap A03 (the lab's chosen primary node) or B02, compare
   the 0–0.075 V or 0–0.678 V square wave against a threshold, and timestamp
   the edges. A comparator is the natural front end; a direct GPIO will not
   work because 0.678 V is below the Pi's logic-high threshold.
2. **Write side:** generate a 0.5 ms / 1.0 ms square wave into A02, AC-
   coupled and attenuated to roughly 0.3–0.8 V peak. The PCjr's own LM358
   comparator does the slicing.
3. **The timing budget is not the risk.** The Pi Zero W with pigpio has
   microsecond resolution against 250 µs half-bits. The risks are analog
   level, ground noise, the BIOS's implicit preconditions (especially PB4),
   and the BASIC container (§9.2).
4. **The milestone should be capture-and-replay, not synthesis.** Capture a
   real `SAVE "CAS1:…"` from the PCjr, store the raw block bytes (or raw
   audio), and replay them. That exercises both directions and the CRC
   without having to construct a header that has never been checked against a
   PCjr.

---

## 2. The connector and what is actually on each pin

The cassette connector is an 8-contact keyed header at the rear of the
system board. [DOC] TR §2-41 p.67, figure *Cassette Connector
Specifications*; repeated at TR §3-92 p.258.

| Pin | Signal | Direction (relative to PCjr) | What it is |
|---|---|---|---|
| A01 | LOGIC GND | — | Signal ground. Use this as the Pi ground reference. |
| A02 | CASS AUDIO IN | input to PCjr | Recorder earphone output; drives the LM358 read stage. |
| A03 | MIKE AUDIO OUT | output from PCjr | Write signal at MIC level, nominal 0.075 V high. |
| A04 | MOTOR CONTROL | relay contact | One side of the dry relay contact. |
| B01 | KEY PLUG | — | Mechanical key. |
| B02 | AUX DATA OUT | output from PCjr | Write signal at AUX level, nominal 0.678 V high. |
| B03 | MOTOR CONTROL SW | relay contact | Other side of the dry relay contact. |
| B04 | SHIELD GND | — | Shield ground. Do not use as the signal return. |

[DOC] TR §2-41 p.67; [DOC] TR §3-92 p.258 for the recorder-end mapping.

### 2.1 The official adapter cable

The official cable maps the PCjr to three recorder plugs:

| Recorder plug | PCjr signal pin | PCjr ground pin |
|---|---|---|
| Aux (red) | B02 (AUX DATA OUT) | A01 |
| Ear (black) | A02 (CASS AUDIO IN) | A01 |
| Remote (gray) | A04 (MOTOR CONTROL) | B03 |

[DOC] TR §3-92 p.258, figure *Connector Specifications (Recorder End)*.

Two facts follow that matter for the Pi:

- **A03 is unused by the official cable.** The cable sends the PCjr's output
  to the recorder through B02 (AUX), not A03 (MIC). If a real recorder is
  attached and you also want a Pi tap, A03 is the pin that is electrically
  free.
- **B02 is the node the cable actually uses.** It is also the larger signal
  (0.678 V vs 0.075 V) and therefore the easier node for a comparator. The
  lab's decision to make A03 primary and B02 a cross-check is workable, but
  the electrical analysis in §10 recommends capturing both and letting the
  bench data decide.

[UNVERIFIED] The physical connector on this particular machine has not been
continuity-checked against the table in this report. Do that first, with the
power off, before attaching anything.

---

## 3. Electrical layer

### 3.1 Write path: timer 2 to the connector

The write path is a resistor divider driven by a three-state buffer. The
block diagram is at TR §2-40 p.66; the component values and topology are on
schematic sheet 9 (B-11, PDF p.509).

```text
+5 V
  │
 3.9k  R29
  │
  ├──────────────► 74LS125 (ZM13) output (pin 11)
  │                     input (pin 12) = GND
  │                     enable (pin 13) = timer-2 path via 74LS04
 4.7k  R30
  │
  ├──────────────► B02  AUX DATA OUT   (0.678 V high)
  │
 1.2k  R31
  │
  ├──────────────► A03  MIKE AUDIO OUT (0.075 V high)
  │
 150 Ω R32
  │
 GND
```

[DOC] TR §2-40 p.66 shows the same divider and the two level labels;
[SCH] B-11/p.509 shows R29/R30/R31/R32 and the 74LS125.

The 74LS125's data input is grounded. When the buffer is enabled it pulls
the top of the divider low; when it is disabled its output is high-Z and the
3.9 kΩ resistor pulls the top to +5 V. The result is a two-level square wave
at each tap. The timer-2 output drives the enable, so the square wave period
equals the timer period. The block diagram draws the timer directly into the
gate; the schematic inserts a 74LS04 inverter. The inverter changes the
polarity, not the period, and polarity is irrelevant to the BIOS decoder
(§5.4).

**Levels.** With the buffer disabled (high-Z), the divider is
`3.9k + 4.7k + 1.2k + 150 = 9.95 kΩ`:

- `B02 = 5 V × (1.2k + 150) / 9.95k = 0.678 V`
- `A03 = 5 V × 150 / 9.95k = 0.0754 V`

[DERIVED] from the schematic values; both agree with the printed labels
“0.678 V to AUX Input” and “0.075 V to MIC Input” on TR §2-40 p.66. With the
buffer enabled (output low, `VOL` roughly 0.2–0.4 V), the taps fall to a few
tens of millivolts at B02 and a few millivolts at A03. [DERIVED] The exact
low level depends on the LS125's `VOL` and is not specified in the manual;
measure it.

**Source impedance.** Looking back into the tap with the buffer disabled:

- B02: `1.35k ∥ (3.9k + 4.7k) = 1.16 kΩ` [DERIVED]
- A03: `150 ∥ (3.9k + 4.7k + 1.2k) = 148 Ω` [DERIVED]

The schematic also places a 0.01 µF capacitor from each tap to ground
(C7 on B02, C24 on A03) [SCH] B-11/p.509. Those capacitors were not drawn on
the block diagram. Their effect is an RC low-pass:

- B02: `τ = 1.16k × 0.01µ = 11.6 µs`; 10–90% rise ≈ 25 µs. [DERIVED]
- A03: `τ = 148 × 0.01µ = 1.48 µs`; 10–90% rise ≈ 3.3 µs. [DERIVED]

Both edges are fast compared with the 250 µs half-bit, so the capacitor does
not change the decoding. It does mean the tap is not a perfect voltage
source; a comparator with a high input impedance is the right load.

**What the Pi sees.** A unipolar square wave between roughly 0 V and
0.678 V (B02) or 0.075 V (A03). It is ground-referenced to A01. It is not
5 V logic, and it is not symmetric around ground. The Pi's GPIO is 3.3 V
CMOS, so 0.678 V is safe to touch but will read as a logic low; direct
connection cannot work. This is the single most important electrical fact
for the read side.

### 3.2 Read path: connector to PC4

The read path is an AC-coupled comparator with hysteresis. The block diagram
is at TR §2-40 p.66; the component-level circuit is on schematic sheet 9
(B-11, PDF p.509).

```text
A02 CASS AUDIO IN
  │
 0.047 µF  C31
  │
 18k  R54
  │
  ├──────────────► LM358 pin 2 (−)
  │                   │
 18k  R53              │
  │                   │
 GND                  │
                      │
                 LM358 pin 1 (out) ──► 18k R56 ──► diode clamp ──► 8255 PC4
                      │                              (cathode at node,
                      │                               anode at GND)
                      └── 1 MΩ R51 ──► pin 3 (+)
                                          │
                                        18k R55
                                          │
                                         GND
```

[DOC] TR §2-40 p.66 shows the 0.047 µF / 18k input, the LM358, the 1 MΩ
feedback, the 18k output resistor and the silicon diode clamp; [SCH]
B-11/p.509 gives the actual designations and values: C31 0.047 µF,
R54 18 kΩ, R53 18 kΩ, R51 1 MΩ, R55 18 kΩ, LM358 (ZM26) on +5 V / −6 V
rails.

**Topology.** The cassette signal is AC-coupled by C31 and attenuated 2:1
by R54/R53 before the inverting input (pin 2). The non-inverting input
(pin 3) sits at ground through R55 and receives positive feedback from the
output through R51. That is a Schmitt-trigger comparator: the 1 MΩ/18 kΩ
divider sets the hysteresis, and the input crossing point is near 0 V.

**Hysteresis.** The LM358 runs on asymmetric rails (+5 V / −6 V per the
schematic), so its output swing is not symmetric and the hysteresis is not a
single number. With a 1 MΩ/18 kΩ divider, the shift at pin 3 is
`V_swing × 18k / (1M + 18k) = V_swing × 0.0177`:

| Assumed output swing | Shift at pin 3 | Referred to A02 (2:1) |
|---|---|---|
| 0 … +3.5 V (≈3.5 V) | ≈ 62 mV | ≈ 124 mV |
| +3.5 … −4.5 V (≈8 V) | ≈ 140 mV | ≈ 280 mV |

[DERIVED] The first row is the conservative “output never goes negative”
case; the second is closer to what an LM358 on a −6 V rail actually does,
because its output can swing to roughly 1.5 V above the negative rail. The
real value depends on the LM358's output saturation, its input offset, and
the source impedance. Measure the transfer characteristic (sweep A02 slowly
and watch PC4) before choosing a drive amplitude. The qualitative point —
the stage has hysteresis and produces clean edges from a noisy signal — is
what matters; the numeric value is a range until measured. [UNVERIFIED]

**The “18 Ohm” discrepancy.** The block diagram labels the resistor from the
non-inverting input to ground as “18 Ohm”; the schematic shows R55 as
**18 kΩ**. The block diagram is a simplified drawing and the scan is easy to
misread. Use 18 kΩ. [INFERRED] from the schematic part value; the block
diagram's “18 Ohm” is treated as a typo, but this is a discrepancy worth
recording.

**Output clamp.** The op-amp output goes through R56 (18 kΩ) to the
“Cassette Data In” node (PC4). A silicon diode from ground (anode) to that
node (cathode) clamps negative excursions at about −0.4 V. The positive
side is limited by the LM358's +5 V rail to about +3.5 V. The 8255 PC4 input
therefore sees roughly −0.4 V to +3.5 V, which is within the 8255's absolute
maximum and TTL-compatible. [DOC] TR §2-40 p.66; [DERIVED] for the clamp
voltages.

**Input impedance and high-pass.** At A02, the AC input impedance is
`R54 + R53 = 36 kΩ` (the op-amp input is high impedance). With C31 =
0.047 µF, the high-pass corner is

`f = 1 / (2π × 36k × 0.047µ) = 94 Hz`. [DERIVED]

The lowest fundamental in the cassette signal is 1 kHz (a 1 bit), so the
high-pass does not remove the data; it does differentiate the square wave
slightly, which the comparator tolerates.

**What the Pi must drive.** A02 expects a recorder's earphone output: an AC
signal, roughly a few hundred millivolts to about 1 V, biased at 0 V by
R53. It is not a 5 V logic input. The Pi's 3.3 V GPIO must be AC-coupled and
attenuated; see §10.

### 3.3 Motor control, relay, and wrap

The motor is switched by a dry relay contact across A04 and B03. The relay
coil is driven by a 74LS04-inverter / peripheral-driver pair, and it
energizes only when **PB3 = 0 and PB4 = 0**. [DOC] TR §2-32 p.58, §2-41
p.67; [DOC] TR §2-39 p.65 (“Bit PB4 … must be ‘low’ when the motor is to be
turned on”). The schematic is [SCH] B-11/p.509.

The driver part number is disputed in the corpus: the prose on TR §2-39
p.65 says “7547”, the block diagram on TR §2-41 p.67 is OCR'd as “SN75475”,
and the schematic on B-11 is marked “75477”. `facts.md` records the prose /
block-diagram conflict as `cassette_driver_part_conflict`. Use the
schematic's **75477** as the working identification, but treat the part
number as unresolved. [INFERRED]

The lab's own relay test is recorded in `facts.md` (`relay_pb4_toggles`,
`pb3_relay_gate`): PB4 alone toggles the relay audibly with PB3 held at 0;
a separate test found PB3 also opens the relay with PB4 held at 0, but that
result is marked `failed_to_disprove` (survived one disproof attempt) and is
explicitly “NOT empirical, NOT manual-verified.”

**Wrap.** When the motor control is off, the interface connects the write
output back to the read input, so PC4 sees the timer-2 waveform. [DOC] TR
§2-39 p.65 (“The cassette interface has a wrap feature which connects the
output to the input when the motor control is ‘off’”); [DOC] TR §2-34 p.60
(“If the cassette-motor relay is ‘off’, this pin will contain the same data
as the 8253-5 timer 2 output”). The POST test exercises exactly this: it
turns the motor off, runs timer 2 at count 1234, and reads PC4
[CODE] BIOS 1677–1709. The exact switch element is not shown on the block
diagrams; the schematic shows the relay and the surrounding gates, but the
contact mapping is not legible enough to assert. [UNVERIFIED] Treat the wrap
as “documented behaviour, unspecified topology” and confirm with the POST
test rather than by tracing the schematic.

**PB4 precondition — a real gotcha.** `MOTOR_ON` clears **only PB3**
[CODE] BIOS 10400–10404. It does not clear PB4. `WRITE_BLOCK` clears PB1
and sets PB0 but does not touch PB4 [CODE] BIOS 10668–10671. Therefore the
BIOS cassette routines assume the caller has left PB4 = 0. Nothing in the
cassette code enforces it. If a program sets PB4 = 1 (for example, to
disable the internal beeper) and then calls `INT 15h` AH=2 or AH=3, the
relay will not close and the operation will fail or time out.

The boot state is disputed:

- The BIOS POST writes `0Dh` to port B at [CODE] BIOS 607–608:
  `0000 1101b`, i.e. **PB3 = 1, PB4 = 0, PB2 = 1, PB0 = 1**. The cassette
  POST test later restores that saved value at [CODE] BIOS 1728–1729.
- The lab's empirical cold-boot note in `facts.md` (`relay_pb4_toggles`)
  says `OUT 97,20` produced no click and `OUT 97,4` clicked, and concludes
  “BIOS leaves PB4=1 at boot.” That observation is equally explained by
  **PB3 = 1, PB4 = 0**: `OUT 97,20` (decimal 20 = `14h` = `0001 0100b`)
  clears PB3 and sets PB4 (net: still de-energized, no click), then
  `OUT 97,4` (decimal 4 = `04h` = `0000 0100b`) clears PB4 (energize,
  click).

The two readings cannot be distinguished without reading port 61h. Do that
at boot (`PRINT INP(97)` in BASIC) and record the byte. [UNVERIFIED] Until
then, treat “PB4 = 0 at boot” as the code-derived expectation and “PB4 = 1”
as the lab note's alternative, not as a settled fact.

### 3.4 Port bits that matter

| Bit | Port | Role | Source |
|---|---|---|---|
| PB0 | 61h | Timer 2 gate (speaker/beeper path). Set by `WRITE_BLOCK`. | TR §2-30 p.56; BIOS 10670 |
| PB1 | 61h | Speaker data; cleared by `WRITE_BLOCK` to silence the beeper. | TR §2-30 p.56; BIOS 10668–10669 |
| PB3 | 61h | Cassette motor off when 1; motor on when 0 (with PB4 = 0). | TR §2-32 p.58; BIOS 10400–10404 |
| PB4 | 61h | Disables internal beeper and cassette motor relay when 1; must be 0 for the relay. | TR §2-32 p.58; BIOS 10400–10404 (does not touch it) |
| PC4 | 62h | Cassette data in (shaped read signal). | TR §2-34 p.60; BIOS 10439–10441 |
| PC5 | 62h | Timer channel 2 output (test point, not the cassette input). | TR §2-34 p.60 |

The 8255 is at I/O addresses 60–67h and the 8253 at 40–47h
[DOC] TR §2-29 p.55. In BASIC, `INP(97)` reads port 61h and `OUT 97,v`
writes it; `INP(98)` reads port 62h. [DOC] BR p.146 (`INP`), p.251 (`OUT`).

---

## 4. Signal encoding and timing

### 4.1 The timer

Timer 2 is an 8253 channel programmed to **mode 3** (square wave) with
binary counting. [DOC] TR §5-49 p.385; [CODE] BIOS 10672–10673 (`B6h` to
the timer control port). In mode 3 the output period is the count divided
by the input clock:

`T = count / f_clk`.

The manual gives the timer clock as 1.19 MHz in one place [DOC] TR §2-85
p.111 and 1.1925 MHz in another [DOC] TR §2-35 p.61. The derivations below
use 1.1925 MHz; the 0.2% difference is irrelevant to the tolerances.

The BIOS uses two counts:

| Bit | Count | Period | Half-period |
|---|---|---|---|
| 1 | 1184 | `1184 / 1.1925e6 = 992.9 µs` | 496.4 µs |
| 0 | 592 | `592 / 1.1925e6 = 496.4 µs` | 248.2 µs |

[CODE] BIOS 10790–10793; [DERIVED] arithmetic. The manual rounds these to
1.0 ms and 0.5 ms [DOC] TR §5-48 p.384, and the timing chart on TR §5-49
p.385 shows 500/500 µs and 250/250 µs. The chart and the code agree.

### 4.2 Why the read threshold is 1776

`READ_BYTE` measures two consecutive half-bit intervals and adds them
[CODE] BIOS 10580–10590. The sum is one full period. It compares the sum
with `06F0h` = 1776 [CODE] BIOS 10590.

- a 0 bit: `2 × 592 = 1184` counts
- a 1 bit: `2 × 1184 = 2368` counts
- midpoint: `(1184 + 2368) / 2 = 1776` counts

[DERIVED] The comparison is exactly the midpoint between the two legal
periods. In time, 1776 timer-1 counts = 744.6 µs (timer 1 counts at
twice the 1.1925 MHz clock; see §4.3). That is the decoder's decision
boundary; it is not a tight tolerance, which is why a recorder with a few
percent of speed error still works.

### 4.3 The timer-1 measurement and the factor of two

`READ_HALF_BIT` does not use timer 2. It latches **timer 1** and subtracts
successive latches to measure the time between edges [CODE] BIOS
10640–10648. Timer 1 is in **mode 3** during cassette operations, so the
counter is decremented by **2 per clock** and a latch-to-latch difference is
twice the elapsed clock count.

The mode-3 state is set up before the cassette code runs and restored after
the routines that borrow timer 1:

- POST initializes timer 1 to mode 3 with count `FFFFh` [CODE] BIOS
  928–930.
- The POST video test temporarily switches it to mode 0 [CODE] BIOS
  1169–1174, then the boot code restores mode 3 with count 0 [CODE] BIOS
  1332–1338.
- The diskette code temporarily switches it to mode 0 [CODE] BIOS
  8339–8348; the `ENABLE` routine restores mode 3 with count `FFFFh`
  [CODE] BIOS 7900–7909.

The cassette routines themselves never reprogram timer 1; they only latch
it. A cassette call made in the middle of a diskette transfer would see the
wrong mode, but that is not a normal call sequence.

That is why a 496.4 µs half-bit reads as about 1184 counts:

`496.4 µs × 1.1925 MHz × 2 = 1184 counts`. [DERIVED]

The factor of two is not stated in the PCjr manual; it is standard 8253
mode-3 behaviour. The POST test confirms it independently (§5.7). [INFERRED]
Treat the factor as established by the POST arithmetic and the
`READ_BYTE` threshold, and confirm it on the bench by latching timer 1
across a known interval.

### 4.4 The block record

```text
motor on
  leader: 2048 one bits (256 bytes of FFh)      ≈ 2.048 s
  sync bit: one 0 bit                            ≈ 0.5 ms
  sync byte: 16h, MSB first                      ≈ 5.5 ms
  for each 256-byte data block:
      256 data bytes, MSB first
      2 CRC bytes: one's complement of CRC, MSB first
  trailer: 32 one bits (4 bytes of FFh)          ≈ 32 ms
motor off
```

[DOC] TR §5-48 p.384 (leader, sync bit, sync byte `16h`, 256-byte blocks,
CRC per block); [DOC] TR §5-50 p.386 (block figure); [DOC] TR §5-51 p.387
(component table); [CODE] BIOS 10677 (`0800h` = 2048 leader bits),
10685 (sync bit 0), 10688 (sync byte `16h`), 10701–10727 (CRC), 10732
(`32` trailer bits), 10742 (motor off).

Two details that are easy to get wrong:

- **The leader is 2048 bits, not 256 bits.** The manual says “256 bytes of
  all 1's”; the code loads `0800h` = 2048 into CX and writes one bit per
  loop [CODE] BIOS 10677–10682. 2048 bits at 1 ms = 2.048 s.
- **The last data block is padded.** If the requested byte count is not a
  multiple of 256, the write routine keeps writing the last byte until the
  block is full [DOC] TR §5-49 p.385; [CODE] BIOS 10704–10712. The reader
  therefore always sees whole 256-byte blocks and must use the requested
  count (CX) to know how many bytes are real.

### 4.5 CRC

The CRC is CRC-16-CCITT:

- polynomial `G(x) = x^16 + x^12 + x^5 + 1` [DOC] TR §5-51 p.387;
- initial value `FFFFh` [CODE] BIOS 10701, 10499;
- data shifted in MSB first [CODE] BIOS 10756–10766;
- the write routine transmits the **one's complement** of the register,
  MSB first [CODE] BIOS 10720–10727;
- the read routine feeds the two received CRC bytes through the same
  routine and compares the residue with `1D0Fh` [CODE] BIOS 10516–10519.

[DERIVED] For a block of data `D`, let `C = CRC(D)` with init `FFFFh`. The
transmitted value is `~C`. Feeding `~C` through the same bit-serial routine
leaves the standard residue `1D0Fh`. A Python check over `bytes(range(256))`
gave `CRC = 3FBDh`, transmitted `C042h`, residue `1D0Fh`, matching the BIOS
constant. This is a derivation, not a manual statement; it is strong because
it reproduces the exact constant in the code.

The CRC is computed over the **data bytes only**, not over the leader, the
sync bit, or the sync byte. The sync byte is checked separately against
`16h` [CODE] BIOS 10478–10480.

---

## 5. The BIOS software contract

### 5.1 Entry point and dispatch

`INT 15h` vectors to `CASSETTE_IO` at `F000:F859` [CODE] BIOS 11298,
10359. The entry pushes DS, calls `W1`, and returns with `RET 2`
[CODE] BIOS 10359–10367. `W1` decodes AH:

| AH | Function | Code |
|---|---|---|
| 0 | motor on | 10381–10382 |
| 1 | motor off | 10383–10384 |
| 2 | read block | 10385–10386 |
| 3 | write block | 10387–10389 |
| other | AH = 80h, CF = 1 | 10390–10393 |

[DOC] TR §5-47 p.383; [CODE] BIOS 10368–10394.

**Register contract** [DOC] TR §5-47 p.383; [CODE] BIOS 10332–10356:

- AH=2: `ES:BX` = buffer, `CX` = bytes requested. On return `DX` = bytes
  actually read, `BX` advanced, `AH` = status, CF set on error.
- AH=3: `ES:BX` = buffer, `CX` = bytes to write. On return `CX` = 0,
  `AH` = status. The write routine reports no errors; it returns AX = 0
  [CODE] BIOS 10743–10744.
- AH=0/1: no buffer; `AH` returns 0.

**Status codes** [DOC] TR §5-48 p.384; [CODE] BIOS 10344–10347,
10526–10550:

| AH | Meaning |
|---|---|
| 00h | no error |
| 01h | CRC error |
| 02h | no data transitions (timeout during a byte) |
| 04h | no leader found (timeout during leader search) |
| 80h | invalid command |

### 5.2 `MOTOR_ON` and `MOTOR_OFF`

`MOTOR_ON` reads port B, clears PB3, writes it back, and clears AH
[CODE] BIOS 10400–10404. `MOTOR_OFF` reads port B, sets PB3, and jumps to
the same write/return path [CODE] BIOS 10411–10413. Neither touches PB4.
The relay therefore depends on the caller's PB4 state (§3.3).

### 5.3 `WRITE_BLOCK` in prose

Entry: `ES:BX` buffer, `CX` bytes [CODE] BIOS 10665–10667.

1. **Silence the beeper and gate timer 2.** Read port B, clear PB1, set PB0,
   write back [CODE] BIOS 10668–10671. This does not touch PB3/PB4.
2. **Program timer 2.** Write `B6h` to the timer control port: channel 2,
   LSB then MSB, mode 3, binary [CODE] BIOS 10672–10673.
3. **Start the motor and wait.** `BEGIN_OP` calls `MOTOR_ON` and runs a
   delay of `BL = 42h` outer loops × `CX = 700h` inner loops, described in
   the listing as “approximately 1/2 second” [CODE] BIOS 10674, 10841–10850.
4. **Set the nominal 1-bit period.** Load AX = 1184 and call the timer-load
   helper [CODE] BIOS 10675–10676.
5. **Write the leader.** CX = `0800h` (2048 bits); each iteration sets
   carry (a 1 bit) and calls `WRITE_BIT` [CODE] BIOS 10677–10682.
6. **Disable interrupts and write the sync bit.** `CLI`, clear carry (a 0
   bit), call `WRITE_BIT` [CODE] BIOS 10683–10685. The manual says all 8259
   interrupts are disabled during write operations [DOC] TR §5-49 p.385.
7. **Write the sync byte.** AL = `16h`, call `WRITE_BYTE`
   [CODE] BIOS 10688–10689.
8. **For each 256-byte block:** initialize CRC to `FFFFh`, fetch bytes from
   `ES:[BX]`, call `WRITE_BYTE`, advance BX and decrement CX unless CX is
   already zero, loop 256 times [CODE] BIOS 10700–10712.
9. **Write the CRC.** Load the CRC register, complement it, write the high
   byte first, then the low byte [CODE] BIOS 10720–10727.
10. **Repeat** until CX = 0 [CODE] BIOS 10728–10729.
11. **Re-enable interrupts and write the trailer.** `STI`, CX = 32, write
    32 one bits [CODE] BIOS 10731–10736.
12. **Turn timer 2 off and stop the motor.** Write `B0h` (channel 2, mode
    0), load count 1, call `MOTOR_OFF`, return AX = 0
    [CODE] BIOS 10738–10744.

The write routine's comments say “TWO EDGES ARE WRITTEN PER BIT”
[CODE] BIOS 10759, 10782. That is the key to the encoding: the timer
square wave supplies both edges, and the *interval between edges* is the
half-bit.

### 5.4 `READ_BLOCK` in prose

Entry: `ES:BX` buffer, `CX` bytes [CODE] BIOS 10415–10432.

1. **Save registers and set retries.** SI = 7 leader-search retries
   [CODE] BIOS 10433–10436.
2. **Start the motor and wait.** `BEGIN_OP` [CODE] BIOS 10437.
3. **Leader search.** Read PC4, mask bit 4, store in `LAST_VAL`
   [CODE] BIOS 10439–10441. Set DX = 16250 [CODE] BIOS 10442. Loop: check
   the break flag, decrement DX, call `READ_HALF_BIT`; if the call times out
   (no edge), loop; if DX reaches zero, jump to the “no data” exit
   [CODE] BIOS 10443–10448. Note that DX is decremented only on the timeout
   path, so it is a budget of failed edge-waits, not a count of transitions;
   the listing's own comment (“# OF TRANSITIONS TO LOOK FOR”) is loose.
4. **Confirm the leader.** Once an edge is found, set DX = `0378h` (888) and
   CX = `0200h` (512). Loop over half-bits: if no transition, restart the
   leader search; compare the pulse width with DX; if the width is too
   short (a 0 bit), restart; count 512 half-bits of 1s [CODE] BIOS
   10451–10473. 512 half-bits = 256 one bits.
5. **Sync.** Skip the other half of the sync bit, read the sync byte, compare
   with `16h`; if it does not match, retry the leader search
   [CODE] BIOS 10477–10480, 10541–10544.
6. **Data blocks.** For each block: CRC = `FFFFh`, DX = 256; loop reading
   bytes. If `READ_BYTE` returns carry (no transitions), exit with AH=2. If
   CX is not zero, store the byte at `ES:[BX]`, increment BX, decrement CX.
   After 256 bytes, read the two CRC bytes and compare the CRC register with
   `1D0Fh`; on mismatch, AH=1 and exit; otherwise, if CX is not zero, read
   another block [CODE] BIOS 10497–10524.
7. **Trailer and motor off.** If there was no error, read one trailer byte;
   then `STI`, `MOTOR_OFF`, restore the return code, set carry if AH > 0,
   return [CODE] BIOS 10531–10559.

The leader-search constants are worth reading carefully:

- DX = 16250 is the budget of timed-out edge-waits before the leader search
  gives up [CODE] BIOS 10442, 10445–10448. Each failed wait is up to 100
  polls of port C, so the total is seconds long — consistent with “wait for
  the tape to reach the leader.”
- DX = `0378h` = 888 and CX = `0200h` = 512 are the width and count used to
  confirm 256 one bits [CODE] BIOS 10451–10452. The manual describes this
  as “must detect all 1 bits for approximately 1/4 of the leader length”
  [DOC] TR §5-49 p.385.

### 5.5 `READ_BYTE` and `READ_HALF_BIT`

`READ_BYTE` reads 8 bits MSB first [CODE] BIOS 10570–10618:

- CL = 8.
- For each bit: save CX, call `READ_HALF_BIT` (first half), if CX=0 it is a
  timeout; save BX (the first half's width), call `READ_HALF_BIT` again
  (second half), if CX=0 timeout; pop the first width into AX, add to BX
  (the sum is the full period); compare with `06F0h`; complement carry so
  carry = 1 for a one bit; rotate carry into CH; call `CRC_GEN`; decrement
  CL and loop.
- After 8 bits, AL = CH; clear carry; return. On timeout, set carry and
  return.

`READ_HALF_BIT` [CODE] BIOS 10630–10650:

- CX = 100 (the no-edge timeout).
- AH = `LAST_VAL` (the last PC4 bit 4 value).
- Loop: read port C, mask bit 4, compare with AH; `LOOPE` until it changes
  or CX reaches zero.
- Store the new value in `LAST_VAL`.
- Latch timer 1: write `40h` to the timer control port, read the low byte
  and high byte of channel 1, combine into AX.
- BX = `EDGE_CNT` (the previous latch); subtract AX; store AX in
  `EDGE_CNT`; return BX = the half-bit width.

The timeout is a software loop, not a hardware timer. Its duration depends
on the CPU clock and the 8255's I/O wait states; the listing does not state
it. It must be longer than a legal 500 µs half-bit, or the decoder could not
work at all, and it is the mechanism behind the AH=2 “no data transitions”
error. [INFERRED] Time a real timeout on the bench if the Pi ever has to
emulate the error path.

### 5.6 `CRC_GEN`

[CODE] BIOS 10812–10836. The routine assumes the data bit is in carry and
updates `CRC_REG`:

```text
AX = CRC_REG
RCR AX,1        ; rotate right through carry
RCL AX,1        ; rotate left through carry
CLC
if overflow (carry XOR old MSB):
    AX ^= 0810h
    STC
RCL AX,1        ; shift the data bit in
CRC_REG = AX
```

This is the bit-serial form of CRC-16-CCITT with the data bit shifted into
the low end. The `0810h` constant is `1021h` shifted right one bit, matching
the rotate sequence; it is not a different polynomial. [DERIVED] The residue
check in §4.5 confirms the implementation.

### 5.7 The POST wrap test

[CODE] BIOS 1667–1738. This is the only place the BIOS tests the cassette
data path without a recorder, and it is a useful independent check of the
timing model.

1. Motor off (wrap mode): read port B, OR `09h` (set PB3 and PB0), write
   back [CODE] BIOS 1679–1681.
2. Disable timer interrupts [CODE] BIOS 1683–1685.
3. Timer 2 mode 3, count **1234** [CODE] BIOS 1686–1691.
4. Read PC4 into `LAST_VAL`, then call `READ_HALF_BIT` twice to set up, then
   call it again and add the two measured half-bit widths
   [CODE] BIOS 1695–1705.
5. Compare the sum with `0A9Ah` (2714) and `08ADh` (2221)
   [CODE] BIOS 1706–1709. Nominal is `2 × 1234 = 2468`; the limits are
   ±10% [CODE] BIOS 1675–1676.
6. If out of range, error `2300h` (“data path error”); if in service mode,
   additionally energize the relay and verify that `READ_HALF_BIT` times out
   (the wrap is disconnected), otherwise error `23FFh` (“relay failed to
   pick”) [CODE] BIOS 1717–1735.

The nominal arithmetic is a clean confirmation of the timer model:

- timer 2 count 1234 → period `1234 / 1.1925e6 = 1.0348 ms`;
- two half-bit intervals = one period = 1.0348 ms;
- timer 1 counts at 2× the clock, so 1.0348 ms → `1.0348e-3 × 2 × 1.1925e6
  = 2468` counts. [DERIVED]

The POST test therefore independently confirms both the timer-2 period
formula and the timer-1 factor of two. If the Pi later measures a different
count for a known period, suspect the clock source or the timer mode before
suspecting the code.

---

## 6. Timing budget for the Pi

### 6.1 What the Pi has to resolve

| Quantity | Value | Source |
|---|---|---|
| 1-bit period | 992.9 µs (nominal 1.0 ms) | [CODE] 10790; [DERIVED] |
| 0-bit period | 496.4 µs (nominal 0.5 ms) | [CODE] 10793; [DERIVED] |
| Half-bit difference | 248.2 µs | [DERIVED] |
| BIOS decision boundary (two halves) | 744.6 µs / 1776 timer-1 counts | [CODE] 10590; [DERIVED] |
| POST tolerance | ±10% around 1.0348 ms | [CODE] 1675–1676, 1706–1709 |
| Motor start delay | ≈ 0.5 s | [DOC] TR §5-49 p.385; [CODE] 10843–10848 |

The Pi Zero W's pigpio library can timestamp GPIO edges with microsecond
resolution and generate waveforms with microsecond resolution. The smallest
interval that matters is 248 µs, roughly 250× the timer granularity. Even
with tens of microseconds of software jitter, the margin is enormous. The
Pi is “easily within limits” for both directions; the report therefore
treats timing as a tolerance/correction problem, not a feasibility problem.

### 6.2 Tolerances that actually matter

1. **Recorder speed / Pi clock.** The BIOS boundary is the midpoint between
   0.5 ms and 1.0 ms, so a ±10% period error still lands on the correct
   side. The POST test uses ±10% explicitly. A Pi generated from its own
   crystal will be far inside that; a real cassette deck's speed error is
   the larger term.
2. **Edge asymmetry.** The write divider's 0.01 µF caps and the PCjr's
   read high-pass can shift edge times by a few microseconds to a few tens
   of microseconds, not hundreds. The comparator's hysteresis adds a small
   threshold-dependent delay, which cancels on alternating edges to first
   order. The running shifter still shows ≈32 µs of rise/fall lag, the same
   as the earlier build; it is inconsequential at the 248 µs half-bit
   difference (~13%) and no correction is planned. Use same-polarity edges
   when deriving times.
3. **Motor start.** The BIOS waits ≈ 0.5 s after `MOTOR_ON` before writing
   or searching. If the Pi is emulating a recorder and starts playing audio
   immediately, the first part of the leader may be missed. Start the Pi's
   playback on the relay closure (A04/B03) or add a delay of at least the
   BIOS's own 0.5 s.
4. **Leader length.** The PCjr writes 2.048 s of leader. The reader searches
   for an edge and then confirms 256 one bits (512 half-bits). A replay
   should preserve the full leader; shortening it risks the reader not
   locking.
5. **CRC timing.** The CRC is computed over bits as they are read/written;
   there is no separate CRC clock. Any bit slip corrupts the CRC, which is
   the intended detection mechanism.

### 6.3 Read-side sampling

To decode the PCjr's output, the Pi needs edge timestamps, not a high-
fidelity waveform. Two viable approaches:

- **Comparator + GPIO edge interrupts.** The comparator turns the analog
  square wave into a 3.3 V logic signal; pigpio timestamps each edge. Measure
  the interval between same-polarity edges (full period) and classify
  against 744.6 µs. This is the lowest-jitter, lowest-CPU approach.
- **ADC sampling.** Sample at ≥ 20 kSa/s (50 µs), threshold in software, and
  measure runs. This gives diagnostic amplitude information and tolerates a
  poorly chosen comparator threshold, at the cost of more data and more
  software.

For the first bench run, do both: comparator for the decode, ADC/scope for
the waveform. The comparator path is the one that will become the interface.

---

## 7. Read side: PCjr → Pi

### 7.1 What is on the wire

At A03 (MIC) or B02 (AUX), the signal is a unipolar square wave:

- high ≈ 0.075 V (A03) or 0.678 V (B02);
- low ≈ a few mV (A03) or a few tens of mV (B02);
- period 496.4 µs (0 bit) or 992.9 µs (1 bit);
- source impedance ≈ 148 Ω (A03) or 1.16 kΩ (B02), with 0.01 µF to ground.

[DERIVED] from §3.1; [DOC] TR §2-40 p.66 for the labels; [SCH] B-11/p.509
for the parts.

### 7.2 Decoding algorithm

The BIOS's own decoder is the reference:

1. Wait for an edge; record the timer.
2. On each subsequent edge, compute the interval since the previous edge
   (a half-bit).
3. Sum two consecutive half-bit intervals (one full period).
4. Compare with 1776 timer-1 counts, which is 744.6 µs.
5. A sum below the threshold is a 0 bit; above is a 1 bit.
6. Assemble 8 bits MSB first into a byte.
7. Search for the leader (256 one bits), then the sync bit (0), then the
   sync byte `16h`.
8. Read 256-byte blocks, each followed by 2 CRC bytes; check the CRC
   residue against `1D0Fh`.
9. After the last requested block, read the trailer and stop.

The Pi can implement the same logic with edge timestamps:

```text
on edge:
    dt = now - last_edge
    last_edge = now
    if dt is a half-bit:
        if have_first_half:
            period = first_half + dt
            bit = period > 744.6 us
            shift into byte
        else:
            first_half = dt
```

Practical notes:

- Use **same-polarity edges** (e.g., rising only) and compare the full
  period directly; this avoids the half-bit bookkeeping and is equivalent to
  the BIOS's two-half sum.
- The PCjr's output polarity may be inverted relative to the timer (the
  schematic has an inverter before the 74LS125). It does not matter: period
  is polarity-independent.
- The first edge after motor-on may be a partial period; discard it and
  start measuring from the second same-polarity edge.
- The leader is 2.048 s of 1 bits. Use it to calibrate the Pi's own clock
  against the PCjr's: the measured leader period should be 992.9 µs; if it
  is consistently off, scale the threshold. Do not “correct” the PCjr's
  clock in the data; just widen the decision boundary if needed.
- The CRC is the integrity check. If the CRC fails, do not silently accept
  the block; report it, as the BIOS does (AH=1).

### 7.3 Capture node choice

The lab decision is A03 primary, B02 cross-check. The electrical case for
B02 is strong:

| | A03 (MIC) | B02 (AUX) |
|---|---|---|
| High level | 0.075 V | 0.678 V |
| Comparator threshold | ~37 mV | ~340 mV |
| Source impedance | ~148 Ω | ~1.16 kΩ |
| 0.01 µF edge time | ~3.3 µs | ~25 µs |
| Official cable uses it? | no | yes (Aux) |
| Noise sensitivity | higher (small signal) | lower |
| Pi load sensitivity | low | low (high-Z comparator) |

[DERIVED] from §3.1. Recommendation: capture **both** in the first bench
session. Use B02 for the first comparator because the threshold is 9×
larger and ordinary comparator offset (a few mV) is negligible; use A03 to
confirm the divider and to have a tap that is free when a real recorder is
on B02. If A03 is required as the production tap, use a low-offset
comparator (e.g., TLV3201, ±5 mV max) or a ×5 gain stage before the
comparator. Do not decide from the schematic alone; the bench data decides.

---

## 8. Write side: Pi → PCjr

### 8.1 What the PCjr expects at A02

A02 is the input of the LM358 read stage:

- AC-coupled by C31 (0.047 µF);
- 2:1 attenuated by R54/R53 (18 kΩ each);
- compared against ground with hysteresis; the estimate is ≈ 62 mV at the
  op-amp input (≈ 124 mV at the connector) if the output swing is 3.5 V, or
  up to ≈ 140 mV / 280 mV if the output uses the full +5 V / −6 V swing
  (see §3.2 — this is a range until measured);
- input impedance ≈ 36 kΩ AC;
- high-pass corner ≈ 94 Hz.

[DOC] TR §2-40 p.66; [SCH] B-11/p.509; [DERIVED] for the impedance,
corner, and hysteresis.

The PCjr does **not** expect a 5 V logic signal. It expects something like a
recorder's earphone output: an AC signal of a few hundred millivolts to
about 1 V. A 3.3 V GPIO square wave must be AC-coupled and attenuated.

### 8.2 Generating the waveform

The Pi must produce, for each bit:

- 1 bit: 500 µs high, 500 µs low;
- 0 bit: 250 µs high, 250 µs low.

The absolute polarity is not important (the comparator's input is
AC-coupled and the BIOS measures periods), but the **period** must be
correct. A simple pigpio waveform chain or a tight `gpio_trigger` loop can
generate this. For a replay of captured data, store the bit stream (or the
byte stream) and generate the waveform from it; do not resample raw audio
unless you have verified the resampling preserves the edge times.

The full frame for one block:

```text
2.048 s leader (1 bits)
0.5 ms sync bit (0)
5.5 ms sync byte 16h
256 data bytes (each 8 bits, 0.5/1.0 ms per bit)
2 CRC bytes
32 ms trailer (1 bits)
```

[DOC] TR §5-48 p.384, §5-50 p.386; [CODE] BIOS 10677–10736.

### 8.3 Amplitude and coupling

A safe starting point:

```text
Pi GPIO (3.3 V) ── 1 µF ── 10k ──┬── A02
                                  │
                                 3.3k   (2.2k fallback)
                                  │
                                 GND
```

The 10k/2.2k fallback gives about `3.3 × 2.2 / 12.2 = 0.595 V` peak at A02,
which the PCjr's 2:1 attenuator turns into ~0.30 V at the comparator. Against
the 124 mV low-swing hysteresis estimate that is a 2.4× margin; against the
280 mV full-swing estimate it is marginal. [DERIVED] Because the hysteresis is
not yet measured, start with the larger **10k/3.3k** divider
(`3.3 × 3.3 / 13.3 = 0.82 V` at A02, ~0.41 V at the comparator), which
covers both estimates, and reduce it only if the PCjr's input stage
misbehaves. Scope A02 and the PCjr's response and adjust from data, not from
this table.

Do **not** drive A02 with a DC-coupled 3.3 V signal: the PCjr's input is
biased at 0 V through R53, and a DC offset would shift the comparator
operating point. The series capacitor is mandatory. Keep the total series
capacitance large enough that the high-pass corner stays well below 1 kHz:
1 µF into 36 kΩ gives 4.4 Hz; the PCjr's own 0.047 µF dominates at 94 Hz.
[DERIVED]

### 8.4 Motor control and start delay

The PCjr's BIOS turns the motor on before reading or writing and waits about
0.5 s [DOC] TR §5-49 p.385; [CODE] BIOS 10841–10850. If the Pi is replaying
a capture, it should either:

- start playback when it detects the relay contact closing (A04/B03), or
- start playback immediately but begin with a leader at least as long as the
  BIOS expects, so the PCjr's own 0.5 s delay lands inside the leader.

The second is simpler and is what a real recorder does: the tape is already
moving (or the leader is long enough) when the PCjr starts listening. The
PCjr's leader is 2.048 s; preserve it.

The Pi does not need to drive A04/B03. The PCjr's relay is a dry contact;
the Pi can sense it with an optocoupler if it wants to synchronize, but for
the first milestone it can ignore it.

---

## 9. The CAS1 container and the milestone

### 9.1 What the corpus documents

The BIOS block format in §4.4 is the transport. BASIC uses it through
`SAVE`/`LOAD` on `CAS1:`:

- `SAVE "CAS1:NAME"` writes a BASIC program; the motor is turned on and the
  file is written immediately [DOC] BR p.325.
- `LOAD "CAS1:NAME"` reads it; in direct mode, the filenames on the tape are
  displayed with a type letter [DOC] BR p.185.
- Cassette filenames are at most 8 characters and cannot contain colons,
  `00h`, or `FFh` [DOC] BH p.87.
- `CAS1:` is the cassette device, input and output, in all BASIC versions
  [DOC] BH p.90 (OCR prints `CASI:`).
- The type letters are documented: `B` = BASIC internal, `P` = protected
  BASIC internal, `A` = BASIC ASCII, `M` = memory image, `D` = data
  [DOC] BR p.185, p.30. The corpus gives the letters but not their encoding;
  §9.2 supplies the one value confirmed on the PCjr and lists the candidates.

### 9.2 The header: not in the corpus, but documented outside it

The **on-tape header layout** — the bytes that carry the filename, the file
type, the load address/length, and the payload framing — is not described
anywhere in the three books. Searches of the Technical Reference, the BASIC
Reference, and the BASIC Handbook found the commands, the device name, the
filename rules, and the type letters, but not the header bytes. That is a gap
in *this corpus*, not a gap in the world: the layout is documented elsewhere
and is reproduced below [EXT].

The reason the books are silent is layering. The BIOS writes **blocks**: it
takes `CX` bytes from `DS:BX` and wraps them in leader, sync bit, sync byte
`16h`, 256-byte chunks, and CRC [DOC] TR §5-48 p.384, §5-50 p.386. It has no
concept of a filename. The filename, type, and load address live in a
**256-byte block that BASIC fills in** before calling the BIOS — so they never
appear in the BIOS contract, and the BASIC Reference describes `SAVE` only as
"the cassette motor is turned on and the file is immediately written to the
tape" [DOC] BR p.325. The listing confirms the split: `CASSETTE_IO` (BIOS
10359) and `WRITE_BLOCK` (BIOS 10665–10745) contain no `A5h` constant
[CODE], so the header must come from the caller's buffer.

A `SAVE "CAS1:NAME"` therefore produces **two records**: a 256-byte header,
then the data. Only the first 16 bytes of the header are significant.

| Offset | Size | Contents |
|---|---|---|
| `00h` | 1 | `A5h` — marks the block as a BASIC header |
| `01h` | 8 | filename, ASCII, space-padded (`20h`) |
| `09h` | 1 | type byte (table below) |
| `0Ah` | 2 | data length, little-endian |
| `0Ch` | 2 | load segment, little-endian |
| `0Eh` | 2 | load offset, little-endian |
| `10h` | 1 | `00h` |
| `11h` | 239 | filler, `01h` |
| — | 2 | CRC over the block; orientation not confirmed |

Byte order inside the multi-byte fields is not independently confirmed: at
least one header field is LSB-first, but this report does not assert the
order of every field. The header CRC bytes' orientation is likewise unknown;
this is separate from the BIOS transport CRC in §4.5, which is
code-confirmed MSB-first. The bench update reads the header CRC bytes
verbatim, so a replay should copy them as captured rather than recompute
them.

The type byte selects the file format. Only one value is confirmed:

| Value | Status |
|---|---|
| `40h` | **Confirmed:** ASCII listing (`SAVE "name",A`) |
| `00h` | Candidate — guessed binary |
| `20h` | Candidate — guessed protected |
| `80h` | Candidate — guessed tokenized BASIC |
| `01h` | 5150-derived `.M` memory image; not confirmed on the PCjr |
| `02h` | Possible — another protected type; not confirmed |

The PCjr BASIC source, not this report, is the authority for the remaining
values. The letters in §9.1 come from the manuals; their byte encoding other
than `40h` is unconfirmed.

Payload framing differs by type. A binary file is exactly two records:
header, then one data record. ASCII and data files are a **chain** of
records, each with its own leader and CRC; the record-chain marker rule in
the 5150-derived sources (`00h` for "more follows", count+1 for the last) is
[EXT] and unconfirmed on the PCjr.

**Bench observation (`SAVE "name",A`).** Each data record repeats the BIOS
framing: 2048 one bits, the `0` bit, and the `16h` sync byte. The byte
immediately after the sync byte is the actual payload size for that record;
the record is padded to 256 bytes. In ASCII mode the header's data-length,
segment, and offset fields are all `00h`. This is confirmed only for ASCII
`SAVE`; other formats (binary, protected, tokenized, data) are not confirmed
on the PCjr. [HW] for ASCII; [EXT]/[UNVERIFIED] for the rest.

**Bench observation (inter-block gap).** Every block is separated from the
next by an interval in which the motor relay opens and closes again:
`header → gap → data → gap → data …`. The raw capture measures roughly
45,000 µs at the logic level. A remembered 5 ms (possibly 0.5 ms)
specification is unconfirmed and is not asserted here. On a real tape the
gap presumably lets the transport coast down and spin back up, but that
behaviour is unmeasured. Preserve the captured gap when replaying; do not
synthesize a length. [HW] for the relay toggle and the ≈45 ms;
[UNVERIFIED] for the specification and the tape behaviour. See §12.

**Provenance.** The table is given by the *Just Solve the File Format
Problem* wiki entry "IBM PC data cassette", which cites the IBM 5150 Technical
Reference pp.5-106–5-107 and Brutman's waveform page. The same layout is
implemented byte for byte in `ibm-cassette-maker` (`src/main.cpp`,
`generate_basic_header`), whose `bin`/`bas` modes are exercised against real
hardware — its README's `floppy.M found` message witnesses `01h` on a 5150.
The two sources agree on every field; they disagree only in coverage, since
the tool exercises `01h` and `40h` and leaves the `80h`/`20h` bits to the
wiki.

**Partial PCjr confirmation.** The bench capture confirms, for
`SAVE "name",A`, the record size byte, the 256-byte padding, and the
all-zero data-length/segment/offset header fields. The header layout itself
and the type-byte values for other formats remain 5150-derived.

**Do not treat the rest as PCjr-verified.** Every hardware confirmation above
except the ASCII `SAVE` observations is on a 5150. The PCjr's Cassette BASIC
is the same interpreter family and its
BIOS cassette code is the same algorithm, so the layout is expected to be
identical, but that is [INFERRED], not [DOC]. Two ways to close it:

1. capture a real PCjr `SAVE "CAS1:X"` and read block 0 (§9.3 already does
   this), or
2. disassemble the PCjr BASIC ROM and locate the header builder.

[UNVERIFIED] Do not synthesize a CAS1 file for the PCjr from a `.BAS` text
file until one of those checks passes. The safest milestone does not need it.

### 9.3 The minimal milestone: capture and replay

For “load a saved BASIC program”, the Pi can treat the BASIC container as
opaque:

1. On the PCjr, write a known program to tape with `SAVE "CAS1:TEST"`.
2. Capture the PCjr's output at A03/B02 (read side) as a bit stream, then
   as bytes using the §7 decoder. Store the byte stream and the block
   boundaries, or store the raw edge timestamps. Compare block 0 with the
   §9.2 layout — that comparison is the PCjr confirmation.
3. Replay the same byte stream to A02 (write side), preserving the leader,
   sync, blocks, CRC, trailer, and the inter-block motor gap.
4. On the PCjr, `LOAD "CAS1:TEST"` and verify the program is identical.

This exercises the read path, the write path, the BIOS framing, the CRC, and
the timing, without having to construct a header that has never been checked
against a PCjr. It is the right first milestone. The next milestone —
synthesizing a program from a text file — needs the §9.2 layout confirmed on
the PCjr first.

---

## 10. Electrical design options

The following options are for the **read side** (PCjr → Pi) and the **write
side** (Pi → PCjr). They are design choices, not tested circuits. Every
“recommended” line is a starting point for the bench, not a guarantee.

### 10.1 Read side (PCjr → Pi)

**R1 — Direct GPIO.**
Connect A03 or B02 to a Pi GPIO through a series resistor.
*Verdict:* not viable. The high level is 0.075 V or 0.678 V, below the Pi's
logic-high threshold (≈ 1.6 V). The GPIO will read low. The signal is within
the Pi's absolute maximum, so it is safe but useless.
*Risk:* none beyond a wasted attempt; do not connect a 5 V signal this way.

**R2 — Resistive divider + Schmitt trigger.**
The signal is already small; a divider makes it smaller, so this only makes
sense if the signal were 5 V. A 74HC14 with a biased input can slice a
0.678 V signal, but its threshold varies with supply and temperature.
*Verdict:* workable for B02, not preferred.
*Risk:* threshold drift, no precise reference.

**R3 — Comparator with reference and hysteresis (recommended).**
Use a comparator powered from 3.3 V with an input common-mode range that
includes 0 V. Examples: LM393 (open-collector; add a 10 kΩ pull-up to 3.3 V),
TLV3201 (push-pull, low offset), MCP6541. Set the threshold at about half
the high level:

- B02: ≈ 0.34 V;
- A03: ≈ 0.037 V (use a low-offset part or a gain stage).

Add positive feedback for ≈ 50 mV hysteresis to prevent multiple edges on
noise. Add a 10 kΩ series resistor at the comparator input and a 3.3 V
Schottky clamp at the Pi GPIO. Power the comparator from the Pi's 3.3 V rail;
its input can see 0.678 V safely.
*Verdict:* best first choice. Simple, fast, precise enough.
*Risk:* comparator offset and input bias current; for A03, the 37 mV
threshold is close to typical offset, so use a low-offset comparator or
amplify first. The comparator's propagation delay (microseconds or less) is
negligible against 250 µs half-bits.

**R3a — Discrete level shifter (built, current).**
The read front end now running on the bench is not a comparator. It is an
AC-coupled, inverting, Darlington-assisted common-emitter shifter on B02
(AUX DATA OUT): 0.678 Vpp in, 3.3 V / 0 V logic out. Q1 is the first
(helper) stage; Q2 is the final output stage.

```text
B02 (V_in) ── C_in 10 µF (− to B02, + to Q2b)
Q1b ── R1 1 MΩ ── +3.3 V
Q1c ── +3.3 V
Q1e ── Q2b
Q2b ── R2 5.1 kΩ ── +3.3 V
Q2b ── R3 5.1 kΩ ── GND
Q2b ── R4 5.1 kΩ ── GND      (R3 ∥ R4 = 2.55 kΩ)
Q2e ── R5 100 Ω ── GND
Q2c ── V_out ── Pi GPIO
Pi pull-up 1.8 kΩ to +3.3 V
```

Q1 and Q2 are S8050 NPN. The coupling cap lands on the **Q2b** node, which
Q1's emitter also drives: Q1's base is biased through R1, its collector sits
at 3.3 V, and its emitter follows into Q2b. Q2 is the output transistor —
base at Q2b, emitter through the 100 Ω R5 to ground, collector at V_out.
The divider biases Q2b at
`3.3 × 2.55 / (5.1 + 2.55) = 1.10 V`; the divider's Thevenin resistance is
1.7 kΩ, so a 10 µF coupling cap gives a 9.4 Hz high-pass. Q1's 1 MΩ base
bias keeps it off when the input swings negative, preventing base clamping.
Q2 switches against the 100 Ω emitter; the Pi's 1.8 kΩ pull-up returns
V_out to 3.3 V, and the logic low is ≈0.18 V. The stage inverts: invert the
sampled level in software, or ignore polarity because the decoder measures
periods.

[HW] built and running; [DERIVED] for the bias, impedance, and corner. The
cap node and the Q1/Q2 roles were confirmed against the built board.

**R4 — Gain stage + comparator/ADC.**
A non-inverting amplifier (e.g., MCP6002, rail-to-rail, ×5) boosts A03's
0.075 V to 0.375 V, then a comparator or ADC slices it. This makes A03 as
easy as B02.
*Verdict:* the right choice if A03 must be the production tap.
*Risk:* added noise, offset, and supply decoupling; the op-amp's input
range must include 0 V.

**R5 — ADC sampling + software threshold.**
Use an MCP3008 (SPI) or ADS1015 (I2C) at ≥ 20 kSa/s, threshold in software.
*Verdict:* excellent for diagnostics and for a first capture; less ideal as
the final interface because of the extra parts and software.
*Risk:* resolution. With a 3.3 V reference, B02's 0.678 V uses ~20% of the
range (≈ 3.2 mV/LSB), fine; A03's 0.075 V uses ~2% (≈ 3.2 mV/LSB, only ~23
codes), too coarse. Use a lower reference or a gain stage for A03.

**R6 — USB audio capture.**
Feed B02 (through a 10:1 attenuator if needed) into a USB sound card's line
input; record at 44.1/48 kHz; decode in software.
*Verdict:* easiest way to get a raw waveform for analysis; not the final
interface.
*Risk:* the sound card's AGC, filters, and input impedance can distort the
square wave. Disable AGC, use a line input, and verify the edge times
against a scope.

**R7 — Isolation.**
Add a 1:1 audio transformer (600:600 Ω) between the PCjr output and the Pi
input, or a digital isolator (e.g., ADuM1201) after the comparator.
*Verdict:* add only if the PCjr and Pi are on separate supplies, or if
ground loops/noise are a problem. The transformer also steps the voltage,
which can help A03.
*Risk:* transformer bandwidth and phase shift; choose one with a low
cutoff (< 100 Hz) and a high cutoff (> 20 kHz). A digital isolator after the
comparator is cleaner for logic.

**Read-side recommendation.** The bench-built R3a already covers B02. For a
new build, use **B02 → 100 kΩ → TLV3201 (or LM393) with a 0.34 V reference
and ~50 mV hysteresis → 3.3 V logic → Pi GPIO**, with a 3.3 V clamp and a
10 kΩ series resistor.
Capture A03 in parallel with a scope/ADC for comparison. If A03 must be the
production tap, add a ×5 gain stage or use a low-offset comparator with a
37 mV reference. Do not connect either node directly to a GPIO.

### 10.2 Write side (Pi → PCjr)

**W1 — Direct GPIO + AC coupling + attenuator (recommended first try).**
Pi GPIO → 1 µF → 10k/3.3k divider → A02. No series resistor: A02 is
a 36 kΩ AC input, so a pad would only add a ~34 kHz pole.
*Verdict:* simplest, likely sufficient. The PCjr's comparator hysteresis is
estimated at 124–280 mV at the connector (unmeasured); 0.82 V peak gives
~0.41 V at the comparator, a 1.5–3.3× margin. The smaller 10k/2.2k divider
(0.60 V) is the fallback if the larger drive disturbs the input stage.
*Risk:* if the PCjr's actual threshold is higher than the estimate, raise the
drive (for example a 4.7k shunt, or a buffer) and verify on the bench.

**W2 — DAC / filtered PWM.**
Use an I2S DAC or a PWM + RC filter to generate a cleaner waveform with
controlled amplitude.
*Verdict:* useful for testing and for shaping the waveform; overkill for a
square wave.
*Risk:* the DAC's output range and the reconstruction filter; more parts.

**W3 — Transformer coupling.**
Buffer the GPIO (74HC04 or an op-amp), drive a 1:1 or 1:2 audio transformer,
and feed A02.
*Verdict:* the clean way to get galvanic isolation and voltage step-up.
*Risk:* the GPIO cannot drive a transformer directly; the buffer and the
transformer's bandwidth add complexity.

**W4 — Optocoupler.**
An optocoupler is nonlinear and slow; it is not suitable for the analog
waveform unless used as a digital switch with a clean local supply.
*Verdict:* not recommended for the signal path.

**Write-side recommendation.** Start with **W1**: 3.3 V GPIO → 1 µF →
10k/3.3k → A02. Verify the PCjr reads a captured block; drop
to 10k/2.2k if the drive seems too large. If the PCjr is unreliable or if
ground noise is a problem, move to W3 (buffer + transformer). Do not
DC-couple.

### 10.3 Protection and grounding

- Connect the Pi's ground to **A01 (LOGIC GND)**, not B04 (SHIELD GND).
  B04 may carry motor/CRT noise. [DOC] TR §2-41 p.67 for the pin names;
  [UNVERIFIED] for the noise claim, which is a layout expectation.
- The built shifter (§10.1 R3a) already bounds the GPIO node: Q2 switches
  against a 100 Ω emitter and the Pi's 1.8 kΩ pull-up sets the high level.
  No extra 100 Ω–1 kΩ series resistor is needed at that output. For a
  different front end, a series resistor is optional; a 3.3 V Schottky clamp
  (to 3.3 V and to GND) is still cheap insurance against relay/CRT spikes.
- Do not add a large capacitive load to A03/B02; the 0.01 µF caps already
  set the edge times. A comparator input (a few pF) is fine.
- If the Pi is powered from the PCjr (e.g., USB), the grounds are common and
  the clamp is still worthwhile. If the Pi has its own
  supply, check for ground potential differences before connecting A01.

---

## 11. Bench appendix — probe points and manual checks

**This appendix is a plan. None of these measurements has been made for this
report.** The expected values are derived from the documents and code; they
are not measurements. Mark each result “confirmed” or “disagrees” and keep
the raw scope/ADC data.

### 11.1 Probe points

| Node | Pin | Expected (derived) | Load / caution | Status |
|---|---|---|---|---|
| A01 | LOGIC GND | 0 V reference | Use as the Pi ground. | [UNVERIFIED] |
| A02 | CASS AUDIO IN | AC signal, ~0.3–1 V, biased 0 V; 36 kΩ AC input | Pi drives here for replay; AC-couple. | [UNVERIFIED] |
| A03 | MIKE AUDIO OUT | 0 … 0.075 V square, 0.5/1.0 ms; ~148 Ω, 0.01 µF | Small signal; use a ×1 probe, short ground. | [UNVERIFIED] |
| A04 | MOTOR CONTROL | Dry relay contact, one side | Do not assume ground; check against B03. | [UNVERIFIED] |
| B02 | AUX DATA OUT | 0 … 0.678 V square, 0.5/1.0 ms; ~1.16 kΩ, 0.01 µF | Easier read node; official cable uses it. | [UNVERIFIED] |
| B03 | MOTOR CONTROL SW | Dry relay contact, other side | Same caution as A04. | [UNVERIFIED] |
| B04 | SHIELD GND | Shield | Do not use as signal ground. | [UNVERIFIED] |
| B01 | KEY | Mechanical key | — | [UNVERIFIED] |

### 11.2 Manual check sequence

Do these in order. Stop if a step disagrees; do not “fix” it by assumption.

1. **Power off; continuity.**
   - A01 to the PCjr chassis/ground: expected short or low resistance.
     [UNVERIFIED]
   - A04 to B03: expected open with the relay off. [UNVERIFIED]
   - B01 key position: confirm the connector cannot be reversed.
   - Record the actual pin numbering on the physical header; the manual's
     A/B rows may not match the silkscreen.

2. **Power on; boot to BASIC; read port 61h.**
   - `PRINT INP(97)` and decode the byte. This settles the PB3/PB4 boot
     question (§3.3). Expected per the BIOS listing: PB3=1, PB4=0 (byte has
     bit 3 set, bit 4 clear). The lab's cold-boot note suggests PB4=1;
     record which it is. [UNVERIFIED]

3. **Relay check.**
   - `OUT 97,4` (decimal 4 = `04h`: PB4=0, PB3=0) should energize the relay;
     `OUT 97,20` (decimal 20 = `14h`: PB4=1) should release it. Listen and,
     if possible, measure A04–B03 continuity. [UNVERIFIED]
   - `OUT 97,12` (decimal 12 = `0Ch`: PB3=1, PB4=0) should release it (the
     lab's `pb3_relay_gate` test). [UNVERIFIED]

4. **Idle output levels.**
   - Scope A03 and B02 with the machine idle. Record the high and low
     levels. The divider's idle state depends on the timer/74LS125 state;
     do not assume it is 0 V. [UNVERIFIED]
   - Compare with the derived 0.075 V / 0.678 V high levels. A DMM will
     average a square wave; use a scope for peak values.

5. **Write a known block.**
   - In BASIC, enter a short program and `SAVE "CAS1:TEST"`.
   - Capture A03 and B02 on a scope or logic analyzer. Verify:
     - leader ≈ 2.048 s of 1 kHz square wave (1.0 ms period);
     - a 0.5 ms sync bit, then the `16h` byte pattern;
     - 256-byte blocks with 2 CRC bytes;
     - an inter-block gap of ≈45,000 µs, with the relay opening and closing;
     - trailer ≈ 32 ms of 1 kHz.
   - Measure the actual bit periods at both taps. Expected: 992.9 µs and
     496.4 µs; the PCjr's crystal and the divider's RC will shift them
     slightly. [UNVERIFIED]

6. **Read it back with the Pi.**
   - Connect the comparator front end to B02 (first choice) and decode the
     capture. Verify the bytes and the CRC residue (`1D0Fh` per block).
     [UNVERIFIED]
   - Repeat at A03. Compare the decoded byte streams; they should be
     identical. If A03 is too noisy, that is the answer to the node-choice
     question.

7. **Replay to the PCjr.**
   - Generate the captured block stream into A02 with W1. Verify
     `LOAD "CAS1:TEST"` reproduces the program. [UNVERIFIED]
   - If it fails, scope A02 at the PCjr pin and at the comparator input
     (pin 2 of the LM358 is not a connector pin; probe the A02 side of C31
     or the R54/R53 node only with a careful, low-capacitance probe).
     Check amplitude, DC bias, and edge times before changing the code.

8. **POST check.**
   - Power-cycle with no cassette attached. The cassette POST test should
     pass (no `2300h` error). If it fails, the wrap/data path or the relay
     is suspect before the Pi is involved. [UNVERIFIED]
   - In service mode, the relay check (`23FFh`) can be exercised; do not
     enable service mode casually.

9. **Timer cross-check.**
   - If you have a way to run code on the PCjr, latch timer 1 across a known
     interval and verify the 2× factor. The POST test already implies it;
     this is a direct confirmation. [UNVERIFIED]

### 11.3 What “confirmed” means

A claim is confirmed only when the measurement is written down with the
instrument, the probe point, the amplitude scale, and the time scale. A
scope trace that “looks right” is not a confirmation. In particular:

- “The relay clicks” confirms the coil, not the contact.
- “The program loads” confirms the whole chain, not each block's CRC.
- “The waveform is 1 kHz” confirms the period, not the 0/1 distinction;
  capture a known byte pattern to confirm the encoding.

---

## 12. Uncertainty register

| # | Question | Current state | How to settle it |
|---|---|---|---|
| 1 | Does the PCjr leave PB4=0 at boot? | BIOS code says yes (0Dh at 607–608); lab note suggests PB4=1. | Read `INP(97)` at boot. |
| 2 | Is the read stage's hysteresis really ~62 mV at pin 3? | Derived from R51/R55 and an assumed 3.5 V output swing; could be ~140 mV if the output uses the −6 V rail. | Measure the comparator transfer curve. |
| 3 | Is the block diagram's “18 Ohm” a typo for 18 kΩ? | Schematic says R55 = 18 kΩ; block diagram says 18 Ohm. | Trust the schematic; confirm by measurement if building a model. |
| 4 | What is the exact wrap topology? | Prose says output-to-input when motor off; POST proves the behaviour; schematic contact mapping is not legible. | Trace sheet 9 at higher resolution or measure continuity in both relay states. |
| 5 | What is the CAS1/BASIC header layout? | The table is [EXT] and proven on the 5150. On the PCjr, only `SAVE "name",A` is confirmed: its size byte, padding, and zeroed header fields. The type mapping other than `40h` and the CRC orientation are unknown. | Capture a real PCjr `SAVE` with known content for each format and diff block 0. |
| 6 | What is the PCjr's exact timer clock? | 1.19 MHz (TR §2-85) vs 1.1925 MHz (TR §2-35). | Measure the leader period; the 0.2% difference is negligible. |
| 7 | Does `MOTOR_ON` work if PB4=1? | No: the relay is disabled. The BIOS does not clear PB4. | Deliberately set PB4=1, call `INT 15h` AH=0, observe. |
| 8 | Is A03 usable as a production tap? | 0.075 V, ~148 Ω; needs a low-offset comparator or gain. | Compare A03 and B02 captures on the bench. |
| 9 | Does the Pi's 3.3 V GPIO, attenuated to 0.8 V, reliably drive A02? | Derived margin 1.5–3.3× the estimated hysteresis; untested. | Scope A02 and run a `LOAD`. |
| 10 | Does the PCjr's leader search tolerate a replay that starts mid-leader? | Unknown; preserve the full 2.048 s leader. | Test with shortened leaders only after the full-leader case works. |
| 11 | How long is the gap between blocks, and what does it do on tape? | Bench sees the relay open and close between every block; the capture measures ≈45,000 µs. A remembered 5 ms (or 0.5 ms) specification is unconfirmed, and the tape's coast-down/spin-up is unmeasured. | Re-capture one block boundary at 1 µs resolution with A04–B03 and B02; compare against a real transport recording. |

---

## 13. Source map

### 13.1 Primary hardware and BIOS

| Topic | Source |
|---|---|
| Connector pinout | TR §2-41 p.67; TR §3-92 p.258 |
| Official adapter cable | TR §3-91 p.257, §3-92 p.258 |
| Cassette overview, wrap | TR §2-39 p.65 |
| Write/read block diagrams | TR §2-40 p.66 |
| Motor control block diagram | TR §2-41 p.67 |
| PB3/PB4 | TR §2-32 p.58 |
| PC4/PC5 | TR §2-34 p.60 |
| 8255 bit map | TR §2-30 p.56 |
| I/O map | TR §2-29 p.55 |
| Timer 1 clock select | TR §2-35 p.61 |
| Beeper / PB1 / PB4 | TR §2-85 p.111 |
| Sound subsystem / cassette audio | TR §2-87 p.113, §2-88 p.114 |
| Component-level cassette circuit | TR Appendix B, sheet 9, B-11, PDF p.509 |
| Connector net names | TR Appendix B, sheet 12, B-14, PDF p.512 |
| INT 15h API and status | TR §5-47 p.383, §5-48 p.384 |
| Bit timing and write block | TR §5-48 p.384, §5-49 p.385 |
| Read block, block figure | TR §5-50 p.386 |
| CRC polynomial and record table | TR §5-51 p.387 |

### 13.2 BIOS listing

| Lines | Content |
|---|---|
| 227–231 | `EDGE_CNT`, `CRC_REG`, `LAST_VAL` |
| 607–608 | POST port B initialization (`0Dh`) |
| 928–939 | Timer 1 mode 3; port A0 D5 clock select |
| 1667–1738 | POST cassette wrap test |
| 10332–10356 | INT 15h header comments and status codes |
| 10359–10367 | `CASSETTE_IO` entry |
| 10368–10394 | `W1` dispatch |
| 10395–10414 | `MOTOR_ON`, `MOTOR_OFF` |
| 10415–10560 | `READ_BLOCK` |
| 10570–10618 | `READ_BYTE` |
| 10630–10650 | `READ_HALF_BIT` |
| 10665–10745 | `WRITE_BLOCK` |
| 10753–10772 | `WRITE_BYTE` |
| 10774–10810 | `WRITE_BIT` |
| 10812–10836 | `CRC_GEN` |
| 10841–10850 | `BEGIN_OP` |
| 11298 | INT 15h vector |

### 13.3 BASIC

| Topic | Source |
|---|---|
| `SAVE` to `CAS1:` | BR p.325 |
| `LOAD` and file-type letters | BR p.185 |
| `BLOAD` and `.M` files | BR p.30 |
| `MOTOR` | BR p.210 |
| `INP` / `OUT` | BR p.146, p.251 |
| Cassette filename rules | BH p.87 |
| `CAS1:` device | BH p.90 (OCR `CASI:`) |

### 13.4 Outside the corpus

| Topic | Source |
|---|---|
| On-tape header layout (`A5h`, name, type, size, segment, offset) | *Just Solve the File Format Problem*, "IBM PC data cassette"; cites 5150 TR pp.5-106–5-107 |
| Working implementation of the same layout | `github.com/ShreksHellraiser/ibm-cassette-maker`, `src/main.cpp` |
| Waveform walkthrough, 5150 and PCjr | `brutman.com/Cassette_Waveforms` |

### 13.5 Lab records

| Record | File |
|---|---|
| Relay/PB4 empirical tests | `facts.md`, `relay_pb4_toggles`, `pb3_relay_gate` |
| Motor circuit and connector | `facts.md`, `cassette_motor_circuit`, `cassette_connector_pinout` |
| Project scope | `docs/project_state.md` |
| Test log | `docs/test_log.md` |
| Source index | `docs/cassette-source-directory.md` |

---

## 14. Bottom line

- The PCjr cassette interface is a **period-encoded square wave**, not an
  audio modem. The Pi is fast enough by a wide margin.
- The read side is a **small unipolar square wave** at A03 (0.075 V) or B02
  (0.678 V). It needs a comparator or ADC; a direct GPIO cannot see it.
- The write side needs an **AC-coupled, attenuated** square wave into A02;
  the PCjr's LM358 comparator does the rest.
- The BIOS transport is **leader + sync + 256-byte blocks + CRC**, and the
  CRC is standard CRC-16-CCITT with residue `1D0Fh`.
- The **CAS1/BASIC header is not in the corpus**, but it is documented
  elsewhere and reproduced in §9.2: `A5h`, 8-char name, type byte, size,
  segment, offset. It is proven on the 5150, not yet on the PCjr, except for
  the `SAVE "name",A` size byte, padding, and zeroed header fields. Only
  `40h` is a confirmed type value. The first
  milestone should still be capture-and-replay of a real `SAVE`, not synthesis
  from a text file.
- The main non-obvious risks are **PB4** (the BIOS does not clear it), the
  **wrap topology** (documented behaviour, unverified switch), and the
  **A03 vs B02** choice (A03 is free but 9× smaller).
- Every number in this report that is marked [DERIVED], [INFERRED], or
  [UNVERIFIED] still needs a bench measurement before it is treated as fact.
