# INSTRUCTIONS

**Quest:** build the `cassio/` skeleton. **Rule:** stubs only. **Boss:** the
gate at the bottom.

You are here: the working codec round-trips one ASCII block. The next move is
to name the seams, not fill them. `ROADMAP.md` has the full plan; this file is
the starter quest.

## The map

```text
cli        -> container, blocks, timing, crc
transport  -> blocks, edges
container  -> Header, Record, CasFile
blocks     -> crc
timing     -> nothing
crc        -> nothing
```

- Core imports only stdlib and each other.
- `transport` is the only module that knows `pigpio`.
- `cli` is the only module that knows `sys`, `argparse`, and file paths.
- If a core module needs a GPIO pin or a filename, the seam is wrong.

## Minimum surface

Rename freely; keep the arrows.

| Module | Stub at least |
|---|---|
| `crc.py` | `update_crc(rem, byte) -> int` |
| `timing.py` | `classify(us) -> int`, `bits_to_edges`, `edges_to_bits` |
| `blocks.py` | `Block`, `encode_block`, `decode_block` |
| `container.py` | `Header`, `FileType`, `Record`, `CasFile`, `parse_container`, `render_container` |
| `capture.py` | `Edge`, `read_raw`, `write_raw`, `split_blocks` |
| `transport.py` | `Transport`, `PigpioTransport`, `FakeTransport` |
| `cli.py` | `main` |

## Stub rules

- Core signatures take and return `bytes`, not `str`.
- Data classes are dumb. Parsing and rendering are functions.
- Pick a CRC home: `Block.data` (256 bytes) + `Block.crc`, or raw 258 bytes.
- Pick whether `Header.size` is authoritative or derived. If both, add
  `CasFile.size` / `with_size()` now.
- `Edge` is `(tick_us, level)`. `timing` works on durations.
- One exception per layer, with `block` / `edge` / `duration` context.
- No `print` in core. No globals for pin or timings.
- Docstring says input/output, not algorithm.
- Body is `raise NotImplementedError`.

## The gate

Stubs are done when every box is checked:

- [ ] `cassio/__init__.py` exports the public surface.
- [ ] `python3 -m py_compile cassio/*.py` passes.
- [ ] `python3 -c "import cassio"` works on a machine without `pigpio`.
- [ ] Every public type and function imports cleanly.
- [ ] Only `transport.py` imports `pigpio`; only `cli.py` imports `sys` and
  `argparse`.
- [ ] The current scripts are describable as compositions:
  - `load.py` = read hex → parse blocks → `transport.send(blocks)`
  - `save.py` = `transport.capture()` → write raw
  - `decoder.py` = read raw → edges → blocks → container → render
- [ ] The edge cases are expressible without changing a signature: sizes
  0/1/254/255/256, 1/2/N records, bytes `0x00`/`0x0d`/`0x1a`, header fields,
  gaps and unknown durations, bad sync/CRC, tick wrap, polarity, stdin/stdout.
- [ ] `git diff --stat` shows only new stubs — no edits to `hi.*` or the
  working scripts.

If a box fails, fix the seam, not the implementation. Do not start filling in
bodies until the gate is green.

## Don't do yet

- Don't implement the codec.
- Don't write the test suite. That's the next quest.
- Don't touch `hi.raw`, `hi.txt`, or `hi.hex`.
- Don't move the working scripts.
- Don't build a BASIC tokenizer.

## Next

Green gate, then hand me the API and I'll write the tiered tests plus the
hidden spoilers, starting with `level0_golden.py`. Then fill the bodies one
layer at a time.
