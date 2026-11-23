#!/bin/sh
# Usage: bench/merkle_check.sh
#   VINE=path/to/vine (default: vine on PATH); RUNNER=path/to/zkvine-run
#   (default: runner/target/release/zkvine-run).
# Checks the Merkle tree (commit, open, root_of; two columns, Poseidon2) against the Python
# reference, with the hash written in Vine and as an extrinsic, and prints the costs.
set -eu
VINE=${VINE:-vine}
cd "$(dirname "$0")/.."
RUNNER=${RUNNER:-runner/target/release/zkvine-run}
tmp=$(mktemp -d)
trap 'command rm -rf "$tmp"' EXIT
show() {
  printf '%s\n' "$1" | awk '/Total|Extrinsic|Depth|Breadth/ {printf "%s=%s ", $1, $2} END {print ""}'
}
for k in 1 4; do
  want=$(cd ref && python3 merkle_ref.py "$k")
  out=$("$VINE" run bench/merkle_bench.vi --lib zkvine --config log_n "$k" --config index 1 --breadth-first --no-perf 2>&1)
  [ "$(printf '%s\n' "$out" | head -1)" = "$want" ] || { echo "MISMATCH (Vine) log_n=$k"; exit 1; }
  printf 'vine      log_n=%-2s ok ' "$k"
  show "$out"
done
for k in 4 10 14; do
  want=$(cd ref && python3 merkle_ref.py "$k")
  "$VINE" build bench/merkle_bench.vi --lib zkvine --config log_n "$k" --config extrinsic true > "$tmp/m.iv"
  out=$("$RUNNER" "$tmp/m.iv" --breadth-first 2>&1)
  [ "$(printf '%s\n' "$out" | head -1)" = "$want" ] || { echo "MISMATCH (extrinsic) log_n=$k"; exit 1; }
  printf 'extrinsic log_n=%-2s ok ' "$k"
  show "$out"
done
