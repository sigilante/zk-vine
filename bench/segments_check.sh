#!/bin/sh
# Usage: bench/segments_check.sh SEED NODES K [HEAP]   (VINE=path/to/vine; default: vine on PATH)
# HEAP is the IVM heap per run (default 24G; a 2^9 trace needs more than the IVM's default).
# Needs /usr/bin/time. Runs the whole trace first, then the segments, back to back.
# Proves one reduction with the STARK prover in Vine twice: once whole, and once as K time
# segments (ref/segments.py) run as K concurrent processes. Checks that every proof equals
# the Python reference's, that the whole proof verifies, and that the segment proofs chain
# from the initial net to the final net. Prints the wall time and IVM counters of each run.
set -eu
VINE=${VINE:-vine}
seed=$1 nodes=$2 k=$3 heap=${4:-24G}
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
trap 'command rm -rf "$tmp"' EXIT
(cd ref && python3 - "$seed" "$nodes" "$k" "$tmp") <<'PY'
import sys
import ledger_case as C, ledger_stark as L, segments as S
seed, nodes, k, tmp = int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
air, rows = L.honest_air(seed, nodes=nodes)
open(f"{tmp}/whole.vi", "w").write(C.vine(air))
for j, s in enumerate(S.split(air, k)):
    open(f"{tmp}/seg{j}.vi", "w").write(C.vine(s))
print(f"seed {seed}, {nodes} nodes: {len(rows)} rows, 2^{air.log_n} padded; "
      f"{k} segments of {[len(s.rows) for s in S.split(air, k)]} rows")
PY
run() {  # name
  /usr/bin/time -p "$VINE" run "$tmp/$1.vi" --lib zkvine --breadth-first --no-perf --heap "$heap" \
    > "$tmp/$1.out" 2> "$tmp/$1.time"
  sed -n 's/^proof //p' "$tmp/$1.out" > "$tmp/$1.json"
}
cost() {  # name
  awk '/Total|Depth|Heap/ {printf "%s=%s ", $1, $2} /^real/ {printf "wall=%ss", $2}' \
    "$tmp/$1.out" "$tmp/$1.time"
}
start=$(date +%s)
run whole
echo "whole:     $(cost whole)"
mid=$(date +%s)
j=0
while [ $j -lt "$k" ]; do run "seg$j" & j=$((j + 1)); done
wait
end=$(date +%s)
j=0
while [ $j -lt "$k" ]; do echo "segment $j: $(cost seg$j)"; j=$((j + 1)); done
echo "wall: whole $((mid - start)) s, $k segments concurrently $((end - mid)) s"
(cd ref && python3 - "$seed" "$nodes" "$k" "$tmp") <<'PY'
import json, sys
import ledger_stark as L, segments as S, stark_ref as R
seed, nodes, k, tmp = int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
air, _ = L.honest_air(seed, nodes=nodes)
whole = json.load(open(f"{tmp}/whole.json"))
assert whole == json.loads(json.dumps(R.prove(air))), "whole: differs from the reference"
assert R.verify(whole, L.Ledger) is True
segs = [json.load(open(f"{tmp}/seg{j}.json")) for j in range(k)]
for j, (p, s) in enumerate(zip(segs, S.split(air, k))):
    assert p == json.loads(json.dumps(R.prove(s))), f"segment {j}: differs from the reference"
ok = S.verify_chain(segs, air.interface, air.initial, air.final)
assert ok is True, ok
print("ok: every Vine proof equals the reference's; the whole proof verifies; the segments chain")
PY
