#!/usr/bin/env python3
"""Reference for bench/fri_bench.vi: the same polynomial and the same output lines.

The fold is done on coefficients, as in zkvine/fri.vi. It is also checked here against the
fold as RISC Zero's verifier computes it from a row of 16 values (interpolate, then
evaluate at mix / x), at a few rows of every round."""
import sys

from ext4_ref import P, add, mul, inv
from ntt_ref import ROOT_27, ntt
from poseidon2_ref import sponge


def root_of_unity(log_n):
    return pow(ROOT_27, 1 << (27 - log_n), P)


def scale(a, k):
    return [x * k % P for x in a]


def evaluate(coefficients, x):
    """coefficients: extension elements; x: an extension element."""
    total = [0, 0, 0, 0]
    for c in reversed(coefficients):
        total = add(mul(total, x), c)
    return total


def merkle_root(rows):
    layer = [sponge(row) for row in rows]
    while len(layer) > 1:
        layer = [sponge(layer[i] + layer[i + 1]) for i in range(0, len(layer), 2)]
    return layer[0]


def lines(log_n):
    n = 1 << log_n
    poly = [[((i * i + 3 * j + 1) % 2**32) % P for j in range(4)] for i in range(n)]
    out, levels = [], log_n
    while levels > 8:
        size = 4 << levels
        w = root_of_unity(levels + 2)
        values = [ntt([c[j] for c in poly] + [0] * (size - len(poly)), w) for j in range(4)]
        rows = [[values[j][g + i * (size // 16)] for j in range(4) for i in range(16)] for g in range(size // 16)]
        root = merkle_root(rows)
        out.append("root " + " ".join(map(str, root)))
        mix = root[:4]
        powers = [[1, 0, 0, 0]]
        for _ in range(15):
            powers.append(mul(powers[-1], mix))
        folded = []
        for k in range(len(poly) // 16):
            total = [0, 0, 0, 0]
            for j in range(16):
                total = add(total, mul(powers[j], poly[16 * k + j]))
            folded.append(total)
        # The verifier's fold of a row: the polynomial of degree below 16 through the 16
        # values at x * zeta^i, evaluated at mix / x. It must equal the folded polynomial
        # at x^16.
        zeta = pow(w, size // 16, P)
        for g in (0, 1, size // 16 - 1):
            x = pow(w, g, P)
            row = [[values[j][g + i * (size // 16)] for j in range(4)] for i in range(16)]
            inner = [scale([sum(row[i][j] * pow(zeta, -i * d % 16, P) for i in range(16)) % P for j in range(4)],
                           pow(16, P - 2, P)) for d in range(16)]
            got = evaluate(inner, scale(mix, pow(x, P - 2, P)))
            assert got == evaluate(folded, [pow(x, 16, P), 0, 0, 0]), (levels, g)
        poly, levels = folded, levels - 4
    checksum = sum(c[j] * (i + 1) * (j + 1) for i, c in enumerate(poly) for j in range(4)) % 2**32
    out.append(f"final {1 << levels} coefficients; checksum {checksum}")
    return out


if __name__ == "__main__":
    print("\n".join(lines(int(sys.argv[1]) if len(sys.argv) > 1 else 9)))
