#!/bin/sh
# Usage: bench/input_check.sh   (VINE, RUNNER as in the other check scripts)
# Checks the input extrinsics against Python on a file of 1,003 bytes, and with no input.
set -eu
VINE=${VINE:-vine}
cd "$(dirname "$0")/.."
RUNNER=${RUNNER:-runner/target/release/zkvine-run}
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
python3 -c "
import sys
data = bytes((i * 37 + 11) % 256 for i in range(1003))
open('$tmp/in.bin', 'wb').write(data)
padded = data + bytes(-len(data) % 4)
words = sum(int.from_bytes(padded[i:i + 4], 'little') for i in range(0, len(padded), 4)) % 2**32
print(len(data), sum(data) % 2**32, words, 0, 0)" > "$tmp/want"
"$VINE" build bench/input_check.vi --lib zkvine > "$tmp/p.iv"
got=$("$RUNNER" "$tmp/p.iv" --input "$tmp/in.bin" --breadth-first 2>&1)
[ "$(printf '%s\n' "$got" | head -1)" = "$(cat "$tmp/want")" ] || { echo "MISMATCH: $(printf '%s\n' "$got" | head -1) vs $(cat "$tmp/want")"; exit 1; }
printf '1,003 bytes ok '
printf '%s\n' "$got" | awk '/Total|Extrinsic|Depth|Breadth/ {printf "%s=%s ", $1, $2} END {print ""}'
[ "$("$RUNNER" "$tmp/p.iv" --no-stats)" = "0 0 0 0 0" ] || { echo "MISMATCH with no input"; exit 1; }
echo "no input ok"
