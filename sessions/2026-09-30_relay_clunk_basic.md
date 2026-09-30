# Handoff — relay clunk via BASIC OUT (single scope)

Date: 2026-09-30
Scope: confirm PB4 relay control with direct-mode BASIC.

## Verified this session

- Cartridge BASIC `OUT` toggles the cassette motor relay. Values,
direction, boot state: facts `relay_pb4_toggles`.
- Machine-code route failed silently first. BASIC `OUT` closed the
gap. See facts `mc_port61_rmw_fail`.
- IRPING2 not run this scope. Transport was not in question.

No anchor earned. Direct-mode BASIC `OUT` produced no retypable
`<PROG>.BAS`/`.ASM` pair; no program in the anchor sense passed
hardware this session.

## Open questions

- PB3's independent effect on the relay: untested. Cheapest close is
`OUT 97,4` vs `OUT 97,28`, same five-alternation protocol.
- Root cause of `mc_port61_rmw_fail`: not investigated. Suspects
include RMW-from-bad-read, 8255 mode register, bridge-call state.
- Relay contacts under a real cassette motor load: unverified.
- Whether machine-code relay control is needed at all, given BASIC
`OUT` works for human-paced work.

## Loose ends

- `no-speaker` lint rule fires on any `out 61h`. Skipped on both relay
probes this session. Rule is IBM-PC scoped and does not reconcile
with PCjr PB3/PB4 on the same port. Needs a scope of its own.
- jr.py case-fold fix (user-applied) not verified through MCP.

## Suggested next scope

Timer 2 audio path. Program 8253 CH2 for an audible frequency; verify
on the beeper or scope at A03. Precede with the PB3 confirm above — it
is two BASIC lines, stays in the same session, and prevents an
unresolved manual claim from following into Timer 2.

## Ground truth

No new anchor. No existing anchor touched this session.