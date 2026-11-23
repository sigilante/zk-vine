#!/bin/sh
# Usage: bench/lde_check.sh [log_n ...]   (VINE=path/to/vine; default: vine on PATH)
# Checks the inverse transform (a round trip) and the low-degree extension (blowup 4, onto
# the coset 31 * H) against the Python reference, and prints the cost of both together.
set -eu
VINE=${VINE:-vine}
cd "$(dirname "$0")/.."
for k in "${@:-8}"; do
  out=$("$VINE" run bench/lde_bench.vi --lib zkvine --config log_n "$k" --breadth-first --no-perf 2>&1)
  got=$(printf '%s\n' "$out" | head -1)
  want=$(python3 ref/lde_ref.py "$k" 2)
  [ "$got" = "$want" ] || { echo "MISMATCH log_n=$k: got '$got', want '$want'"; exit 1; }
  printf 'log_n=%-2s ok ' "$k"
  printf '%s\n' "$out" | awk '/Total|Extrinsic|Depth|Breadth|Heap/ {printf "%s=%s ", $1, $2} END {print ""}'
done
