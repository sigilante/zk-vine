#!/bin/sh
# Usage: bench/run.sh [log_n ...]   (VINE=path/to/vine; default: vine on PATH)
# Runs the three NTT benchmarks (list, tree, tree in natural-order layout) at each size,
# checks each checksum against the Python reference, and prints interactions, extrinsic
# calls, depth, breadth and heap.
set -eu
VINE=${VINE:-vine}
cd "$(dirname "$0")/.."
for k in "${@:-8}"; do
  want=$(python3 ref/ntt_ref.py "$k" | sed 's/.*checksum = //')
  for b in ntt tree_ntt; do
    out=$("$VINE" run bench/${b}_bench.vi --lib zkvine --config log_n "$k" --breadth-first --no-perf 2>&1)
    got=$(printf '%s\n' "$out" | head -1 | sed 's/.*checksum = //')
    [ "$got" = "$want" ] || { echo "MISMATCH $b log_n=$k: got $got, want $want"; exit 1; }
    printf '%-8s log_n=%-2s ok ' "$b" "$k"
    printf '%s\n' "$out" | awk '/Total|Extrinsic|Depth|Breadth|Heap/ {printf "%s=%s ", $1, $2} END {print ""}'
  done
  out=$("$VINE" run bench/tree_ntt_bench.vi --lib zkvine --config log_n "$k" --config msb true --breadth-first --no-perf 2>&1)
  got=$(printf '%s\n' "$out" | head -1 | sed 's/.*checksum = //')
  [ "$got" = "$want" ] || { echo "MISMATCH tree_ntt msb log_n=$k: got $got, want $want"; exit 1; }
  printf '%-8s log_n=%-2s ok ' "tree msb" "$k"
  printf '%s\n' "$out" | awk '/Total|Extrinsic|Depth|Breadth|Heap/ {printf "%s=%s ", $1, $2} END {print ""}'
done
