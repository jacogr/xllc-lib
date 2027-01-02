# Copyright (c) 2026, 2027 xllc contributors
# SPDX-License-Identifier: MIT OR Apache-2.0

from collections import defaultdict
from pathlib import Path
from statistics import median
import sys
import random

from measure import sample

out = Path(sys.argv[1])
layouts = [f"{v}-{p}" for v in ("regular", "isolated") for p in (0, 16, 32, 48)]
rng = random.Random(126)
pairs = defaultdict(list)
shape = None
for rep in range(-1, 16):
    rng.shuffle(layouts)
    for layout in layouts:
        rows = {}
        for side in (["base", "candidate"] if rep % 2 == 0 else ["candidate", "base"]):
            rows[side] = sample(out / side / layout)
            current = {k: v[0] for k, v in rows[side].items()}
            if shape is None:
                shape = current
            if len(current) != 26 or shape != current:
                raise ValueError(f"{layout} {side} workload or capacity changed")
        if rep >= 0:
            for k in shape:
                pairs[layout, k].append((rows["base"][k][1], rows["candidate"][k][1]))
    print(f"Completed round {rep}", file=sys.stderr, flush=True)

print("\n16 AB/BA pairs per layout after one discarded warm-up. Delta = median paired percentage change in ns/op.\n")
print("|Layout|Keys|Op|Batch|Baseline|Candidate|Delta %|MAD pp|Slower / 16|AB %|BA %|")
print("|" + "---|" * 11)
for (layout, k), observations in sorted(pairs.items()):
    a, b = zip(*observations)
    changes = [100 * (y / x - 1) for x, y in observations]
    delta = median(changes)
    mad = median(abs(x - delta) for x in changes)
    print(f"|{layout}|{'|'.join(k[:3])}|{median(a):.2f}|{median(b):.2f}|{delta:+.2f}|{mad:.2f}|{sum(x>0 for x in changes)}|{median(changes[::2]):+.2f}|{median(changes[1::2]):+.2f}|")
