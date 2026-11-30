#!/bin/sh
# Usage: bench/costs.sh            (VINE=path/to/vine; default: vine on PATH)
# The cost table of docs/costs.md, in one command. Every kernel runs in the net: the only
# extrinsics are Vine's own N32 operations (no runner/ needed). Each run's output is first
# checked against its Python reference in ref/; a mismatch stops the script. Counts are
# from `vine run --breadth-first`, so depth and breadth are those of a machine with
# unlimited parallelism. Takes a few minutes and about 1.2 GB.
set -eu
VINE=${VINE:-vine}
cd "$(dirname "$0")/.."
printf '%-34s %14s %12s %10s %9s\n' kernel interactions "N32 ops" depth breadth
# row LABEL BENCH "CONFIGS" "REFERENCE COMMAND" MODE
#   MODE checksum: compare the text after "checksum = " on the first line;
#   MODE lines: compare the first lines of output with the reference's, all of them.
row() {
  out=$("$VINE" run "bench/$2" --lib zkvine $3 --breadth-first --no-perf 2>&1)
  want=$(sh -c "$4")
  [ -n "$want" ] || { echo "EMPTY REFERENCE: $1"; exit 1; }
  case $5 in
    checksum)
      got=$(printf '%s\n' "$out" | head -1 | sed 's/.*checksum = //')
      want=$(printf '%s\n' "$want" | sed 's/.*checksum = //') ;;
    lines)
      n=$(printf '%s\n' "$want" | wc -l | tr -d ' ')
      got=$(printf '%s\n' "$out" | head -"$n") ;;
  esac
  [ "$got" = "$want" ] || { echo "MISMATCH: $1"; exit 1; }
  printf '%s\n' "$out" | awk -v l="$1" '
    $1=="Total" {t=$2} $1=="Extrinsic" {e=$2} $1=="Depth" {d=$2} $1=="Breadth" {b=$2}
    END {gsub("_", ",", t); gsub("_", ",", e); gsub("_", ",", d); gsub("_", ",", b);
         printf "%-34s %14s %12s %10s %9s\n", l, t, e, d, b}'
}
for k in 8 12 16; do
  row "NTT on a list, 2^$k" ntt_bench.vi "--config log_n $k" "python3 ref/ntt_ref.py $k" checksum
  row "NTT on a tree, 2^$k" tree_ntt_bench.vi "--config log_n $k" "python3 ref/ntt_ref.py $k" checksum
done
row "Poseidon2, one permutation" poseidon2_bench.vi "--config count 1" "cd ref && python3 poseidon2_ref.py 1" lines
row "Poseidon2, chain of 21" poseidon2_bench.vi "--config count 21" "cd ref && python3 poseidon2_ref.py 21" lines
row "LDE (blowup 4) + round trip, 2^12" lde_bench.vi "--config log_n 12" "python3 ref/lde_ref.py 12 2" lines
row "Division by x - z (x2) + eval, 2^12" divide_bench.vi "--config log_n 12" "cd ref && python3 divide_ref.py 12" lines
row "Merkle commit + open, 2^10 rows" merkle_bench.vi "--config log_n 10 --config index 1" "cd ref && python3 merkle_ref.py 10" lines
row "FRI commit phase, 2^9 coeffs" fri_bench.vi "--config log_n 9" "cd ref && python3 fri_ref.py 9" lines
row "FRI commit phase, 2^11 coeffs" fri_bench.vi "--config log_n 11" "cd ref && python3 fri_ref.py 11" lines
