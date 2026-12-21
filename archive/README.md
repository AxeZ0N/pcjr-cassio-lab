# Archived legacy helpers

These standalone single-block scripts were the original workflow before the
`cassio` package. They are kept for the frozen `golden/hi.raw` capture reference and
historical comparison, not as the active interface.

Active commands live in `cassio` (`python3 -m cassio ...`); see
`../cassio/README.md` and `../ROADMAP.md`.

`decoder.py` and `encoder.py` need no local imports. `load.py` and `save.py`
still import the shared `pycjr.py` from the repository root, so run them with
the root on `PYTHONPATH`:

```bash
PYTHONPATH=. python3 archive/save.py CAS1:HI > roundtrip.raw
python3 archive/decoder.py roundtrip.raw > roundtrip.txt
python3 archive/encoder.py roundtrip.txt > roundtrip.hex
PYTHONPATH=. python3 archive/load.py roundtrip.hex
```
