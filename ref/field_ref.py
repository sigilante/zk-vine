#!/usr/bin/env python3
"""Reference for bench/field_check.vi."""
import sys

M31, BB = 2**31 - 1, 15 * 2**27 + 1
count = int(sys.argv[1]) if len(sys.argv) > 1 else 2000
x, m, b = 123456789, 1, 1
for _ in range(count):
    x = (x * 1664525 + 1013904223) % 2**32
    a = x >> 1
    am, ab = a % M31, a % BB
    m = (m * am + am - am * am) % M31
    b = (b * ab + ab - ab * ab) % BB
print(f"m31 = {m}; babybear = {b}")
