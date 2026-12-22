# Fresh fixtures

Step 6 captures one fixture at a time with the validated transport/raw path.
Raw captures exist for all ten fixtures (2026-12-21); only `full`, `full+1`,
`full-1`, and `multi` have original committed sources, the rest have
`source.bas` added alongside (see `MANIFEST.md`), and `binary` does not
unframe. The codec suite is green at `38ac444` (177 tests OK, 4 fixture skips);
see `../cassio/PLAN.md` ("Current state — 2026-12-21") for the current blockers
and open contract decisions.

## Layout

```text
fixtures/
  MANIFEST.md          # one row per fixture; command, source, status, notes
  <name>/
    <name>.raw         # actual PigpioTransport.capture ticks, written by raw.write_raw
    <name>.txt         # clean CasFile text (not generated yet)
    <name>.hex         # unframed PaddedBlocks, one per line (not generated yet)
    source.bas         # PCjr BASIC source (multi keeps multi.bas; binary is a snippet)
```

Fixture names: `empty`, `ascii`, `token`, `protected` (stored as
`protected/protect.raw`), `full-2`, `full-1`, `full`, `full+1`, `multi`,
`binary`. BASIC cassette names are at most 8 characters, so `protected` is
saved as `PROTECT`.

## Capture path

1. Prepare the source program on the PCjr and note the exact PCjr command.
2. Capture with `PigpioTransport().capture(name, mode)`; keep actual ticks.
3. Write the evidence with `raw.write_raw(ticks, ...)` to `<name>.raw`.
   Levels are canonical alternating `0/1`; ticks are the evidence. Do not edit
   captured ticks.
4. Normalize with `raw.durations_from_ticks(ticks)` and decode with
   `framing.unframe(...)`; write `<name>.hex` via `PaddedBlock.to_hex()`.
5. Where the `.txt` slice applies, unpad the blocks through `CasFile` and write
   `<name>.txt`.
6. Fill the command, source program, and status in `MANIFEST.md`. Lock the
   fixture's gate in `ROADMAP.md` before starting the next fixture.

`archive/save.py` remains the frozen legacy capture reference; fresh captures use
`PigpioTransport`. See `../ROADMAP.md` and `../cassio/PLAN.md` step 6.
