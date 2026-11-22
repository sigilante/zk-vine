#!/bin/sh
# Usage: bench/ext4_check.sh   (VINE=path/to/vine; default: vine on PATH)
# Checks the degree-4 extension field against the Python reference (a 200-step fold, and
# chains of multiplications and of inversions), and prints the cost of each chain.
set -eu
VINE=${VINE:-vine}
cd "$(dirname "$0")/.."
got=$("$VINE" run bench/ext4_check.vi --lib zkvine --no-stats 2>&1)
want=$(python3 ref/ext4_ref.py)
[ "$got" = "$want" ] || { echo "MISMATCH: got $got, want $want"; exit 1; }
echo "200-step fold ok"
for invert in false true; do
  for n in 100 200; do
    out=$("$VINE" run bench/ext4_bench.vi --lib zkvine --config count "$n" --config invert "$invert" --breadth-first --no-perf 2>&1)
    [ "$(printf '%s\n' "$out" | head -1)" = "$(python3 ref/ext4_ref.py chain "$n" "$invert")" ] || { echo "MISMATCH chain invert=$invert count=$n"; exit 1; }
    printf 'invert=%-5s count=%-3s ok ' "$invert" "$n"
    printf '%s\n' "$out" | awk '/Total|Extrinsic|Depth|Breadth/ {printf "%s=%s ", $1, $2} END {print ""}'
  done
done
