#!/usr/bin/env python3
"""Reference for bench/merkle_bench.vi: the same tree and the same output line."""
import sys

from poseidon2_ref import P, sponge


def commit(rows):
    """rows in index order; the tree is indexed least-significant bit first."""
    if len(rows) == 1:
        return sponge(rows[0])
    return sponge(commit(rows[0::2]) + commit(rows[1::2]))


def line(log_n):
    n = 1 << log_n
    rows = [[(i * i + 1) % P, (7 * i + 3) % P] for i in range(n)]
    root = commit(rows)
    return f"root {' '.join(map(str, root))}; path {log_n}; true false false false false"


if __name__ == "__main__":
    print(line(int(sys.argv[1]) if len(sys.argv) > 1 else 4))
