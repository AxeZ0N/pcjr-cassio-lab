# cassio

PCjr cassette core: encode, load, decode.

## Commands

```bash
uv run -m cassio encode -i hi.txt -o hi.hex
uv run -m cassio load -i hi.hex
uv run -m cassio decode -i hi.raw -o hi.txt   # next
```

## Invariants

- `hi.raw -> hi.txt -> hi.hex` is byte-identical.
- A block is sync `0x16` + 256 data bytes + 2 CRC bytes; CRC is verified.
- Formats and gates live in `../ROADMAP.md`.

## Layout

| File | Owns |
|---|---|
| `casfile.py` | `Header`, `Record`, `CasFile`, `.txt` parse/render |
| `crc.py` | `crc16` |
| `blocks.py` | `HeaderBlock`, `DataBlock`, `PaddedBlock`; pad/unpad; `.hex` |
| `framing.py` | bit periods, classification, durations <-> bits |
| `raw.py` | `Edge`, `.raw` I/O, block splitting |
| `transport.py` | pigpio send/capture, `FakeTransport` |
| `cli.py` | `encode`, `load`, `decode`, `save`, `inspect` |
