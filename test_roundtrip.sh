#!/usr/bin/env bash
# Round-trip smoke test: edges -> text -> blocks must reproduce the golden files.
set -euo pipefail
cd "$(dirname "$0")"

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

fail() {
    echo "FAIL: $*" >&2
    exit 1
}

python3 decoder.py hi.raw > "$tmp/hi.txt"
cmp -s "$tmp/hi.txt" hi.txt || fail "decoded text differs from hi.txt"

python3 decoder.py hi.raw | python3 encoder.py - > "$tmp/hi.hex"
cmp -s "$tmp/hi.hex" hi.hex || fail "re-encoded blocks differ from hi.hex"

python3 -m cassio encode -i hi.txt -o "$tmp/cli.hex"
cmp -s "$tmp/cli.hex" hi.hex || fail "cassio CLI output differs from hi.hex"

python3 -m unittest discover -s cassio/tests -t . || fail "unit tests failed"

echo "ok: hi.raw -> hi.txt -> hi.hex; unit tests green"
