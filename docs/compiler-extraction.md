<!--
Copyright (c) 2026 xllc contributors
SPDX-License-Identifier: MIT OR Apache-2.0
-->

# Extracting shared code from the compiler

This is a delivery plan. Each row moves code already used by [xllc](https://github.com/jacogr/xllc). A library change is complete upstream when its contract and fixtures pass on a published compiler. Adoption is complete when the compiler pins that revision, uses the shared code and removes the duplicated implementation.

## A — Counted bytes and checked sizes

Keep this layer usable without a binding catalogue, including when imported by a freestanding program. Preserve the existing borrowed byte representation of `%Str`.

| Work | Prerequisites | Contract |
| --- | --- | --- |
| [FNV-1a](https://github.com/jacogr/xllc-lib/issues/17) | Independent | One 64-bit implementation under hashing, reused by byte and string hashing |
| [Base conversions](https://github.com/jacogr/xllc-lib/issues/18) | Independent | Hex digits and bytes, fixed-width fingerprints and decimal formatting in caller storage |
| [A1 UTF-8](https://github.com/jacogr/xllc-lib/issues/21) | Independent | Advance past malformed prefixes without losing the next lead byte. Callers decide whether to reject or replace |
| [A2 Strings](https://github.com/jacogr/xllc-lib/issues/22) | FNV-1a | Unchecked half-open slices, byte search and hashing. Keep checked slice start/count semantics distinct |
| [A3 Sizes](https://github.com/jacogr/xllc-lib/issues/20) | Independent | Checked addition and count-to-byte conversion with the compiler's signed index ceiling. Reject zero stride and leave outputs unchanged on failure |

[Compiler adoption LA](https://github.com/jacogr/xllc/issues/1114) follows these five changes. Preserve JSON escaping, include-path validation, raw LLVM output and report fingerprints. Keep grammar and diagnostics in the compiler.

## B — Optional allocation and storage

[B0](https://github.com/jacogr/xllc-lib/issues/23) adds external libc bindings to allocation tests. Keep a separate run without binding flags for the core. B0 can proceed during A. Start B1–B3 after B0, A3 and the [generic syntax migration](https://github.com/jacogr/xllc-lib/issues/16).

| Work | Existing behavior to preserve |
| --- | --- |
| [B1 Heap](https://github.com/jacogr/xllc-lib/issues/24) | Zeroed typed allocations, explicit release and unchanged slots on failure |
| [B2 Array](https://github.com/jacogr/xllc-lib/issues/25) | Reserve capacity without changing length. Failure retains ownership. Reacquire addresses after growth |
| [B3 Arena](https://github.com/jacogr/xllc-lib/issues/26) | Stable addresses, checked block rounding, eight-byte alignment limit and whole-arena teardown |
| [B4 Buffer](https://github.com/jacogr/xllc-lib/issues/27) | After B1, B2, A2 and base conversions, preserve view invalidation, append, detach, replacement and cleanup. Keep fixed-capacity writers independent |

[LB1](https://github.com/jacogr/xllc/issues/1115) adopts B1–B3 after LA and [compiler generic migration](https://github.com/jacogr/xllc/issues/1111). Check the compiler's arena snapshots when moving block records. [LB2](https://github.com/jacogr/xllc/issues/1116) follows LB1 and B4. Keep allocation limits explicit for each supported host.

**Stop before JAM codecs.** At the [B review](https://github.com/jacogr/xllc/issues/1118), record both revisions, host CI, clean bootstrap and verification, full tests, lifetime and failure cases, runtime and peak memory changes. Exercise readers, writers, slices and endian operations without libc. Record a decision with the maintainer before starting protocol work. C can proceed independently.

## C — Collections and output

| Work | Prerequisites | Boundary |
| --- | --- | --- |
| [C1 Index](https://github.com/jacogr/xllc-lib/issues/28) | B1, B2, A2 | Stable borrowed string keys, integer values and collision handling |
| [C2 String set](https://github.com/jacogr/xllc-lib/issues/30) | C1, B3 | First-seen order and explicit borrowing versus interning |
| [C3 Formatting](https://github.com/jacogr/xllc-lib/issues/29) | B4 | Buffer formatting with borrowed arguments |
| [C4 JSON writer](https://github.com/jacogr/xllc-lib/issues/31) | A1, B4, base conversions | Streaming output, escaping and integer boundaries |

[LC1](https://github.com/jacogr/xllc/issues/1119) adopts C1–C2 after LB1. [LC2](https://github.com/jacogr/xllc/issues/1117) adopts C3–C4 after LB2. Keep compiler templates, schemas, process execution, diagnostics and source mapping downstream.

## Integration

Use quoted selective imports. Keep shared code within the source bootstrap's supported subset. Coordinate changes to the compiler's vendor pin so each update includes previously adopted work. Review each upstream PR before pinning a merged revision. Check the actual consumers with `inspect --usage` and `inspect --refs`, then compare representative outputs and run the compiler's build and verification from source.
