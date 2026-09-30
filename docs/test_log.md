# pcjr-cassio-lab — Test Log

Append-only. Format: `YYYY-MM-DD  PROG  stage=N  result  notes`.

2026-09-28  (open)  — lab created, 101 facts / 7 anchors / 22 sessions inherited from pcjr-ir-lab
## 2026-09-30 · pb3_relay_isolation

{
"id": "pb3_relay_isolation",
"hypothesis": "H — PB3 independently opens the cassette motor relay when PB4=0.",
"falsifier": "F — after OUT 97,20 and OUT 97,4 (audible energize), OUT 97,12 (PB3=1, PB4=0) produces no audible relay transition.",
"clean_run": "S — quiet room; OUT 97,4 produces a clearly audible transition; OUT 97,12 executes without error.",
"verdict": "failed_to_disprove"
}