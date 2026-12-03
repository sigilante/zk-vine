# zkVine

- *Arguments and measurements are in [`net-proofs.md`](net-proofs.md) and [`costs.md`](costs.md).*

## Summary

A program runs and produces an answer.  A proof lets someone else check that answer without running the program again:  the prover does the work once and writes a proof, and the verifier does a much smaller check on that proof.  The record of those steps, one row per step, is called the program's trace.

zkVine makes such proofs for interaction nets, a model of computation in which a program is a graph that rewrites itself one small step at a time.  zkVine's prover is written in [Vine](https://github.com/VineLang/vine), a language that compiles to interaction nets, so the prover itself is an interaction net.

**As of today, zkVine uses mathematics in the style of zero knowledge but is not hiding.**

```mermaid
flowchart LR
    I["initial net<br/>(public)"] -->|"reduce<br/>(Python today)"| F["final net<br/>(public)"]
    I -.-> P["prover<br/>(STARK, written in Vine)"]
    F -.-> P
    T["trace:<br/>one row per rewrite"] --> P
    P --> Pr["proof"]
    Pr --> V{"verifier"}
    I -.-> V
    F -.-> V
    V -->|accept| Y["initial reduces to final"]
    V -->|reject| N["proof refused"]
```

* dotted lines are public statements
* solid lines are data

The verifier never sees the trace:  it sees the two nets, the proof, and the few trace rows that the proof opens at random positions.

zkVine today proves the reduction of randomly generated nets (`ref/ledger_case.py` builds them from a seed).  Compiling real programs to nets has not been built yet; and the prover's own run on the IVM is not what is proved.

## Interaction Nets

A net is a set of **nodes** joined by **wires**. Each node has one *principal* port and some *auxiliary* ports. When two nodes are joined principal to principal, they form an **active pair**, and a fixed rule replaces the pair with a few new nodes. A net with no active pair left is **normal**: it is finished.

* [Interaction nets (Jupyter notebook)](https://sigilante.github.io/inets/notebooks/index.html?path=interaction-nets.ipynb)

zkVine uses Lafont's three combinators: ε (an eraser, no auxiliary ports), and γ and δ (two auxiliary ports each).  Take one of their six rules, γ meeting γ.  It removes both nodes and joins their auxiliary wires straight through:

```mermaid
flowchart LR
    subgraph before["before: an active pair"]
        direction LR
        a((a)) --- g1["γ"]
        b((b)) --- g1
        g1 ===|principal| g2["γ"]
        g2 --- c((c))
        g2 --- d((d))
    end
    subgraph after["after: two wires"]
        direction LR
        a2((a)) --- c2((c))
        b2((b)) --- d2((d))
    end
    before ==> after
```

An interaction rule fixes which auxiliary port joins which.  Every step is local, touching two nodes but nothing else.  Steps on different active pairs do not interfere, so they can resolve in any order or in parallel, and still yields the same the result.  This property is called *strong confluence* and is why the trace of an inets program may list independent steps in any order and be proved in pieces.

## The Ledger

Proof systems such as RISC Zero prove the execution of a CPU.  To prove a net reduction that way, you would run a reducer program on the CPU and pay for each of its instructions and memory accesses.  zkVine instead writes the reduction down directly, as a ledger of records, whose rows make up the trace:

- A record is one live node:  its kind, the wires on its ports, and the row that made it.
- A row of the trace is one rewrite, which consumes the active pair (two records) and produces the records for which the rule calls.
- The name of a wire derives from the row that produced it, so names never collide and no memory allocator is needed.

```mermaid
flowchart TB
    Init["initial net's records"] -->|"count as produced"| ledger
    subgraph ledger["the trace (illustrative)"]
        direction TB
        R1["row 1: consume γ₁, δ₁ → produce γ₂, γ₃, δ₂, δ₃"]
        R2["row 2: consume γ₂, ε₁ → produce ε₂, ε₃"]
        R3["row 3: …"]
    end
    ledger -->|"count as consumed"| Fin["final net's records"]
```

The proof establishes three things:

1. **Legality.**  Each row is a legal rewrite.  The two consumed records share their principal wire, and the produced records are the ones the rule gives.  These are ordinary polynomial constraints on the row.  (Polynomial constraints are low-degree equations, typically degree 2 or 3, that encode the correctness rules of a computation.)
2. **Balance.**  Total products (counting the initial net) equals total consumption (counting the final net).  Nothing is created from thin air or lost.
3. **Order.**  A row consumes only records made by earlier rows.  (Balance alone would allow a loop in which row 5 uses what row 7 makes and row 7 uses what row 5 makes; the order check is to rule that out.)

Together these properties mean the rows form a legal reduction of the initial net to the final net ([`net-proofs.md` §2](net-proofs.md#2-why-balance-and-order-give-a-reduction)).  Separately, the verifier checks that the final net is normal.

> **N.B.**  when two like nodes annihilate (γ with γ, or δ with δ), two wires unify.  A record already written cannot be renamed, so the row writes a link record stating that the two names are the same wire, and later rows clean the links up.  On random nets this costs about 0.43 extra rows per interaction.

## The prover

The proof system is a STARK. In outline, the prover:

```mermaid
flowchart LR
    A["trace<br/>(one row per step)"] --> B["extend each column<br/>(NTT, low-degree extension)"]
    B --> C["commit<br/>(Merkle tree, Poseidon2)"]
    C --> D["challenges<br/>(from the commitments)"]
    D --> E["balance and order sums<br/>(auxiliary columns)"]
    E --> F["check the constraints<br/>at random points"]
    F --> G["FRI: show it is<br/>a low-degree polynomial"]
    G --> H["proof"]
```

Each step is written in Vine in `zkvine/` and checked against a Python reference in `ref/`; kernels are listed below.  The STARK itself is `stark.vi`, with the ledger's constraints in `ledger_air.vi`.  The Vine prover's proof is checked for equality with the Python reference proof, and the Python verifier accepts it (`bench/ledger_check.sh`).

| Step                                    | Done by                                                                         |
| --------------------------------------- | ------------------------------------------------------------------------------- |
| Reduce the net and write the trace      | Python (`ref/ledger_case.py`, `ledger/model.py`)                                |
| Prove (everything in the diagram above) | Vine, on the IVM (the interaction-net virtual machine); or the Python reference |
| Verify                                  | Python (`ref/stark_ref.py`, `ref/ledger_stark.py`)                              |

## Why Vine?

Mostly, it's an experiment for Vine and the Hedera IVM's performance and capability set.  STARKs are compute-bound (hash/SIMD throughput) because data fits in cache. ⁠ They are moderately parallelizable because NTT and Merkle construction parallelize well within each FRI round, but the rounds themselves are sequential.

Vine compiles to an interaction net and runs on the IVM, which evaluates every independent part of a program at once.  A prover written that way gets its parallelism without scheduling it.  Most of a STARK prover's work within a round (the NTTs, the hashing, the folding) is parallel by nature, so it fits.  The cost today is speed and memory: a 320-row trace takes about 3 billion IVM interactions, minutes of wall time and a heap peaking at about 14 GB.

## Piecemeal proving

Because any order of independent steps is a valid trace, a long reduction can be cut into segments and each segment proved on its own, at the same time:

```mermaid
flowchart LR
    N0["initial net"] --> S1["segment 1<br/>proof"]
    S1 --> B1["boundary net<br/>(public)"]
    B1 --> S2["segment 2<br/>proof"]
    S2 --> B2["boundary net<br/>(public)"]
    B2 --> S3["segment 3<br/>proof"]
    S3 --> NF["final net"]
```

Each segment proves "this net reduces to that net" with the same STARK, and the net at each cut is published. The verifier checks every segment proof and that the boundaries line up; the
chain then proves that the initial net reduces to the final one, with internal wires possibly renamed. This is the shape RISC Zero uses for long programs.

zkVine builds and measures it (`ref/segments.py`, `bench/segments_check.sh`). On one 320-row trace, four segments proved at once took 59 s in Vine, against 260 s for the whole trace, at the price of four proofs instead of one. That is one run on a shared machine, not a clean speedup:  one segment alone took 35 s, and the whole proof grows faster than its work, likely because of its heap ([§11, "Measured"](net-proofs.md#11-parallel-proving-and-verifying)).

Not built:  cutting by region of the net rather than by time, sharing one challenge across all segments, and folding the segment proofs into one by recursion.  [`net-proofs.md` §11](net-proofs.md#11-parallel-proving-and-verifying) analyses these and their open problems.

## Caveat

As mentioned above, we use the mathematics of zero knowledge but do not yet implement the hiding property.  That would mean hiding the trace from anyone who studies the proof.

Thus the parameterization (32 queries, no grinding) are a proof of concept rather than a secure implementation.

## In Conclusion

We are interested in comparing the inets implementation to other proof systems within functional computing (lambda terms, combinator calculi, Nock ISA), where a CPU-based proof system would spend most of its effort emulating a reducer and its memory.  In the ledger, memory is just the balance check, and each row is narrow and uniform.  On paper this ledger costs at most about 470 table cells per interaction, against about 5,000 for a zkVM running a reducer.

<!-- ## Glossary

- **Active pair**: two nodes joined at their principal ports; the only place a net can step.
- **AIR**: the set of constraints every row of the trace must satisfy.
- **BabyBear**: the prime field (p = 15·2²⁷ + 1) in which the STARK does its arithmetic.
- **FRI**: the part of a STARK that shows a committed function is close to a low-degree
  polynomial.
- **Grinding**: extra work a prover must do to make forging harder; off here.
- **IVM**: the interaction-net virtual machine Vine runs on.
- **Ledger**: the reduction written as records consumed and produced, row by row.
- **LogUp**: a way to check that two lists are equal as multisets with one running sum.
- **Merkle tree**: a tree of hashes; its root commits to a table, and a path opens one row.
- **Normal**: a net with no active pair left.
- **NTT**: the fast Fourier transform over a finite field; it turns columns into polynomials.
- **Poseidon2**: the hash function used for commitments and challenges.
- **Query**: a random position at which the verifier asks the prover to open its tables.
- **Record**: one live node in the ledger.
- **Segment**: a piece of a reduction, proved on its own.
- **STARK**: a proof system built from hashing and polynomials, with no trusted setup.
- **Trace**: the table of rewrites, one row per step.
- **Zero-knowledge**: a proof that reveals nothing beyond the statement's truth. -->
