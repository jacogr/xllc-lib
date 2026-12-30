<!--
Copyright (c) 2026 xllc contributors
SPDX-License-Identifier: MIT OR Apache-2.0
-->

# Generic collections plan

Choose the representation by the question the caller needs to answer.
A set can detect a repeat, a map can look up an associated value, and a
bitset can track membership in a bounded integer domain. For a sequence
that must remain sorted, use ordered edits. Insertion order alone cannot
establish canonical order. A decoder that must reject out-of-order input
should validate it before any sorting or deduplication.

The current [key trait](../lib/key.xlls), [string index](../lib/collections/index.xlls)
and [ordered string set](../lib/collections/string_set.xlls) remain available.
The following interfaces are proposals for the published compiler.

## Hash collections

1. [C1 — Key contracts](https://github.com/jacogr/xllc-lib/issues/77).
   Exercise scalar and byte keys through generic forwarding. Equal keys
   must hash equally. Compare full keys on a hash match, including collisions
   between unequal keys. Keep the existing direct-mapped lookup semantics.
   Review the result types and key adapters before building the index.
2. [C2 — Shared index](https://github.com/jacogr/xllc-lib/issues/79).
   Store cached hashes and dense positions in open-addressed slots. Keep
   the slot layout independent of K and V. Probe through collisions against
   a borrowed key sequence using `%Key`. Rehash cached entries on growth.
   Check wraparound, spare capacity, overflow and failure before C3.
3. [C3 — Set](https://github.com/jacogr/xllc-lib/issues/80).
   Keep keys in a dense array. Try a single lookup for insert with
   `!i1` returning true for a new key, false for a duplicate and failure
   for allocation errors. A duplicate needs no allocation. Review the
   set and index together before adding values.
4. [C4 — Map](https://github.com/jacogr/xllc-lib/issues/81).
   Add a parallel dense value array. Replace an existing value in place,
   retaining the original key and iteration position. Exercise `?V` for
   lookup so a stored zero remains distinct from absence. Review both
   public APIs before adoption.
5. [C5 — Adoption review](https://github.com/jacogr/xllc-lib/issues/82).
   Compare the specialized string collections with the generic versions
   on compiler workloads. Preserve stable IDs, borrowed bytes, arena
   interning and bootstrap behavior. Measure probing, memory and elapsed
   time alongside code clarity. Verify the compiler from source with
   temporary roots. Decide separately for each collection before changing
   consumers or pins.

### Storage and failure

Start empty with zero initialization. Provide reserve and explicit destroy.
The collection owns its allocations. Copies of keys and values are shallow.
Keep referenced key bytes live and immutable while stored. Callers remain
responsible for resources referenced by values, including on replacement.

Reserve space before publishing an entry. Preserve mappings, lengths and
iteration order on failure. A successful intermediate allocation can move
a buffer even if a later allocation fails. Document when callers must
reacquire views and how to handle arguments that alias collection storage.
Keep iteration in insertion order across growth. Defer hash deletion until a
consumer establishes its ordering and position requirements.

## Independent work

- [C6 — Bitset](https://github.com/jacogr/xllc-lib/issues/78) can proceed
  alongside C1. Start with checked membership, set, unset and reset.
  Specify the logical count, padding, empty storage and bounds. Test the
  last bit of one word and the first bit of the next. Keep wire encoding
  separate.
- [C7 — Sorted helpers](https://github.com/jacogr/xllc-lib/issues/83)
  follows the C6 review for scheduling. Start with lower bound and exact
  search, then insertion, unique insertion and ordered removal. Use an
  explicit comparison and caller capacity. Check duplicate policy, full
  storage, absent keys and overlapping shifts.

Use inline tests for behavior, including negative controls. Follow the
[fixture conventions](../AGENTS.md#library-and-fixtures) and run the
library suite with both binding roots. Record the compiler version.
