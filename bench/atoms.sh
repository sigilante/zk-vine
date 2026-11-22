#!/bin/sh
# Usage: bench/atoms.sh   (VINE=path/to/vine; default: vine on PATH)
# Prints, for each small operation in bench/atoms_bench.vi, what one application costs in a
# chain: interactions, extrinsic calls among them, and depth. Each figure is the difference
# between chains of 2,000 and 1,000, divided by 1,000, less the cost of the empty loop.
set -eu
VINE=${VINE:-vine}
cd "$(dirname "$0")/.."
measure() {
  "$VINE" run bench/atoms_bench.vi --lib zkvine --config op "$1" --config count "$2" --breadth-first --no-perf 2>&1 |
    awk '/Total/ {t=$2} /Extrinsic/ {e=$2} /Depth/ {d=$2} END {gsub("_","",t); gsub("_","",e); gsub("_","",d); print t, e, d}'
}
per() {
  a=$(measure "$1" 1000)
  b=$(measure "$1" 2000)
  echo "$a $b" | awk '{printf "%.1f %.1f %.1f", ($4-$1)/1000, ($5-$2)/1000, ($6-$3)/1000}'
}
base=$(per empty)
printf '%-12s %14s %14s %10s\n' operation interactions extrinsic depth
printf '%-12s %14s %14s %10s   (the loop itself, with the test of `op`)\n' empty $base
for op in n32_add n32_mul fork call branch bb_add bb_sub bb_mul ext_add ext_mul list_rotate; do
  echo "$(per $op) $base" | awk -v op="$op" '{printf "%-12s %14.1f %14.1f %10.1f\n", op, $1-$4, $2-$5, $3-$6}'
done
