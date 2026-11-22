#!/usr/bin/env python3
"""Reference for bench/poseidon2_bench.vi: Poseidon2 over BabyBear, width 24, in plain
integers, written from the description of the permutation and the constants in
ref/poseidon2_constants.py. Usage: poseidon2_ref.py [COUNT]"""
import sys

from poseidon2_constants import DIAGONAL, FIRST_FULL, LAST_FULL, PARTIAL

P = 15 * 2**27 + 1


def external(c):
    out, sums = [0] * 24, [0] * 4
    for i in range(6):
        x = c[4 * i:4 * i + 4]
        t0, t1 = x[0] + x[1], x[2] + x[3]
        t2, t3 = 2 * x[1] + t1, 2 * x[3] + t0
        t4, t5 = 4 * t1 + t3, 4 * t0 + t2
        block = [t3 + t5, t5, t2 + t4, t4]
        for j in range(4):
            sums[j] += block[j]
            out[4 * i + j] = block[j]
    return [(out[i] + sums[i % 4]) % P for i in range(24)]


def permute(c):
    c = external(c)
    for r in range(4):
        c = external([pow(c[i] + FIRST_FULL[24 * r + i], 7, P) for i in range(24)])
    for k in PARTIAL:
        c[0] = pow(c[0] + k, 7, P)
        total = sum(c) % P
        c = [(total + DIAGONAL[i] * c[i]) % P for i in range(24)]
    for r in range(4):
        c = external([pow(c[i] + LAST_FULL[24 * r + i], 7, P) for i in range(24)])
    return c


def sponge(elems):
    cells, first, elems = [0] * 24, True, list(elems)
    while first or elems:
        first = False
        block, elems = elems[:16], elems[16:]
        cells = permute(block + [0] * (16 - len(block)) + cells[16:])
    return cells[:8]


# The vector published with the parameters.
assert permute(list(range(24)))[:3] == [0x2ed3e23d, 0x12921fb0, 0x0e659e79]

if __name__ == "__main__":
    count = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    cells = list(range(24))
    for _ in range(count):
        cells = permute(cells)
    print("cells", *cells, end="; ")
    print("digest", *sponge(cells))
