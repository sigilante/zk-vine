"""An executable model of the ledger AIR of docs/net-proofs.md, for the symmetric
interaction combinators (con, dup, era): a trace generator and a constraint checker.

The checker plays the verifier of an AIR: it sees the public initial and final nets and the
trace columns, draws challenges, and checks every row's polynomial constraints and the
LogUp sums. It does not commit to anything or run FRI; it checks what a STARK would prove.

Records are (kind, born, w0, w1, w2). A wire name is a pair (k, i): the i-th fresh wire of
row k, or (0, i) for the initial net. Kinds: ERA 0, CON 1, DUP 2, LINK 3. A link (a, b) is
stored with w0 = a, w1 = b, w2 = NONE.
"""

import random

P = 15 * 2**27 + 1          # BabyBear
NONE = (0, 0)               # the empty wire slot; initial names start at (0, 1)
ERA, CON, DUP, LINK = 0, 1, 2, 3
KINDS = ("era", "con", "dup", "link")
LIMB = 15                   # range-check limbs: k - born - 1 = lo + 2^15 hi, each < 2^15


# ---------------------------------------------------------------- the extension field
# F_p[x] / (x^4 + 11), as in zkvine/ext4.vi.

def emul(a, b):
    c = [0] * 7
    for i in range(4):
        for j in range(4):
            c[i + j] += a[i] * b[j]
    return tuple((c[i] - 11 * (c[i + 4] if i + 4 < 7 else 0)) % P for i in range(4))


def eadd(a, b):
    return tuple((x + y) % P for x, y in zip(a, b))


def esub(a, b):
    return tuple((x - y) % P for x, y in zip(a, b))


def escale(a, s):
    return tuple(x * s % P for x in a)


def econst(s):
    return (s % P, 0, 0, 0)


ZERO, ONE = econst(0), econst(1)


def epow(a, e):
    r = ONE
    while e:
        if e & 1:
            r = emul(r, a)
        a = emul(a, a)
        e >>= 1
    return r


def einv(a):
    return epow(a, P**4 - 2)


def batch_inv(xs):
    """Inverses of many nonzero extension elements with one inversion."""
    pre, acc = [], ONE
    for x in xs:
        pre.append(acc)
        acc = emul(acc, x)
    inv = einv(acc)
    out = [None] * len(xs)
    for i in range(len(xs) - 1, -1, -1):
        out[i] = emul(inv, pre[i])
        inv = emul(inv, xs[i])
    return out


def rand_ext(rng):
    return tuple(rng.randrange(P) for _ in range(4))


# ---------------------------------------------------------------- nets

def canonical(records):
    """Every record a 5-tuple (kind, born, pair, pair, pair) of ints in [0, p), kind in
    0..3. The bus sees fields mod p, so a net checked in any other way (normality,
    comparison) must be canonical, or a name written as i + p passes the bus as i while
    looking like another wire everywhere else."""
    def ok_int(v):
        return type(v) is int and 0 <= v < P
    for r in records:
        if not (isinstance(r, tuple) and len(r) == 5 and ok_int(r[0]) and r[0] <= LINK
                and ok_int(r[1])):
            return False
        for w in r[2:]:
            if not (isinstance(w, tuple) and len(w) == 2 and ok_int(w[0]) and ok_int(w[1])):
                return False
    return True


def check_well_formed(records, interface):
    """The verifier's check on a public initial net: canonical; every name in exactly two
    slots, except interface names, in one; no fresh names; born 0."""
    if not canonical(records):
        return False
    count = {}
    for kind, born, *ws in records:
        if born != 0 or kind not in (ERA, CON, DUP):
            return False
        arity = 0 if kind == ERA else 2
        if any(w != NONE for w in ws[1 + arity:]):
            return False
        for w in ws[:1 + arity]:
            if w == NONE or w[0] != 0:
                return False
            count[w] = count.get(w, 0) + 1
    for w, c in count.items():
        if c != (1 if w in interface else 2):
            return False
    return all(count.get(w) == 1 for w in interface)


def contract(records, prefer=()):
    """The net with links contracted: each wire name replaced by its class's
    representative. Returns the non-link records and the map."""
    parent = {}

    def find(w):
        root = w
        while parent.get(root, root) != root:
            root = parent[root]
        while w != root:                    # path compression: near-linear on any input
            parent[w], w = root, parent[w]
        return root

    for kind, _, a, b, _ in records:
        if kind == LINK:
            ra, rb = find(a), find(b)
            if ra != rb:
                if ra in prefer:
                    ra, rb = rb, ra
                parent[ra] = rb
    nodes = [(k, find(w0), find(w1), find(w2)) for k, _, w0, w1, w2 in records if k != LINK]
    return nodes, find


def is_normal(records):
    """No two principal ports joined, after contracting links."""
    nodes, _ = contract(records)
    seen = set()
    for _, w0, _, _ in nodes:
        if w0 in seen:
            return False
        seen.add(w0)
    return True


def to_text(records, interface=()):
    """inets text for the net with links contracted (wire (k, i) is named wk_i)."""
    nodes, _ = contract(records, set(interface))
    nm = lambda w: f"w{w[0]}_{w[1]}"
    eqs = []
    for k, w0, w1, w2 in nodes:
        eqs.append(f"{nm(w0)} = era" if k == ERA else f"{nm(w0)} = {KINDS[k]}({nm(w1)} {nm(w2)})")
    return "; ".join(eqs)


# ---------------------------------------------------------------- the trace

COLS = (
    "sI sR sM "                                    # row kinds: interaction, resolve, merge
    "aE aC aD aL bE bC bD bL "                     # kinds of the consumed records A and B
    "bornA bornB "
    "A0k A0i A1k A1i A2k A2i B0k B0i B1k B1i B2k B2i "
    "rCC rDD rCD rDC rEX rXE rEE "                  # rule selectors
    "oA oB "                                       # orientation bits for link rows
    "X0k X0i X1k X1i "                             # the "other ends" chosen by oA and oB
    "lA0 lA1 lB0 lB1"                              # range-check limbs
).split()


def _onehot(prefix, kind):
    return {f"{prefix}{c}": int(kind == i) for i, c in enumerate("ECDL")}


def row_for(k, A, B, kind, oA=0, oB=0):
    """The main columns of row k consuming records A and B. `kind` is "I" (interaction),
    "R" (resolve node A through link B) or "M" (merge links A and B); oA, oB pick the
    matched ends. Limbs are computed in the field, so a dishonest order shows up as limbs
    out of range rather than as a Python error."""
    row = dict.fromkeys(COLS, 0)
    row["s" + kind] = 1
    row.update(_onehot("a", A[0]))
    row.update(_onehot("b", B[0]))
    row["bornA"], row["bornB"] = A[1], B[1]
    for name, rec in (("A", A), ("B", B)):
        for j in range(3):
            row[f"{name}{j}k"], row[f"{name}{j}i"] = rec[2 + j]
    if kind == "I":
        ka, kb = A[0], B[0]
        rule = {(CON, CON): "rCC", (DUP, DUP): "rDD", (CON, DUP): "rCD", (DUP, CON): "rDC",
                (ERA, ERA): "rEE"}.get((ka, kb)) or ("rEX" if ka == ERA else "rXE")
        row[rule] = 1
    elif kind == "R":
        row["oA"] = oA
        row["X0k"], row["X0i"] = B[3] if oA == 0 else B[2]
    else:
        row["oA"], row["oB"] = oA, oB
        row["X0k"], row["X0i"] = A[3] if oA == 0 else A[2]
        row["X1k"], row["X1i"] = B[3] if oB == 0 else B[2]
    for name, born in (("A", A[1]), ("B", B[1])):
        d = (k - born - 1) % P
        row[f"l{name}0"], row[f"l{name}1"] = d % 2**LIMB, d >> LIMB
    return row


def rewrite(k, A, B, kind, oA=0, oB=0):
    """What the step produces, computed directly from the rules (independently of the
    AIR's produced_slots, so that an honest trace checks the AIR against the rules)."""
    f = [(k, i) for i in range(4)]
    if kind == "R":
        other = B[3] if oA == 0 else B[2]
        return [(A[0], k, other, A[3], A[4])]
    if kind == "M":
        xa = A[3] if oA == 0 else A[2]
        xb = B[3] if oB == 0 else B[2]
        return [(LINK, k, xa, xb, NONE)]
    ka, kb = A[0], B[0]
    if ka == kb == ERA:
        return []
    if ka == kb:
        return [(LINK, k, A[3], B[3], NONE), (LINK, k, A[4], B[4], NONE)]
    if ka == ERA:
        return [(ERA, k, B[3], NONE, NONE), (ERA, k, B[4], NONE, NONE)]
    if kb == ERA:
        return [(ERA, k, A[3], NONE, NONE), (ERA, k, A[4], NONE, NONE)]
    return [(kb, k, A[3], f[0], f[1]), (kb, k, A[4], f[2], f[3]),
            (ka, k, B[3], f[0], f[2]), (ka, k, B[4], f[1], f[3])]


def generate(initial, max_rows=100_000, rng=None):
    """Reduce `initial` to normal form, writing the trace. Steps are chosen at random:
    an active pair if there is one, else a node whose principal wire is an end of a link,
    else two links that share an end. Returns (rows, final records, finished)."""
    rng = rng or random.Random(0)
    live = list(initial)
    rows = []
    while len(rows) < max_rows:
        k = len(rows) + 1
        principal = {}
        for r in live:
            if r[0] != LINK:
                principal.setdefault(r[2], []).append(r)
        pairs = [v for v in principal.values() if len(v) == 2]
        oA = oB = 0
        if pairs:
            A, B = rng.choice(pairs)
            if rng.random() < 0.5:
                A, B = B, A
            kind = "I"
        else:
            ends = {}
            for l in live:
                if l[0] == LINK:
                    ends.setdefault(l[2], []).append((l, 0))
                    ends.setdefault(l[3], []).append((l, 1))
            res = [(n, l, o) for n in live if n[0] != LINK for (l, o) in ends.get(n[2], [])]
            if res:
                A, B, oA = rng.choice(res)
                kind = "R"
            else:
                mer = [(es[0][0], es[0][1], es[1][0], es[1][1]) for es in ends.values()
                       if len(es) == 2 and es[0][0] is not es[1][0]]
                if not mer:
                    return rows, live, True
                A, oA, B, oB = rng.choice(mer)
                kind = "M"
        rows.append(row_for(k, A, B, kind, oA, oB))
        live.remove(A)
        live.remove(B)
        live.extend(rewrite(k, A, B, kind, oA, oB))
    return rows, live, False


# ---------------------------------------------------------------- the AIR

def _w(r, name):
    return (r[name + "k"], r[name + "i"])


def _mix(sel_vals):
    """sum of selector * pair, componentwise."""
    k = sum(s * v[0] for s, v in sel_vals) % P
    i = sum(s * v[1] for s, v in sel_vals) % P
    return (k, i)


def produced_slots(r, k):
    """The four produced slots as (gate, (kind, born, w0, w1, w2)), each field a polynomial
    of degree at most 2 in the row's columns."""
    A0, A1, A2 = _w(r, "A0"), _w(r, "A1"), _w(r, "A2")
    B0, B1, B2 = _w(r, "B0"), _w(r, "B1"), _w(r, "B2")
    X0, X1 = _w(r, "X0"), _w(r, "X1")
    f = [(k % P, i) for i in range(4)]
    rCC, rDD, rCD, rDC, rEX, rXE = (r[n] for n in "rCC rDD rCD rDC rEX rXE".split())
    sR, sM = r["sR"], r["sM"]
    kindA = (r["aC"] * CON + r["aD"] * DUP) % P            # degree 1
    ann = (rCC + rDD) % P
    com = (rCD + rDC) % P
    # Slot 0
    g0 = (ann + com + rEX + rXE + sR + sM) % P
    kind0 = (ann * LINK + rCD * DUP + rDC * CON + sR * kindA + sM * LINK) % P
    w00 = _mix([(ann, A1), (com, A1), (rEX, B1), (rXE, A1), (sR, X0), (sM, X0)])
    w01 = _mix([(ann, B1), (com, f[0]), (sR, A1), (sM, X1)])
    w02 = _mix([(com, f[1]), (sR, A2)])
    # Slot 1
    g1 = (ann + com + rEX + rXE) % P
    kind1 = (ann * LINK + rCD * DUP + rDC * CON) % P
    w10 = _mix([(ann, A2), (com, A2), (rEX, B2), (rXE, A2)])
    w11 = _mix([(ann, B2), (com, f[2])])
    w12 = _mix([(com, f[3])])
    # Slots 2 and 3 (commutation only)
    g2 = com
    kind2 = (rCD * CON + rDC * DUP) % P
    w20, w21, w22 = B1, f[0], f[2]
    w30, w31, w32 = B2, f[1], f[3]
    gated = lambda g, w: ((g * w[0]) % P, (g * w[1]) % P)
    born = k % P
    return [
        (g0, (kind0, born * g0 % P, w00, w01, w02)),
        (g1, (kind1, born * g1 % P, w10, w11, w12)),
        (g2, (kind2, born * g2 % P, gated(g2, w20), gated(g2, w21), gated(g2, w22))),
        (g2, (kind2, born * g2 % P, gated(g2, w30), gated(g2, w31), gated(g2, w32))),
    ]


def consumed_slots(r):
    act = (r["sI"] + r["sR"] + r["sM"]) % P
    out = []
    for n in "AB":
        kind = (r[n.lower() + "C"] * CON + r[n.lower() + "D"] * DUP + r[n.lower() + "L"] * LINK) % P
        out.append((act, (kind, r["born" + n], _w(r, n + "0"), _w(r, n + "1"), _w(r, n + "2"))))
    return out


def constraints(r, k, order=True):
    """Every polynomial constraint of the row; each must be 0. Degree at most 3."""
    c = []
    sI, sR, sM = r["sI"], r["sR"], r["sM"]
    act = sI + sR + sM
    bits = "sI sR sM aE aC aD aL bE bC bD bL rCC rDD rCD rDC rEX rXE rEE oA oB".split()
    c += [r[b] * (1 - r[b]) for b in bits]                                   # booleans
    c.append(act * (1 - act))                                                # at most one row kind
    c.append(r["aE"] + r["aC"] + r["aD"] + r["aL"] - act)                    # one kind each
    c.append(r["bE"] + r["bC"] + r["bD"] + r["bL"] - act)
    aE, aC, aD, aL = (r[n] for n in "aE aC aD aL".split())
    bE, bC, bD, bL = (r[n] for n in "bE bC bD bL".split())
    c.append(r["rCC"] - sI * aC * bC)                                        # rule selectors
    c.append(r["rDD"] - sI * aD * bD)
    c.append(r["rCD"] - sI * aC * bD)
    c.append(r["rDC"] - sI * aD * bC)
    c.append(r["rEX"] - sI * aE * (bC + bD))
    c.append(r["rXE"] - sI * (aC + aD) * bE)
    c.append(r["rEE"] - sI * aE * bE)
    c.append(sI * (aL + bL))                                                 # no links in interactions
    c.append(sI * (r["A0k"] - r["B0k"]))                                     # shared principal wire
    c.append(sI * (r["A0i"] - r["B0i"]))
    c.append(sR * aL)                                                        # resolution: node + link
    c.append(sR * (1 - bL))
    c.append(sM * (1 - aL))                                                  # merge: link + link
    c.append(sM * (1 - bL))
    oA, oB = r["oA"], r["oB"]
    for x in "ki":
        # matched end of B (resolution) and of A, B (merge); X = the other ends
        endB = (1 - oA) * r["B0" + x] + oA * r["B1" + x]
        c.append(sR * (r["A0" + x] - endB))
        c.append(sR * (r["X0" + x] - ((1 - oA) * r["B1" + x] + oA * r["B0" + x])))
        endA_m = (1 - oA) * r["A0" + x] + oA * r["A1" + x]
        endB_m = (1 - oB) * r["B0" + x] + oB * r["B1" + x]
        c.append(sM * (endA_m - endB_m))
        c.append(sM * (r["X0" + x] - ((1 - oA) * r["A1" + x] + oA * r["A0" + x])))
        c.append(sM * (r["X1" + x] - ((1 - oB) * r["B1" + x] + oB * r["B0" + x])))
    for n in "AB" if order else "":                                          # born < k
        c.append(act * (k - r["born" + n] - 1 - r[f"l{n}0"] - 2**LIMB * r[f"l{n}1"]))
    # Padding rows (no row kind) need no constraints of their own: every gate is a
    # multiple of a row-kind or rule selector, so they contribute nothing to either bus.
    return [x % P for x in c]


def fingerprint(rec, beta_pows):
    kind, born, w0, w1, w2 = rec
    fields = (kind, born, w0[0], w0[1], w1[0], w1[1], w2[0], w2[1])
    acc = ZERO
    for f, b in zip(fields, beta_pows):
        acc = eadd(acc, escale(b, f))
    return acc


def check(initial, interface, final, rows, rng=None, require_normal=True, order=True):
    """The verifier. Returns (ok, reason). order=False drops the born < k check (limb
    constraints and range bus), to show that it is needed."""
    rng = rng or random.Random()
    if not check_well_formed(initial, interface):
        return False, "initial net not well formed"
    # Row cap. The order check needs k - born - 1 < 2^30 never to wrap (rows < p - 2^30),
    # and the range bus needs fewer than p lookups in all, at 4 a row: the second binds.
    if len(rows) > (P - 1) // 4:
        return False, "too many rows"
    if not canonical(final) or len(final) > 4 * len(rows) + len(initial):
        return False, "final net not canonical"
    for k, r in enumerate(rows, 1):
        if any(type(r.get(n, 0)) is not int or not 0 <= r.get(n, 0) < P for n in COLS) \
                or set(r) - set(COLS):
            return False, f"row {k}: bad column"
        bad = [i for i, v in enumerate(constraints(r, k, order)) if v]
        if bad:
            return False, f"row {k}: constraints {bad} fail"
    if require_normal and not is_normal(final):
        return False, "final net not normal"
    # Challenges, drawn after the main trace is fixed.
    alpha, beta, alpha_r = rand_ext(rng), rand_ext(rng), rand_ext(rng)
    bp = [ONE]
    for _ in range(7):
        bp.append(emul(bp[-1], beta))
    # Record bus: produced - consumed, per row (these are the inverse columns h and the
    # running sum Z of the AIR), must equal final - initial.
    terms, signs = [], []
    for k, r in enumerate(rows, 1):
        for g, rec in produced_slots(r, k):
            terms.append(esub(alpha, fingerprint(rec, bp)))
            signs.append(g)
        for g, rec in consumed_slots(r):
            terms.append(esub(alpha, fingerprint(rec, bp)))
            signs.append(-g)
    pub, pub_signs = [], []
    for rec in final:
        pub.append(esub(alpha, fingerprint(rec, bp)))
        pub_signs.append(1)
    for rec in initial:
        pub.append(esub(alpha, fingerprint(rec, bp)))
        pub_signs.append(-1)
    if any(t == ZERO for t in terms + pub):
        return False, "challenge hit a fingerprint"
    inv = batch_inv(terms + pub)
    z = ZERO
    for s, h in zip(signs, inv[:len(terms)]):      # h * (alpha - fp) = 1; term = gate * h
        z = eadd(z, escale(h, s))
    zpub = ZERO
    for s, h in zip(pub_signs, inv[len(terms):]):
        zpub = eadd(zpub, escale(h, s))
    if z != zpub:
        return False, "record bus does not balance"
    if not order:
        return True, "ok (order not checked)"
    # Range bus: every limb is in [0, 2^15), by lookup into the table 0..2^15-1. (In the
    # AIR the prover supplies the table's multiplicities; here they are counted.)
    looked = []
    for r in rows:
        if r["sI"] + r["sR"] + r["sM"]:
            looked += [r["lA0"], r["lA1"], r["lB0"], r["lB1"]]
    mult = {}
    for v in looked:
        mult[v] = mult.get(v, 0) + 1
    lhs_t = [esub(alpha_r, econst(v)) for v in looked]
    table = list(range(2**LIMB))
    rhs_t = [esub(alpha_r, econst(t)) for t in table]
    if any(t == ZERO for t in lhs_t + rhs_t):
        return False, "range challenge hit"
    inv = batch_inv(lhs_t + rhs_t)
    lhs = ZERO
    for h in inv[:len(lhs_t)]:
        lhs = eadd(lhs, h)
    rhs = ZERO
    for t, h in zip(table, inv[len(lhs_t):]):
        if t in mult:
            rhs = eadd(rhs, escale(h, mult[t]))
    if lhs != rhs:
        return False, "range bus does not balance"
    return True, "ok"
