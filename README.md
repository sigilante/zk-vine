# zkvine

A STARK prover for interaction-net reductions, and the proving kernels it is built from, written
in [Vine](https://github.com/VineLang/vine) and measured on the IVM in interactions, depth and
breadth.

## What this is

A proof lets someone check a computation's answer without redoing it. zkvine proves
**interaction-net reductions**. An interaction net is a graph that rewrites itself in small
local steps; given a public initial net and a public final net, the proof shows that one
rewrites to the other by legal steps. The reduction is written as a ledger with one row per
rewrite. Each row consumes two node records and produces new ones, so the proof needs no
memory argument (the part of a CPU-based proof that shows each read returns what was last
written). The prover is itself a Vine program; Vine compiles to an interaction net, and the
IVM runs it.

```mermaid
flowchart LR
    I["initial net<br/>(public)"] -->|"reduce<br/>(Python today)"| F["final net<br/>(public)"]
    T["trace:<br/>one row per rewrite"] --> P["STARK prover<br/>(in Vine)"]
    I -.-> P
    F -.-> P
    P --> Pr["proof"]
    Pr --> V{"verifier<br/>(Python)"}
    I -.-> V
    F -.-> V
    V -->|accept| A["initial reduces to final"]
    V -->|reject| N["proof refused"]
```

The nets proved today are random interaction-combinator nets generated from a seed;
compiling real programs to nets is not built.
[`docs/explainer.md`](docs/explainer.md) explains the whole thing in plain terms, with
diagrams; [`docs/net-proofs.md`](docs/net-proofs.md) has the argument and the measurements.

State: an experiment. The STARK prover in Vine proves that an interaction net reduced to its
normal form. Its proofs equal a Python reference's value for value, and the Python verifier
accepts them. The prover is built from kernels (two fields, an extension field, NTTs,
low-degree extension, Merkle trees, FRI, SHA-256 and Poseidon2), each checked against its
reference.

The proofs are not yet zero-knowledge (nothing hides the trace rows a proof opens), and the
parameters are a demonstration's. The code is not constant-time and has not been reviewed.
Do not use it to protect anything.

## Contents

| Path | Holds |
|---|---|
| `zkvine/babybear.vi` | BabyBear (p = 15·2²⁷ + 1): add, sub, Montgomery mul, pow, roots of unity |
| `zkvine/m31.vi` | Mersenne-31 (p = 2³¹ − 1): add, sub, mul |
| `zkvine/ext4.vi` | The degree-4 extension of BabyBear, modulo x⁴ + 11 |
| `zkvine/ntt.vi` | Radix-2 NTT over BabyBear on a `List[N32]` |
| `zkvine/tree_ntt.vi` | The same transform on a perfect binary tree |
| `zkvine/sha256.vi` | SHA-256 (FIPS 180-4): the compression function and the hash of a byte list |
| `zkvine/sha256_ext.vi` | SHA-256 with the compression function as an extrinsic |
| `zkvine/lde.vi` | Inverse transform and low-degree extension onto a shifted, larger domain, on trees |
| `zkvine/divide.vi` | Division of a polynomial by x - z as a scan over a tree, and evaluation at a point |
| `zkvine/fri.vi` | The prover's side of a FRI round with RISC Zero's parameters: evaluate, lay out the rows, fold by 16 |
| `zkvine/merkle.vi` | Merkle tree over the rows of column trees: commit, open, and the root a path leads to; the digest type and both hashes are passed in |
| `zkvine/stark.vi` | A STARK prover (DEEP-ALI with FRI): main and auxiliary traces, constraints from a closure |
| `zkvine/ledger_air.vi` | The ledger AIR: the constraints that make a trace a reduction of interaction combinators |
| `ledger/` | An executable model of the ledger AIR, with forged traces it must reject (`python3 ledger/test_model.py`: about a minute, needs `inets`) |
| `ref/stark_ref.py`, `ref/ledger_stark.py` | The STARK prover and verifier in Python, and the ledger AIR on it |
| `ref/segments.py` | A reduction proved in time segments with public boundaries, and the chain verifier |
| `zkvine/input.vi` | Random access to the runner's input file, through extrinsics |
| `zkvine/poseidon2_rounds.vi` | The Poseidon2 rounds as straight-line code (generated) |
| `zkvine/poseidon2.vi`, `poseidon2_ext.vi` | Poseidon2 over BabyBear (width 24), and the same with the permutation as an extrinsic |
| `tools/gen_poseidon2.py` | Writes the Poseidon2 constants, and the rounds as straight-line Vine, from the published `risc0-zkp` crate |
| `runner/` | `zkvine-run`: the IVM with this repository's extrinsics added (Rust) |
| `tests/` | Tests run by `vine test` |
| `bench/` | Benchmark programs and `run.sh` |
| `ref/` | Python references that print the same lines |
| `docs/explainer.md` | What the project proves, in plain terms, with diagrams |
| `docs/net-proofs.md` | Proving net reductions: the ledger, its soundness argument, the STARK as built, parallel proving |
| `bench/costs.sh`, `docs/costs.md` | The cost table of every kernel in the net, in one command, and a write-up of it |
| `NOTES.md` | Results, open questions, status log |

## Run

Needs a `vine` binary built from VineLang/vine (tested at commit `cf0c325`) and Python 3.
The scripts that use an extrinsic also need `runner/` built, which needs a checkout or
symlink of that repository at `runner/vine` and the Rust toolchain it pins
(`nightly-2025-11-11`): see `runner/README.md`.

```sh
VINE=/path/to/vine bench/run.sh 8 12 16      # the three NTTs, checked against ref/ntt_ref.py
VINE=/path/to/vine bench/lde_check.sh 8 12   # inverse transform and low-degree extension
VINE=/path/to/vine bench/divide_check.sh 8 12 # division by x - z, and evaluation at a point
VINE=/path/to/vine bench/merkle_check.sh     # Merkle tree (build runner/ first)
VINE=/path/to/vine bench/fri_check.sh 9 13   # FRI commit phase (build runner/ first)
vine run bench/field_check.vi --lib zkvine   # compare with: python3 ref/field_ref.py
vine test tests/sha256_test.vi --lib zkvine  # the FIPS 180-4 vectors
VINE=/path/to/vine bench/sha256_check.sh     # 131 lengths against hashlib, and the cost table
VINE=/path/to/vine bench/sha256_ext_check.sh # the same through the extrinsic (build runner/ first)
vine test tests/ext4_test.vi --lib zkvine    # the extension field
VINE=/path/to/vine bench/ext4_check.sh       # the same against the Python reference, and its cost
vine test tests/poseidon2_test.vi --lib zkvine  # Poseidon2: the published vectors
VINE=/path/to/vine bench/poseidon2_check.sh  # Poseidon2 in Vine and as an extrinsic, against Python
VINE=/path/to/vine bench/stark_check.sh 6 9  # the STARK on Fibonacci, against ref/stark_ref.py
VINE=/path/to/vine bench/ledger_check.sh     # the ledger STARK on a small net: Vine's proof equals Python's and verifies
python3 ref/segments.py 0 128 4              # Python prover: one reduction proved whole and in 4 segments
VINE=/path/to/vine bench/segments_check.sh 0 128 4  # heavy: the same in Vine (minutes, up to ~14 GB heap, 4 processes)
```

## Result so far

At n = 2¹⁶ the list NTT runs at depth 4,196,177 and breadth 22; the tree NTT at depth 1,317
and breadth 45,230, with 38% fewer interactions (re-measured 2026-11-23, after the root of
unity changed). The table and its conditions are in `NOTES.md`.

## Licence

MIT (see `LICENSE`), © 2026 N. E. Davis / Sigilante. The Poseidon2 round constants are
read from RISC Zero's published `risc0-zkp` crate (Apache-2.0) by `tools/gen_poseidon2.py`.
