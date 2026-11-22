#!/bin/sh
# Usage: bench/sha256_check.sh   (VINE=path/to/vine; default: vine on PATH)
# Checks SHA-256 against Python's hashlib for every length from 0 to 130 bytes, checks the
# chained compression function, and prints interactions, extrinsic calls, depth and breadth.
set -eu
VINE=${VINE:-vine}
cd "$(dirname "$0")/.."
got=$("$VINE" run bench/sha256_lengths.vi --lib zkvine --no-stats 2>&1)
want=$(python3 ref/sha256_ref.py lengths)
[ "$got" = "$want" ] || { echo "MISMATCH in lengths 0..130"; exit 1; }
echo "lengths 0..130 ok"
for b in 1 2 101 201; do
  out=$("$VINE" run bench/sha256_bench.vi --lib zkvine --config blocks "$b" --breadth-first --no-perf 2>&1)
  [ "$(printf '%s\n' "$out" | head -1)" = "$(python3 ref/sha256_ref.py chain "$b")" ] || { echo "MISMATCH blocks=$b"; exit 1; }
  printf 'blocks=%-3s ok ' "$b"
  printf '%s\n' "$out" | awk '/Total|Extrinsic|Depth|Breadth/ {printf "%s=%s ", $1, $2} END {print ""}'
done
