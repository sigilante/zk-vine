#!/usr/bin/env python3
"""A toy STARK over BabyBear, prover and verifier, in plain Python: the reference that the
prover in Vine is checked against, and the verifier that judges the Vine prover's proofs.

The protocol is the textbook one (DEEP-ALI with FRI), written from the published
descriptions, with this repository's conventions so that the Vine code can match it value
for value:

- trace columns interpolated over H = <w_n> and extended by 4 onto the coset 31 * <v>,
  v of order 4n, in natural order x_i = 31 * v^i (as `lde.vi`);
- the extended rows committed in a Merkle tree indexed least-significant bit first, rows i
  and i + N/2 siblings (as `merkle.vi`, `merkle_ref.commit`), leaves and nodes hashed with
  the Poseidon2 sponge (as `poseidon2.vi`);
- the composition polynomial split into chunks of degree below n, committed the same way;
- one out-of-domain point z in the degree-4 extension (as `ext4.vi`), and a DEEP
  combination F of degree below n;
- FRI on F(31 y), in the layout of `fri.vi`: blowup 4, fold by 16 on coefficients, a round's
  Merkle rows holding one coset of 16 extension values coordinate by coordinate, adjacent
  rows siblings; until at most 256 coefficients remain, which are sent;
- every challenge drawn from a Poseidon2 transcript of everything sent before it.

Parameters (32 queries, blowup 4, no grinding) are a demonstration's, not a security claim.

    python3 ref/stark_ref.py prove LOG_N > proof.json      # the Fibonacci example
    python3 ref/stark_ref.py verify < proof.json
    python3 ref/stark_ref.py test                          # honest and tampered proofs
"""
import json
import sys

from ext4_ref import P, add, sub, mul, inv
from ntt_ref import ROOT_27, ntt
from poseidon2_ref import sponge

SHIFT = 31
BLOWUP_BITS = 2
FOLD = 16
FINAL_BITS = 8
QUERIES = 32
E1, E0 = [1, 0, 0, 0], [0, 0, 0, 0]


def root(log_n):
    return pow(ROOT_27, 1 << (27 - log_n), P)


def emb(a):
    return [a % P, 0, 0, 0]


def epow(a, e):
    out = E1
    while e:
        if e & 1:
            out = mul(out, a)
        a = mul(a, a)
        e >>= 1
    return out


def batch_inv(xs):
    pre, acc = [], E1
    for x in xs:
        pre.append(acc)
        acc = mul(acc, x)
    i = inv(acc)
    out = [None] * len(xs)
    for k in range(len(xs) - 1, -1, -1):
        out[k] = mul(i, pre[k])
        i = mul(i, xs[k])
    return out


def evaluate(coefficients, x):
    """Extension coefficients at an extension point."""
    total = E0
    for c in reversed(coefficients):
        total = add(mul(total, x), c)
    return total


# ---------------------------------------------------------------- polynomials over a coset

def interpolate(values, log_n, shift=1):
    """Coefficients of the polynomial whose values at shift * w^i are `values` (base field)."""
    n = len(values)
    c = ntt(values, pow(root(log_n), P - 2, P))
    inv_n, inv_s = pow(n, P - 2, P), pow(shift, P - 2, P)
    s, out = 1, []
    for x in c:
        out.append(x * inv_n % P * s % P)
        s = s * inv_s % P
    return out


def extend(coefficients, log_size, shift=1):
    """Values on shift * <v>, v of order 2^log_size, in natural order."""
    size = 1 << log_size
    s, scaled = 1, []
    for c in coefficients:
        scaled.append(c * s % P)
        s = s * shift % P
    return ntt(scaled + [0] * (size - len(scaled)), root(log_size))


# ---------------------------------------------------------------- Merkle trees

def bitrev(i, bits):
    return int(format(i, f"0{bits}b")[::-1], 2) if bits else 0


def lsb_tree(rows):
    """The tree indexed least-significant bit first (merkle.vi): rows i and i + N/2 are
    siblings at the bottom. It is the tree of adjacent pairs over the rows in bit-reversed
    order; returns its layers."""
    bits = len(rows).bit_length() - 1
    return nat_layers([rows[bitrev(j, bits)] for j in range(len(rows))])


def lsb_commit(rows):
    return lsb_tree(rows)[-1][0]


def lsb_path(layers, i):
    """Siblings from the top down, for row i."""
    bits = len(layers) - 1
    return nat_path(layers, bitrev(i, bits))[::-1]


def lsb_root_of(leaf_row, i, path):
    """The root a path leads to; the depth is the path's length."""
    h = sponge(leaf_row)
    bits = [(i >> d) & 1 for d in range(len(path))]
    for d in range(len(path) - 1, -1, -1):
        h = sponge(h + path[d]) if bits[d] == 0 else sponge(path[d] + h)
    return h


def nat_layers(rows):
    """The tree with adjacent rows siblings (fri.vi): every layer, leaves first."""
    layer = [sponge(r) for r in rows]
    layers = [layer]
    while len(layer) > 1:
        layer = [sponge(layer[k] + layer[k + 1]) for k in range(0, len(layer), 2)]
        layers.append(layer)
    return layers


def nat_path(layers, i):
    path = []
    for layer in layers[:-1]:
        path.append(layer[i ^ 1])
        i >>= 1
    return path


def nat_root_of(leaf_row, i, path):
    h = sponge(leaf_row)
    for sib in path:
        h = sponge(h + sib) if i & 1 == 0 else sponge(sib + h)
        i >>= 1
    return h


# ---------------------------------------------------------------- the transcript

class Transcript:
    def __init__(self):
        self.state = [0] * 8

    def absorb(self, elems):
        self.state = sponge(self.state + [e % P for e in elems])

    def ext(self):
        self.state = sponge(self.state + [1])
        return self.state[:4]

    def index(self, bits):
        self.state = sponge(self.state + [2])
        return self.state[0] & ((1 << bits) - 1)


# ---------------------------------------------------------------- AIRs

# An AIR gives:
#   width, aux_width   base columns of the main trace and of the auxiliary trace (an
#                      extension column is four base columns, coordinate by coordinate);
#   challenges         extension elements drawn after the main trace is committed, from
#                      which the auxiliary trace is built (0: no auxiliary phase);
#   degree             the largest constraint degree;
#   public()           base elements, absorbed first; from_public(log_n, public) rebuilds
#                      the AIR on the verifier's side and check_public() judges the statement;
#   trace()            the main rows; aux(rows, chals) the auxiliary rows;
#   constraints(cur, nxt, chals)
#                      four lists of extension values, each 0 where it must hold:
#                      on every row, on every row but the last (nxt is the next row),
#                      on the first row, on the last row.

class Fibonacci:
    """Two columns a, b: a' = b, b' = a + b; a = b = 1 on the first row; b = y on the
    last. Public input: y."""
    width = 2
    aux_width = 0
    challenges = 0
    degree = 1

    def __init__(self, log_n, y=None):
        self.log_n = log_n
        self.y = y

    @classmethod
    def from_public(cls, public):
        log_n, y = public
        return cls(log_n, y)

    def check_public(self):
        return True

    def check_challenges(self, chals):
        return True

    def trace(self):
        n = 1 << self.log_n
        a, b, rows = 1, 1, []
        for _ in range(n):
            rows.append([a, b])
            a, b = b, (a + b) % P
        self.y = rows[-1][1]
        return rows

    def public(self):
        return [self.log_n, self.y]

    def constraints(self, cur, nxt, chals):
        a, b = cur
        a2, b2 = nxt
        return ([], [sub(a2, b), sub(b2, add(a, b))],
                [sub(a, E1), sub(b, E1)], [sub(b, emb(self.y))])


def chunks_of(air):
    return max(1, air.degree - 1)


def combine(air, kinds, factors, lambdas):
    """sum of lambda_k * constraint_k * factor of its kind."""
    total, k = E0, 0
    for values, f in zip(kinds, factors):
        for c in values:
            total = add(total, mul(lambdas[k], mul(c, f)))
            k += 1
    return total


def composition_at(air, x, cur, nxt, lambdas, chals=()):
    """C at an extension point x, from the trace's values there and at w x."""
    n = 1 << air.log_n
    last = emb(pow(root(air.log_n), n - 1, P))
    zh_inv = inv(sub(epow(x, n), E1))
    factors = [zh_inv, mul(sub(x, last), zh_inv), inv(sub(x, E1)), inv(sub(x, last))]
    return combine(air, air.constraints(cur, nxt, chals), factors, lambdas)


def constraint_count(air, chals):
    zero = [E0] * (air.width + air.aux_width)
    return sum(len(v) for v in air.constraints(zero, zero, chals))


# ---------------------------------------------------------------- the prover

def commit_columns(rows, log_n, log_big):
    width = len(rows[0])
    coeffs = [interpolate([r[j] for r in rows], log_n) for j in range(width)]
    vals = [extend(c, log_big, SHIFT) for c in coeffs]
    big = 1 << log_big
    lde_rows = [[vals[j][i] for j in range(width)] for i in range(big)]
    tree = lsb_tree(lde_rows)
    return coeffs, vals, lde_rows, tree


def prove(air, honest=True):
    """honest=False skips the prover's own degree checks and truncates, as a cheating
    prover would, so that the verifier has to catch a false statement itself."""
    rows = air.trace()
    n, log_n = len(rows), air.log_n
    log_big = log_n + BLOWUP_BITS
    big = 1 << log_big
    step = 1 << BLOWUP_BITS                        # w x is `step` places further on
    v = root(log_big)
    xs = [SHIFT * pow(v, i, P) % P for i in range(big)]
    t = Transcript()
    t.absorb(air.public())

    # 1. The trace, extended and committed; then the auxiliary trace, if any.
    t_coeffs, t_vals, t_rows, t_tree = commit_columns(rows, log_n, log_big)
    t_root = t_tree[-1][0]
    t.absorb(t_root)
    chals = [t.ext() for _ in range(air.challenges)]
    a_root = None
    if air.challenges:
        a_coeffs, a_vals, a_rows, a_tree = commit_columns(air.aux(rows, chals), log_n, log_big)
        a_root = a_tree[-1][0]
        t.absorb(a_root)
        t_coeffs, t_vals = t_coeffs + a_coeffs, t_vals + a_vals
    cols = len(t_vals)

    # 2. The composition polynomial, on the extended domain, then split and committed.
    lambdas = [t.ext() for _ in range(constraint_count(air, chals))]
    w = root(log_n)
    last = pow(w, n - 1, P)
    zh = batch_inv([emb(pow(x, n, P) - 1) for x in xs])
    first_inv = batch_inv([emb(x - 1) for x in xs])
    last_inv = batch_inv([emb(x - last) for x in xs])
    c_vals = []
    for i, x in enumerate(xs):
        cur = [emb(t_vals[j][i]) for j in range(cols)]
        nxt = [emb(t_vals[j][(i + step) % big]) for j in range(cols)]
        factors = [zh[i], mul(emb(x - last), zh[i]), first_inv[i], last_inv[i]]
        c_vals.append(combine(air, air.constraints(cur, nxt, chals), factors, lambdas))
    D = chunks_of(air)
    c_coeffs = [interpolate([c[j] for c in c_vals], log_big, SHIFT) for j in range(4)]
    assert honest is not True or all(x == 0 for j in range(4) for x in c_coeffs[j][D * n:]), \
        "composition degree"
    chunk_coeffs = [[[c_coeffs[j][d * n + m] for j in range(4)] for m in range(n)] for d in range(D)]
    chunk_vals = [[extend([c[j] for c in chunk_coeffs[d]], log_big, SHIFT) for j in range(4)]
                  for d in range(D)]
    if honest in ("fri", "fold"):
        # The cheat FRI must catch: commit C's true values, which are not of low degree.
        chunk_vals = [[[c[j] for c in c_vals] for j in range(4)]] + \
            [[[0] * big for j in range(4)] for _ in range(D - 1)]
    c_rows = [[chunk_vals[d][j][i] for d in range(D) for j in range(4)] for i in range(big)]
    c_tree = lsb_tree(c_rows)
    c_root = c_tree[-1][0]
    t.absorb(c_root)

    # 3. The out-of-domain point and the values there.
    z = t.ext()
    wz = mul(emb(w), z)
    ext_coeffs = [[emb(c) for c in col] for col in t_coeffs]
    t_z = [evaluate(c, z) for c in ext_coeffs]
    t_wz = [evaluate(c, wz) for c in ext_coeffs]
    c_z = [evaluate(chunk_coeffs[d], z) for d in range(D)]
    if honest in ("fri", "fold"):
        # ... and claim at z the value the constraints require, so the check at z passes.
        c_z = [composition_at(air, z, t_z, t_wz, lambdas, chals)] + [E0] * (D - 1)
    for e in t_z + t_wz + c_z:
        t.absorb(e)

    # 4. The DEEP combination F, of degree below n.
    gammas = [t.ext() for _ in range(2 * cols + D)]
    inv_z = batch_inv([sub(emb(x), z) for x in xs])
    inv_wz = batch_inv([sub(emb(x), wz) for x in xs])
    f_vals = []
    for i in range(big):
        total, k = E0, 0
        for j in range(cols):
            tv = emb(t_vals[j][i])
            total = add(total, mul(gammas[k], mul(sub(tv, t_z[j]), inv_z[i])))
            total = add(total, mul(gammas[k + 1], mul(sub(tv, t_wz[j]), inv_wz[i])))
            k += 2
        for d in range(D):
            cv = [chunk_vals[d][j][i] for j in range(4)]
            total = add(total, mul(gammas[k], mul(sub(cv, c_z[d]), inv_z[i])))
            k += 1
        f_vals.append(total)
    f_coeffs = [interpolate([f[j] for f in f_vals], log_big, SHIFT) for j in range(4)]
    assert honest is not True or all(x == 0 for j in range(4) for x in f_coeffs[j][n:]), "DEEP degree"
    # FRI runs on F(SHIFT * y), whose values on <v> are F's on the coset.
    s, poly = 1, []
    for m in range(n):
        poly.append([f_coeffs[j][m] * s % P for j in range(4)])
        s = s * SHIFT % P

    # 5. FRI: commit and fold until at most 2^FINAL_BITS coefficients.
    layers, levels = [], log_n
    while levels > FINAL_BITS:
        size = 4 << levels
        wv = root(levels + 2)
        values = [ntt([c[j] for c in poly] + [0] * (size - len(poly)), wv) for j in range(4)]
        if honest == "fold" and not layers:
            # The cheat the fold must catch: the first layer is F's true values.
            values = [[f[j] for f in f_vals] for j in range(4)]
        frows = [[values[j][g + i * (size // FOLD)] for j in range(4) for i in range(FOLD)]
                 for g in range(size // FOLD)]
        tree = nat_layers(frows)
        t.absorb(tree[-1][0])
        mix = t.ext()
        powers = [E1]
        for _ in range(FOLD - 1):
            powers.append(mul(powers[-1], mix))
        folded = []
        for k in range(len(poly) // FOLD):
            total = E0
            for j in range(FOLD):
                total = add(total, mul(powers[j], poly[FOLD * k + j]))
            folded.append(total)
        layers.append((frows, tree))
        poly, levels = folded, levels - 4
    for c in poly:
        t.absorb(c)

    # 6. Queries.
    queries = []
    for _ in range(QUERIES):
        r = t.index(log_big - 4)
        positions = [r + q * (big // FOLD) for q in range(FOLD)]
        q = {
            "row": r,
            "trace": [[t_rows[p], lsb_path(t_tree, p)] for p in positions],
            "comp": [[c_rows[p], lsb_path(c_tree, p)] for p in positions],
            "fri": [],
        }
        if a_root is not None:
            q["aux"] = [[a_rows[p], lsb_path(a_tree, p)] for p in positions]
        rr = r
        for frows, tree in layers:
            g = rr % len(frows)
            q["fri"].append([frows[g], nat_path(tree, g)])
            rr = g
        queries.append(q)

    proof = {
        "public": air.public(),
        "trace_root": t_root,
        "comp_root": c_root,
        "t_z": t_z, "t_wz": t_wz, "c_z": c_z,
        "fri_roots": [tree[-1][0] for _, tree in layers],
        "final": poly,
        "queries": queries,
    }
    if a_root is not None:
        proof["aux_root"] = a_root
    return proof


# ---------------------------------------------------------------- the verifier

def _canon(x):
    return type(x) is int and 0 <= x < P


def _values(xs, length=None):
    """A list of canonical field elements (ints in [0, p); no bools, floats or aliases)."""
    return type(xs) is list and (length is None or len(xs) == length) and all(map(_canon, xs))


def _list_of(xs, ok, length=None):
    return type(xs) is list and (length is None or len(xs) == length) and all(ok(x) for x in xs)


def _ext(x):
    return _values(x, 4)


def _digest(x):
    return _values(x, 8)


def _opening(width, depth):
    return lambda o: type(o) is list and len(o) == 2 and _values(o[0], width) \
        and _list_of(o[1], _digest, depth)


def well_formed(proof, air):
    """Every value the right type, length and canonical: one encoding per proof, and
    nothing absorbed into the transcript that the checks below do not read."""
    log_n = air.log_n
    log_big = log_n + BLOWUP_BITS
    D = chunks_of(air)
    cols = air.width + air.aux_width
    rounds, levels = 0, log_n
    while levels > FINAL_BITS:
        rounds, levels = rounds + 1, levels - 4
    keys = {"public", "trace_root", "comp_root", "t_z", "t_wz", "c_z", "fri_roots", "final",
            "queries"} | ({"aux_root"} if air.challenges else set())
    if type(proof) is not dict or set(proof) != keys:
        return "wrong fields"
    if not (_digest(proof["trace_root"]) and _digest(proof["comp_root"])
            and (not air.challenges or _digest(proof["aux_root"]))):
        return "malformed root"
    if not (_list_of(proof["t_z"], _ext, cols) and _list_of(proof["t_wz"], _ext, cols)
            and _list_of(proof["c_z"], _ext, D)):
        return "malformed out-of-domain values"
    if not (_list_of(proof["fri_roots"], _digest, rounds)
            and _list_of(proof["final"], _ext, 1 << levels)):
        return "wrong FRI shape"
    qkeys = {"row", "trace", "comp", "fri"} | ({"aux"} if air.challenges else set())
    for q in proof["queries"] if type(proof["queries"]) is list else [None]:
        if type(q) is not dict or set(q) != qkeys or not _canon(q["row"]):
            return "malformed query"
        if not (_list_of(q["trace"], _opening(air.width, log_big), FOLD)
                and _list_of(q["comp"], _opening(4 * D, log_big), FOLD)
                and (not air.challenges or _list_of(q["aux"], _opening(air.aux_width, log_big), FOLD))):
            return "malformed opening"
        if type(q["fri"]) is not list or len(q["fri"]) != rounds:
            return "wrong number of FRI openings"
        size = 1 << log_big
        for o in q["fri"]:
            if not _opening(4 * FOLD, (size // FOLD).bit_length() - 1)(o):
                return "malformed FRI opening"
            size //= FOLD
    return True


def verify(proof, air_class=Fibonacci):
    """True, or the reason the proof is refused. Never raises on any input."""
    try:
        return _verify(proof, air_class)
    except Exception as e:                       # a backstop: the checks should refuse first
        return f"malformed proof ({type(e).__name__})"


def _verify(proof, air_class):
    if type(proof) is not dict or not _values(proof.get("public")) or not proof["public"]:
        return "malformed statement"
    log_n = proof["public"][0]
    if not 2 <= log_n <= 25:
        return "trace size out of range"
    try:
        air = air_class.from_public(proof["public"])
    except (ValueError, TypeError, IndexError, KeyError, AssertionError):
        return "malformed statement"
    ok = air.check_public()
    if ok is not True:
        return f"statement refused: {ok}"
    ok = well_formed(proof, air)
    if ok is not True:
        return ok
    n = 1 << log_n
    log_big = log_n + BLOWUP_BITS
    big = 1 << log_big
    v, w = root(log_big), root(log_n)
    D = chunks_of(air)
    cols = air.width + air.aux_width
    t = Transcript()
    t.absorb(air.public())
    t.absorb(proof["trace_root"])
    chals = [t.ext() for _ in range(air.challenges)]
    if air.challenges:
        ok = air.check_challenges(chals)
        if ok is not True:
            return ok
        t.absorb(proof["aux_root"])
    lambdas = [t.ext() for _ in range(constraint_count(air, chals))]
    t.absorb(proof["comp_root"])
    z = t.ext()
    t_z, t_wz, c_z = proof["t_z"], proof["t_wz"], proof["c_z"]
    if len(t_z) != cols or len(t_wz) != cols or len(c_z) != D:
        return "wrong number of out-of-domain values"
    for e in t_z + t_wz + c_z:
        t.absorb(e)

    # The constraints hold at z.
    lhs = composition_at(air, z, t_z, t_wz, lambdas, chals)
    rhs, zn = E0, epow(z, n)
    for d in range(D):
        rhs = add(rhs, mul(epow(zn, d), c_z[d]))
    if lhs != rhs:
        return "composition does not match the constraints at z"

    gammas = [t.ext() for _ in range(2 * cols + D)]
    wz = mul(emb(w), z)
    rounds = 0
    levels = log_n
    while levels > FINAL_BITS:
        rounds += 1
        levels -= 4
    if len(proof["fri_roots"]) != rounds or len(proof["final"]) != 1 << levels:
        return "wrong FRI shape"
    mixes = []
    for froot in proof["fri_roots"]:
        t.absorb(froot)
        mixes.append(t.ext())
    for c in proof["final"]:
        t.absorb(c)

    if len(proof["queries"]) != QUERIES:
        return "wrong number of queries"
    for q in proof["queries"]:
        r = t.index(log_big - 4)
        if q["row"] != r:
            return "query out of order"
        positions = [r + k * (big // FOLD) for k in range(FOLD)]
        # Openings of the trace and the composition at the 16 positions.
        f_here = []
        for k, p in enumerate(positions):
            trow, tpath = q["trace"][k]
            crow, cpath = q["comp"][k]
            if len(trow) != air.width or len(tpath) != log_big \
                    or lsb_root_of(trow, p, tpath) != proof["trace_root"]:
                return "trace opening"
            if air.aux_width:
                arow, apath = q["aux"][k]
                if len(arow) != air.aux_width or len(apath) != log_big \
                        or lsb_root_of(arow, p, apath) != proof["aux_root"]:
                    return "auxiliary opening"
                trow = trow + arow
            if len(crow) != 4 * D or len(cpath) != log_big \
                    or lsb_root_of(crow, p, cpath) != proof["comp_root"]:
                return "composition opening"
            x = emb(SHIFT * pow(v, p, P))
            total, k2 = E0, 0
            for j in range(cols):
                tv = emb(trow[j])
                total = add(total, mul(gammas[k2], mul(sub(tv, t_z[j]), inv(sub(x, z)))))
                total = add(total, mul(gammas[k2 + 1], mul(sub(tv, t_wz[j]), inv(sub(x, wz)))))
                k2 += 2
            for d in range(D):
                cv = crow[4 * d:4 * d + 4]
                total = add(total, mul(gammas[k2], mul(sub(cv, c_z[d]), inv(sub(x, z)))))
                k2 += 1
            f_here.append(total)
        # FRI: each round's row, its path, and the fold into the next.
        expect = f_here                      # values of this round's polynomial at the row
        rr, size = r, big
        if len(q["fri"]) != rounds:
            return "wrong number of FRI openings"
        for rnd, (frow, fpath) in enumerate(q["fri"]):
            g = rr % (size // FOLD)
            vals = [[frow[j * FOLD + i] for j in range(4)] for i in range(FOLD)]
            if rnd == 0:
                if vals != expect:
                    return "first FRI row does not match the DEEP values"
            elif vals[rr // (size // FOLD)] != expect:
                return f"FRI round {rnd} does not match the fold of round {rnd - 1}"
            if nat_root_of(frow, g, fpath) != proof["fri_roots"][rnd] or len(fpath) != (size // FOLD).bit_length() - 1:
                return f"FRI opening, round {rnd}"
            wv = root(size.bit_length() - 1)
            zeta = pow(wv, size // FOLD, P)
            x = pow(wv, g, P)
            inner = []
            for d in range(FOLD):
                acc = [0, 0, 0, 0]
                for i in range(FOLD):
                    acc = add(acc, [c * pow(zeta, -i * d % FOLD, P) % P for c in vals[i]])
                inner.append([c * pow(FOLD, P - 2, P) % P for c in acc])
            expect = evaluate(inner, mul(mixes[rnd], emb(pow(x, P - 2, P))))
            rr, size = g, size // FOLD
        final_x = emb(pow(root(size.bit_length() - 1), rr, P))
        if rounds and evaluate(proof["final"], final_x) != expect:
            return "final polynomial does not match the last fold"
        if not rounds:
            for k, p in enumerate(positions):
                if evaluate(proof["final"], emb(pow(v, p, P))) != f_here[k]:
                    return "final polynomial does not match the DEEP values"
    return True


# ---------------------------------------------------------------- tests

def _tests():
    import copy
    for log_n in (6, 9, 12):
        proof = prove(Fibonacci(log_n))
        assert verify(proof) is True, (log_n, verify(proof))
        print(f"log_n = {log_n}: honest proof accepted "
              f"({len(proof['fri_roots'])} FRI rounds, {len(proof['final'])} final coefficients)")
    proof = prove(Fibonacci(9))

    def tamper(what, f):
        bad = copy.deepcopy(proof)
        f(bad)
        why = verify(bad)
        assert why is not True, f"tampered proof accepted: {what}"
        print(f"tampered proof refused: {what}: {why}")

    tamper("a different claimed result", lambda b: b["public"].__setitem__(1, (b["public"][1] + 1) % P))
    tamper("a trace value at z", lambda b: b["t_z"][0].__setitem__(0, (b["t_z"][0][0] + 1) % P))
    tamper("a composition value at z", lambda b: b["c_z"][0].__setitem__(1, 7))
    tamper("an opened trace row", lambda b: b["queries"][3]["trace"][5][0].__setitem__(0, 5))
    tamper("an opened FRI row", lambda b: b["queries"][0]["fri"][0][0].__setitem__(17, 5))
    tamper("a final coefficient", lambda b: b["final"][2].__setitem__(0, 1))
    tamper("the trace root", lambda b: b["trace_root"].__setitem__(0, 1))

    # A false statement proved honestly by a dishonest trace: the right shape, wrong values.
    class Bad(Fibonacci):
        def trace(self):
            rows = super().trace()
            rows[10][1] = (rows[10][1] + 1) % P
            return rows
    try:
        prove(Bad(9))
        raise AssertionError("an honest prover formed a proof of a wrong trace")
    except AssertionError as e:
        assert "degree" in str(e), e
        print("a trace that breaks a constraint: the honest prover refuses to form a proof")
    for seed_row in (10, 300, 511):
        class Bad2(Fibonacci):
            def trace(self):
                rows = super().trace()
                rows[seed_row][0] = (rows[seed_row][0] + 3) % P
                return rows
        for cheat in (False, "fri", "fold"):
            why = verify(prove(Bad2(9), honest=cheat))
            assert why is not True, "a cheating prover's proof of a wrong trace was accepted"
            how = {False: "truncating", "fri": "committing C's true values, consistent at z",
                   "fold": "and also FRI's first layer from F's true values"}[cheat]
            print(f"a cheating prover ({how}), trace broken at row {seed_row}: refused: {why}")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "test"
    if cmd == "stages":
        proof = prove(Fibonacci(int(sys.argv[2])))
        print(f"y {proof['public'][1]}")
        print("trace root", *proof["trace_root"])
        print("composition root", *proof["comp_root"])
        for name in ("t_z", "t_wz", "c_z"):
            for k, e in enumerate(proof[name]):
                print(f"{name} {k}", *e)
    elif cmd == "prove":
        print(json.dumps(prove(Fibonacci(int(sys.argv[2])))))
    elif cmd == "verify":
        r = verify(json.load(sys.stdin))
        print("accepted" if r is True else f"refused: {r}")
        sys.exit(0 if r is True else 1)
    else:
        _tests()
