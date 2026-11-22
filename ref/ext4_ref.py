#!/usr/bin/env python3
"""Reference for bench/ext4_check.vi, and with `chain COUNT true|false` for
bench/ext4_bench.vi: BabyBear[x] / (x^4 + 11), in plain integers.

The inverse here is a^(p^4 - 2), computed with the multiplication alone, so it shares
nothing with the closed formula used in zkvine/ext4.vi."""
import sys

P = 15 * 2**27 + 1


def mul(a, b):
    c = [0] * 7
    for i in range(4):
        for j in range(4):
            c[i + j] += a[i] * b[j]
    for k in (6, 5, 4):  # x^k = -11 x^(k - 4)
        c[k - 4] -= 11 * c[k]
    return [x % P for x in c[:4]]


def power(a, e):
    out = [1, 0, 0, 0]
    while e:
        if e & 1:
            out = mul(out, a)
        a = mul(a, a)
        e >>= 1
    return out


def inv(a):
    return power(a, P**4 - 2)


def add(a, b):
    return [(x + y) % P for x, y in zip(a, b)]


def sub(a, b):
    return [(x - y) % P for x, y in zip(a, b)]


def order(a):
    """The multiplicative order of a in BabyBear; p - 1 = 2^27 * 3 * 5."""
    e = P - 1
    for q in (2, 3, 5):
        while e % q == 0 and pow(a, e // q, P) == 1:
            e //= q
    return e


# x^4 + 11 = x^4 - a with a = -11 is irreducible over BabyBear. By Lidl and Niederreiter,
# Finite Fields, Theorem 3.75: x^t - a is irreducible over F_q exactly when every prime
# factor of t divides the order e of a but not (q - 1) / e, and q = 1 mod 4 if 4 divides t.
_e = order(P - 11)
assert _e % 2 == 0 and ((P - 1) // _e) % 2 == 1 and P % 4 == 1


def chain(count, invert):
    """The line bench/ext4_bench.vi prints."""
    step, acc = [3, 1000000007, 2013265920, 42], [5, 6, 7, 8]
    for _ in range(count):
        acc = add(inv(acc), step) if invert else mul(acc, step)
    return " ".join(map(str, acc))


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "chain":
        print(chain(int(sys.argv[2]), sys.argv[3] == "true"))
        sys.exit()
    count = int(sys.argv[1]) if len(sys.argv) > 1 else 200
    seed, acc = 123456789, [1, 0, 0, 0]
    for _ in range(count):
        c = []
        for _ in range(5):
            seed = (seed * 1664525 + 1013904223) % 2**32
            c.append((seed >> 1) % P)
        x, k = c[:4], c[4]
        acc = mul(sub(add(mul(acc, x), inv(x)), [v * k % P for v in x]), inv(add(acc, x)))
    print("ext4 =", *acc)
