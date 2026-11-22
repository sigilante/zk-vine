#!/bin/sh
# Usage: bench/sha256_ext_check.sh
#   VINE=path/to/vine (default: vine on PATH); RUNNER=path/to/zkvine-run
#   (default: runner/target/release/zkvine-run; build it with `cargo build -r` in runner/).
# Checks SHA-256 with the compression function as an extrinsic: every length from 0 to 130
# bytes against Python's hashlib, and the chained compression, with the cost of each run.
set -eu
VINE=${VINE:-vine}
cd "$(dirname "$0")/.."
RUNNER=${RUNNER:-runner/target/release/zkvine-run}
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
"$VINE" build bench/sha256_ext_lengths.vi --lib zkvine > "$tmp/lengths.iv"
got=$("$RUNNER" "$tmp/lengths.iv" --no-stats 2>&1)
want=$(python3 ref/sha256_ref.py lengths)
[ "$got" = "$want" ] || { echo "MISMATCH in lengths 0..130"; exit 1; }
echo "lengths 0..130 ok (extrinsic)"
for b in 1 2 101 201; do
  "$VINE" build bench/sha256_ext_bench.vi --lib zkvine --config blocks "$b" > "$tmp/chain.iv"
  out=$("$RUNNER" "$tmp/chain.iv" --breadth-first 2>&1)
  [ "$(printf '%s\n' "$out" | head -1)" = "$(python3 ref/sha256_ref.py chain "$b")" ] || { echo "MISMATCH blocks=$b"; exit 1; }
  printf 'blocks=%-3s ok ' "$b"
  printf '%s\n' "$out" | awk '/Total|Extrinsic|Depth|Breadth/ {printf "%s=%s ", $1, $2} END {print ""}'
done
