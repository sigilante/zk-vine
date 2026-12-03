#!/bin/sh
# Usage: bench/ledger_check.sh [seed:log_n[:nodes] ...]   (VINE=path/to/vine; default: vine on PATH)
# For each case, writes the program `ref/ledger_case.py` makes (a random combinator net's
# reduction, with its statement and padded main trace), runs the STARK prover in Vine on it,
# and checks that the proof is the one `ref/ledger_stark.py` produces, that the Python
# verifier accepts it with the ledger AIR, and that it refuses a copy with one opened
# auxiliary value changed. Prints the cost.
set -eu
VINE=${VINE:-vine}
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
trap 'command rm -rf "$tmp"' EXIT
for c in "${@:-3:3}"; do
  seed=$(echo "$c" | cut -d: -f1)
  k=$(echo "$c" | cut -d: -f2)
  nodes=$(echo "$c:8" | cut -d: -f3)
  (cd ref && python3 ledger_case.py "$seed" "$k" "$nodes") > "$tmp/case.vi"
  "$VINE" run "$tmp/case.vi" --lib zkvine --breadth-first --no-perf > "$tmp/out" 2>&1
  sed -n 's/^proof //p' "$tmp/out" > "$tmp/proof.json"
  [ -s "$tmp/proof.json" ] || { echo "seed=$seed log_n=$k: no proof"; cat "$tmp/out"; exit 1; }
  if grep -q "not of low degree" "$tmp/out"; then
    echo "seed=$seed log_n=$k: prover reports a degree failure"; exit 1
  fi
  (cd ref && python3 - "$seed" "$k" "$nodes" "$tmp/proof.json") <<'PY'
import json, sys
import ledger_case as C, ledger_stark as L, stark_ref as R
seed, k, nodes, path = int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
mine = json.load(open(path))
ref = json.loads(json.dumps(R.prove(C.case(seed, k, nodes))))
assert mine == ref, f"seed={seed} log_n={k}: the Vine proof differs from the reference's"
assert R.verify(mine, L.Ledger) is True, R.verify(mine, L.Ledger)
bad = json.loads(json.dumps(mine))
row = bad["queries"][0]["aux"][0][0]
row[0] = (row[0] + 1) % R.P
assert R.verify(bad, L.Ledger) is not True, "a tampered proof was accepted"
air = C.case(seed, k, nodes)
print(f"seed={seed} log_n={k} nodes={nodes} ok ({len(air.rows)} rows, "
      f"{sum(r['sI'] for r in air.rows)} interactions): proof equals the reference's, accepted; "
      f"tampered copy refused ({len(json.dumps(mine)):,} bytes)", end=" ")
PY
  awk '/Total|Extrinsic|Depth|Heap/ {printf "%s=%s ", $1, $2} END {print ""}' "$tmp/out"
done
