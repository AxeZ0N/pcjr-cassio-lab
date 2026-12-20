#!/usr/bin/env bash
# Round-trip smoke test: legacy .raw decode, clean .txt, and wire .hex must
# agree with the golden files.
set -euo pipefail
cd "$(dirname "$0")"

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

fail() {
    echo "FAIL: $*" >&2
    exit 1
}

# Legacy evidence: decoder.py still produces the frozen 8-line text.
python3 decoder.py hi.raw > "$tmp/hi.legacy.txt"
cmp -s "$tmp/hi.legacy.txt" hi.legacy.txt || fail "decoded text differs from hi.legacy.txt"

python3 decoder.py hi.raw | python3 encoder.py - > "$tmp/hi.hex"
cmp -s "$tmp/hi.hex" hi.hex || fail "re-encoded blocks differ from hi.hex"

# Clean .txt is the byte-faithful logical form of hi.hex.
python3 - "$tmp" <<'PY'
import sys
from pathlib import Path

from cassio.blocks import PaddedBlock
from cassio.casfile import CasFile

blocks = [PaddedBlock.from_hex(line) for line in Path("hi.hex").read_text().splitlines()]
cas = CasFile.from_blocks([blocks[0].unpad_header(), blocks[1].unpad_data()])
Path(sys.argv[1], "hi.txt").write_text(cas.to_txt())
PY
cmp -s "$tmp/hi.txt" hi.txt || fail "clean text differs from hi.txt"

# Clean .txt re-encodes to the same wire blocks.
python3 - <<'PY' > "$tmp/hi.hex"
from pathlib import Path

from cassio.casfile import CasFile

cas = CasFile.from_txt(Path("hi.txt").read_text())
for block in cas.to_blocks():
    print(block.pad().to_hex())
PY
cmp -s "$tmp/hi.hex" hi.hex || fail "clean text re-encodes to different blocks"

# Tick-only .raw path: byte-identical I/O, then hi.raw -> unframe -> hi.hex.
python3 - "$tmp" > "$tmp/hi.raw.hex" <<'PY'
import io
import sys
from pathlib import Path

from cassio.framing import unframe
from cassio.raw import durations_from_ticks, read_raw, write_raw

ticks = read_raw(io.StringIO(Path("hi.raw").read_text()))

written = io.StringIO()
write_raw(ticks, written)
Path(sys.argv[1], "hi.raw").write_text(written.getvalue())

for block in unframe(durations_from_ticks(ticks)):
    print(block.to_hex())
PY
cmp -s "$tmp/hi.raw" hi.raw || fail "read/write of hi.raw is not byte-identical"
cmp -s "$tmp/hi.raw.hex" hi.hex || fail "unframed hi.raw differs from hi.hex"

# Legacy CLI still reads the frozen legacy text until it migrates.
python3 -m cassio encode -i hi.legacy.txt -o "$tmp/cli.hex"
cmp -s "$tmp/cli.hex" hi.hex || fail "cassio CLI output differs from hi.hex"

python3 -m unittest discover -s cassio/tests -t . || fail "unit tests failed"

echo "ok: legacy golden, hi.raw -> unframe -> hi.hex, clean hi.txt <-> hi.hex; unit tests green"
