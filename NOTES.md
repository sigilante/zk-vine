# Notes

Append dated lines to Status; do not rewrite earlier ones.

## Measurements, 2026-11-21

Vine `cf0c325` (release build, Rust nightly-2025-11-11), Apple M4 Max, 16 cores.
Command: `bench/run.sh 4 6 8 10 12 14 16`, which runs each benchmark with `--breadth-first`.
Each row's checksum (the sum of `out[k]·(k+1)` mod 2³²) equals the Python reference's; for
n ≤ 256 the reference is itself checked against the O(n²) definition of the transform.
Counts include building the input and computing the checksum.

| log n | NTT | Interactions | Extrinsic calls | Depth | Breadth | Heap (bytes) |
|---|---|---|---|---|---|---|
| 4 | list | 11,197 | 3,469 | 2,285 | 4 | 19,824 |
| 4 | tree | 6,224 | 2,280 | 986 | 6 | 31,616 |
| 8 | list | 214,358 | 64,758 | 17,906 | 11 | 287,200 |
| 8 | tree | 127,315 | 46,879 | 1,111 | 114 | 921,840 |
| 12 | list | 4,698,602 | 1,419,690 | 263,861 | 17 | 4,469,216 |
| 12 | tree | 2,870,934 | 1,051,306 | 1,216 | 2,360 | 17,844,960 |
| 16 | list | 96,185,605 | 29,074,721 | 4,196,170 | 22 | 69,920,080 |
| 16 | tree | 59,633,568 | 21,752,828 | 1,321 | 45,142 | 249,682,496 |

Sizes 6, 10 and 14 were also run and fit the same pattern.

What the table shows:

1. **The data structure sets the depth.** On a list, depth grows in proportion to n
   (about 64 per element) and breadth stays near log n. On a tree, depth grows by 46 to 79
   for each four-fold increase in n, and breadth grows in proportion to n.
2. **Most of the tree NTT's depth is a fixed cost.** Depth is 986 at n = 16. The likely
   source is the 27-bit exponentiation that finds the root of unity; this is not yet measured.
3. **About a third of all interactions are extrinsic calls** (30% list, 36% tree). The rest
   is the net's own plumbing.
4. **Heap in breadth-first mode grows with breadth**: 250 MB at n = 2¹⁶ for the tree.

Wall time for the tree NTT at n = 2¹⁶, default (depth-first) schedule, one run each, not a
careful benchmark: 1,117 ms with no workers, 309 ms with 4, 177 ms with 8. The list NTT took
2,799 ms with no workers.

## Not done

- The inverse transform, and a round-trip test.
- An M31 transform: M31 has no large power-of-two subgroup, so it needs the circle-group
  NTT. `m31.vi` is field arithmetic only (checked by `bench/field_check.vi`, 2,000 steps).
- A cost for one field multiply in isolation, and the same kernels with a hypothetical
  `field_mul` extrinsic.
- Edge cases of the field code beyond the one pseudo-random sequence (0, p − 1, and so on).
- A hash (Poseidon2) and a Merkle tree.
- A licence.

## Scope (Neal, 2026-11-21)

A new ZK implementation targeting Vine, Hedera and interaction nets, as a demonstration.
The proof system is **not yet decided**; BabyBear and M31 are the starting fields. Remote:
`sigilante/zk-vine` (private).

Out of scope here:

- Combinator crossover work (pure S and SKI on interaction nets): `sigilante/ski-vine`.
- Proofs *about* net reduction (a STARK for interactions, as zkSKI is for SKI): undecided,
  and not started. A paper test comes first: constraints per interaction for a small system.
- Language back ends and tooling (for example a Hedera IR explorer): later, in other repositories.

## Observations about Vine made along the way

- `N32::mul_high` and `add_high` are `pub.numeric`, so outside code reaches the high word
  through `N64::mul_n32_n32` and a destructuring pattern.
- A function `ntt` in a module `ntt` could not be imported as `ntt::ntt` from another
  library ("cannot find `ntt` in `#zkvine::ntt`"); renaming the function to `forward`
  worked. Not investigated; it may be intended.
- A recursive enum matched with a wildcard arm must be declared `enum*`.

## Status

- 2026-11-21: Repository created (branch `master`, no commits yet). BabyBear, M31, list NTT
  and tree NTT written; all agree with the Python references at the sizes above.
- 2026-11-21: Scope set by Neal (above). Remote `origin` = `sigilante/zk-vine` added; first commit made locally, not pushed.
- 2026-11-21: Pushed `master` (4826d75) to `sigilante/zk-vine` with Neal's approval.
- 2026-11-22: This repository holds generic modules only (fields, transforms, and later
  hashes, Merkle and FRI checking), written and tested from public sources. Work that is
  specific to one consumer lives in separate repositories that depend on this one.
