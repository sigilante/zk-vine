#!/usr/bin/env python3
"""Reference for bench/lde_bench.vi: the same input and the same output line."""
import sys

from ntt_ref import P, ROOT_27, ntt


def root(log_n):
    return pow(ROOT_27, 1 << (27 - log_n), P)


def line(log_n, log_blowup):
    n, big = 1 << log_n, 1 << (log_n + log_blowup)
    a = [((i * i + 1) % 2**32) % P for i in range(n)]
    w, v = root(log_n), root(log_n + log_blowup)
    # the polynomial whose values on H are `a`, by the O(n^2) definition when small
    inv_n = pow(n, P - 2, P)
    coefficients = [x * inv_n % P for x in ntt(a, pow(w, P - 2, P))]
    assert ntt(coefficients, w) == a
    out = ntt([c * pow(31, i, P) % P for i, c in enumerate(coefficients)] + [0] * (big - n), v)
    if big <= 1024:
        for k in (0, 1, big // 2 + 3, big - 1):
            x = 31 * pow(v, k, P) % P
            assert out[k] == sum(c * pow(x, i, P) for i, c in enumerate(coefficients)) % P
    round_trip = sum(x * (k + 1) for k, x in enumerate(a)) % 2**32
    extension = sum(x * (k + 1) for k, x in enumerate(out)) % 2**32
    return f"n = {n}; blowup = {1 << log_blowup}; round trip = {round_trip}; extension = {extension}"


if __name__ == "__main__":
    print(line(int(sys.argv[1]) if len(sys.argv) > 1 else 8, int(sys.argv[2]) if len(sys.argv) > 2 else 2))
