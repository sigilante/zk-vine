"""Tests of the ledger model: honest traces are accepted and agree with inets; forged
traces are rejected, each by the check it targets.

    python3 ledger/test_model.py            (needs `inets` for the cross-check)
"""

import random
import sys

sys.path.insert(0, __file__.rsplit("/", 1)[0])
import model as M
from model import CON, DUP, ERA, LINK, NONE

try:
    from inets.system import bundled
    from inets.text import read, same
    COMB = bundled("combinators")
except ImportError:
    COMB = None


def random_net(rng, nodes, free):
    """A random well-formed net of `nodes` agents with `free` interface wires."""
    kinds = [rng.choice((CON, CON, DUP, DUP, ERA)) for _ in range(nodes)]
    slots = [(n, j) for n, k in enumerate(kinds) for j in range(1 if k == ERA else 3)]
    if (len(slots) - free) % 2:
        free += 1
    rng.shuffle(slots)
    names = {}
    w = 1
    for s in slots[:free]:
        names[s] = (0, w)
        w += 1
    rest = slots[free:]
    for a, b in zip(rest[::2], rest[1::2]):
        names[a] = names[b] = (0, w)
        w += 1
    recs = []
    for n, k in enumerate(kinds):
        ws = [names[(n, j)] for j in range(1 if k == ERA else 3)] + [NONE] * (2 if k == ERA else 0)
        recs.append((k, 0, *ws))
    interface = {names[s] for s in slots[:free]}
    return recs, interface


def honest(seed, nodes=8, free=2, max_rows=2000):
    rng = random.Random(seed)
    init, iface = random_net(rng, nodes, free)
    rows, final, done = M.generate(init, max_rows, rng)
    return init, iface, rows, final, done


def inets_agrees(init, iface, rows, final):
    """Interactions and the normal form agree with inets's reducer."""
    text = M.to_text(init, iface)
    net, free = read(COMB, text)
    r = net.reduce(max_interactions=10_000)
    if r.reason != "normal":
        return None
    mine = sum(1 for row in rows if row["sI"])
    if r.interactions != mine:
        return False
    nodes, find = M.contract(final, set(iface))
    if any(find(w) != w for w in iface) or not nodes:
        return "count"  # interface wires joined to each other, or nothing left: counts only
    net2, free2 = read(COMB, M.to_text(final, iface))
    return same(net, free, net2, free2)


def test_honest(n=300):
    ok = compared = counted = skipped = 0
    for seed in range(n):
        init, iface, rows, final, done = honest(seed)
        if not done:
            skipped += 1
            continue
        good, why = M.check(init, iface, final, rows, random.Random(seed))
        assert good, (seed, why)
        ok += 1
        if COMB:
            a = inets_agrees(init, iface, rows, final)
            assert a is not False, ("inets disagrees", seed)
            compared += a is True
            counted += a == "count"
    print(f"honest: {ok} traces accepted ({skipped} not finished in 2,000 rows); "
          f"inets: {compared} with the same normal form and count, {counted} with the same count "
          f"(normal form not comparable as text), {ok - compared - counted} not finished by inets")


def find_trace(pred, n=500):
    """An honest finished trace with a row satisfying pred."""
    for seed in range(n):
        init, iface, rows, final, done = honest(seed)
        if done and any(pred(r) for r in rows):
            return init, iface, rows, final
    raise AssertionError("no such trace")


def rejected(init, iface, final, rows, expect, **kw):
    good, why = M.check(init, iface, final, rows, random.Random(1), **kw)
    assert not good, f"forgery accepted ({expect})"
    assert expect in why, f"rejected for '{why}', expected '{expect}'"
    return why


def test_forgeries():
    out = []

    # 1. A resolution row that rewires a node through a link it is not on.
    init, iface, rows, final = find_trace(lambda r: r["sR"])
    i = next(j for j, r in enumerate(rows) if r["sR"])
    bad = [dict(r) for r in rows]
    bad[i]["A0k"], bad[i]["A0i"] = 99, 1
    out.append(("resolution through a link the node is not on",
                rejected(init, iface, final, bad, "constraints")))

    # 2. A different 'other end' for the resolved node.
    bad = [dict(r) for r in rows]
    bad[i]["X0k"], bad[i]["X0i"] = 98, 1
    out.append(("resolved node sent to the wrong end",
                rejected(init, iface, final, bad, "constraints")))

    # 3. Two records that do not share a principal wire, interacted.
    init, iface, rows, final = find_trace(lambda r: r["sI"])
    i = next(j for j, r in enumerate(rows) if r["sI"])
    bad = [dict(r) for r in rows]
    bad[i]["B0i"] += 1
    out.append(("interaction of two nodes not joined",
                rejected(init, iface, final, bad, "constraints")))

    # 4. The wrong rule for the kinds (annihilate a con with a dup).
    init, iface, rows, final = find_trace(lambda r: r["rCD"])
    i = next(j for j, r in enumerate(rows) if r["rCD"])
    bad = [dict(r) for r in rows]
    bad[i]["rCD"], bad[i]["rCC"] = 0, 1
    out.append(("wrong rule for the kinds", rejected(init, iface, final, bad, "constraints")))

    # 5. A record dropped from the final net, or one added.
    init, iface, rows, final = find_trace(lambda r: True)
    if final:
        out.append(("a record dropped from the final net",
                    rejected(init, iface, final[1:], rows, "bus", require_normal=False)))
    out.append(("a record added to the final net",
                rejected(init, iface, final + [(ERA, 0, (0, 999), NONE, NONE)], rows, "bus",
                         require_normal=False)))

    # 6. A record consumed twice: a row repeated later.
    bad = rows + [dict(rows[0])]
    k = len(bad)
    for n, born in (("A", bad[-1]["bornA"]), ("B", bad[-1]["bornB"])):
        d = (k - born - 1) % M.P
        bad[-1][f"l{n}0"], bad[-1][f"l{n}1"] = d % 2**M.LIMB, d >> M.LIMB
    out.append(("a record consumed twice", rejected(init, iface, final, bad, "bus",
                                                   require_normal=False)))

    # 7. A fresh name reused: a row's consumed wire replaced by another row's fresh wire.
    init, iface, rows, final = find_trace(lambda r: r["rCD"])
    j = next(t for t, r in enumerate(rows) if r["rCD"]) + 1      # its k
    later = [t for t, r in enumerate(rows) if t + 1 > j and r["sI"]]
    if later:
        bad = [dict(r) for r in rows]
        t = later[0]
        bad[t]["A1k"], bad[t]["A1i"] = j, 0
        out.append(("a fresh name reused", rejected(init, iface, final, bad, "bus",
                                                   require_normal=False)))

    # 8. A non-normal final net claimed as the result: one step of a longer reduction.
    for seed in range(200):
        init, iface = random_net(random.Random(seed), 8, 2)
        rows1, final1, done1 = M.generate(init, 1, random.Random(seed))
        if not done1 and not M.is_normal(final1):
            break
    assert M.check(init, iface, final1, rows1, random.Random(1), require_normal=False)[0]
    out.append(("stopped early and called it the result",
                rejected(init, iface, final1, rows1, "not normal")))

    # 9. Out of order: the cycle that balances. The initial net is already normal:
    #    N = con(a; a, x), Q = con(c; c, x). Row 1 resolves N through a link that row 2
    #    makes; row 2 annihilates the result with Q.
    a, c, x = (0, 1), (0, 2), (0, 3)
    N = (CON, 0, a, a, x)
    Q = (CON, 0, c, c, x)
    L_ac = (LINK, 2, a, c, NONE)
    N1 = (CON, 1, c, a, x)
    rows9 = [M.row_for(1, N, L_ac, "R", 0), M.row_for(2, N1, Q, "I")]
    assert M.rewrite(1, N, L_ac, "R", 0) == [N1]
    assert L_ac in M.rewrite(2, N1, Q, "I")
    final9 = [r for r in M.rewrite(2, N1, Q, "I") if r != L_ac]     # the loop (x, x)
    good, why = M.check([N, Q], set(), final9, rows9, random.Random(1), order=False)
    assert good, why
    out.append(("a cycle that balances (row 1 uses what row 2 makes)",
                rejected([N, Q], set(), final9, rows9, "range")))

    # 10. A malformed initial net (a wire in three slots).
    out.append(("a malformed initial net",
                rejected([N, Q, (ERA, 0, a, NONE, NONE)], set(), final9, rows9,
                         "not well formed")))

    # 11. A final net with a wire written as name + p (the Chevalier's attack): the bus
    #     reads it as the name, the normality test as another wire.
    a2, b2, c2, d2, w2 = (0, 1), (0, 2), (0, 3), (0, 4), (0, 5)
    pair = [(CON, 0, w2, a2, b2), (DUP, 0, w2, c2, d2)]
    alias = [(CON, 0, w2, a2, b2), (DUP, 0, (0, 5 + M.P), c2, d2)]
    iface = {a2, b2, c2, d2}
    assert not M.check(pair, iface, pair, [], random.Random(1))[0]
    out.append(("a non-normal final net disguised by a name written as name + p",
                rejected(pair, iface, alias, [], "not canonical")))

    # 12. A column that is not a canonical field element.
    init, iface, rows, final = find_trace(lambda r: r["sI"])
    bad = [dict(r) for r in rows]
    bad[0]["lA0"] += M.P
    out.append(("a column outside [0, p)", rejected(init, iface, final, bad, "bad column")))

    for what, why in out:
        print(f"forgery rejected: {what}: {why}")
    print("the cycle of 9 is accepted when the order check is off")


def _degree_at_most(f, d, rng, trials=20):
    """f maps a row (dict of field values) to a list of field values. Checks that each is a
    polynomial of degree <= d, by its (d+1)-th finite difference along random lines."""
    from math import comb
    for _ in range(trials):
        x = {c: rng.randrange(M.P) for c in M.COLS}
        y = {c: rng.randrange(M.P) for c in M.COLS}
        vals = [f({c: (x[c] + t * y[c]) % M.P for c in M.COLS}) for t in range(d + 2)]
        for i in range(len(vals[0])):
            diff = sum((-1) ** (d + 1 - t) * comb(d + 1, t) * vals[t][i] for t in range(d + 2))
            if diff % M.P:
                return False, i
    return True, None


def test_degrees():
    rng = random.Random(7)
    k = 12345
    ok, i = _degree_at_most(lambda r: M.constraints(r, k), 3, rng)
    assert ok, f"constraint {i} has degree above 3"

    def fields(r):
        out = []
        for g, (kind, born, w0, w1, w2) in M.produced_slots(r, k) + M.consumed_slots(r):
            out += [g, kind, born, *w0, *w1, *w2]
        return out
    ok, i = _degree_at_most(fields, 2, rng)
    assert ok, f"record field {i} has degree above 2"
    print(f"degrees: all {len(M.constraints(dict.fromkeys(M.COLS, 0), 1))} row constraints "
          "at most 3; every gate and record field at most 2, so each LogUp inverse "
          "constraint h(alpha - fp) - gate is at most 3")


def test_link_rows(n=300):
    inter = links = 0
    worst = 0.0
    for seed in range(n):
        _, _, rows, _, done = honest(seed)
        if not done:
            continue
        i = sum(r["sI"] for r in rows)
        l = sum(r["sR"] + r["sM"] for r in rows)
        inter += i
        links += l
        if i:
            worst = max(worst, (i + l) / i)
    print(f"rows per interaction on the random nets: {(inter + links) / inter:.3f} overall "
          f"({links:,} link rows for {inter:,} interactions); worst trace {worst:.2f}")


if __name__ == "__main__":
    test_degrees()
    test_honest()
    test_forgeries()
    test_link_rows()
