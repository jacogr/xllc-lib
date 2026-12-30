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
command = [out / "release/bench-blake2b", out / "current.so", out / "old.so", out / "shared.so", out / "loop.so", out / "forced.so", *map(str, sizes)]
rounds = subprocess.check_output(command, input=data)
(out / "rounds.txt").write_bytes(rounds)
samples = {}
for line in rounds.splitlines():
    n, offset, r, calls, x, old, stream, simd, sodium, h, u, l, f, v = map(int, line.split())
    rows = samples.setdefault((n, offset), [])
    if r != len(rows) + 1:
        raise ValueError("out-of-order rounds")
    rows.append((x/calls, old/calls, stream/calls, simd/calls, sodium/calls,
                 h/calls, u/calls, l/calls, f/calls, v/calls,
                 x/old, h/x, u/stream, l/x, f/x, v/stream, l/old, l/h, h/simd, l/simd, h/sodium, l/sodium, f/old, f/simd, f/sodium))

print("## BLAKE2b-256 trial")
print("All ten paths matched hashlib. Medians of 20 paired rounds per case.")
print("X current, O original, T current stream, B simd, S sodium, H shared, U shared stream, L loop + shared, F loop + forced, V loop stream.")
for label, names, start in [
    ("ns/hash", "X O T B S H U L F V", 0),
    ("paired ratios", "X/O H/X U/T L/X F/X V/T L/O L/H H/B L/B H/S L/S F/O F/B F/S", 10),
]:
    print(f"\n### {label}\n")
    print("| Bytes | Offset | " + " | ".join(names.split()) + " |")
    print("|---:" * (2 + len(names.split())) + "|")
    for n in sizes:
        for offset in (0, 1):
            rows = samples[n, offset]
            if len(rows) != 20:
                raise ValueError("incomplete rounds")
            values = list(map(statistics.median, zip(*rows)))
            cells = [f"{v:.6f}" for v in values[start:start+len(names.split())]]
            print(f"| {n} | {offset} | " + " | ".join(cells) + " |")
