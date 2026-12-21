#!/usr/bin/env bash
# Round-trip smoke test: clean .txt, wire .hex, canonical .raw, and the CLI
# must agree with the golden files.
set -euo pipefail
cd "$(dirname "$0")"

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

fail() {
    echo "FAIL: $*" >&2
    exit 1
}

# Clean .txt is the byte-faithful logical form of hi.hex.
python3 - "$tmp" <<'PY'
import sys
from pathlib import Path

from cassio.blocks import PaddedBlock
from cassio.casfile import CasFile

blocks = [PaddedBlock.from_hex(line) for line in Path("golden/hi.hex").read_text().splitlines()]
cas = CasFile.from_blocks([blocks[0].unpad_header(), blocks[1].unpad_data()])
Path(sys.argv[1], "hi.txt").write_text(cas.to_txt())
PY
cmp -s "$tmp/hi.txt" golden/hi.txt || fail "clean text differs from hi.txt"

# Clean .txt re-encodes to the same wire blocks.
python3 - <<'PY' > "$tmp/hi.hex"
from pathlib import Path

from cassio.casfile import CasFile

cas = CasFile.from_txt(Path("golden/hi.txt").read_text())
for block in cas.to_blocks():
    print(block.pad().to_hex())
PY
cmp -s "$tmp/hi.hex" golden/hi.hex || fail "clean text re-encodes to different blocks"

# Tick-only .raw path: byte-identical I/O, then hi.raw -> unframe -> hi.hex.
python3 - "$tmp" > "$tmp/hi.raw.hex" <<'PY'
import io
import sys
from pathlib import Path

from cassio.framing import unframe
from cassio.raw import durations_from_ticks, read_raw, write_raw

ticks = read_raw(io.StringIO(Path("golden/hi.raw").read_text()))

written = io.StringIO()
write_raw(ticks, written)
Path(sys.argv[1], "hi.raw").write_text(written.getvalue())

for block in unframe(durations_from_ticks(ticks)):
    print(block.to_hex())
PY
cmp -s "$tmp/hi.raw" golden/hi.raw || fail "read/write of hi.raw is not byte-identical"
cmp -s "$tmp/hi.raw.hex" golden/hi.hex || fail "unframed hi.raw differs from hi.hex"

# Frame -> ticks -> normalize -> unframe returns the same wire blocks.
python3 - "$tmp" <<'PY'
import sys
from pathlib import Path

from cassio.blocks import PaddedBlock
from cassio.framing import frame, unframe
from cassio.raw import durations_from_ticks

blocks = [
    PaddedBlock.from_hex(line)
    for line in Path("golden/hi.hex").read_text().splitlines()
]
ticks = [0, 1]
for duration in frame(blocks):
    ticks.append(ticks[-1] + duration)
roundtripped = list(unframe(durations_from_ticks(ticks)))
Path(sys.argv[1], "framed.hex").write_text(
    "".join(f"{block.to_hex()}\n" for block in roundtripped)
)
PY
cmp -s "$tmp/framed.hex" golden/hi.hex || fail "framed hi.hex differs after ticks round-trip"

# Fake load sends the wire blocks and reports the framed estimate.
python3 -m cassio load --fake -i golden/hi.hex > "$tmp/load.out" 2> "$tmp/load.err" \
    || fail "cassio load --fake failed"
[ ! -s "$tmp/load.out" ] || fail "cassio load --fake wrote to stdout"
python3 - <<'PY' > "$tmp/load.expected"
from pathlib import Path

lines = Path("golden/hi.hex").read_text().splitlines()
print("Block #0:")
print(lines[0])
print("Block #1:")
print(lines[1])
print("Expected tx time: 6.853")
PY
cmp -s "$tmp/load.err" "$tmp/load.expected" || fail "fake load output differs"

# Clean CLI encode/decode are exact inverses on the golden files.
python3 -m cassio encode -i golden/hi.txt -o "$tmp/cli.hex"
cmp -s "$tmp/cli.hex" golden/hi.hex || fail "cassio encode output differs from hi.hex"
python3 -m cassio decode -i golden/hi.hex -o "$tmp/cli.txt"
cmp -s "$tmp/cli.txt" golden/hi.txt || fail "cassio decode output differs from hi.txt"

# CLI frame/unframe cross the .hex <-> .raw boundary.
python3 -m cassio frame -i golden/hi.hex -o "$tmp/cli.raw"
python3 -m cassio unframe -i "$tmp/cli.raw" -o "$tmp/cli.framed.hex"
cmp -s "$tmp/cli.framed.hex" golden/hi.hex || fail "cassio frame/unframe differs from hi.hex"
python3 -m cassio unframe -i golden/hi.raw -o "$tmp/cli.raw.hex"
cmp -s "$tmp/cli.raw.hex" golden/hi.hex || fail "cassio unframe hi.raw differs from hi.hex"
python3 -m cassio unframe -i golden/hi.raw | python3 -m cassio decode > "$tmp/hi.pipeline.txt"
cmp -s "$tmp/hi.pipeline.txt" golden/hi.txt || fail "unframe+decode pipeline differs from hi.txt"

# CLI inspect views each format without changing it.
python3 -m cassio inspect -i golden/hi.hex -o "$tmp/inspect.hex"
grep -q "hex wire blocks: 2" "$tmp/inspect.hex" || fail "inspect hi.hex summary missing"
grep -q "type: ASCII (0x40)" "$tmp/inspect.hex" || fail "inspect hi.hex header missing"
python3 -m cassio inspect -i golden/hi.txt | grep -q "clean CasFile text" \
    || fail "inspect hi.txt output differs"
python3 -m cassio inspect -i golden/hi.raw \
    | grep -Fq "zero halves (150..350 us): count 7612, 209..290 us, avg 248.1 us" \
    || fail "inspect hi.raw output differs"

unit_out=$(python3 -m unittest discover -s cassio/tests -t . 2>&1) \
    || fail "unit tests failed"
printf '%s\n' "$unit_out" | grep -Eq '^Ran 176 tests in [0-9.]+s$' \
    || fail "unexpected unit test count: $unit_out"
last_line=$(printf '%s\n' "$unit_out" | tail -n 1)
case "$last_line" in
    "OK"|"OK (skipped="*")") ;;
    *) fail "unit tests did not finish OK: $last_line" ;;
esac

echo "ok: golden/hi.raw -> unframe -> golden/hi.hex, clean golden/hi.txt <-> golden/hi.hex, frame/ticks round-trip, CLI matrix, fake load; 176 tests OK"
