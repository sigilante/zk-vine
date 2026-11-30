#!/bin/sh
# Usage: bench/stark_check.sh [log_n ...]   (VINE=path/to/vine; default: vine on PATH)
# Runs the STARK prover in Vine on the Fibonacci example at each size; checks that its
# proof is the one `ref/stark_ref.py` produces, that the Python verifier accepts it, and
# that it refuses the same proof with one opened trace value changed. Prints the cost.
set -eu
VINE=${VINE:-vine}
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
trap 'command rm -rf "$tmp"' EXIT
for k in "${@:-6}"; do
  "$VINE" run bench/stark_bench.vi --lib zkvine --config log_n "$k" --breadth-first --no-perf > "$tmp/out" 2>&1
  sed -n 's/^proof //p' "$tmp/out" > "$tmp/proof.json"
  [ -s "$tmp/proof.json" ] || { echo "log_n=$k: no proof"; cat "$tmp/out"; exit 1; }
  grep -q "not of low degree" "$tmp/out" && { echo "log_n=$k: prover reports a degree failure"; exit 1; }
  python3 - "$k" "$tmp/proof.json" <<'PY'
import json, sys
sys.path.insert(0, "ref")
import stark_ref as R
k, path = int(sys.argv[1]), sys.argv[2]
mine = json.load(open(path))
ref = json.loads(json.dumps(R.prove(R.Fibonacci(k))))
assert mine == ref, f"log_n={k}: the Vine proof differs from the reference's"
assert R.verify(mine) is True, f"log_n={k}: refused: {R.verify(mine)}"
bad = json.loads(json.dumps(mine))
row = bad["queries"][0]["trace"][0][0]
row[0] = (row[0] + 1) % R.P
assert R.verify(bad) is not True, f"log_n={k}: a tampered proof was accepted"
print(f"log_n={k} ok: proof equals the reference's, accepted; tampered copy refused "
      f"({len(mine['fri_roots'])} FRI rounds, {len(json.dumps(mine)):,} bytes)", end=" ")
PY
  awk '/Total|Extrinsic|Depth|Breadth|Heap/ {printf "%s=%s ", $1, $2} END {print ""}' "$tmp/out"
done
