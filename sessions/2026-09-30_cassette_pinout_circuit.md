# Handoff — cassette pinout and motor control circuit

Date: 2026-09-30
Scope: Distill the cassette connector pinout and motor control circuit
from the technical reference; run a clean PB3 relay-gate test.

## Verified this session

- Cassette connector pinout and motor control signal path. Facts:
`cassette_connector_pinout`, `cassette_motor_circuit`.
- Driver part-number discrepancy between prose and schematic. Fact:
`cassette_driver_part_conflict`.
- PB3 relay gate survived one disproof attempt (PB4 held at 0). Fact:
`pb3_relay_gate`.
- IRPING2 not run this scope. Transport was not in question.

No anchor earned. Direct-mode BASIC `OUT` produced no retypable
`<PROG>.BAS`/`.ASM` pair.

## Open questions

- Contact polarity of A04↔B03 against a real cassette deck. Depends on
deck wiring; not resolvable from the manual.
- B03's function beyond being the second relay contact terminal. The
name "MOTOR CONTROL SW" hints at a possible manual switch path; no
schematic evidence either way.
- SN75475 internal topology: whether the driver requires both In and S
asserted, or S is an enable gating In. Manual 2-39 describes PB4 as
"enabling" the driver, which suggests enable semantics; schematic 2-41
shows both signals routed through separate inverters to separate
driver pins, consistent with either.

## Loose ends

- One clean repeat of the PB3 test promotes `pb3_relay_gate` from
`analysis` to `empirical`. Two BASIC lines.
- Scope trace of the relay (resistor across A04↔B03, probe on either
end) would give a waveform reference. Not required for the audible
smoke test.
- Manual Locator row for "Cassette interface" still points at 2-39 only;
motor control diagram is 2-41, connector wiring is B-14. Deferred —
facts carry their own page citations.

## Suggested next scope

Timer 2 audio path. Program 8253 CH2 for an audible frequency; verify
on the beeper or scope at A03 (MIKE AUDIO OUT). Precede with the second
PB3 run.

## Ground truth

No new anchor. No existing anchor touched this session.