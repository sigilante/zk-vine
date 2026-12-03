# zkVine

A system of zero-knowledge-proving kernels written in [Vine](https://github.com/VineLang/vine), measured on the IVM in interactions, depth and breadth.

<img width="1280" height="720" alt="image" src="https://github.com/user-attachments/assets/36b92107-d2b6-4ac8-b5ab-a759dd603667" />

**Status ~2026.12.4:  the code is experimental and non-hiding.  We have implemented two fields, an extension field, three NTTs (one in natural-order layout), low-degree extension, a Merkle tree, and the commit phase of FRI, SHA-256 and Poseidon2.**

Start with the [explainer](./docs/explainer.md).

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
| `zkvine/input.vi` | Random access to the runner's input file, through extrinsics |
| `zkvine/poseidon2_rounds.vi` | The Poseidon2 rounds as straight-line code (generated) |
| `zkvine/poseidon2.vi`, `poseidon2_ext.vi` | Poseidon2 over BabyBear (width 24), and the same with the permutation as an extrinsic |
| `tools/gen_poseidon2.py` | Writes the Poseidon2 constants, and the rounds as straight-line Vine, from the published `risc0-zkp` crate |
| `runner/` | `zkvine-run`: the IVM with this repository's extrinsics added (Rust) |
| `tests/` | Tests run by `vine test` |
| `bench/` | Benchmark programs and `run.sh` |
| `ref/` | Python references that print the same lines |
| `bench/costs.sh`, `docs/costs.md` | The cost table of every kernel in the net, in one command, and a write-up of it |
| `NOTES.md` | Results, open questions, status log |

## Using it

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
```

## Results thus far

At n = 2¹⁶ the list NTT runs at depth 4,196,177 and breadth 22; the tree NTT at depth 1,317
and breadth 45,230, with 38% fewer interactions (re-measured 2026-11-23, after the root of
unity changed). The table with its conditions are given in [`NOTES.md`](NOTES.md).

## Licence

MIT (see `LICENSE`), © 2026 N. E. Davis / Sigilante for [ZeroAttest](https://zeroattest.com). The Poseidon2 round constants are read from RISC Zero's published `risc0-zkp` crate (Apache-2.0) by `tools/gen_poseidon2.py`.
