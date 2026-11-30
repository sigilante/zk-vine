# What a proving kernel costs on an interaction net

*Draft, 2026-11-30. Not yet published.*

A STARK prover spends its time in a few kernels: number-theoretic transforms, polynomial
arithmetic over a finite field, a hash, Merkle trees built from the hash, and FRI. This
repository writes those kernels in [Vine](https://github.com/VineLang/vine), a language
that compiles to interaction nets, and runs them on Vine's interaction-net machine, the
IVM. The question is the one an interaction-net processor raises: how much work does a
proving kernel make, and how much of it can run at once?

The table's rows come from one command, `bench/costs.sh`, and every run is first checked
against an independent Python reference in `ref/`; the other figures in the text are
arithmetic on those rows, except one earlier measurement, marked as such. The field is BabyBear
(p = 15·2²⁷ + 1). Poseidon2 and FRI use RISC Zero's published parameters (width 24; fold
by 16, blowup 4). All the arithmetic is in the net: the only operations the machine supplies
are its own 32-bit word operations (add, subtract, multiply and the high word of a product,
compare, bitwise), the kind of operations a processor's ALU provides. Vine's statistics call
these calls "extrinsic"; the table calls them *N32 ops*. Field multiplication, the hash, and everything above them
are interaction-net programs.

## The measurements

Vine at commit `cf0c325`, `vine run --breadth-first`. *Interactions* is the total count of
rewrites; *N32 ops* is how many of them were word operations; *depth* is the number of
parallel rounds the machine needed with unlimited cores; *breadth* is interactions divided by
depth, the average number that could run at once.

| Kernel | Interactions | N32 ops | Depth | Breadth |
|---|---:|---:|---:|---:|
| NTT on a list, 2⁸ | 214,317 | 64,717 | 17,906 | 11 |
| NTT on a tree, 2⁸ | 127,143 | 46,753 | 1,087 | 116 |
| NTT on a list, 2¹² | 4,698,725 | 1,419,833 | 263,841 | 17 |
| NTT on a tree, 2¹² | 2,868,378 | 1,048,776 | 1,212 | 2,366 |
| NTT on a list, 2¹⁶ | 96,186,901 | 29,076,017 | 4,196,177 | 22 |
| NTT on a tree, 2¹⁶ | 59,568,402 | 21,687,688 | 1,317 | 45,230 |
| Poseidon2, one permutation (marginal) | 42,467 | 20,375 | 4,220 | 10 |
| Low-degree extension (blowup 4) and a round trip, 2¹² | 21,872,061 | 7,908,036 | 2,500 | 8,748 |
| Division by x − z, twice, and an evaluation, 2¹² | 16,864,541 | 6,170,225 | 4,326 | 3,898 |
| Merkle tree, commit and one opening, 2¹⁰ rows | 89,488,043 | 42,578,526 | 48,716 | 1,836 |
| FRI commit phase, 2⁹ coefficients (one round) | 34,024,167 | 15,026,880 | 54,209 | 627 |
| FRI commit phase, 2¹¹ coefficients (one round) | 139,821,939 | 61,225,220 | 64,395 | 2,171 |

The Poseidon2 row is the difference between a chain of 21 permutations and a chain of one,
divided by 20, so it leaves out the benchmark's own setup. The other rows include building
their input and printing a checksum.

## What the table shows

**The shape of the data sets the depth.** The two NTTs do the same field arithmetic. One
holds its values in a list, the other in a balanced binary tree. At 2¹⁶ points the list
version needs 4.2 million rounds with about 22 interactions ready on average; the tree version needs 1,317 rounds with 45,000 ready on average, and does 38% fewer
interactions in all. On the tree, depth grows by about a hundred for each sixteen-fold
increase in size over the three sizes measured, consistent with logarithmic growth.
Nothing in the program says "parallel"; the parallelism is in how the data is shaped, and
reduction exposes it.

**Once the plumbing is gone, what is left is arithmetic.** Poseidon2 first written over
lists of 24 cost 87,193 interactions a permutation (an earlier measurement, in `NOTES.md`),
more than half of it pushing and popping lists. Generated as straight-line code over 24
named values, it costs 42,467, of which 20,375 are word operations: about 2.1 interactions
per word operation. The
lesson generalizes: in an interaction net, data structures are not free, and a kernel is
fast when its structure is as flat as its arithmetic allows.

**The hash is the critical path.** One permutation is narrow, about 10 interactions ready at
a time across 4,220 rounds, because each round of Poseidon2 depends on the last. A Merkle
tree of 2¹⁰ rows is about two thousand permutations, but its depth, 48,716, is close to
eleven and a half permutations end to end: about one per level of the tree, plus the leaf
hash. The work is wide; the time is set by the hash's own depth, once per level. FRI builds a
Merkle tree each round, so its depth, too, is mostly hashing. On a machine with many cores,
the transform
and the polynomial arithmetic parallelize almost perfectly, and the hash's sequential depth
is what remains.

**Word operations are 30% to 48% of the work.** The rest is structure, copying and
erasing, which the counts do not separate. That is the overhead an interaction-net processor exists to
make cheap.

## What this is not

- **Not a whole prover.** These are its kernels, each checked on its own. There is no
  constraint system, transcript or query phase here.
- **Not real sizes.** Production provers typically run much longer traces than these. The counts here
  grow roughly in proportion to size (FRI from 2⁹ to 2¹¹: 4.1 times), and breadth-first
  reduction keeps every ready interaction in memory, which at those sizes needs a different
  memory design than the IVM's.
- **Not timings.** Interaction counts and depth are properties of the program, the same on
  every machine. Wall-clock times depend on the machine and are not reported here.
- **Not constant time, and not reviewed for security.** Nothing here should protect anything.
- **One encoding.** Different data layouts give different numbers; the list and tree NTTs
  are one example of how large the difference can be.

## Reproduce

```sh
VINE=/path/to/vine bench/costs.sh
```

Needs a `vine` binary built from VineLang/vine at `cf0c325` and Python 3. It takes a few
minutes and about 1.2 GB of memory.
