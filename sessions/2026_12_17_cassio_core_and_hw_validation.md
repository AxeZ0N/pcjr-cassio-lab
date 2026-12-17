# Cassio core + hardware validation — 2026-12-17

## Outcome

`cassio` now owns the proven encode and load paths:

- `hi.raw -> hi.txt -> hi.hex` stays byte-identical; `./test_roundtrip.sh` is green.
- `hi.hex` loads on the live PCjr through `PigpioTransport`; no hardware debug was needed.
- Decode/capture remains legacy or stubbed. The next work is fixture-driven, one minimum fixture at a time.

## Timeline

1. **Skeleton and encode slice**
   - Established the `cassio` seams: core modules are stdlib-only, `pigpio` stays inside `transport`, `cli` owns `sys`/`argparse`/paths.
   - Implemented CRC, `Header`/`FileType`, `Block`, `parse_container`, `encode_blocks`, and CLI `encode`.
   - `hi.txt` re-encodes to `hi.hex` byte-for-byte.

2. **Pre-hardware load slice**
   - Implemented `Transport`/`FakeTransport`/`PigpioTransport`, wave setup, `estimate`, block-gap timing, and CLI `load`.
   - Added strict checks for daemon connection, pulse counts, wave creation/chaining, and cleanup.
   - Verified with `py_compile`, the golden smoke test, `--fake` load (expected `6.853 s`), and a synthetic pigpio module.

3. **Strictness pass**
   - Reframed strict guards as fail-loud tripwires, not blockers: each assertion marks one proven assumption and retires only with fixture evidence.
   - Added block CRC validation on construction, exact 17-byte header parsing, `FileType` symmetry in `to_bytes`, `record.last` enforcement, empty-send rejection, and `actual_s is not None`.
   - Reordered `PigpioTransport`: connect/check `set_mode` before typing `LOAD`; create audio waves only after the IR sender finishes, because `PCjrIRSender` clears the shared wave engine.

4. **Live hardware validation**
   - Correct invocation: `uv run -m cassio load -i hi.hex` (or `uv run python -m cassio load -i hi.hex`).
   - The live PCjr loaded `hi.hex` with no debugging required.

5. **Post-validation fixes**
   - `wave_send_once()` returns the number of DMA control blocks on success, not `0`. The first live run failed after one character with `wave_send_once failed: 529`; the value was a successful transmit. Changed the check to `rc < 0`.
   - `uv run cassio load` executes `cassio/__main__.py` as a plain script, so relative imports fail. Use `-m cassio` / `python -m cassio`.

## Decisions

- **Golden oracle:** `hi.*` and the legacy scripts define the proven behavior; leniency in the legacy scripts is not permission to be lenient.
- **Fail loud:** implement only behavior proven by hardware, fixture, or source; otherwise raise.
- **Transport order:** daemon/pin setup before PCjr keystrokes; audio wave creation after IR traffic.
- **Cleanup:** `try/finally` clears waves and stops the pigpio client on every path.
- **Block integrity:** a `Block` cannot exist with a mismatched CRC.
- **Header contract:** exactly 17 bytes; `kind` must be a `FileType`; name padding is space-only for byte-preserving round trips.
- **Single-record slice:** `encode_blocks` requires one record with `last=True` and a 1–254 byte payload.
- **`.cas`:** blocked until `multi.raw` establishes record framing/chaining.
- **Roadmap shape:** status, formal formats, one next fixture, and a machine-readable gate table with a `min_fixture` column.

## Red herrings

- **`wave_send_once` 529:** looked like a pigpio failure; it was a successful DMA control-block count. Positive success values must be checked with `< 0`, not `!= 0`.
- **`uv run cassio`:** looked like a package/import bug; uv was executing the directory as a script. Module invocation is required.
- **Initializing audio waves before `LOAD`:** would have created `one_bit`, then had it cleared by the IR sender's per-key `wave_clear()`. Caught during prep; waves must be initialized after `_write`.
- **Strict guards as blockers:** initially treated as obstacles; they are the current spec encoded as tripwires.
- **Prior hardware red herrings** (from `2026_12_14_cassio_round_trip_debug.md`): polarity, leading-zero bit truncation, `wave_add_generic` chunk merging, voltage droop, missing `0x1A` EOF, and relay-click interpretation. All were ruled out by capture/scope evidence; the real issue was the truncated-bit/pulse-budget chain.

## Commits

- `65535b4` — Complete cassio pre-hardware load slice
- `ff1c32b` — Fail loud on setup, block CRC, and container gates
- `82ade35` — Fix `wave_send_once` success check
- `194e4a2` — user commit on top; not part of this work

## Next

Roadmap is being reduced to a status board, formal format contracts, and a gate table. The first minimum fixture is still being chosen: `token.raw` (smallest new type) versus `multi.raw` (record-chaining unlock). No new fixture has been captured yet.
