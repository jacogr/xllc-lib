# Copyright (c) 2026 xllc contributors
# SPDX-License-Identifier: MIT OR Apache-2.0

"""Compare 64-bit FNV-1a hashes against Rust fnv and a scalar C reference."""
from pathlib import Path
import statistics
import subprocess
import sys

def fnv(data):
    h = 0xcbf29ce484222325
    for byte in data:
        h = ((h ^ byte) * 0x100000001b3) % (1 << 64)
    return h.to_bytes(8, "little")


sizes = (0, 1, 2, 3, 4, 6, 7, 8, 9, 15, 16, 17, 24, 31, 32, 33, 63, 64, 65,
         127, 128, 129, 255, 256, 257, 1024, 4096, 65536)
message = b"foobar" + bytes(i % 256 for i in range(max(sizes) - 6))
answers = {n: fnv(message[:n]) for n in sizes}
# The same known answers as tests/crypto/digest.xlls.
if answers[0].hex() != "25232284e49cf2cb" or answers[6].hex() != "e86739f771419485":
    raise ValueError("incorrect FNV-1a reference")
out = Path(sys.argv[1])
command = [out / "compare", sys.argv[2], *map(str, sizes)]
rounds = subprocess.check_output(command, input=message + b"".join(answers[n] for n in sizes))
(out / "rounds.txt").write_bytes(rounds)
samples = {(n, offset): [] for n in sizes for offset in (0, 1)}
for line in rounds.splitlines():
    n, offset, r, calls, x, rust, c, stream, rs, cs = map(int, line.split())
    rows = samples[n, offset]
    times = (x, rust, c, stream, rs, cs)
    if r != len(rows) + 1 or min(calls, *times) <= 0:
        raise ValueError("invalid round")
    ratios = (x / rust, x / c, stream / rs, stream / cs, stream / x)
    rows.append(tuple(t / calls for t in times) + ratios)
if any(len(rows) != 24 for rows in samples.values()):
    raise ValueError("incomplete FNV-1a-64 results")

print("## FNV-1a-64")
print("\nAll six paths matched the Python reference before timing.")
print("Median ns/hash and paired ratios over 24 rounds. Offset is relative to 64-byte alignment.")
print("Rust fnv 1.0.7 and local scalar C. Streaming uses two spans with an empty update between them.")
misses = [0] * 4
for title, columns, start in [
    ("Latency", ["XLLC", "Rust", "C", "XLLC stream", "Rust stream", "C stream"], 0),
    ("Ratios", ["X / Rust", "X / C", "Stream / Rust stream", "Stream / C stream", "Stream / X"], 6),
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
print(f"\nMisses out of {len(samples)} against Rust and C respectively "
      f"were {misses[0]} and {misses[1]} direct, {misses[2]} and {misses[3]} streaming.")
