#!/usr/bin/env python3
"""Serial and parallel proofs of one reduction (net-proofs.md section 11).

A reduction's trace is cut into K time segments. Segment j is an ordinary ledger statement,
"the net I_j reduces to F_j", proved by the unchanged ledger STARK with I_j and F_j public,
so the K proofs need nothing from each other and run concurrently. They are chained through
their public boundaries: I_1 is the initial net, I_{j+1} = canon(F_j), and canon(F_K) =
canon(final). canon renames every wire other than the interface's to (0, i) in a fixed order
and sets every born to 0, so a boundary is an initial net in the ledger's own sense (links
allowed). Reduction composes, so if each segment proof is sound, the chain proves initial ->*
a net equal to final up to the names of its internal wires (the soundness error is about K
times one proof's, by a union bound).

That holds in the accepting direction only. canon numbers internal wires in the sorted order
of their old names, so it is not a canonical form of a net up to isomorphism: a final net
named in another order is refused even though it is the same net. Honest finals pass because
split's renaming preserves that order. canon also refuses an interface index within K of p
(its internal names would reach p); the single-proof verifier accepts such a statement.

The segments replay the serial trace's steps: the same records consumed, the same rules, in
the same order, with wires renamed at each boundary. This is the RISC Zero shape of
continuations (public state at each cut), not yet the region segments or the multiset digest
of section 11: each boundary is the whole live net, published.

    python3 ref/segments.py SEED NODES K [JOBS]   # prove serially and in K segments, compare
    python3 ref/segments.py test
"""
import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor

import ledger_stark as L
import stark_ref as R

sys.path.insert(0, __file__.rsplit("/", 2)[0] + "/ledger")
import model as M  # noqa: E402

P = R.P


# ---------------------------------------------------------------- boundaries

def canon(records, interface):
    """The net with internal wires renamed (0, base), (0, base + 1), ... in sorted order of
    the old names, and every born 0. The interface keeps its names; base is above them."""
    base = 1 + max((w[1] for w in interface), default=0)
    names = sorted({w for _, _, *ws in records for w in ws
                    if w != M.NONE and w not in interface})
    ren = {w: (0, base + i) for i, w in enumerate(names)}
    ren.update({w: w for w in interface})
    ren[M.NONE] = M.NONE
    return sorted((k, 0, ren[a], ren[b], ren[c]) for k, _, a, b, c in records), ren


def boundary_well_formed(records, interface):
    """The initial net of a later segment: as check_well_formed, but links allowed (a link
    has two wires). Every name in exactly two slots, interface names in one, born 0."""
    if not M.canonical(records):
        return False
    count = {}
    for kind, born, *ws in records:
        if born != 0:
            return False
        arity = {M.ERA: 0, M.CON: 2, M.DUP: 2, M.LINK: 1}[kind]
        if any(w != M.NONE for w in ws[1 + arity:]):
            return False
        for w in ws[:1 + arity]:
            if w == M.NONE or w[0] != 0:
                return False
            count[w] = count.get(w, 0) + 1
    for w, c in count.items():
        if c != (1 if w in interface else 2):
            return False
    return all(count.get(w) == 1 for w in interface)


class Segment(L.Ledger):
    """A segment's statement: I reduces to F, where I is a boundary (links allowed) and F
    need not be normal. Same AIR, same public encoding as Ledger; only the verifier's
    checks on I and F are relaxed. The chain verifier adds normality for the last F."""

    def check_public(self):
        n = 1 << self.log_n
        if not boundary_well_formed(self.initial, self.interface):
            return "initial net not well formed"
        if not M.canonical(self.final) or len(self.final) > 4 * n + len(self.initial):
            return "final net not canonical"
        slots = {}
        for _, _, *ws in self.final:
            for w in ws:
                if w != M.NONE:
                    slots[w] = slots.get(w, 0) + 1
        if any(c > 2 for c in slots.values()):
            return "final net has a name in more than two slots"
        if 2 * n >= P - n:
            return "too many rows for the range table"
        if 6 * n + len(self.initial) + len(self.final) >= P:
            return "too many records for the bus"
        return True


# ---------------------------------------------------------------- splitting a trace

def consumed(row):
    """The records a row consumes, read back from its columns."""
    def rec(x):
        kind = next(i for i, c in enumerate("ECDL") if row[f"{x.lower()}{c}"])
        return (kind, row[f"born{x}"], *[(row[f"{x}{j}k"], row[f"{x}{j}i"]) for j in range(3)])
    kind = "I" if row["sI"] else "R" if row["sR"] else "M"
    return rec("A"), rec("B"), kind, row["oA"], row["oB"]


def take(live, rec):
    cs = live[rec]
    c = cs.pop()
    if not cs:
        del live[rec]
    return c


def split(air, k):
    """The serial trace of `air` cut into k segments of near-equal length, each a Segment
    whose rows replay the serial rows on renamed wires."""
    rows = air.rows
    cuts = [len(rows) * j // k for j in range(k + 1)]
    iface = air.interface
    # serial record -> its copies' names in the current segment (a list: two erasers on one
    # wire are equal records)
    live = {}
    for r in air.initial:
        live.setdefault(r, []).append(r)
    out = []
    for j in range(k):
        start, ren = canon([c for cs in live.values() for c in cs], iface)
        live = {s: [tuple([c[0], 0] + [ren[w] for w in c[2:]]) for c in cs]
                for s, cs in live.items()}
        assert sorted(c for cs in live.values() for c in cs) == start
        seg_rows = []
        for lk, row in enumerate(rows[cuts[j]:cuts[j + 1]], 1):
            gk = cuts[j] + lk
            A, B, kind, oA, oB = consumed(row)
            a, b = take(live, A), take(live, B)
            seg_rows.append(M.row_for(lk, a, b, kind, oA, oB))
            for s, c in zip(M.rewrite(gk, A, B, kind, oA, oB), M.rewrite(lk, a, b, kind, oA, oB)):
                live.setdefault(s, []).append(c)
        log_n = max(2, (len(seg_rows) - 1).bit_length())
        out.append(Segment(log_n, iface, start, sorted(c for cs in live.values() for c in cs), seg_rows))
    return out


# ---------------------------------------------------------------- the chain verifier

def _verify_segment(proof):
    return R.verify(proof, Segment)


def verify_chain(proofs, interface, initial, final, jobs=1):
    """True if the segment proofs chain the public initial net to the public final net.
    The boundaries are checked first; the proofs, independent, on `jobs` processes."""
    try:
        segs = [Segment.from_public(p["public"]) for p in proofs]
    except Exception as e:                  # noqa: BLE001
        return f"malformed public input: {e}"
    # The final net in one encoding (as Ledger.check_public requires): canonical ints, so no
    # name aliases another mod p. Its born values are not compared (canon erases them).
    if not segs or not M.check_well_formed(initial, interface) or not M.canonical(final) \
            or not M.is_normal(final):
        return "statement not well formed"
    if segs[0].initial != canon(initial, interface)[0]:
        return "first segment does not start at the initial net"
    for j, s in enumerate(segs):
        if s.interface != interface:
            return f"segment {j}: interface differs"
        if j + 1 < len(segs) and segs[j + 1].initial != canon(s.final, interface)[0]:
            return f"segment {j + 1} does not start where segment {j} ends"
    if canon(segs[-1].final, interface)[0] != canon(final, interface)[0]:
        return "last segment does not end at the final net"
    if jobs > 1:
        with ProcessPoolExecutor(max_workers=jobs) as ex:
            verdicts = list(ex.map(_verify_segment, proofs))
    else:
        verdicts = map(_verify_segment, proofs)
    for j, v in enumerate(verdicts):
        if v is not True:
            return f"segment {j}: {v}"
    return True


# ---------------------------------------------------------------- side by side

def _prove(air):
    t = time.perf_counter()
    proof = json.loads(json.dumps(R.prove(air)))
    return proof, time.perf_counter() - t


def compare(seed, nodes, k, jobs=None):
    air, rows = L.honest_air(seed, nodes=nodes)
    assert air is not None, "the reduction did not finish"
    segs = split(air, k)
    inter = sum(r["sI"] for r in rows)
    print(f"seed {seed}, {nodes} nodes: {len(rows)} rows ({inter} interactions), "
          f"{k} segments of {[len(s.rows) for s in segs]} rows")

    t = time.perf_counter()
    serial, _ = _prove(air)
    t_serial = time.perf_counter() - t
    t = time.perf_counter()
    assert R.verify(serial, L.Ledger) is True
    v_serial = time.perf_counter() - t

    t = time.perf_counter()
    with ProcessPoolExecutor(max_workers=jobs or k) as ex:
        results = list(ex.map(_prove, segs))
    t_par = time.perf_counter() - t
    proofs = [p for p, _ in results]
    t = time.perf_counter()
    ok = verify_chain(proofs, air.interface, air.initial, air.final, jobs or k)
    v_par = time.perf_counter() - t
    assert ok is True, ok

    size = lambda p: len(json.dumps(p))
    bound = sum(len(s.initial) for s in segs[1:])
    print(f"{'':24}{'serial':>14}{'segmented':>14}")
    print(f"{'trace (padded rows)':24}{1 << air.log_n:>14,}{sum(1 << s.log_n for s in segs):>14,}")
    print(f"{'prove, wall (s)':24}{t_serial:>14.1f}{t_par:>14.1f}")
    print(f"{'prove, total CPU (s)':24}{t_serial:>14.1f}{sum(d for _, d in results):>14.1f}")
    print(f"{'longest proof (s)':24}{t_serial:>14.1f}{max(d for _, d in results):>14.1f}")
    print(f"{'verify, wall (s)':24}{v_serial:>14.1f}{v_par:>14.1f}")
    print(f"{'proof bytes':24}{size(serial):>14,}{sum(map(size, proofs)):>14,}")
    print(f"{'boundary records':24}{0:>14}{bound:>14}")
    return serial, proofs


# ---------------------------------------------------------------- tests

def _split_tests():
    """Splitting is exact: every segment's rows check against the model, and the chain
    closes. Returns the number of nets covered."""
    nets = 0
    for seed in range(12):
        air, _ = L.honest_air(seed, nodes=16)
        if air is None:                     # the reduction did not finish
            continue
        for k in (1, 2, 3, 5):
            if k > len(air.rows):
                continue
            segs = split(air, k)
            assert sum(len(s.rows) for s in segs) == len(air.rows)
            for s in segs:
                assert s.check_public() is True, s.check_public()
                ok, why = M.check(s.initial, s.interface, s.final, s.rows, require_normal=False)
                assert ok, (seed, k, why)
            assert canon(segs[-1].final, air.interface)[0] == canon(air.final, air.interface)[0]
        nets += 1
    return nets


def _chain_tests():
    """Proved and chained; a broken chain is refused."""
    air, _ = L.honest_air(3, nodes=8)
    segs = split(air, 2)
    proofs = [json.loads(json.dumps(R.prove(s))) for s in segs]
    args = (air.interface, air.initial, air.final)
    assert verify_chain(proofs, *args) is True
    print("two segments proved and chained")
    assert verify_chain(proofs[::-1], *args) is not True
    assert verify_chain(proofs[:1], *args) is not True
    assert verify_chain(proofs[1:], *args) is not True
    # A segment that skips work: prove the second segment from a different start.
    other, _ = L.honest_air(7, nodes=8)
    alien = json.loads(json.dumps(R.prove(split(other, 2)[1])))
    assert verify_chain([proofs[0], alien], *args) is not True
    # An intermediate boundary that is not normal must not end the chain.
    assert verify_chain(proofs[:1], air.interface, air.initial, segs[0].final) is not True
    # The final net in a second encoding: an internal name aliased by + p (the Wizard's and
    # the Chevalier's finding). canon's order is kept, so only the canonicity check refuses it.
    air, _ = L.honest_air(0, nodes=10)
    proofs = [json.loads(json.dumps(R.prove(s))) for s in split(air, 3)]
    assert verify_chain(proofs, air.interface, air.initial, air.final, 3) is True
    names = sorted({w for _, _, *ws in air.final for w in ws
                    if w != M.NONE and w not in air.interface})
    top = names[-1]
    alias = (top[0], top[1] + P)
    aliased = [(k, b, *[alias if w == top else w for w in ws]) for k, b, *ws in air.final]
    assert verify_chain(proofs, air.interface, air.initial, aliased) == "statement not well formed"
    print("refused: reordered, truncated, headless, spliced, stopped early, aliased final")


def _tests():
    # The model's own check, used on each segment, takes the boundary's well-formedness
    # (links allowed). Patched for the split tests only; the chain tests run unpatched.
    strict = M.check_well_formed
    M.check_well_formed = boundary_well_formed
    try:
        nets = _split_tests()
    finally:
        M.check_well_formed = strict
    print(f"split: on {nets} random nets (of 12 seeds; the rest do not finish), every segment "
          "is a valid trace, and the chain closes")
    _chain_tests()


if __name__ == "__main__":
    if sys.argv[1:] == ["test"]:
        _tests()
    else:
        seed, nodes, k = map(int, sys.argv[1:4])
        compare(seed, nodes, k, int(sys.argv[4]) if len(sys.argv) > 4 else None)
