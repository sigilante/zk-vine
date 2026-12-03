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

This table was measured on 2026-11-21 with 31^15 as the root of unity. With 137 (since
2026-11-23) the figures differ by under 1%: for example the tree NTT at n = 16 is 1,002
deep, and at 2^16 it is 1,317 deep with breadth 45,230.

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

## SHA-256, 2026-11-22

`zkvine/sha256.vi`, written from FIPS 180-4. Same build and machine as above.

Checks, all passing:

- `vine test tests/sha256_test.vi --lib zkvine`: the standard vectors (the empty message,
  "abc", the 448-bit message, one million "a"). A copy of the test with one digest altered
  fails and exits 1, so the harness does report failures.
- `bench/sha256_check.sh`: one message of every length from 0 to 130 bytes gives the digest
  Python's hashlib gives (131 of 131); and the chained compression function agrees with an
  independent Python transcription of the standard at 1, 2, 101 and 201 blocks.

Cost, with `--breadth-first`, from the difference between 101 and 201 chained compressions
(and, for the whole hash, between 6,400 and 12,800 bytes):

| | Interactions | Of which extrinsic calls | Depth | Breadth |
|---|---|---|---|---|
| One compression | 4,238 | 2,511 | 1,080 | about 4 |
| One 64-byte block through `hash` | 6,616 | 3,133 | 1,080 | about 6 |

- 60% of a compression is extrinsic calls: the 32-bit additions, rotations and logic.
- Depth is about 17 per round. The rounds form a chain, so one hash is sequential; breadth
  has to come from hashing many things at once.
- Packing bytes into blocks from a `List` costs about 2,400 interactions per block on top of
  the compression.
- One million bytes: 103,383,232 interactions, 1.8 s with no workers, heap high-water
  142 MB (one run).

These figures are for the version that waits for its state (below). Before that change a
compression was 4,200 interactions at depth 1,130.

**The stall with 8 workers, explained** (same day). It was not slowness. The IVM divides
the heap among workers when they start, about 1/(N+1) each: 455 MB apiece for 8 workers
on the 4 GiB default. Hashing 512,000 bytes has a heap high-water mark of about 597 MB, most
of it in one worker; that worker ran out, panicked ("OOM"), and the dispatch thread waited
for it for ever (0% CPU). With `-H 16G` the same run finishes in 513 ms; with 2 workers
(1.3 GiB each) it finishes in 520 ms. A draft report is in
`~/Code/english-ivy/outreach/issues/worker-oom-hang-draft/`.

**Our own problem, which that exposed, and its fix.** `hash` needed about 1.2 KB of heap
per input byte (597 MB for 512,000 bytes). The block loop runs off the length of the byte
list, which is known at once, so every block's 64 rounds were built before the state from
the previous block existed. Memory grew with the total work.

The fix is in `compress`: it tests a word of the incoming state (`h0 ^ h0 == 0`, always
true) and builds the rounds inside the branch. A test on a value cannot be decided until
the value exists, so each compression is built only when its state arrives.

| 512,000 bytes | Before | After |
|---|---|---|
| Heap high-water, no workers | 597 MB | 73 MB |
| With 8 workers, default heap | hangs (worker out of memory) | 835 ms |

What is left is the byte list itself: a `List` of N bytes alone has the same high-water
mark as hashing it (9.2 MB for 64,000 bytes, about 144 bytes of heap per byte). The cost of
the gate is 38 interactions per compression. A chain of compressions driven by a counter
(`bench/sha256_bench.vi`) never had the problem: 77 KB of heap at 100 blocks and at 1,000.

The general point: on the IVM a call is built as soon as it is made, whether or not its
inputs are ready. A long sequential computation has to be made to wait for its own data.

## SHA-256 compression as an extrinsic, 2026-11-22

`runner/` is a small Rust binary: the IVM with the standard extrinsics plus
`zk:sha256:compress` (24 words in, 8 out). `zkvine/sha256_ext.vi` calls it. The Vine
compression function in `sha256.vi` is the reference it is checked against.

Checks (`bench/sha256_ext_check.sh`), all passing: every length from 0 to 130 bytes agrees
with hashlib through the extrinsic; the chained compression agrees at 1, 2, 101 and 201
blocks; the Rust function passes the two FIPS examples in its own unit tests.

| One compression | Interactions | Of which extrinsic calls | Depth |
|---|---|---|---|
| In Vine (`sha256::compress`) | 4,238 | 2,511 | 1,080 |
| As an extrinsic (`sha256_ext::compress`) | 102 | 34 | 53 |

So the extrinsic is about 42 times cheaper in interactions and 20 times shallower. Its 102
interactions are not the hash: they are the packing of 24 inputs and 8 outputs through
binary extrinsic nodes, since an IVM extrinsic takes two values or returns two.

What this settles: an out-of-tree binary can add extrinsics to the IVM using only public
parts of the `ivm` and `ivy` crates, and a Vine program compiled by the stock `vine build`
can call them. What it does not give: `vine run`, `vine test` and the REPL for such
programs; they go through `vine build` and the runner.

## The degree-4 extension field, 2026-11-22

`zkvine/ext4.vi`: BabyBear[x] / (x⁴ + 11), four Montgomery-form coefficients, lowest degree
first. Addition, subtraction, negation, scaling by a base element, multiplication, inverse
(zero inverts to zero). `babybear::inv` was added for it.

Checks, all passing:

- `vine test tests/ext4_test.vi --lib zkvine`: x⁴ = −11; identities; commutativity,
  associativity and distributivity on fixed elements; a·a⁻¹ = 1; 0⁻¹ = 0; scaling and the
  embedding of the base field.
- `bench/ext4_check.sh`: a 200-step fold mixing every operation agrees with
  `ref/ext4_ref.py`. The reference multiplies polynomials and reduces, and inverts by raising
  to the power p⁴ − 2, so it shares nothing with the closed formula in `ext4.vi`. It also
  checks that x⁴ + 11 is irreducible, by the criterion for binomials (Lidl and
  Niederreiter, Theorem 3.75).
- Chains of 100 and 200 multiplications, and of inversions, give the reference's values
  (`bench/ext4_check.sh` compares them with `ref/ext4_ref.py chain`).

| One operation | Interactions | Of which extrinsic calls | Depth |
|---|---|---|---|
| Multiplication | 475 | 215 | 43 |
| Inversion (plus one addition) | 1,749 | 814 | 640 |

The inversion's depth is the base-field inverse, a 31-bit exponentiation done step by step.

## Poseidon2, 2026-11-22

`zkvine/poseidon2.vi`: Poseidon2 over BabyBear, width 24, 8 full and 21 partial rounds,
S-box x⁷, and the sponge on it (rate 16, output 8, no padding). The parameters are those of
RISC Zero's Poseidon2 (their published `risc0-zkp` crate, Apache-2.0); `tools/gen_poseidon2.py`
reads the constants from the crate and writes them for the Vine code, the Rust runner and
the Python reference. `zkvine/poseidon2_ext.vi` is the same with the permutation as the
extrinsic `zk:poseidon2:permute` (24 in, 24 out) in `runner/`.

Checks, all passing:

- `vine test tests/poseidon2_test.vi --lib zkvine`: the two vectors published with the
  parameters (one permutation; the hash of 32 elements).
- `bench/poseidon2_check.sh`: chains of 1, 2, 11 and 21 permutations followed by a hash,
  in Vine and through the extrinsic, agree with `ref/poseidon2_ref.py`.
- `cargo test` in `runner/`: the published permutation vector, on the Rust implementation.

| One permutation | Interactions | Of which extrinsic calls | Depth |
|---|---|---|---|
| In Vine | 87,193 | 30,330 | 12,524 |
| As an extrinsic | 461 | 149 | 73 |

(Measured with the cells in lists, as first written. Since 2026-11-23 the rounds are
straight-line code and a permutation in Vine is 42,469 interactions, 4,212 deep: see
"Poseidon2 without lists".)

A permutation in Vine is about 1,350 field multiplications; it was written on lists of 24. Like `compress`,
`permute` waits for its input before building its rounds.

## Random-access input, 2026-11-22

`zkvine/input.vi` and three extrinsics in `runner/` (`zk:input:len`, `byte`, `word`) read the
file given to the runner with `--input`. `bench/input_check.sh` compares them with Python on
a 1,003-byte file and with no file.

Why: input through `IO` is a chain. Reading 223 KB from stdin a byte at a time has depth
2.9 million (about 13 per byte), whatever is done with it afterwards. Reads through these
extrinsics do not wait on one another.

## Prover lower layers, begun 2026-11-23

`lde.vi`: `inverse` (the forward transform with the inverse root, then a scale), and
`extend`, which takes values on the domain of size 2^k to values on a domain 2^m times
larger, shifted by a constant. `bench/lde_check.sh` compares a round trip and an extension
(blowup 4, shift 31) with Python. Both together, `--breadth-first`:

| Rows | Interactions | Depth | Breadth |
|---|---|---|---|
| 2^8 | 999,723 | 2,311 | 432 |
| 2^12 | 21,872,061 | 2,500 | 8,748 |

`merkle.vi`: a tree of digests in the shape of the column trees. `commit` hashes each row
(one value from each column) and each pair of children; `open` returns the siblings from
the top down without consuming the tree; `verify` checked a path. The hash was a parameter.
(Rewritten the same day: see "Merkle node cost" below. There are now two hashes, `leaf` and
`node`, and `root_of` in place of `verify`.)
Because the trees are indexed least-significant bit first, rows i and i + n/2 (the points
x and -x) are siblings at the bottom. `bench/merkle_check.sh` compares the root with Python
and checks a good path, a wrong row and a wrong index. Two columns, Poseidon2 as an
extrinsic, commit plus one opening and three verifications:

| Rows | Interactions | Depth | Breadth |
|---|---|---|---|
| 2^10 | 1,673,305 | 5,594 | 299 |
| 2^14 | 26,365,028 | 6,977 | 3,778 |

Depth grows by about 350 per level in both; the work is wide. These are figures for this
encoding, as elsewhere.

## Merkle node cost, 2026-11-23

Measured in a chain, with the permutation as an extrinsic: a node hash written as
`hash(left ++ right)` on list digests cost 630 interactions and 285 of depth, of which the
permutation was 498 and 57. The rest was joining and splitting lists. `merkle.vi` is now
generic in the digest type, with separate `leaf` and `node` hashes, and
`poseidon2_ext::compress` passes two 8-tuples straight to the extrinsic. The same
benchmark as above:

| Rows | Interactions | Depth | Breadth |
|---|---|---|---|
| 2^10 | 1,229,903 (was 1,673,305) | 3,199 (was 5,594) | 384 |
| 2^14 | 19,509,986 (was 26,365,028) | 3,632 (was 6,977) | 5,371 |

A level now adds about 108 of depth, against about 350. Leaf hashing still goes through
lists. Calls to the generic functions need the digest type written out
(`merkle::commit[D, _, _](...)`): left to inference, the compiler reports "search limit
reached when finding impl of trait `Fork[?]`".

## A transform in natural-order layout, 2026-11-23

`tree_ntt::forward_msb` gives the same values as `forward` in a tree indexed
most-significant bit first, which is the layout of an array in natural order. A Merkle tree
over it has rows i and i + 1 as siblings, as RISC Zero's trees do, and the 2^k points that
differ in the top k bits are one position in each of the 2^k subtrees k levels down, so
`merkle::commit` over those subtrees as columns puts a whole coset in one leaf. Checked by
`bench/run.sh` against the same reference: at 2^12, 3,234,304 interactions against
2,868,378 for `forward`, depth 1,213 against 1,212.

## FRI commit phase, 2026-11-23

`fri.vi` follows RISC Zero's parameters and layout (fold 16, blowup 4, a Merkle row holding
one coset of 16 extension values coordinate by coordinate). The polynomial stays in
coefficient form: a fold by 16 with mix m sends coefficient 16k + j to m^j times it, summed
into coefficient k, and coefficients 16k + j for fixed j are one subtree four levels down
a least-significant-bit-first tree. So a fold is a sum of 16 subtrees, with no
interpolation. Each round evaluates with `forward_msb`, and the 16 subtrees four levels
down each coordinate's values are the columns for `merkle::commit`.

`bench/fri_check.sh` compares every round's root and a checksum of the final coefficients with
`ref/fri_ref.py`, which also checks the coefficient fold against the fold a verifier
computes from a row (interpolate 16 values, evaluate at mix / x). The mix is taken from the
root as a stand-in for a transcript. Poseidon2 as an extrinsic, `--breadth-first`:

| Coefficients | Rounds | Interactions | Depth | Breadth |
|---|---|---|---|---|
| 2^9 | 1 | 7,079,750 | 9,690 | 730 |
| 2^13 | 2 | 149,107,985 | 14,941 | 9,979 |
| 2^14 | 2 | 313,615,614 | 15,923 | 19,695 |

Not written: the transcript, the final polynomial's commitment, the queries (rows and
truncated paths), and the seal's word order. Not yet judged by a RISC Zero verifier: the
roots agree with our own reference only.

## Division by x - z as a scan, 2026-11-23

A DEEP quotient divides a polynomial by x - z. Synthetic division (RISC Zero's
`poly_divide`) takes each quotient coefficient from the one above it: a chain as long as
the polynomial, about 43 of depth per coefficient here, so about 700,000 at 2^14.

`divide.vi` does it as a scan. Quotient coefficient i is the value at z of the
coefficients above i. A pass up a tree in index order finds each right half's value at z;
a pass down gives each half the value of everything above it. About two extension
multiplications per coefficient (synthetic division has one), and a depth of twice the
tree's. The coefficients are reordered into index order and back (`reverse`, no
arithmetic). `evaluate` is the one-pass form for a base-field polynomial at an extension
point: the even part at x^2 plus x times the odd part at x^2.

`bench/divide_check.sh` compares two divisions in a row and one evaluation with plain
synthetic division and a Horner sum in Python (the quotient's checksum, both remainders,
the value). Both divisions and the evaluation together, `--breadth-first`:

| Coefficients | Interactions | Depth | Breadth |
|---|---|---|---|
| 2^8 | 972,737 | 3,623 | 268 |
| 2^12 | 16,864,476 | 4,326 | 3,898 |
| 2^14 | 70,315,170 | 4,823 | 14,579 |

## Poseidon2 without lists, 2026-11-23

Profiled by stopping the permutation after each stage (a scratch copy with a `stage`
switch). Per permutation, with lists: the first matrix 1,700 interactions; each full round
4,665; each of the 21 partial rounds 2,294; 87,190 in all by this method (87,193 in the table). A partial round's arithmetic
is about 925 (one S-box, a sum of 24, 24 multiplications by the diagonal, 24 additions),
so more than half its cost was popping, pushing and walking lists, and instantiating the
table of constants each round.

`poseidon2_rounds.vi` (generated by `tools/gen_poseidon2.py`) is the same permutation as
straight-line code: 24 named cells, one function per round, the constants written in
place, the sum of 24 as a tree. `poseidon2::permute` converts its list once at each end.

| Per permutation | Interactions | Depth | Word operations |
|---|---|---|---|
| with lists | 87,193 | 12,514 | not recorded |
| straight-line | 42,469 | 4,212 | about 20,400 |

That is about 2.1 interactions per word operation, the ratio of the single operations
measured by `bench/atoms.sh`: what is left is the arithmetic. The published vectors and
`bench/poseidon2_check.sh` pass. Programs that hash with Poseidon2 in Vine (the "vine" rows of the
Merkle table above, and anything built on them) now cost about half what was recorded;
those rows were not re-measured. Nor was the division table, which moved by under 0.01%
when `quotient` began finding the depth itself.

## Not done

- An M31 transform: M31 has no large power-of-two subgroup, so it needs the circle-group
  NTT. `m31.vi` is field arithmetic only (checked by `bench/field_check.vi`, 2,000 steps).
- A cost for one field multiply in isolation, and the same kernels with a hypothetical
  `field_mul` extrinsic.
- Edge cases of the base-field code beyond the one pseudo-random sequence (0, p − 1, and so on).
- A faster base-field inverse than exponentiation.
- SHA-256 over a tree or array of bytes instead of a `List`.

## Scope (Neal, 2026-11-21)

A new ZK implementation targeting Vine, Hedera and interaction nets, as a demonstration.
The proof system is **not yet decided**; BabyBear and M31 are the starting fields. Remote:
`sigilante/zk-vine`.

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
- 2026-11-22: SHA-256 added with tests and measurements (above). Vine's own test runner is in use: `#[test]` functions run by `vine test`.
- 2026-11-22: The 8-worker stall traced to the per-worker heap split and an unnoticed worker panic; heap appetite of `hash` noted.
- 2026-11-22: `compress` now waits for its state; heap for 512,000 bytes fell from 597 MB to 73 MB. All checks rerun and passing.
- 2026-11-22: `runner/` added with the `zk:sha256:compress` extrinsic; `sha256_ext.vi`; checks passing.
- 2026-11-22: `ext4.vi` added with tests, reference and measurements.
- 2026-11-22: Poseidon2 added, in Vine and as an extrinsic, with tests and measurements.
- 2026-11-22: Corrections from a documentation review (the Angel): comments on `root`, `permute` and `compress`; two figures; the extension-field chains are now compared with the reference by `bench/ext4_check.sh`; build needs in the README.
- 2026-11-22: Input extrinsics added to the runner, with `input.vi`.
- 2026-11-23: `lde.vi` and `merkle.vi` added (branch `prover-layers`).
- 2026-11-23: Merkle tree made generic in the digest; tuple digests and a direct two-digest hash.
- 2026-11-23: `forward_msb` added.
- 2026-11-23: `fri.vi`: the commit phase of FRI in RISC Zero's layout.
- 2026-11-23: `babybear::root_27` is now 137, RISC Zero's generator of the subgroup of order
  2^27 (it was 31^15), so that a domain's points come in their order. Found when a seal in
  their layout was refused by a verifier for it: the same set of points, in another order.
  Also `Tree::at_msb`, `Tree::natural`, `Hashes::layer`, `Hashes::open_msb`.
- 2026-11-23, after review: `merkle::root_of` takes the tree's depth and returns nothing for
  a path of another length or an index beyond the tree (it ignored both). The benchmark
  checks both. Tables above re-measured with the root 137 (LDE, `forward_msb`, FRI).
  `Hashes::layer`, `open_msb`, `Tree::at_msb` and `natural` have no check of their own
  here. A `Tree` does not record
  whether it is indexed least- or most-significant bit first: the caller must know.
  `merkle::commit` does not check that its columns are non-empty and of one shape.
- 2026-11-23: `divide.vi`: division by x - z as a scan, and evaluation at a point (branch `deep-division`).
- 2026-11-23: Poseidon2 rounds generated as straight-line code: 42,469 interactions per permutation, from 87,193.
- 2026-11-23, after review (Gnome): `divide::quotient` finds the trees' depth itself; passing a wrong `levels` had given a wrong quotient with no error. Every probe of `quotient`, `evaluate` and `reverse` at the edges (no points, a zero point, a repeated point, depth 0 and 1, an exactly divisible polynomial) agreed with an independent Python model.
- 2026-11-23, after review (Angel): notes marked where later work superseded them. For the "search limit reached ... Fork[?]" error on generic calls, the Vine maintainers' advice is to drop the `*` from the type parameter and list `Fork[T], Drop[T]` after the `fn` bound.
- 2026-11-30: `bench/costs.sh` (every kernel in the net, each checked against its reference) and `docs/costs.md`, a write-up of the table (branch `writeup`). `bench/fri_bench.vi` now hashes in Vine by default; `fri_check.sh` passes `--config extrinsic true`.
- 2026-11-30: `docs/costs.md` supersedes the Merkle rows above (now measured with Poseidon2 in Vine). Its Poseidon2 row (42,467 interactions, depth 4,220) is the marginal cost from chains of 1 and 21, so it differs slightly from the single-permutation figures above.
- 2026-12-01: A STARK prover in Vine (`zkvine/stark.vi`, branch `stark`): the Fibonacci example end to end (trace, composition, z, DEEP, FRI, 32 queries), written out as JSON. At 2^6 and 2^9 its proof is identical to `ref/stark_ref.py`'s and the Python verifier accepts it (`bench/stark_check.sh`). Cost at 2^9: 564M interactions, 38 s, 1.9 GB. At 2^6, depth 559k for the prover with its queries; writing the proof out as one string adds 24M interactions and 9.7M depth (strings are joined sequentially), so the depth reported by the check is the serialiser's, not the prover's.
- 2026-12-01: Step 3 (branch `ledger-stark`): the STARK prover in Vine proves combinator reductions. `ref/ledger_stark.py` puts the model's AIR on `ref/stark_ref.py` (now with an auxiliary phase); `zkvine/ledger_air.vi` is the same in Vine on a generic `stark::prove`. `bench/ledger_check.sh`: at 2^3-2^5 (up to 31 rows, 23 interactions) the Vine proof equals the reference's and the Python verifier accepts it; at 2^9 (one FRI fold) also, for 3.09B interactions, 66 s, 13.6 GB heap (needs `--heap 24G`; the default heap OOMs at ~4.6 GB). Reviewed: Wizard (sound; range lookup relies on the record bus, now stated), Chevalier (no forgery; a quadratic union-find hang, unchecked log_n, raising on malformed input, unbound extra coordinates, many encodings of one proof: all fixed, with regression tests). Order check is now a lookup into the row-index table instead of limbs (net-proofs.md section 9).
- 2026-12-01: `docs/net-proofs.md` sections 10 (where nets fit in ZK, and their limits) and 11 (parallel proving and verifying: witness generation needs no sequential pre-pass, segments by region joined on the bus by a shared challenge or a multiset digest, aggregation tree; the verifier stays succinct but gains little; the cross-segment order check is open). Analysis only, unreviewed except for prose (Grammarian).
- 2026-12-01 (branch `segments`): serial vs segmented proofs of one trace. `ref/segments.py` cuts a trace into K time segments with public boundaries (renamed, born 0, links allowed), proves each with the unchanged ledger STARK, and chains them (`python3 ref/segments.py test`: splits valid, chain closes; reordered, truncated, spliced and early-stopped chains refused). 320 rows at 2^9: Python prover 7.7 s whole, 2.1 s wall in 4 segments (8.1 s CPU), 1.2 s in 8; proof bytes 2.2 MB to 7.3 MB / 13.3 MB. Vine (`bench/segments_check.sh 0 128 4`): whole 204 s, 3.09B interactions, 14.1 GB heap; 4 concurrent segments 43 s, 0.82B and 3.6 GB each; every proof equals the reference's. Machine shared with other jobs. net-proofs.md section 11.
- 2026-12-01 (branch `segments`, after review: Wizard sound-with-gaps, Chevalier no forgery, Angel): the chain verifier now requires the final net canonical (an internal name aliased by + p had been accepted); docstring and section 11 say acceptance implies initial ->* final up to internal names, not the converse (canon is order-dependent), and that the error is about K times one proof's; the tests' patched well-formedness check is restored before the chain tests, which now include the aliased final; test count corrected to 8 nets of 12 seeds. Vine rerun back to back: whole 260 s, 4 concurrent segments 59 s each, one segment alone 35 s (whole is superlinear: 3.75x the interactions, 7.5x the time); section 9's 66 s for the same 3.09B interactions is not reproduced. Dropped the unsourced 125M / depth 2.0M parallelism figure.
- 2026-12-04: docs/explainer.md (plain-terms guide with Mermaid diagrams) and a README overview; reviewed by the Angel (claims vs code) and the Grammarian, fixes applied; README's light commands (ledger_check.sh, stark_check.sh 6) rerun and pass.
