# Copyright (c) 2026 xllc contributors
# SPDX-License-Identifier: MIT OR Apache-2.0

"""Summarize paired same-process rounds without discarding slow samples."""
import statistics
import sys

samples = {}
for line in sys.stdin:
    size, _, native, zebra, openssl = line.split()
    x, z, o = map(float, (native, zebra, openssl))
    samples.setdefault(size, []).append((x, z, o, x / z, x / o))

print("## Ed25519 verification")
print("\nMedian µs per raw verification including key preparation. Ratios use paired rounds.\n")
print("| Message bytes | XLLC | Zebra | OpenSSL | XLLC / Zebra | XLLC / OpenSSL |")
print("|---:|---:|---:|---:|---:|---:|")
for size, rows in samples.items():
    x, z, o, xz, xo = map(statistics.median, zip(*rows))
    print(f"| {size} | {x:.3f} | {z:.3f} | {o:.3f} | {xz:.4f}× | {xo:.4f}× |")
