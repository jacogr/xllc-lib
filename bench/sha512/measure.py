# Copyright (c) 2026 xllc contributors
# SPDX-License-Identifier: MIT OR Apache-2.0

"""Check complete paired rounds and report median SHA-512 latencies and ratios."""
import hashlib
from pathlib import Path
import statistics
import subprocess
import sys

sizes = (0, 1, 32, 63, 64, 65, 111, 112, 113, 127, 128, 129,
         239, 240, 241, 255, 256, 257, 1024, 4096, 65536)
message = hashlib.shake_256(b"xllc/sha512/v1").digest(max(sizes))
answers = b"".join(hashlib.sha512(message[:n]).digest() for n in sizes)
out = Path(sys.argv[1])
result = subprocess.check_output([out / "compare", *map(str, sizes)], input=message + answers)
version, rounds = result.split(b"\n", 1)
(out / "rounds.txt").write_bytes(rounds)
samples = {(n, offset): [] for n in sizes for offset in (0, 1)}
for line in rounds.splitlines():
    n, offset, r, calls, x, rust, ssl, stream, rs, os, parts = map(int, line.split())
    rows = samples[n, offset]
    if r != len(rows) + 1 or min(calls, x, rust, ssl, stream, rs, os, parts) <= 0:
        raise ValueError("invalid round")
    times = (x, rust, ssl, stream, rs, os, parts)
    ratios = (x / rust, x / ssl, stream / rs, stream / os, stream / x, parts / x)
    rows.append(tuple(t / calls for t in times) + ratios)
if any(len(rows) != 28 for rows in samples.values()):
    raise ValueError("incomplete SHA-512 results")

print("## SHA-512")
print("\nAll seven paths matched hashlib before timing.", version.decode())
print("Median ns/hash and paired ratios over 28 rounds. Offset is relative to 64-byte alignment.")
print("Stream uses three updates. Parts is the XLLC three-part Ed25519 helper.")
misses = [0] * 4
for title, columns, start in [
    ("Latency", ["XLLC", "Rust", "OpenSSL", "XLLC stream", "Rust stream", "OpenSSL stream", "Parts"], 0),
    ("Ratios", ["X / Rust", "X / OpenSSL", "Stream / Rust stream", "Stream / OpenSSL stream",
                "Stream / X", "Parts / X"], 7),
]:
    print(f"\n### {title}\n")
    print("| Bytes | Offset | " + " | ".join(columns) + " |")
    print("|---:" * (len(columns) + 2) + "|")
    for (n, offset), rows in samples.items():
        values = list(map(statistics.median, zip(*rows)))[start:start + len(columns)]
        cells = [f"{v:.4f}×" if start else f"{v:.2f}" for v in values]
        if start:
            for i, ratio in enumerate(values[:4]):
                if ratio >= 1:
                    misses[i] += 1
                    cells[i] = f"**{cells[i]}**"
        print(f"| {n} | {offset} | " + " | ".join(cells) + " |")
print(f"\nMisses out of {len(samples)} against RustCrypto and OpenSSL respectively "
      f"were {misses[0]} and {misses[1]} direct, {misses[2]} and {misses[3]} streaming.")
