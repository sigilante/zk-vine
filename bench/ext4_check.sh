#!/bin/sh
# Usage: bench/ext4_check.sh   (VINE=path/to/vine; default: vine on PATH)
# Checks the degree-4 extension field against the Python reference, and prints the cost of
# one multiplication and one inversion.
set -eu
VINE=${VINE:-vine}
cd "$(dirname "$0")/.."
got=$("$VINE" run bench/ext4_check.vi --lib zkvine --no-stats 2>&1)
want=$(python3 ref/ext4_ref.py)
[ "$got" = "$want" ] || { echo "MISMATCH: got $got, want $want"; exit 1; }
echo "200-step fold ok"
for invert in false true; do
  for n in 100 200; do
    printf 'invert=%-5s count=%-3s ' "$invert" "$n"
    "$VINE" run bench/ext4_bench.vi --lib zkvine --config count "$n" --config invert "$invert" --breadth-first --no-perf 2>&1 |
      awk '/Total|Extrinsic|Depth|Breadth/ {printf "%s=%s ", $1, $2} END {print ""}'
  done
done
