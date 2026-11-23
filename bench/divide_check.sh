#!/bin/sh
# Usage: bench/divide_check.sh [log_n ...]   (VINE=path/to/vine; default: vine on PATH)
# Checks division by x - z as a scan (two divisions in a row) and evaluation at a point
# against plain synthetic division and a Horner sum in Python, and prints the cost.
set -eu
VINE=${VINE:-vine}
cd "$(dirname "$0")/.."
for k in "${@:-8}"; do
  out=$("$VINE" run bench/divide_bench.vi --lib zkvine --config log_n "$k" --breadth-first --no-perf 2>&1)
  got=$(printf '%s\n' "$out" | head -1)
  want=$(cd ref && python3 divide_ref.py "$k")
  [ "$got" = "$want" ] || { echo "MISMATCH log_n=$k: got '$got', want '$want'"; exit 1; }
  printf 'log_n=%-2s ok ' "$k"
  printf '%s\n' "$out" | awk '/Total|Extrinsic|Depth|Breadth/ {printf "%s=%s ", $1, $2} END {print ""}'
done
