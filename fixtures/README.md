# Fresh fixtures

Step 6 captures one fixture at a time with the validated transport/raw path.
Nothing here is captured yet; each directory is a stub waiting for its
hardware run.

## Layout

```text
fixtures/
  MANIFEST.md          # one row per fixture; command, source, status, notes
  <name>/
    <name>.raw         # actual PigpioTransport.capture ticks, written by raw.write_raw
    <name>.txt         # clean CasFile text
    <name>.hex         # unframed PaddedBlocks, one per line
    source.bas         # PCjr BASIC source (or source.txt for ASCII text)
```

Fixture names: `empty`, `ascii`, `token`, `full`, `full+1`, `multi`.
`fixtures/full-1/source.bas` is a 255-byte boundary probe variant, not a
capture fixture yet.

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
