#!/bin/sh
# Usage: bench/fri_check.sh [log_n ...]
#   VINE=path/to/vine (default: vine on PATH); RUNNER=path/to/zkvine-run
#   (default: runner/target/release/zkvine-run).
# Checks the FRI commit phase (evaluate, commit, fold by 16; Poseidon2 as an extrinsic)
# against the Python reference: every round's root and a checksum of the final coefficients. The
# reference also checks the fold against the one a verifier computes from a row.
set -eu
VINE=${VINE:-vine}
cd "$(dirname "$0")/.."
RUNNER=${RUNNER:-runner/target/release/zkvine-run}
tmp=$(mktemp -d)
trap 'command rm -rf "$tmp"' EXIT
for k in "${@:-9}"; do
  want=$(cd ref && python3 fri_ref.py "$k")
  "$VINE" build bench/fri_bench.vi --lib zkvine --config log_n "$k" --config extrinsic true > "$tmp/f.iv"
  out=$("$RUNNER" "$tmp/f.iv" --breadth-first 2>&1)
  rounds=$(printf '%s\n' "$want" | wc -l | tr -d ' ')
  [ "$(printf '%s\n' "$out" | head -"$rounds")" = "$want" ] || { echo "MISMATCH log_n=$k"; exit 1; }
  printf 'log_n=%-2s rounds=%s ok ' "$k" "$((rounds - 1))"
  printf '%s\n' "$out" | awk '/Total|Extrinsic|Depth|Breadth/ {printf "%s=%s ", $1, $2} END {print ""}'
done
