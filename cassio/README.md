# cassio

PCjr cassette core: encode, decode, frame, unframe, save, load, inspect.

## Commands

```bash
uv run -m cassio encode -i golden/hi.txt -o golden/hi.hex
uv run -m cassio decode -i golden/hi.hex -o golden/hi.txt
uv run -m cassio frame -i golden/hi.hex -o golden/hi.raw
uv run -m cassio unframe -i golden/hi.raw -o golden/hi.hex
uv run -m cassio load --fake -i golden/hi.hex
uv run -m cassio save CAS1:HI -o capture.hex --raw capture.raw \
  --glitch-us 150 --idle-ms 5000 --timeout-s 15.0
uv run -m cassio inspect -i golden/hi.hex
```

`encode`/`decode` cross `.txt` <-> `.hex`; `frame`/`unframe` cross
`.hex` <-> `.raw`; `save`/`load` meet the PCjr; `inspect` is a human view,
not a codec.

## Invariants

- `golden/hi.raw -> unframe -> decode` matches `golden/hi.txt` byte-for-byte.
- `golden/hi.txt <-> golden/hi.hex` is an exact inverse; `golden/hi.raw` and `golden/hi.hex` are frozen.
- A block is sync `0x16` + 256 data bytes + 2 CRC bytes; CRC is verified.
- Data blocks carry 0..255 bytes: length byte `0` = 255 bytes, `1` = empty,
  `n` = `n-1`; fill is ignored on read and written as canonical `0x00`.
- Records chain in 255-byte blocks; the final record is 0..254 bytes, with an
  empty final record when the payload length is 0 or a multiple of 255. Header
  `size` is preserved metadata, not validated against payload length.
- Decoder trailer values are opaque after the required leading 60 one-halves;
  malformed tail durations are ignored with a `RuntimeWarning` naming the
  block and offset.
- Formats and gates live in `../ROADMAP.md`.

## Verification

`./test_roundtrip.sh` checks the golden files and runs the unit suite (198
tests OK, 4 pending fixture skips).

## Layout

| File | Owns |
|---|---|
| `casfile.py` | `Header`, `Record`, `CasFile`, `.txt` parse/render |
| `crc.py` | `crc16` |
| `blocks.py` | `HeaderBlock`, `DataBlock`, `PaddedBlock`; pad/unpad; `.hex` |
| `framing.py` | bit periods, framing phases, `frame`/`unframe` |
| `raw.py` | `.raw` tick I/O, normalization, durations |
| `transport.py` | pigpio send/capture, `FakeTransport` |
| `inspect.py` | human-readable views of `.raw` / `.hex` / `.txt` |
| `cli.py` | `encode`, `decode`, `frame`, `unframe`, `save`, `load`, `inspect` |
