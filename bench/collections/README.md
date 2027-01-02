<!--
Copyright (c) 2026, 2027 xllc contributors
SPDX-License-Identifier: MIT OR Apache-2.0
-->

# Native collection benchmarks

Use a published xllc nightly, LLVM with Clang, Python 3 and the libc directory
from xllc-bindings. Set `SDKROOT=$(xcrun --show-sdk-path)` and export it on
macOS. Run from the library root with absolute paths.

```sh
export XLLC=/path/to/bin/xllc LLVM_BIN=/path/to/llvm/bin
export BINDINGS_DIR=/path/to/xllc-bindings/bindings/libc
make bench-collections
```

The existing native Bench jobs run this target through `make bench` with
both binding directories set. See `build/bench/collections/summary.md` or
the workflow summary for compiler, machine flags, capacities and timings.

## Workloads

[The fixture](cases.c) starts at zero and prints the low 32 bits of each
successive integer multiplied by 2654435761 as eight lowercase hex digits.
Identifiers use `tmp_` followed by the digits. Paths share a compiler source
directory prefix and end in `source_XXXXXXXX.xlls`. A separate untimed
correctness control selects 32 keys with low hash bits 15 to force wraparound
in the initial 16 slots and growth through two boundaries.

Each row totals 32,768 operations in independent batches of 64 or 8,192.
Fresh insert borrows immutable bytes. Fresh intern copies them into an arena.
Both start empty and include growth. Mixed batches repeat the first eighth
of the keys eight times, for 87.5% duplicates. Hit and miss batches use
`@index.find` on a prefilled borrowed set with the original keys or the next
disjoint group. The integer control inserts consecutive i64 keys into a
generic Set with an odd multiplicative hash.

[Each timed loop](batch.xlls) records results in a prepared array. Input
generation, prefill, validation and destruction happen outside the interval.
The timer uses raw uptime on Darwin and monotonic time on Linux. Every batch
checks returned IDs or insertion flags, counts, dense order, stored values,
lookup and string backing ownership. Incorrect results fail the run.
Slots measure final index capacity and exclude dense storage and arena bytes.

## Compare two revisions on one host

Build the baseline first. Save its executable under `build/` before switching
to the candidate with the identical benchmark files. Keep the nightly,
bindings, flags, CPU and host load fixed. Record both revisions and build logs.

```sh
mkdir -p build
git rev-parse HEAD > build/base.rev
make bench-collections > build/base.log && cp build/bench/collections/run build/base
# Switch to the candidate revision here.
git rev-parse HEAD > build/candidate.rev
make bench-collections > build/candidate.log && cp build/bench/collections/run build/candidate
python3 bench/collections/measure.py build/base build/candidate --reps 10
```

The driver warms each executable once, then alternates launch order AB, BA
for ten measured pairs. Each column gives the median of the per-run ns/op
and median absolute deviation from that median. Compare like rows within
this paired run. Separate CI runners provide independent baselines only.
Timing differences never determine pass or fail.
