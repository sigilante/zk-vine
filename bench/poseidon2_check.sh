#!/bin/sh
# Usage: bench/poseidon2_check.sh
#   VINE=path/to/vine (default: vine on PATH); RUNNER=path/to/zkvine-run
#   (default: runner/target/release/zkvine-run).
# Checks Poseidon2 written in Vine, and as an extrinsic, against the Python reference on
# chains of permutations, and prints the cost of each run.
set -eu
VINE=${VINE:-vine}
cd "$(dirname "$0")/.."
RUNNER=${RUNNER:-runner/target/release/zkvine-run}
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
for n in 1 2 11 21; do
  want=$(cd ref && python3 poseidon2_ref.py "$n")
  out=$("$VINE" run bench/poseidon2_bench.vi --lib zkvine --config count "$n" --breadth-first --no-perf 2>&1)
  [ "$(printf '%s\n' "$out" | head -1)" = "$want" ] || { echo "MISMATCH (Vine) count=$n"; exit 1; }
  printf 'vine      count=%-2s ok ' "$n"
  printf '%s\n' "$out" | awk '/Total|Extrinsic|Depth|Breadth/ {printf "%s=%s ", $1, $2} END {print ""}'
  "$VINE" build bench/poseidon2_ext_bench.vi --lib zkvine --config count "$n" > "$tmp/p.iv"
  out=$("$RUNNER" "$tmp/p.iv" --breadth-first 2>&1)
  [ "$(printf '%s\n' "$out" | head -1)" = "$want" ] || { echo "MISMATCH (extrinsic) count=$n"; exit 1; }
  printf 'extrinsic count=%-2s ok ' "$n"
  printf '%s\n' "$out" | awk '/Total|Extrinsic|Depth|Breadth/ {printf "%s=%s ", $1, $2} END {print ""}'
done
