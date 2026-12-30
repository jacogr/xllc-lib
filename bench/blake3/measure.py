# Copyright (c) 2026 xllc contributors
# SPDX-License-Identifier: MIT OR Apache-2.0

"""Compare unkeyed 32-byte BLAKE3 hashes on the published vector inputs."""
from pathlib import Path
import re
import statistics
import subprocess
import sys

# Keep one copy of the BLAKE3 team's answers. Require every selected length.
fixture = Path("tests/crypto/blake3.xlls").read_text()
pattern = r'@answer\((?:null|%data),\s*(\d+),\s*&s"((?:\\[0-9A-Fa-f]{2}){32})"\)'
answers = {int(n): bytes.fromhex(value.replace("\\", "")) for n, value in re.findall(pattern, fixture)}
sizes = (0, 1, 8, 63, 64, 65, 127, 128, 129, 1023, 1024, 1025, 2048, 2049,
         3072, 3073, 4096, 4097, 8192, 8193, 16384, 31744, 102400)
out = Path(sys.argv[1])
command = [out / "compare", sys.argv[2], *map(str, sizes)]
rounds = subprocess.check_output(command, input=b"".join(answers[n] for n in sizes))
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
    raise ValueError("incomplete BLAKE3 results")

print("## BLAKE3")
print("\nAll six paths matched the published 32-byte answers before timing.")
print("Median ns/hash and paired ratios over 24 rounds. Offset is relative to 64-byte alignment.")
print("C direct uses a single update. Streaming uses two spans with an empty update between them.")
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
