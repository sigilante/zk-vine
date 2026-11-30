# Proving that an interaction net reduced: a paper test

*Draft, 2026-11-30. Estimates, not an implementation. The soundness argument in §2 has not
been reviewed and must be before anything is built on it.*

## 0. The question

Can a STARK prove "this net, reduced, gives this result" more cheaply than by proving a
conventional zkVM running an interaction-net reducer? The test asked for in `NOTES.md`
("constraints per interaction for a small system") is answered here on paper, for Lafont's
interaction combinators and then for the IVM's five agents, with the IVM's own statistics
from this repository's kernels supplying the numbers that decide it.

The proof system assumed is RISC Zero's kind: an AIR over BabyBear (p = 15·2²⁷ + 1), with
extension-field challenges, LogUp-style lookups and FRI. Column and constraint counts below
are estimates from writing the constraints out by hand. Where a number is a guess, it says so.

## 1. The idea: a ledger, not a memory

A zkVM proves a RAM machine: every load and store goes through a memory argument that sorts
or permutes accesses by address and time and checks that each read returns the last write.
An interaction-net reducer run inside a zkVM pays that price for its heap, on top of the
cost of the reducer's instructions.

An interaction net needs none of it. A reduction is a sequence of steps, each of which
removes two nodes joined at their principal ports and adds a bounded number of new ones.
Every wire joins exactly two ports. So a reduction can be stated as a **ledger**:

- A **record** is a live node: `(kind, param, born, w0, w1, w2)`, where `w0` is the name of
  the wire on its principal port, `w1` and `w2` the wires on its auxiliary ports, `param` a
  label or value, and `born` the row that produced it.
- A **row** of the trace is one step. It *consumes* two records that share `w0` and
  *produces* the records the rule's right-hand side gives.
- **Fresh wire names** come from the row: the i-th new wire of row k is named from (k, i). No
  allocator, no free list, no addresses.
- **Balance.** One LogUp sum states that the initial net plus every produced record equals
  every consumed record plus the final net, as multisets. The initial and final nets are
  public (or committed); their terms are computed by the verifier.
- **Order.** Balance alone is not enough: it admits a "reduction" in which row 5 consumes
  what row 7 produces and row 7 what row 5 produces. Each row therefore checks `born < k` for
  both records it consumes, a range check.
- **Fusion.** An annihilation joins wires: in γ ⋈ γ, the wire on one node's first auxiliary
  port is joined to the wire on the other's second. Names cannot be merged in place, so the row
  produces a **link** record `(a, b)` saying the two wires are one. A later row resolves it:
  a node whose principal wire is `a`, plus the link, becomes the same node with principal
  wire `b` (and two links in a chain become one). This is the indirection the IVM itself
  performs when it links two ports.

## 2. Why balance and order give a reduction (sketch, unreviewed)

Suppose the initial net is well formed: each wire name occurs in exactly two port slots (or
once, for a free wire of the interface). Each rule's right-hand side preserves that, and fresh
names are unique by construction. Records are consumed at most once, because the multiset
balance pairs each consumption with one production (or one initial record), with multiplicities
far below p. Order gives each consumed record an earlier producer. So, by induction on k, the
records live before row k form a well-formed net, both records row k consumes are in it, and
because they share their principal wire, they are joined there: an active pair. Row k is then
a legal step, and the records left after the last row are the net that the steps produce. By
strong confluence, any order of steps that reaches a normal form reaches the same one, so the
prover may choose the order.

Points this sketch passes over, for the review: the soundness of LogUp's multiplicities over
BabyBear; that a link joins exactly the right two wires (orientation of `(a, b)`); free wires
of the interface; that a row cannot consume a record with itself; and what the claim is when
reduction does not reach a normal form.

## 3. Lafont's interaction combinators

Three agents: ε (no auxiliary ports), γ and δ (two each). Six rules: γ⋈γ and δ⋈δ annihilate
(two links), γ⋈δ commutes (four nodes, four fresh wires), ε meets γ or δ (two erasers), ε⋈ε
(nothing).

Row kinds: an interaction, a link resolution, a link merge, padding.

| Main columns (base field) | Count |
|---|---:|
| Kind of each consumed record, one-hot over {ε, γ, δ, link} | 8 |
| `born` of each consumed record | 2 |
| Wires of the two records (the shared principal wire once, except in link rows) | 6 |
| Row kind selectors | 3 |
| Range-check limbs for `k − born − 1` (two 15-bit limbs per record) | 4 |
| **Main, total** | **23** |

The row index k and the fresh names are preprocessed or computed, not committed.

LogUp terms per row: 2 consumed records, at most 4 produced (γ⋈δ), 4 range lookups: 10. The
fields of a produced record are selector-weighted sums of the row's columns (degree 2), so the
record's fingerprint, a random linear combination of its fields, has degree 2, and each term's
inverse column satisfies a degree-3 constraint. That is 10 inverse columns and one running sum,
each in the degree-4 extension: **44 base columns**.

| Constraints | Count |
|---|---:|
| Booleans (kinds, row kinds) | 11 |
| One kind per record; at most one row kind | 3 |
| Shared principal wire in an interaction row | 1 |
| Kinds allowed by the row kind (a resolution takes a node and a link, and so on) | 3 |
| Limb decompositions of `k − born − 1` | 2 |
| LogUp inverses | 10 |
| Running sum | 1 |
| **Total** | **31, degree at most 3** |

So about **67 base-field cells per row**, plus a shared 2¹⁵-row range table. Rows per
interaction are 1, plus the link rows: at most two per annihilation.

## 4. The IVM

The IVM's agents are a binary combinator with a 16-bit label, the eraser, the graft (a
reference to a named net), extrinsic values (N32, F32, IO, branch tables) and extrinsic
functions (`merge` and `split`). What the ledger adds:

- **Parameters.** A label, a net identifier, a function identifier, or a 32-bit value. An N32
  does not fit in one BabyBear element, so values take two 16-bit limbs: about 3 more columns
  per record.
- **Extrinsic calls.** A call row consumes the function node and its value and produces the
  result. The arithmetic itself is a lookup into a separately proved ALU table with 16-bit
  limbs: one more LogUp term per row, the result's two limbs, an operation code. Word
  operations are 30% to 48% of interactions in our kernels (`docs/costs.md`), so the ALU
  table's rows matter: at a guessed 25 cells a row, about 10 cells per interaction.
- **The merge turn.** A `merge` whose second operand is not yet a value is turned around
  before the call (uncounted in the IVM's statistics). In the ledger that is a row of its own,
  or a rule that consumes three records; either costs one more input record's columns.
- **Rule selectors.** Twenty rules, selected by the pair of kinds: about 20 columns if
  materialized to keep degrees at 3.
- **Grafts.** A graft row consumes the graft node and its partner and produces the named net's
  first records, read from a preprocessed table of templates; continuation rows produce the
  rest, at most four records each.

That is roughly 65 main and 56 auxiliary columns: **about 120 base cells per row**, plus about
10 per interaction for the ALU table. These counts are estimates; the IVM's twenty rules were
not written out constraint by constraint.

### Rows per interaction, measured

The test the ledger could fail is the extra rows: links (fusion) and graft continuations. Both
can be bounded from the IVM's own statistics. Each annihilation creates at most two links, and
each link costs at most one later row. Every record a graft continuation produces is a node
the IVM allocates, and the IVM counts its allocations (two 8-byte words a node,
`ivm/src/runtime/allocator.rs`; the count includes wire cells, so it is an upper bound). So

  rows per interaction ≤ 1 + 2 · (annihilations / interactions) + (nodes allocated / interactions) / 4.

From `vine run` (default schedule) on this repository's kernels:

| Kernel | Interactions | Annihilate | Nodes allocated | Bound on rows per interaction |
|---|---:|---:|---:|---:|
| Poseidon2, chain of 21 | 992,783 | 13% | 1.13 per interaction | 1.54 |
| NTT on a tree, 2¹² | 2,868,378 | 28% | 1.21 | 1.86 |
| NTT on a list, 2¹² | 4,698,725 | 44% | 1.37 | 2.22 |
| Merkle tree, 2⁶ rows | 6,447,290 | 13% | 1.13 | 1.54 |
| FRI commit phase, 2⁹ | 34,024,167 | 18% | 1.16 | 1.65 |

The bound is between 1.5 and 2.2 rows per interaction. With about 120 cells a row and 10 for
the ALU, the ledger costs **roughly 190 to 280 base cells per IVM interaction**.

## 5. The baseline: a zkVM running a reducer

The IVM as built retires about **295 instructions per interaction** on an Apple M4 Max
(macOS `time -l`, the difference between two sizes so that compilation and start-up cancel:
the tree NTT at 2¹⁰ and 2¹², 293; Poseidon2 chains of 1 and 21, 296). That is ARM64, with
64-bit port words, the IVM's scheduler and its host dispatch included. A RISC-V guest would
differ: 64-bit ports cost two words on rv32, while a reducer written for the guest could drop
the scheduler. Each guest instruction is a cycle of the zkVM's circuit, plus memory-argument
work for every load and store; we have not checked the current width of RISC Zero's rv32im
circuit.

Even on generous assumptions (50 instructions per interaction, 100 cells per cycle, a guess),
the zkVM route costs about 5,000 cells per interaction, against about 250 for the ledger: a
factor of twenty. At the IVM's own 295 instructions it is closer to a hundred. **The ledger
passes the paper test** on the condition that the soundness argument of §2 holds.

## 6. What linearity buys

Everything the zkVM's memory argument exists for is absent: no read-modify-write, no "previous
value" witness, no sort by address and time, no allocator, no page tables. A record is written
once and read once. That is also what makes segments cheap: a trace split into segments is
joined by the set of records live at the boundary, each consumed exactly once later, with one
more multiset check across segments (as SP1 joins its segments' memory with a global digest)
and no paging of memory in and out.

## 7. Further ideas, not yet tested

- **Prove only what reaches the output.** By confluence, a partial reduction's output is a
  prefix of the full one, and erasure and copying that never reach the IO chain need not be
  proved. The proved counts would then not be the IVM's.
- **Name fused wires ahead of time.** The prover knows the whole run, so it could give wires
  that will fuse the same name from birth and drop the link rows. Soundness is subtle: a fusion
  claimed but never performed could join unconnected nodes. Test by searching small nets for
  fake certificates.
- **Fold one parallel round at a time** (the IVM's depth as the number of folding steps). This
  leaves the RISC Zero model, so it is listed for completeness.

## 8. Next steps

1. Review §2 (the Wizard) and the sizing (the Chevalier, for the cross-segment check).
2. Write the combinators' AIR as a small executable model: a Python trace generator from
   `inets` and a constraint checker, with tampered traces that must fail.
3. Measure rows per interaction exactly (link rows actually used, template sizes) by
   instrumenting a reducer, replacing the bound of §4.
4. Measure a reducer in a zkVM for the baseline, replacing the guess of §5.
