#!/usr/bin/env python3
"""Reference for bench/ntt_bench.vi: plain-integer BabyBear NTT, same input, same output line."""
import sys

P = 15 * 2**27 + 1
ROOT_27 = 137  # RISC Zero's generator of the subgroup of order 2^27
assert pow(ROOT_27, 1 << 27, P) == 1 and pow(ROOT_27, 1 << 26, P) == P - 1


def ntt(a, w):
    n = len(a)
    if n == 1:
        return a
    e, o = ntt(a[0::2], w * w % P), ntt(a[1::2], w * w % P)
    lo, hi, wk = [], [], 1
    for x, y in zip(e, o):
        t = wk * y % P
        lo.append((x + t) % P)
        hi.append((x - t) % P)
        wk = wk * w % P
    return lo + hi


def line(log_n):
    n = 1 << log_n
    w = pow(ROOT_27, 1 << (27 - log_n), P)
    assert pow(w, n, P) == 1 and pow(w, n // 2, P) != 1
    a = [((i * i + 1) % 2**32) % P for i in range(n)]
    out = ntt(a, w)
    # cross-check against the O(n^2) definition for small n
    if n <= 256:
        assert out == [sum(a[j] * pow(w, j * k, P) for j in range(n)) % P for k in range(n)]
    checksum = sum(x * (k + 1) for k, x in enumerate(out)) % 2**32
    return f"n = {n}; head = {', '.join(map(str, out[:4]))}; checksum = {checksum}"


if __name__ == "__main__":
    print(line(int(sys.argv[1]) if len(sys.argv) > 1 else 8))
