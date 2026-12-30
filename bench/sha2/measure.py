# Copyright (c) 2026 xllc contributors
# SPDX-License-Identifier: MIT OR Apache-2.0

"""Check complete paired rounds and report median SHA-2 latencies and ratios."""
import hashlib
from pathlib import Path
import statistics
import subprocess
import sys

out = Path(sys.argv[1])
bits = int(sys.argv[2])
if bits == 256:
    sizes = (0, 1, 32, 55, 56, 57, 63, 64, 65, 119, 120, 121,
             127, 128, 129, 255, 256, 257, 1024, 4096, 65536)
    digest = hashlib.sha256
elif bits == 512:
    sizes = (0, 1, 32, 63, 64, 65, 111, 112, 113, 127, 128, 129,
             239, 240, 241, 255, 256, 257, 1024, 4096, 65536)
    digest = hashlib.sha512
else:
    raise ValueError("unsupported benchmark digest")

latency = ["XLLC", "Rust", "OpenSSL", "XLLC stream", "Rust stream", "OpenSSL stream"]
comparisons = ["X / Rust", "X / OpenSSL", "Stream / Rust stream", "Stream / OpenSSL stream", "Stream / X"]
if bits == 512:
    latency.append("Parts")
    comparisons.append("Parts / X")
count = 4 * len(latency)
message = hashlib.shake_256(f"xllc/sha{bits}/v1".encode()).digest(max(sizes))
answers = b"".join(digest(message[:n]).digest() for n in sizes)
result = subprocess.check_output([out / "compare", *map(str, sizes)], input=message + answers)
version, rounds = result.split(b"\n", 1)
(out / "rounds.txt").write_bytes(rounds)
samples = {(n, offset): [] for n in sizes for offset in (0, 1)}
for line in rounds.splitlines():
    n, offset, r, calls, *times = map(int, line.split())
    rows = samples[n, offset]
    if len(times) != len(latency) or r != len(rows) + 1 or min(calls, *times) <= 0:
        raise ValueError("invalid round")
    x, rust, ssl, stream, rs, evp = times[:6]
    ratios = (x / rust, x / ssl, stream / rs, stream / evp, stream / x)
    if bits == 512:
        ratios += (times[6] / x,)
    rows.append(tuple(t / calls for t in times) + ratios)
if any(len(rows) != count for rows in samples.values()):
    raise ValueError(f"incomplete SHA-{bits} results")

print(f"## SHA-{bits}")
print(f"\nAll {len(latency)} paths matched hashlib before timing.", version.decode())
print(f"Median ns/hash and paired ratios over {count} rounds. Offset is relative to 64-byte alignment.")
print("Stream uses three updates.")
if bits == 512:
    print("Parts is the XLLC three-part Ed25519 helper.")
misses = [0] * 4
for title, columns, start in [("Latency", latency, 0), ("Ratios", comparisons, len(latency))]:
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
