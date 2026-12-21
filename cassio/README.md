# cassio

PCjr cassette core: encode, decode, frame, unframe, save, load, inspect.

## Commands

```bash
uv run -m cassio encode -i hi.txt -o hi.hex
uv run -m cassio decode -i hi.hex -o hi.txt
uv run -m cassio frame -i hi.hex -o hi.raw
uv run -m cassio unframe -i hi.raw -o hi.hex
uv run -m cassio load --fake -i hi.hex
uv run -m cassio save CAS1:HI -o capture.hex --raw capture.raw
uv run -m cassio inspect -i hi.hex
```

`encode`/`decode` cross `.txt` <-> `.hex`; `frame`/`unframe` cross
`.hex` <-> `.raw`; `save`/`load` meet the PCjr; `inspect` is a human view,
not a codec.

## Invariants

- `hi.raw -> unframe -> decode` matches `hi.txt` byte-for-byte.
- `hi.txt <-> hi.hex` is an exact inverse; `hi.raw` and `hi.hex` are frozen.
- A block is sync `0x16` + 256 data bytes + 2 CRC bytes; CRC is verified.
- Formats and gates live in `../ROADMAP.md`.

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
