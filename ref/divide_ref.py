#!/usr/bin/env python3
"""Reference for bench/divide_bench.vi: synthetic division as RISC Zero's `poly_divide`
does it (each quotient coefficient from the one above), and a Horner sum."""
import sys

from ext4_ref import P, add, mul


def poly_divide(p, z):
    """Replaces p by its quotient by x - z, in place; returns the remainder."""
    cur = [0, 0, 0, 0]
    for i in reversed(range(len(p))):
        nxt = add(mul(z, cur), p[i])
        p[i] = cur
        cur = nxt
    return cur


def line(log_n):
    n = 1 << log_n
    p = [[((i * i + 3 * j + 1) % 2**32) % P for j in range(4)] for i in range(n)]
    z1, z2 = [5, 6, 7, 8], [1000003, 2, 0, 999]
    value = [0, 0, 0, 0]
    for c in reversed(p):
        value = add(mul(value, z1), [c[0], 0, 0, 0])
    r1 = poly_divide(p, z1)
    r2 = poly_divide(p, z2)
    checksum = sum(c[j] * (i + 1) * (j + 1) for i, c in enumerate(p) for j in range(4)) % 2**32
    show = lambda e: " ".join(map(str, e))
    return f"quotient {checksum}; remainders {show(r1)}, {show(r2)}; value {show(value)}"


if __name__ == "__main__":
    print(line(int(sys.argv[1]) if len(sys.argv) > 1 else 8))
