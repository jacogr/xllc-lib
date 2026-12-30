# Copyright (c) 2026 xllc contributors
# SPDX-License-Identifier: MIT OR Apache-2.0
# Adapted from Ragnaröx. Copyright (c) 2026 ragnarox contributors.

import hashlib
from pathlib import Path
import statistics
import subprocess
import sys

# Same deterministic prefixes and independent 32-byte answers as Ragnaröx.
sizes = (0, 1, 32, 36, 64, 127, 128, 129, 255, 256, 257, 407, 439, 471, 1024, 1868, 4096, 49635, 65536)
message = hashlib.shake_256(b"ragnarox/blake2b-256/v1").digest(max(sizes))
data = b"".join(hashlib.blake2b(message[:n], digest_size=32).digest() + message[:n] for n in sizes)
out = Path(sys.argv[1])
command = [out / "release/bench-blake2b", out / "current.so", out / "old.so", *map(str, sizes)]
rounds = subprocess.check_output(command, input=data)
(out / "rounds.txt").write_bytes(rounds)
samples = {}
for line in rounds.splitlines():
    n, offset, r, calls, x, old, stream, simd, sodium = map(int, line.split())
    rows = samples.setdefault((n, offset), [])
    if r != len(rows) + 1:
        raise ValueError("out-of-order rounds")
    rows.append((x/calls, old/calls, stream/calls, simd/calls, sodium/calls,
                 x/old, stream/x, x/simd, x/sodium))

print("## BLAKE2b-256")
print("\nMedian ns/hash and median paired ratios across 20 rounds. All five paths matched hashlib.")
print("Direct / competitor below 1× wins. Offset is relative to a 64-byte boundary.\n")
print("| Bytes | Offset | Direct | 3069481 | Stream | blake2b_simd | libsodium | Direct / old | Stream / direct | Direct / simd | Direct / sodium |")
print("|---:" * 11 + "|")
wins = [0, 0]
for n in sizes:
    for offset in (0, 1):
        rows = samples[n, offset]
        if len(rows) != 20:
            raise ValueError("incomplete rounds")
        values = list(map(statistics.median, zip(*rows)))
        cells = [f"{v:.2f}" for v in values[:5]] + [f"{v:.4f}×" for v in values[5:]]
        for i, ratio in enumerate(values[-2:]):
            if ratio >= 1:
                cells[i - 2] = f"**{cells[i - 2]}**"
            else:
                wins[i] += 1
        print(f"| {n} | {offset} | " + " | ".join(cells) + " |")
total = len(samples)
print(f"\nMisses out of {total} cases — blake2b_simd {total-wins[0]}, libsodium {total-wins[1]}.")
