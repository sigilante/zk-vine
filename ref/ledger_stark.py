#!/usr/bin/env python3
"""The ledger AIR of docs/net-proofs.md on the toy STARK of stark_ref.py: a proof that a
public net of interaction combinators reduces to a public normal net.

The row constraints and the record fields are the model's own (ledger/model.py:
`constraints`, `produced_slots`, `consumed_slots`), evaluated here over the extension
field. Three things differ from the model, which checks a trace in the clear:

- the row index k is a column, pinned by k = 1 on the first row and k' = k + 1;
- the order check born < k is a lookup of k - born - 1 into the table 0 .. n - 1, which is
  the column k - 1 itself, with a multiplicity column m: one lookup a record, no limbs.
  k - born - 1 is below n for every honest record; for born >= k it wraps to p - (born - k)
  - 1, which is not in the table while n < p - n;
- the LogUp sums are columns of an auxiliary trace, built after the main trace is
  committed from three challenges (alpha and beta for the record bus, alpha_r for the
  range bus): an inverse column for each of the 6 record slots, 2 lookups and the table,
  and the running sums Z and R, all in the extension (4 base columns each). Z ends at the
  public net's sum (final minus initial); R ends at 0.

    python3 ref/ledger_stark.py test      # honest proofs accepted, forgeries refused
"""
import random
import sys

sys.path.insert(0, __file__.rsplit("/", 2)[0] + "/ledger")
import model as M  # noqa: E402
import stark_ref as R  # noqa: E402
from ext4_ref import P, add, sub, mul, inv  # noqa: E402

MAIN = [c for c in M.COLS if not c.startswith("l")] + ["k", "m"]
AUX = ["h0", "h1", "h2", "h3", "h4", "h5", "hA", "hB", "hT", "Z", "R"]
U = [0, 1, 0, 0]


class E:
    """An extension element with the arithmetic operators, so that the model's
    constraint code, written for integers mod p, runs unchanged on extension values."""
    __slots__ = ("v",)

    def __init__(self, v):
        self.v = list(v) if isinstance(v, (list, tuple)) else [v % P, 0, 0, 0]

    @staticmethod
    def of(o):
        return o if isinstance(o, E) else E(o)

    def __add__(self, o):
        return E(add(self.v, E.of(o).v))

    __radd__ = __add__

    def __sub__(self, o):
        return E(sub(self.v, E.of(o).v))

    def __rsub__(self, o):
        return E(sub(E.of(o).v, self.v))

    def __mul__(self, o):
        if isinstance(o, int):
            return E([x * o % P for x in self.v])
        return E(mul(self.v, o.v))

    __rmul__ = __mul__

    def __neg__(self):
        return E(sub([0, 0, 0, 0], self.v))

    def __mod__(self, _p):
        return self


def fp(rec, bp):
    """The record's fingerprint, sum of beta^i times field i, on extension values."""
    kind, born, w0, w1, w2 = rec
    acc = E(0)
    for f, b in zip((kind, born, w0[0], w0[1], w1[0], w1[1], w2[0], w2[1]), bp):
        acc = acc + b * f
    return acc


def encode(records):
    out = [len(records)]
    for kind, born, w0, w1, w2 in records:
        out += [kind, born, *w0, *w1, *w2]
    return out


def decode(xs, i):
    count = xs[i]
    i += 1
    recs = []
    for _ in range(count):
        f = xs[i:i + 8]
        if len(f) != 8:
            raise ValueError("short")
        recs.append((f[0], f[1], (f[2], f[3]), (f[4], f[5]), (f[6], f[7])))
        i += 8
    return recs, i


class Ledger:
    width = len(MAIN)
    aux_width = 4 * len(AUX)
    challenges = 3
    degree = 3
    order = True        # False drops the range lookup (to show that it is needed)

    def __init__(self, log_n, interface, initial, final, rows=None):
        self.log_n = log_n
        self.interface = interface
        self.initial = initial
        self.final = final
        self.rows = rows
        self._v = None

    @classmethod
    def from_public(cls, public):
        log_n, count = public[0], public[1]
        iface = public[2:2 + 2 * count]
        if len(iface) != 2 * count:
            raise ValueError("short")
        interface = {(iface[2 * j], iface[2 * j + 1]) for j in range(count)}
        initial, i = decode(public, 2 + 2 * count)
        final, i = decode(public, i)
        if i != len(public):
            raise ValueError("trailing values")
        return cls(log_n, interface, initial, final)

    def public(self):
        iface = sorted(self.interface)
        out = [self.log_n, len(iface)]
        for w in iface:
            out += list(w)
        return out + encode(self.initial) + encode(self.final)

    def check_public(self):
        """The statement: a well-formed initial net, a canonical normal final net of
        possible size."""
        n = 1 << self.log_n
        if not M.check_well_formed(self.initial, self.interface):
            return "initial net not well formed"
        if not M.canonical(self.final) or len(self.final) > 4 * n + len(self.initial):
            return "final net not canonical"
        if not M.is_normal(self.final):
            return "final net not normal"
        if 2 * n >= P - n:
            return "too many rows for the range table"
        return True

    # -------------------------------------------------------- the prover's traces

    def trace(self):
        n = 1 << self.log_n
        assert len(self.rows) <= n, "trace longer than 2^log_n"
        out = []
        counts = [0] * n
        for k, r in enumerate(self.rows, 1):
            if r["sI"] + r["sR"] + r["sM"]:
                for b in ("bornA", "bornB"):
                    d = (k - r[b] - 1) % P
                    if d < n:
                        counts[d] += 1
        for i in range(n):
            r = self.rows[i] if i < len(self.rows) else dict.fromkeys(M.COLS, 0)
            row = [r[c] % P for c in MAIN[:-2]] + [i + 1, counts[i]]
            out.append(row)
        return out

    def aux(self, rows, chals):
        alpha, beta, alpha_r = chals
        bp = [[1, 0, 0, 0]]
        for _ in range(7):
            bp.append(mul(bp[-1], beta))
        bp = [E(b) for b in bp]
        terms, gates = [], []
        for row in rows:
            r = dict(zip(MAIN, row))
            k = r["k"]
            for g, rec in M.produced_slots(r, k) + M.consumed_slots(r):
                gates.append(g)
                terms.append(sub(alpha, fp(rec, bp).v))
            act = r["sI"] + r["sR"] + r["sM"]
            for b in ("bornA", "bornB"):
                gates.append(act)
                terms.append(sub(alpha_r, [(k - r[b] - 1) % P, 0, 0, 0]))
            gates.append(r["m"])
            terms.append(sub(alpha_r, [(k - 1) % P, 0, 0, 0]))
        invs = M.batch_inv([tuple(t) for t in terms])
        out = []
        z = rr = [0, 0, 0, 0]
        per = 9
        for i in range(len(rows)):
            hs = [[x * gates[per * i + j] % P for x in invs[per * i + j]] for j in range(per)]
            s = hs[0]
            for h in hs[1:4]:
                s = add(s, h)
            s = sub(sub(s, hs[4]), hs[5])
            z = add(z, s)
            rr = add(rr, sub(add(hs[6], hs[7]), hs[8]))
            row = []
            for h in hs + [z, rr]:
                row += h
            out.append(row)
        return out

    # -------------------------------------------------------- the constraints

    def bus_value(self, chals):
        """Final minus initial: the sum the record bus must end at."""
        alpha, beta, _ = chals
        bp = [[1, 0, 0, 0]]
        for _ in range(7):
            bp.append(mul(bp[-1], beta))
        bp = [E(b) for b in bp]
        v = [0, 0, 0, 0]
        for recs, sign in ((self.final, 1), (self.initial, -1)):
            for rec in recs:
                t = sub(alpha, fp(rec, bp).v)
                h = inv(t)
                v = add(v, h) if sign == 1 else sub(v, h)
        return v

    def constraints(self, cur, nxt, chals):
        alpha, beta, alpha_r = (E(c) for c in chals)
        bp = [E(1)]
        for _ in range(7):
            bp.append(bp[-1] * beta)
        if self._v is None or self._v[0] != chals:
            self._v = (chals, E(self.bus_value(chals)))
        V = self._v[1]

        def split(vals):
            main = dict(zip(MAIN, (E(v) for v in vals[:self.width])))
            aux = {}
            for j, name in enumerate(AUX):
                c = [E(v) for v in vals[self.width + 4 * j:self.width + 4 * j + 4]]
                aux[name] = c[0] + c[1] * E(U) + c[2] * E(mul(U, U)) + c[3] * E(mul(U, mul(U, U)))
            return main, aux

        r, a = split(cur)
        r2, a2 = split(nxt)
        k = r["k"]
        act = r["sI"] + r["sR"] + r["sM"]
        rows = list(M.constraints(r, k, order=False))
        slots = M.produced_slots(r, k) + M.consumed_slots(r)
        for j, (g, rec) in enumerate(slots):
            rows.append(a[f"h{j}"] * (alpha - fp(rec, bp)) - g)
        if self.order:
            rows.append(a["hA"] * (alpha_r - (k - r["bornA"] - 1)) - act)
            rows.append(a["hB"] * (alpha_r - (k - r["bornB"] - 1)) - act)
            rows.append(a["hT"] * (alpha_r - (k - 1)) - r["m"])

        def s(x):
            return x["h0"] + x["h1"] + x["h2"] + x["h3"] - x["h4"] - x["h5"]

        def rng(x):
            return x["hA"] + x["hB"] - x["hT"]

        trans = [r2["k"] - k - 1, a2["Z"] - a["Z"] - s(a2)]
        first = [k - 1, a["Z"] - s(a)]
        last = [a["Z"] - V]
        if self.order:
            trans.append(a2["R"] - a["R"] - rng(a2))
            first.append(a["R"] - rng(a))
            last.append(a["R"])
        return tuple([E.of(c).v for c in part] for part in (rows, trans, first, last))


# ---------------------------------------------------------------- tests

def random_net(rng, nodes, free):
    sys.path.insert(0, __file__.rsplit("/", 2)[0] + "/ledger")
    from test_model import random_net as rn
    return rn(rng, nodes, free)


def honest_air(seed, nodes=8, free=2, log_n=None):
    rng = random.Random(seed)
    init, iface = random_net(rng, nodes, free)
    rows, final, done = M.generate(init, 2000, rng)
    if not done:
        return None, rows
    need = max(2, (len(rows) - 1).bit_length())
    return Ledger(log_n or need, iface, init, sorted(final), rows), rows


def _tests():
    import copy
    import time
    seen = 0
    for seed in range(40):
        air, rows = honest_air(seed)
        if air is None or len(rows) < 6:
            continue
        t0 = time.time()
        proof = R.prove(air)
        why = R.verify(proof, Ledger)
        assert why is True, (seed, why)
        print(f"seed {seed}: {len(rows)} rows ({sum(r['sI'] for r in rows)} interactions) "
              f"in 2^{air.log_n}: proof accepted ({time.time() - t0:.1f} s)")
        seen += 1
        if seen == 3:
            break

    # One with FRI rounds: a short trace padded to 2^9.
    air, rows = honest_air(seed, log_n=9)
    t0 = time.time()
    proof = R.prove(air)
    assert R.verify(proof, Ledger) is True
    print(f"seed {seed} padded to 2^9: proof accepted, {len(proof['fri_roots'])} FRI round "
          f"({time.time() - t0:.1f} s)")

    # Statements and proofs tampered with.
    air, rows = honest_air(3)
    proof = R.prove(air)
    assert R.verify(proof, Ledger) is True

    def tamper(what, f, expect=None):
        bad = copy.deepcopy(proof)
        f(bad)
        why = R.verify(bad, Ledger)
        assert why is not True, f"accepted: {what}"
        assert expect is None or expect in why, (what, why)
        print(f"refused: {what}: {why}")

    pub = air.public()
    nf = 2 + 2 * len(air.interface) + 1 + 8 * len(air.initial)    # count of final records
    tamper("a different final net (one wire renamed)",
           lambda b: b["public"].__setitem__(nf + 3, (b["public"][nf + 3] + 1) % P))
    tamper("an auxiliary opening", lambda b: b["queries"][2]["aux"][4][0].__setitem__(5, 9),
           "auxiliary opening")
    tamper("the auxiliary root", lambda b: b["aux_root"].__setitem__(0, 1))

    # False statements by an honest-looking prover: the prover's own degree check fails.
    def refuses(what, air):
        try:
            R.prove(air)
        except AssertionError as e:
            assert "degree" in str(e), e
            print(f"prover cannot form a proof: {what}")
            return
        raise AssertionError(f"proof formed: {what}")

    # A wrong final net: the record bus does not end at its sum.
    good, rows = honest_air(3)
    wrong = list(good.final)
    if wrong:
        kind, born, w0, w1, w2 = wrong[0]
        wrong[0] = (kind, born, w0, w1, w2)
        wrong = wrong[1:]
    refuses("a final net with a record dropped",
            Ledger(good.log_n, good.interface, good.initial, wrong, rows))

    # The balanced cycle of test_model (row 1 uses what row 2 makes): every row constraint
    # and the record bus hold; only the range lookup refuses it.
    CON, NONE = M.CON, M.NONE
    a, c, x = (0, 1), (0, 2), (0, 3)
    N = (CON, 0, a, a, x)
    Q = (CON, 0, c, c, x)
    L_ac = (M.LINK, 2, a, c, NONE)
    N1 = (CON, 1, c, a, x)
    rows9 = [M.row_for(1, N, L_ac, "R", 0), M.row_for(2, N1, Q, "I")]
    final9 = sorted(r for r in M.rewrite(2, N1, Q, "I") if r != L_ac)
    class Unordered(Ledger):
        order = False
    p9 = R.prove(Unordered(2, set(), [N, Q], final9, rows9))
    assert R.verify(p9, Unordered) is True
    print("the balanced cycle is proved and accepted when the range lookup is dropped")
    refuses("the balanced cycle (with the range lookup)", Ledger(2, set(), [N, Q], final9, rows9))

    # A cheating prover that skips its degree checks: the verifier refuses.
    for cheat in (False, "fri", "fold"):
        why = R.verify(R.prove(Ledger(2, set(), [N, Q], final9, rows9), honest=cheat), Ledger)
        assert why is not True
        print(f"cheating prover ({cheat}), the balanced cycle: refused: {why}")


if __name__ == "__main__":
    _tests()
