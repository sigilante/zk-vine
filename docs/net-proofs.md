# Proving that an interaction net reduced: a paper test

*Draft, 2026-11-30, revised after review (the Wizard) the same day. Estimates, not an
implementation. §2's argument holds with the constraints listed there; it is a sketch, not a
proof, and the cross-segment check of §6 is unreviewed.*

## 0. The question

Can a STARK prove "this net reduces to that one" more cheaply than by proving a
conventional zkVM running an interaction-net reducer? The test asked for in `NOTES.md`
("constraints per interaction for a small system") is answered here on paper, for Lafont's
interaction combinators and then for the IVM's agents, with the IVM's own statistics from
this repository's kernels supplying the numbers that decide it.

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
  label or value, and `born` the row that produced it (0 for the initial net).
- A **row** k ≥ 1 of the trace is one step. It *consumes* two records that share `w0` and
  *produces* the records the rule's right-hand side gives.
- **Fresh wire names** are pairs (k, i): the i-th new wire of row k. Initial names are pairs
  (0, i). The two halves enter the fingerprint with separate challenge coefficients, so names
  are distinct by construction and cannot wrap. No allocator, no free list, no addresses.
- **Balance.** One LogUp sum states that the initial net plus every produced record equals
  every consumed record plus the final net, as multisets. The initial and final nets are
  public, and the verifier computes their terms.
- **Order.** Balance alone is not enough: it admits a "reduction" in which row 5 consumes
  what row 7 produces and row 7 what row 5 produces. Each row therefore checks `born < k` for
  both records it consumes, by range-checking `k − born − 1` in [0, 2³⁰). (The STARK of §9
looks it up in the n-row table of row indices instead.)
- **Fusion.** An annihilation joins wires: the wire on one node's auxiliary port is joined to
  the wire on the other's. Names cannot be merged in place, so the row produces a **link**
  record `(a, b)` saying the two wires are one: an identity agent with two slots. A later row
  resolves it: a node whose principal wire is one end of the link, plus the link, becomes the
  same node with principal wire the other end; and two links that share an end become one.
  This is the indirection the IVM itself performs when it links two ports.

## 2. Why balance and order give a reduction

Every record a row produces carries `born = k`, and k is fixed by the trace, so all records
with one fingerprint come from one row or from the initial net. Balance pairs each
consumption with a production; order makes the production earlier. So the records row k
consumes are among those live before it: the initial net plus everything produced before k,
minus everything consumed before k.

The invariant, counting a link as a record with two slots: in the live records before row k,
every internal wire name occurs in exactly two slots, every interface name in one, and no
fresh name of row k or later occurs at all. Each rule preserves it, slot by slot (checked in
review for γ⋈δ, the annihilations, ε against γ or δ, ε⋈ε, resolution and merge). So the two
records row k consumes, which share `w0` in their principal slots, are the two ends of that
wire: an active pair, and row k is a legal step. Resolution and merge rows are the identity on
the net with links contracted; interaction rows are real interactions on it.

This holds only if the AIR enforces the following, which the first draft left out:

1. **Fresh names as pairs**, disjoint from the initial names (§1).
2. **Equalities in link rows.** A resolution row checks that the node's principal wire is an
   end of the link (an orientation bit chooses which); a merge row checks that the two links
   share an end. Without these a resolution row could rewire any node to any wire.
3. **Fixed multiplicities.** Whether a produced or consumed record exists must be a fixed
   function of the row's selectors, never a free column; otherwise a prover could drop records
   (leaving a false final net) or duplicate them.
4. **A row cap.** The order check is sound only for at most p − 2³⁰ = 939,524,097 rows, and
   the range bus only while it has fewer than p lookups in all: at four a row, at most
   (p − 1)/4 = 503,316,480 rows. That second cap binds. (Found by the Chevalier, who forged
   a cycle in a scaled-down field by looking one value up exactly p times; the first draft of
   this note claimed the first cap was enough.) The record bus, at two consumptions a row,
   cannot wrap below it. Across segments with a global k (§6) the cap is on the whole run;
   time segments with public boundaries (§11) restart k, so the cap is per segment.
5. **Canonical values.** Every column, and every field of the initial and final nets, must
   be an integer in [0, p). The bus reads values mod p; a final net whose wire is written as
   name + p balances the bus while passing a normality test as a different wire (the
   Chevalier's second attack, which worked on the model).
6. **A public initial net**, checked by the verifier to be well formed. If it were only
   committed, its well-formedness would need its own proof.
7. **For the IVM, also:** continuation tokens for grafts and label tests (§4).

**What is proved.** "The initial net reduces to this net", with the final net's names
depending on the order the prover chose, and links possibly left in it. To claim "this is the
result", the verifier must also check that the final net is normal once links are contracted,
and compare it up to renaming. For Lafont's combinators, strong confluence lets the prover
choose any order. For the IVM it is assumed rather than shown here: extrinsic calls, IO and
the merge turn need their own argument.

## 3. Lafont's interaction combinators

Three agents: ε (no auxiliary ports), γ and δ (two each). Six rules: γ⋈γ and δ⋈δ annihilate
(two links), γ⋈δ commutes (four nodes, four fresh wires), ε meets γ or δ (two erasers), ε⋈ε
(nothing). Row kinds: an interaction, a link resolution, a link merge, padding.

These counts are those of the executable model in `ledger/model.py` (§8), not estimates.

| Main columns (base field) | Count |
|---|---:|
| Row kind selectors (interaction, resolution, merge) | 3 |
| Kind of each consumed record, one-hot over {ε, γ, δ, link} | 8 |
| `born` of each consumed record | 2 |
| Wires of the two records, three each, each name a pair (k, i) | 12 |
| Rule selectors, kept as columns so that degrees stay at 3 | 7 |
| Orientation bits for link rows | 2 |
| The "other ends" a link row produces, kept as columns for the same reason | 4 |
| Range-check limbs for `k − born − 1` (two 15-bit limbs per record) | 4 |
| **Main, total** | **42** |

The row index k is preprocessed; fresh names are computed from it.

| Row constraints (base field) | Count |
|---|---:|
| Booleans (row kinds, kinds, rule selectors, orientation) | 20 |
| At most one row kind; one kind per consumed record | 3 |
| Rule selectors defined from the kinds (degree 3) | 7 |
| No link in an interaction; a node and a link to resolve; two links to merge | 5 |
| Shared principal wire (interaction) | 2 |
| Link-end equalities and other ends (resolution, merge) | 10 |
| Limb decompositions of `k − born − 1` | 2 |
| **Total** | **49, degree at most 3** |

LogUp terms per row: 2 consumed records, at most 4 produced (γ⋈δ), 4 range lookups: 10. Every
gate and every field of a record is of degree at most 2 in the main columns, so a record's
fingerprint, a random linear combination of its fields, is too, and each term's inverse
constraint `h·(α − fp) − gate` is of degree 3. Ten inverse columns and one running sum, each in
the degree-4 extension: **44 base columns** and 11 extension-field constraints. Padding rows
need no constraints of their own, since every gate is a multiple of a selector.

So about **86 base-field cells per row**, plus a shared 2¹⁵-row range table. Rows per
interaction are 1 plus the link rows, and each link row removes one live link, so there are at
most two per annihilation. On 251 random nets the model used 1.43 rows per interaction in all
(765 interactions, 325 link rows).

## 4. The IVM

The IVM's agents are a binary combinator with a 16-bit label, the eraser, the graft (a
reference to a named net), extrinsic values and extrinsic functions (`merge` and `split`).
What the ledger adds:

- **Parameters.** A label, a net identifier, a function identifier, or a 32-bit value. An N32
  does not fit in one BabyBear element, so values take two 16-bit limbs: about 3 more columns
  per record.
- **Label tests.** Two combinators annihilate when their labels are equal and commute when
  they differ. Equality is a degree-2 check; inequality needs an inverse witness column.
  Grafts likewise branch on whether a label is zero. Without the inequality a prover could
  commute two nodes the IVM would annihilate.
- **Extrinsic calls.** A call row consumes the function node and its value and produces the
  result. The arithmetic itself is a lookup into a separately proved ALU table with 16-bit
  limbs: one more LogUp term per row, the result's two limbs, an operation code. Word
  operations are 30% to 48% of interactions in our kernels (`docs/costs.md`), so the ALU
  table's rows matter: at a guessed 25 cells a row, about 10 cells per interaction. The IVM's
  error flags (an invalid pair, a failed call) must either be public outputs or have no rows.
- **The merge turn.** A `merge` whose second operand is not yet a value is turned around
  before the call; the IVM does not count it. In the ledger it is a row of its own. The call
  that follows reads a value two steps away, which is sound as two legal steps provided the
  row checks that the value's principal wire is the function's auxiliary wire.
- **Rule selectors.** About 20 columns, materialized to keep degrees at 3.
- **Grafts.** A graft row consumes the graft node and its partner and produces the named net's
  first records, read from a preprocessed table of templates. Continuation rows produce the
  rest, at most four records each. Each continuation row consumes and produces a **token**
  record (the graft's row, the template, the position), so that a continuation cannot reuse
  another expansion's wire names; balance and order bind it like any record. Templates must
  be checked once, offline, to use each internal wire exactly twice.
- **Scope.** Boxed host values (`ivm:pair`, lists, `ivm:ref`, which holds a wire inside a
  value) do not fit a 32-bit parameter, and a wire hidden in a value breaks the slot count.
  The ledger as written covers N32, F32, IO and branch tables only.

With wire names as pairs, that is roughly 80 main and 60 auxiliary columns: **about 140 base
cells per row**, plus about
10 per interaction for the ALU table. These counts are estimates; the IVM's rules were not
written out constraint by constraint.

### Rows per interaction, bounded

The test the ledger could fail is the extra rows: links, graft continuations and merge turns.
Each can be bounded from the IVM's own statistics:

- each annihilation creates at most two links, and each link costs at most one later row;
- a template with B binary nodes has at most 3B + 1 nullary agents (erasers, constants,
  graft references), which the IVM keeps inline and never allocates, so a graft needs at most
  B continuation rows; and every binary node the IVM allocates from a template counts toward
  its allocation statistic (two 8-byte words a node, `ivm/src/runtime/allocator.rs`; wire
  cells are counted too, so this overestimates);
- each merge turn allocates a node, so turns are covered by the same statistic.

So

  rows per interaction ≤ 1 + 2 · (annihilations / interactions) + (nodes allocated / interactions).

The first draft divided the last term by four, on the false premise that every record a
template produces is an allocated node; the review found a counterexample. From `vine run`
(default schedule) on this repository's kernels:

| Kernel | Interactions | Annihilate | Nodes allocated | Bound on rows per interaction |
|---|---:|---:|---:|---:|
| Poseidon2, chain of 21 | 992,783 | 13% | 1.13 per interaction | 2.39 |
| NTT on a tree, 2¹² | 2,868,378 | 28% | 1.21 | 2.77 |
| NTT on a list, 2¹² | 4,698,725 | 44% | 1.37 | 3.25 |
| Merkle tree, 2⁶ rows | 6,447,290 | 13% | 1.13 | 2.38 |
| FRI commit phase, 2⁹ | 34,024,167 | 18% | 1.16 | 2.51 |

The bound is between 2.4 and 3.3 rows per interaction. It is loose: it charges a row for
every allocation and for every link, whether or not one is needed. With about 140 cells a row and 10 for the
ALU, the ledger costs **at most about 350 to 470 base cells per IVM interaction**. Measuring
the rows exactly (next steps) would tighten this.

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
the zkVM route costs about 5,000 cells per interaction, against at most about 470 for the
ledger: a factor of more than ten. At the IVM's own 295 instructions it is about sixty.
**The ledger passes the paper test**, with the constraints of §2 and §4 in place.

## 6. What linearity buys

Everything the zkVM's memory argument exists for is absent: no read-modify-write, no "previous
value" witness, no sort by address and time, no allocator, no page tables. A record is written
once and read once. That is also what makes segments cheap: a trace split into segments is
joined by the set of records live at the boundary, each consumed exactly once later, with one
more multiset check across segments (as SP1 joins its segments' memory with a global digest)
and no paging of memory in and out. The row index k must then be global across segments, and
the row cap of §2 applies to the whole run. This part is unreviewed.

## 7. Further ideas, not yet tested

- **Prove only what reaches the output.** Erasure and copying that never reach the IO chain
  might be left out of the proof. Whether the output of a partial reduction can be trusted
  needs its own argument: confluence gives a common reduct, not a prefix.
- **Name fused wires ahead of time.** The prover knows the whole run, so it could give wires
  that will fuse the same name from birth and drop the link rows. Soundness is subtle: a fusion
  claimed but never performed could join unconnected nodes. Test by searching small nets for
  fake certificates.
- **Fold one parallel round at a time** (the IVM's depth as the number of folding steps). This
  leaves the RISC Zero model, so it is listed for completeness.

## 8. Next steps

1. ~~An executable model of the combinators' AIR.~~ Done: `ledger/model.py` and
   `ledger/test_model.py` (2026-11-30). Honest traces of 251 random nets are accepted, and
   249 of them have the same normal form and interaction count as `inets` (the other two the
   same count); eleven kinds of forged trace are rejected, each by the check aimed at it; the
   balanced cycle of §1 is accepted when the order check is switched off; every constraint is
   checked numerically to be of degree at most 3. The model checks what a STARK would prove;
   it commits to nothing and runs no FRI.
2. Measure rows per interaction exactly (link rows actually used, template sizes) by
   instrumenting a reducer, replacing the bound of §4.
3. Measure a reducer in a zkVM for the baseline, replacing the guess of §5.
4. Review §6 (the Chevalier).
5. ~~Prove the AIR with a STARK.~~ Done for small nets (2026-12-01); see §9.

## 9. As built: the STARK

`ref/ledger_stark.py` puts the model's AIR on a toy STARK (`ref/stark_ref.py`: DEEP-ALI and
FRI over BabyBear, Poseidon2 transcript, 32 queries, blowup 4, no grinding: a
demonstration's parameters, not a security claim), and `zkvine/ledger_air.vi` is the same
prover in Vine. The row constraints and record slots are the model's. Three things differ
from §3:

- **The row index is a column**, k = 1 on the first row and k' = k + 1, not preprocessed.
- **The order check is a lookup, not limbs.** k − born − 1 is looked up in the table
  {k − 1} = {0, …, n − 1}, the row-index column itself, with a multiplicity column m: one
  lookup a record, no limb columns, no 2¹⁵-row table. The record bus puts every consumed
  record in the initial net (born 0) or among the produced ones (born = the producing row
  ≤ n), so born is an integer in [0, n], and born ≥ k wraps k − born − 1 to at least p − n,
  outside the table while 3n < p. The lookup alone would not exclude born in
  [p + k − n, p − 1]; the bus does. m needs no constraint. (Reviewed by the Wizard.)
- **The LogUp sums are an auxiliary trace**, built after the main trace is committed from
  three challenges: inverse columns for the 6 record slots, the 2 lookups and the table, and
  running sums Z (records, ending at the public nets' sum) and R (range, ending at 0). That is
  40 main and 44 auxiliary base columns, 64 constraints, degree 3, the composition in 2
  chunks.

The verifier also bounds the statement: n ≤ 2²⁵; at most two slots per name in the final net
(a final net built otherwise made the normality check quadratic, found by the Chevalier);
6n plus the public records below p, so the bus's multiplicities are integers; one canonical
encoding of every value, so a proof has one form.

Measured (`bench/ledger_check.sh`): at 2³, 2⁴ and 2⁵ rows, including a 31-row reduction of
23 interactions, the Vine prover's proof equals the Python reference's value for value and the
Python verifier accepts it. At 2⁹ rows (the same 31-row reduction, padded, so that FRI folds
once) it takes 3.09 billion interactions, 66 s and a 13.6 GB heap (`--heap 24G`). (The 66 s was not reproduced: §11 measured 204 s and 260 s for the same proof.)

## 10. Where nets fit

Nets have a niche in ZK, and it comes from the shape of the reduction, not from speed. The
niche is proofs of functional computation (lambda terms, combinators, Nock-like code), where a
zkVM would spend most of its cycles emulating a reducer and its memory.

- **Memory is a multiset.** Each wire is written once and read once, so memory consistency is
  one LogUp balance (§1, §6) plus one order lookup per record (§9).
- **Rows are local, uniform and narrow.** A row reads two records and writes at most four; the
  kinds of the two agents pick the rule. There is no program counter, instruction decoding or
  register file. §5 puts a zkVM running a reducer at about 5,000 cells per interaction and the
  ledger at about 470 at most (estimates, not measurements). The built ledger row has 84 base
  columns.
- **Any topological order is a valid trace.** By strong confluence, the constraints check that
  each interaction is legal on live records. They never check a schedule (§11).
- **The statement is local.** Normality (no two principal ports joined) is checked node by
  node on the public final net.
- **Sharing.** A net shares work that a reducer copying terms would repeat, so it may leave
  fewer rows to prove. This is not measured here.

The limits are three. Link rows cost about 0.43 per interaction on random nets (§3).
Arithmetic needs native word operations (30-48% of IVM interactions in our benchmarks) and
their ordinary constraints. Our prover itself is costly on the IVM (§9).

## 11. Parallel proving and verifying

Analysis, except the last part ("Measured"): time segments with public boundaries are built,
measured and reviewed (Wizard, Chevalier, Angel). Region segments, the shared challenge or
digest, and aggregation are not built.

A STARK prover has five stages: compute the witness, commit (low-degree extension and Merkle
trees), evaluate the constraints, fold (FRI), and open the queries. Stages two to five are
data-parallel in every STARK, and GPU provers already exploit this. Nets add no parallelism
there; a prover written as a net merely gets it without scheduling. (We have no clean measure
of that yet: the IVM's depth counter is dominated by writing the proof out as one string,
which is sequential.) The gains specific to nets lie in the first stage and in splitting the
work.

**Witness generation.** The AIR checks that each row is a legal interaction on live records,
and the order check asks only that a record's producer come before its consumer. Any
topological order of the interactions is therefore a valid trace, and the rounds of a
parallel reducer, concatenated, give one. A zkVM runs its program sequentially. To prove in
parallel, it must first execute the whole program to find each segment's starting state. A
net needs no such pass, because the execution itself is parallel.

**Segments by region, not only by time.** §6 joins segments by the records live at each
boundary. A segment need not be a time slice. Any set of interactions will do, provided the
graph of segments (which segment feeds which) has no cycle, so that k can run in order across
them. A reduction of independent subterms suggests partitions with few crossing wires, and
therefore small boundaries.

**Independent segment proofs.** All segments must answer to the same bus challenge α. There
are two ways to arrange this:

1. **Two rounds.** Commit every segment's main trace in parallel, draw α from all the roots,
   then build and commit every auxiliary trace in parallel. This is simple, but all execution
   finishes before any auxiliary work begins.
2. **A multiset digest.** Each segment publishes an order-independent, additive hash of the
   records it consumes from and produces to other segments, as SP1 does for its global memory
   (§6). The aggregate checks that the digests sum to final minus initial. Each segment is
   then proved with no shared challenge, as soon as its records exist.

The order check across segments is open. Each segment takes a public range of k, assigned in
the segment graph's order, and a record from an earlier segment is born before the range
starts. But the range lookup of §9 uses the row-index column as its table, and a segment's
column covers only its own range. The fix is either a table as large as the whole run or a
separate check that a crossing record's birth precedes its segment.

**Aggregation.** Segment proofs combine in a binary tree of recursive verifications, so the
wall time is about one segment's proof plus log₂(segments) recursion steps. A wide reduction
splits into many segments proved at once, so the tree is as wide as the net allows.

**Verifying.** A STARK verification is already small: hashes along 32 query paths and one
out-of-domain check. Parallelism helps it little. A verifier written as a net runs the 32
independent queries at once and checks the public final net (well formed, normal) node by
node. The verifier matters most where it is itself proved. In an aggregation tree, the inner
verifier is the computation, and its parallelism is what the tree uses. Through witness
generation and segments, then, nets lower the prover's latency; the verifier stays succinct
but no faster.

**Limits.** A program with little parallelism gains little: a long chain of dependent
interactions is a long chain of segments. Each boundary adds records to the bus. The
alternative is to fold one parallel round at a time (§7), which would make the net's depth the
number of folding steps; it leaves the RISC Zero model.

**Measured: serial and segmented proofs of one trace** (2026-12-01, `ref/segments.py`,
`bench/segments_check.sh`). The simplest form is built: time segments with public
boundaries, the RISC Zero shape of continuations. Segment j proves "I_j reduces to F_j" with
the unchanged ledger AIR and prover; I_{j+1} is F_j with internal wires renamed and births
reset to 0 (a boundary may hold links), and the chain verifier checks each boundary and
normality only at the end. Reduction composes, so no order check crosses a boundary: the
open problem above belongs to region segments, not to these. Acceptance shows the initial net
reduces to a net equal to the final one up to the names of internal wires (the Wizard); the
converse fails, since a final net named in another order is refused. The soundness error is
about K times one proof's. The segments replay the serial
trace's steps on renamed wires. One trace: seed 0, 128 nodes, 320 rows (276 interactions),
padded to 2⁹.

| | whole | 2 segments | 4 segments | 8 segments |
|---|---|---|---|---|
| Python prover, wall | 7.7 s | 4.0 s | 2.1 s | 1.2 s |
| Python prover, total CPU | 7.7 s | 7.8 s | 8.1 s | 8.7 s |
| proof bytes | 2.2 MB | 4.0 MB | 7.3 MB | 13.3 MB |
| boundary records | 0 | 130 | 374 | 838 |
| Vine prover (IVM), wall | 260 s | | 59 s (35 s alone) | |
| Vine prover, interactions | 3.09B | | 4 × 0.82B | |
| Vine prover, heap | 14.1 GB | | 4 × 3.6 GB | |

Every Vine proof equals the Python reference's; the whole proof verifies and the segments
chain. Vine ran the whole trace and then the four segments as concurrent processes, back to
back, on a 16-core machine shared with other jobs (load 4.5 to 5.5); an earlier run gave 204 s
and 43 s. One segment run alone took 35 s. So the whole proof is superlinear in this prover:
3.75 times a segment's interactions take 7.5 times as long, likely the 14 GB heap; four
concurrent segments slow each other by 1.7 times. §9's 66 s for the same 3.09B interactions
is not reproduced on this load and is not explained.

Proving work is flat (6.5% more interactions for four segments), but partly by construction:
every K here pads to 512 rows in all (K = 3 would pad 320 rows to 3 × 128). What grows is the
output: K proofs, and K − 1 boundaries that are each the whole live net. Verifying took about
31 s in Python for the whole proof and the same wall time for four segment proofs on four
processes (it is query-bound); that K proofs cost K times the CPU is inferred, not measured.
Folding them into one is the aggregation tree's job. Shrinking a boundary to a digest is not
a drop-in change: this design is sound because the verifier renames and checks each boundary
in the clear, and with only a digest that must happen in the circuit (fresh names would
otherwise collide across segments), or k must run globally, which brings back the open order
check.
