<!--
Copyright (c) 2026, 2027 xllc contributors
SPDX-License-Identifier: MIT OR Apache-2.0
-->

# xllc-lib

Source libraries for [xllc](https://github.com/jacogr/xllc).

The [cheat sheet](CHEATSHEET.md) has 22 runnable examples, from slicing bytes to looking up keys in a map.

## Counted bytes

`lib/bytes.xlls` has no runtime dependencies. Each range is
a `ptr(&const i8)` followed by an `i64` byte count. Provide that many
readable bytes. A zero count permits a null pointer. Embedded zeroes
are ordinary bytes.

- `@bytes.equal(left, left_len, right, right_len)` returns `i1` and
  compares both lengths and contents.
- `@bytes.find_byte(data, len, byte)` takes an `i8` and returns the first
  zero-based `i64` index or `-1` when absent.
- `@bytes.hash(data, len)` delegates to `@fnv1a64(data, len)`. Import
  `@fnv1a64` directly from `lib/hashing/fnv1a.xlls` for the same counted
  range contract. The empty range hashes to the offset basis
  `0xcbf29ce484222325`.

## Naming storage operations

Choose one spelling per operation. Use the short name when the result is
unambiguous and name the target when the conversion matters. These are
naming examples for prospective APIs.

| Name | Contract to document |
| --- | --- |
| `as_*` or `.view` | Borrow without allocating. Identify the backing owner and what invalidates the view, including growth that reallocates. |
| `to_*` or `.clone` | Produce an independent copy. Explain how it allocates, how failure is reported and who releases the result. |
| `into_*` | Consume the source to produce the target. Specify whether storage is reused and what remains of the source on success and failure. |
| `.take` | Transfer the contents out of a reusable owner. Describe its reset state, which storage moves or stays and its state on failure. |
| `.clear` | Reset logical contents while retaining capacity. Say whether existing views remain valid and when writes can overwrite their bytes. |

[`@slice.from` and `@slice.sub`](#borrowed-slices-and-strings) both borrow.
Copying a `%Str` or `%Slice` copies the pointer and length. If a buffer
grows and replaces its allocation, every copy still points into the old
allocation. To keep the bytes across growth, copy them before growing or
retain an owner that keeps the original allocation live and unchanged.

## Borrowed slices and strings

`%Slice(T)` holds a `ptr(T)` and an `i64` count of elements. Construct it
from a pointer and a count with `@slice.from`. For a fixed array, pass
the first element's address and the array length explicitly.

```llvm
&import "../lib/slice.xlls" { @slice.from, @slice.at }

define i32 @example() {
	~words: [3 x i32] = zeroinitializer
	%view = @slice.from(&addr(~words[0]), &countof(~words))
	&if %item = @slice.at(%view, 2) {
		%item[] = 42
	}
	&ret ~words[2]
}
```

The caller supplies a valid range and keeps its storage live through
every use of a view or pointer into it. Copies and subslices borrow the
same storage. An empty view may have a null pointer.

- `@slice.empty(view)` tests whether the length is zero.
- `@slice.at(view, index)` returns an optional element pointer. Index
  `len` is already outside the view.
- `@slice.sub(view, start, count)` returns an optional slice. An empty
  range at `len` is present. The count must fit in `len - start`.

`@slice.from` declares `&borrowed(%data)`. The pointer supplies the storage.
A local slice descriptor can safely wrap caller-owned bytes. Inspect the
constructor and both returns in the [example](tests/inspect/slice.xlls).

```sh
xllc inspect tests/inspect/slice.xlls --symbol @slice.from --json
xllc inspect tests/inspect/slice.xlls --symbol @local
xllc inspect tests/inspect/slice.xlls --symbol @caller
```

The constructor reports `borrowed_sources: [0]`. Only `@local` reports
`borrow_escape`. Supply storage from the caller or return independent
contents to keep the bytes alive.

`@slice.at` and `@slice.sub` declare `&borrowed(%view/data[])`. The final
`[]` selects the storage behind the pointer. A local copy of the descriptor
can go out of scope while that storage remains live. These findings are
advisory. The compiler can lose track of storage through raw pointers or
calls without a borrowed result contract.

A `%Slice(&const T)` protects its elements through either operation.
Use `@slice.from<&const i32>` to restrict access to mutable words.
`%Bytes` in `lib/slice.xlls` aliases `%Slice(&const i8)`. `%Str` in
`lib/str.xlls` aliases `%Bytes`. `@str.equal` compares the complete byte
sequences, including embedded zeroes and invalid UTF-8. File paths keep
their original bytes. Views provide no trailing terminator.

- `@str.slice(text, start, end)` borrows the unchecked byte range
  `[start, end)`. Ensure `0 <= start <= end <= text.len` and keep the
  backing storage alive. An empty tail points at the end of the range.
  Use `@slice.sub` for a checked start and count.
- `@str.find_byte(text, byte)` returns the first matching byte index
  relative to this view, or `-1` when absent.
- `@str.hash(text)` uses `@bytes.hash` to compute 64-bit FNV-1a over
  exactly the bytes in the view.

### Checking scratch space

`@slice.overlaps(left, right)` accepts read-only and writable byte slices.
It returns true when they share at least one byte. Adjacent ranges and
empty ranges (including null empty slices) never overlap.

Supply live, contiguous ranges that do not wrap, in one flat address space
where pointer values fit in 64 bits and order bytes by address. The check
compares the distance between starts with the earlier range's length.
It neither reads the bytes nor validates the pointers.

```llvm
&import "../lib/slice.xlls" { %Bytes, %Slice, @slice.overlaps }

define i1 @scratch_ok(%Slice(i8) %scratch, %Bytes %input, %Slice(i8) %output) {
	&try !@slice.overlaps(%scratch, %input)
	&try !@slice.overlaps(%scratch, %output)
	&ret true
}
```

Call this before writing scratch. To report the conflicting pair, replace
each `&try` with an `&if @slice.overlaps(...)` branch that reports
`scratch/input` or `scratch/output` before returning false. Input and output
may still overlap when the final copy supports it. Checks are opt-in.
Borrow contracts do not imply disjointness or add `noalias`.

## UTF-8 traversal

`lib/encoding/utf8.xlls` borrows a counted byte range without allocation.
`@utf8.valid(data, len)` checks the entire range. Embedded zeroes are
valid. Empty input may use a null pointer. `%Str` still permits any bytes.

`@utf8.next(data, len, cursor)` takes a writable `i64` byte index. It
returns true after consuming one Unicode scalar. At or beyond the end it
returns false without moving. On malformed input it returns false and
consumes the maximal prefix that could begin a scalar, or one byte for
an invalid lead. For example, with `E2 82 41` the first call stops before
`41`, and the next call consumes that ASCII byte. The caller decides
whether to reject, replace or continue.

## Reading a byte stream

This module imports `endian`. Pass the [LLVM binding root](#llvm-fixtures) when compiling a consumer.

`@reader.from(bytes)` in `lib/reader.xlls` borrows a `%Bytes` view and
starts at byte position zero. Keep the input alive while using the reader
or any view returned by it. `@reader.remaining` and `@reader.empty` report
the available input.

`@reader.from_raw(data, len)` takes a `ptr(&const i8)` and the number of
initialized bytes available to read. It borrows the same storage as
`@reader.from(@slice.from<&const i8>(data, len))` and starts at zero.

`@reader.from` borrows `%bytes/data[]`. On success, `@reader.peek` and
`@reader.take` borrow the same bytes through `%reader/bytes/data[]` and
`~reader/bytes/data[]` respectively. The [inspection example](tests/inspect/reader.xlls)
returns an element of caller storage after advancing a temporary cursor.
Only `@local.prefix` returns a view into an expired local array.

```sh
xllc inspect tests/inspect/reader.xlls -I "llvm=$LLVM_BINDINGS_DIR" --symbol @caller.element
xllc inspect tests/inspect/reader.xlls -I "llvm=$LLVM_BINDINGS_DIR" --symbol @local.prefix
```

- `@reader.peek(reader, count)` returns a borrowed prefix at the current
  position. `@reader.take(reader, count)` returns the same borrowed range
  and advances by `count` only on success. Advancing leaves earlier views
  valid. Both return `?%Bytes` and accept zero bytes at the exact end.
  This use of `.take` for cursor movement warrants separate naming review
  because the [owner convention](#naming-storage-operations) implies a
  transfer. Ownership of the input stays with its original owner.
- `@reader.byte`, `@reader.le16`, `@reader.be16`, `@reader.le32`,
  `@reader.be32`, `@reader.le64` and `@reader.be64` return optional
  integers and consume their width on success. Zero is a present value.

A short read leaves the position unchanged. To make several reads succeed
or fail together, copy the reader and commit the copy after the last read.
This example reads a big-endian length and returns the following payload.

```llvm
&import "../lib/slice.xlls" { %Bytes }
&import "../lib/reader.xlls" { %Reader, @reader.be16, @reader.take }

define ?%Bytes @payload(&ref %Reader ~reader) {
	~trial: %Reader = ~reader
	%size = &try @reader.be16(~trial)
	%body = &try @reader.take(~trial, &(zext i16 %size to i64))
	~reader = ~trial
	&ret %body
}
```

## Checked sizes

`lib/size.xlls` treats `i64` inputs as unsigned counts and limits results
to `2^63 - 1` so they fit a nonnegative signed index. Use these checks for
allocation sizes and offsets. Ordinary unsigned arithmetic can use the
full width of the type.

- `@size.add(a, b, sum)` checks the total count before adding.
- `@size.bytes(count, stride, bytes)` checks the product. A zero stride
  always fails, even for an empty allocation. A zero count with any
  nonzero stride produces zero bytes.

Both functions return `i1` and write the final `&ref i64` only on success.
Neither allocates storage or calls libc.

## Growable arrays

Import `%Array` and `@array.reserve` from `lib/array.xlls` with the libc
bindings available. A separately compiled consumer that only needs the
layout can import `%Array` from `lib/array_type.xlls` without linking another
copy of the allocation functions.

Start with a zeroed `%Array(T)`. Its `data: ptr(T)` owns the allocation.
Both `len: i64` and `cap: i64` count elements. Only the first `len` elements
are initialized. Keep the header outside the allocation.

`@array.reserve(~items/data, ~items/cap, ~items/len, extra)` returns true
when there is room for `extra` more elements. A request that fits leaves
the base and capacity alone. Growth starts at eight elements or doubles
the previous capacity, raising it to the requested total if larger.
Reacquire pointers and views after growth, even if the address looks
unchanged. Initialize new elements before increasing `len`.

A zero element size, alignment above 64 bytes, length above capacity,
checked size failure or failed allocation returns false. The original
allocation, contents and header remain intact. The caller must release
any resources held by live elements and free the latest base exactly once.

Elements with alignment up to eight bytes use `realloc`. For 16, 32 or
64 bytes, growth uses `aligned_alloc`, copies only the initialized prefix
and frees the old base. Both allocations must fit in memory during the
copy. The element stride already includes padding to its ABI alignment.
Provide a base suitable for the element type even when reusing capacity.

## Growable byte buffer

Import `%Buffer` and the operations you need from `lib/buffer.xlls` with
libc bindings. A zeroed descriptor owns no storage. The initialized prefix
can contain zero bytes and has no implicit terminator.

- `@buffer.view` borrows the initialized bytes as a `%Str`. Reacquire the
  view after any successful append or transfer. Reset and destruction
  invalidate all views.
- `@buffer.append` copies a readable range outside the destination
  allocation. An empty input may have a null base. `@buffer.append_byte`
  adds one byte and `@buffer.append_decimal` renders an unsigned `i64`.
  Each returns false on growth failure, preserving the allocation, length,
  contents and existing views.
- `@buffer.take(buf, owner)` transfers the base to a distinct empty
  `ptr(i8)` slot and returns a view into that storage. The buffer becomes
  empty and reusable. Keep the owner live through the last read, then
  release it once with `@heap.release` from `lib/memory/heap.xlls`.
- `@buffer.replace(destination, source)` frees the destination and moves
  the source allocation, length and capacity into it. The source becomes
  empty and reusable. Use distinct descriptors with independent storage.
- `@buffer.reset` frees the allocation and zeroes a borrowed descriptor.
  `@buffer.destroy` consumes the owner and releases its allocation.

## Formatting borrowed bytes

`lib/fmt.xlls` appends to a caller-owned `%Buffer` using
[external libc bindings](#optional-libc-fixtures). Pass a template,
a pointer to `count` readable `%Str` descriptors and the count to
`@fmt.write(~out, template, args, count)`. A zero count permits null.
The wrappers `@fmt.write1` through `@fmt.write4` take individual arguments.

Each adjacent `{}` in the template consumes one argument in order.
Other bytes are literal. Substitutions can be empty, contain NUL or
include braces. Their bytes are copied verbatim without another scan.
Keep the template and arguments live and separate from the destination.

The result is `&Fmt::Ok`, `&Fmt::BadArity` for missing or unused arguments,
or `&Fmt::NoSpace` for a failed append. Failure restores the original
length and contents. Growth can still invalidate earlier views on either
outcome. Reacquire them with `@buffer.view` and release the buffer with
`@buffer.reset` when done.

## Writing into a fixed buffer

This module imports `endian`. Pass the [LLVM binding root](#llvm-fixtures) when compiling a consumer.

`@writer.from` in `lib/writer.xlls` borrows a mutable `%Slice(i8)` and
starts at position zero. The caller owns the buffer. Its length is the
capacity in bytes. Use `@writer.remaining` to check the available space
or `@writer.full` to test for exhaustion.

`@writer.from_raw(out, capacity)` takes a writable `ptr(i8)` and the number
of bytes available to write. It delegates to `@writer.from(@slice.from(out,
capacity))`. The initial position is zero. Capacity says nothing about how
many bytes are initialized. Keep the storage alive while using the writer
or any view taken from it.

Both raw constructors require a live range of the stated size. A null
pointer is valid only for size zero. Neither constructor allocates, checks
the range or enforces separation. Use [explicit overlap checks](#checking-scratch-space)
where required. The [inspection example](tests/inspect/raw.xlls) shows
how each returned cursor borrows its first argument. Only the two local
arrays trigger `borrow_escape`.

```sh
xllc inspect tests/inspect/raw.xlls -I "llvm=$LLVM_BINDINGS_DIR" --symbol @local.writer
xllc inspect tests/inspect/raw.xlls -I "llvm=$LLVM_BINDINGS_DIR" --symbol @caller.writer
```

`@writer.take(~writer, count)` returns an optional writable `%Slice(i8)`
borrowed from the current position. Success advances the cursor immediately
without allocating, copying or initializing bytes. Complete other fallible
checks before taking the range. A zero count succeeds at the exact end,
including on an empty null-backed slice. A position past the end or a count
larger than the remaining capacity returns `none` and leaves both the cursor
and bytes unchanged.

`@writer.byte`, `@writer.le16`, `@writer.be16`, `@writer.le32`,
`@writer.be32`, `@writer.le64` and `@writer.be64` take the writer first
and an integer of the matching width second. Each returns `true` after
writing the complete value and advancing the cursor. Insufficient space
returns `false` and leaves the bytes and position unchanged.

Writer copies have independent cursors and share the destination. Restoring
a saved cursor cannot undo writes. Check total capacity before writing a
multi-field record that must fit as a unit.

```llvm
&import "../lib/writer.xlls" { %Writer, @writer.remaining, @writer.byte, @writer.be16 }

define i1 @header(&ref %Writer ~writer, i8 %kind, i16 %size) {
	&try icmp uge i64 &(@writer.remaining(~writer)), 3
	&try @writer.byte(~writer, %kind)
	&ret @writer.be16(~writer, %size)
}
```

## Unchecked byte access

`lib/endian.xlls` selects the 16-, 32- and 64-bit byte swaps from `<llvm:bit>`.
Pass `-I llvm=path/to/xllc-bindings/bindings/llvm`, including when the import
comes through a reader or writer. The committed declarations are sufficient.

Import only the operations you use from `lib/endian.xlls`. For example,
this function copies a four-byte field from big-endian to little-endian
storage. The import path assumes a consumer in `tests/`.

```llvm
&import "../lib/endian.xlls" { @load.be32, @store.le32 }

define void @copy.field(ptr(&const i8) %src, ptr(i8) %dst) {
	%value = @load.be32(%src)
	@store.le32(%dst, %value)
	ret void
}
```

| Suffix for `@load.` and `@store.` | Value | Bytes accessed |
|---|---|---|
| `byte` | `i8` | 1 |
| `le16`, `be16` | `i16` | 2 |
| `le32`, `be32` | `i32` | 4 |
| `le64`, `be64` | `i64` | 8 |

Pass the address of the first byte. The caller must provide enough live
readable or writable bytes. These operations perform no bounds checks
and never advance a cursor. Loads return the integer and stores take the
address first and return `void`. All accesses use `align 1`.

`le` means little-endian and `be` means big-endian. LLVM folds the target
byte order at optimization time, leaving a byte swap only for the opposite
order. For example, bytes `81 92` give `0x9281` with `@load.le16` and
`0x8192` with `@load.be16`.

## Arena allocation

Import `%Arena`, `@arena.create`, `@arena.alloc` and `@arena.destroy` from
`lib/memory/arena.xlls` with [libc bindings](#optional-libc-fixtures).
Use a zero-initialized arena on Linux x86-64, Linux arm64 or macOS arm64.
These hosts have 64-bit pointers and `size_t`, a 24-byte block header
and at least eight-byte alignment for libc allocations.

`@arena.create<T>(~arena)` reserves one uninitialized element.
`@arena.alloc<T>(~arena, count)` reserves a contiguous array. Both return
null without changing the arena on allocation failure, zero count or
stride, alignment above 64 bytes, or overflow of the signed 64-bit
index limit during multiplication, rounding or block sizing.

Ordinary allocations round up to eight bytes. For 16, 32 or 64 bytes,
the arena pads the actual cursor address to the next suitable boundary.
This costs at most 8, 24 or 56 bytes respectively. Growth prepends a block
of at least 4096 bytes without moving older storage. For read-only accounting,
walk `head` through `%Arena.Block.previous`. Both `size` and `used` include
the header, and `used` includes padding. The remaining space is `size - used`.

Keep one owner for the chain. Release nested resources separately.
`@arena.destroy(~arena)` frees all blocks, invalidates every returned
address and resets the arena for reuse. Never free individual elements.

## JSON token reader

Use [encoding/json_reader.xlls](lib/encoding/json_reader.xlls) with both
binding roots. `@json.reader(source)` starts in strict JSON mode.
`@json.reader.jsonc(source)` also accepts line comments and non-nesting
block comments between tokens. Both preserve the original byte positions.
Comment delimiters inside strings are ordinary text.

The following function reads a single JSON string and rejects extra input.

```llvm
&import "lib/encoding/json_reader.xlls" {
    %JsonReader, %JsonToken, @json.reader, @json.next,
    &JsonKind::String, &JsonKind::End
}
&import "lib/buffer.xlls" { %Buffer, @buffer.reset }
&import "lib/str.xlls" { %Str, @str.equal }

define i1 @matches(%Str %source, %Str %expected) {
    ~r: %JsonReader = @json.reader(%source)
    ~scratch: %Buffer = zeroinitializer
    &defer @buffer.reset(~scratch)
    ~t: %JsonToken
    &try @json.next(~r, ~scratch, ~t)
    &try icmp eq i32 ~t/kind, &JsonKind::String
    &try @str.equal(~t/text, %expected)
    &try @json.next(~r, ~scratch, ~t)
    &ret icmp eq i32 ~t/kind, &JsonKind::End
}
```

On success, `~t/start` is the zero-based byte offset of the token, including
the opening quote for strings. `~r/input/pos` points just past it.
`~t/kind` is an `i32` member of `&JsonKind`.

| Kinds | `~t/text` |
| --- | --- |
| `Object`, `EndObject`, `Array`, `EndArray`, `Comma`, `Colon` | One punctuation byte |
| `True`, `False`, `Null`, `Number` | Original spelling, with no numeric conversion |
| `String` | UTF-8 bytes without quotes, including any decoded NUL |
| `End` | Empty view at normal end of input |

Keep the source alive and unchanged. Plain tokens borrow the source.
For a string with escapes, `~t/decoded` is true and the view borrows the
caller’s scratch allocation. Initialize scratch to zero and keep it
separate from the source. Treat a further call with the same buffer,
mutation or reset as invalidating decoded views. To keep an escaped key
while reading its value, use different token slots and different buffers.
Reset each buffer after the last use of its views, including on failure.

On false, discard the token. The reader retains the first `~r/error`
and original `~r/input/pos`. The `&JsonError` codes identify an unexpected
byte (`Token`), invalid comment opener (`Comment`), malformed `Literal` or
`Number`, raw string `Control`, bad `Escape` or `Surrogate`, or invalid
`Utf8`. Invalid UTF-8 points to the lead byte. An isolated low surrogate or a
complete second unit outside the low-surrogate range points to the first
hex digit of that unit. If the required second escape is missing, the
offset identifies the byte where its backslash or `u` was expected.
For example, the closing quote in `"\uD800"` gives `Surrogate` at byte 7.
Without that closing quote the reader reports `UnexpectedEnd` at byte 7,
the input length.

`NoSpace` reports the cursor at failed
buffer growth and can leave partial scratch contents.

The token API validates individual tokens. Use the container operations
below for separators, nested values and trailing input. Run
`make test-json-reader` with both [binding directories](#llvm-fixtures)
set to exercise the inline cases.

### Reading containers

`@json.value` requires a scalar or an opening token. For each `Object` or
`Array`, keep a fresh zeroed `%JsonItems` until that container closes.
Call `@json.member` for an object or `@json.element` for an array. Both
return false on error. On success, check `~items/done` first. True means
the closing delimiter was consumed, including for an empty container.
Otherwise consume exactly one value before asking for the next item.

`@json.member` reads the key and colon. Use separate scratch storage for
the value if you retain the key. Separator and end checks examine the
input directly. A subsequent member call may reuse the key buffer.
`@json.element` needs no scratch. Keep each parent iterator while reading
a nested container and resume it after the nested iterator reaches done.

This example accepts one JSONC object and validates each value without
building a tree. The caller can inspect the key before or after skipping.

```llvm
&import "lib/encoding/json_reader.xlls" {
    %JsonReader, %JsonItems, %JsonToken, &JsonKind::Object,
    @json.reader.jsonc, @json.value, @json.member, @json.skip_value, @json.read.finish
}
&import "lib/buffer.xlls" { %Buffer, @buffer.reset }
&import "lib/str.xlls" { %Str }

define i1 @read_object(%Str %source) {
    ~r: %JsonReader = @json.reader.jsonc(%source)
    ~keys: %Buffer = zeroinitializer
    ~values: %Buffer = zeroinitializer
    &defer @buffer.reset(~keys)
    &defer @buffer.reset(~values)
    ~items: %JsonItems = zeroinitializer
    ~token: %JsonToken
    &try @json.value(~r, ~values, ~token)
    &try icmp eq i32 ~token/kind, &JsonKind::Object
    &while true {
        &try @json.member(~r, ~items, ~keys, ~token)
        &if ~items/done { &break }
        &try @json.skip_value(~r, ~values)
    }
    &ret @json.read.finish(~r)
}
```

`@json.skip_value` validates one complete value starting at its first
token. It can reuse its scratch for every nested key and string. It allows
64 simultaneously open containers per skip and reports `Depth` at the
65th opener. Callers driving their own recursion set their own limit.
After consuming one complete root, call `@json.read.finish` to check only
the remaining whitespace and optional comments. To validate a whole
document, use `skip_value` followed by `read.finish` on a fresh reader.

Strict mode rejects comments and trailing commas. JSONC also permits
one trailing comma after a nonempty object or array, even with comments
before the closing delimiter. Keys must still be quoted. Missing or
doubled entries fail in both modes. Field names and duplicates are
caller policy.

Structural errors use the same byte cursor as token errors. Look for
`Mismatch` at a wrong closer, `MissingComma`, `MissingColon`, `ExpectedKey`
or `ExpectedValue` at an unexpected byte, `TrailingComma` at the closer
in strict mode, and `TrailingInput` at the first extra byte. A required
token or delimiter missing at EOF gives `UnexpectedEnd`.

## JSON writer

Import `%Json` and the required `@json.*` operations from
`lib/encoding/json.xlls` with [libc bindings](#optional-libc-fixtures).
Start with a zero-initialized writer. Write one root value, pairing
`object` and `array` with `end_object` and `end_array`. The caller balances
containers and supplies a value for every key. Use `@json.field.string`
and the other field helpers for named values. The writer emits separators.

Keys and values borrow counted bytes for the call. Keep them separate
from the output buffer. The writer escapes quotes, backslashes and control
bytes, preserves valid UTF-8 and writes U+FFFD for each maximal invalid
prefix. Signed and unsigned operations cover the full 64-bit ranges.

Call `@json.finish` once to append LF, then borrow the bytes with
`@buffer.view(~writer/buffer)`. Finish rejects an empty document, a
dangling key or a second finish. The caller checks nesting. Every
write can invalidate earlier output views, even on failure. Discard a
partial document on failure. Use `@json.destroy` after success
or failure to free storage, invalidate views and reset the writer.

## Hexadecimal and decimal conversion

Both modules use caller storage without allocation or a trailing NUL.

- `lib/encoding/hex.xlls` provides `@hex.lower` and `@hex.upper` for the
  low four bits of an `i8`. Pass a pointer to two writable bytes and an
  `i8` to `@hex.byte_lower` or `@hex.byte_upper`. The high digit comes first,
  including a leading zero. `@hex.decode` accepts either ASCII case and
  returns an `i8` from 0 to 15 or -1 on invalid input.
  `@hex.decode_byte(first, second, ~byte)` returns false and leaves the
  output unchanged if either digit is invalid.
- `lib/encoding/decimal.xlls` provides `@decimal.u64(~digits, value)`.
  Pass a writable `[20 x i8]` and an unsigned `i64`. The returned index
  starts the digits in the range `[index, 20)`. Zero writes one digit
  at index 19. Earlier bytes remain unchanged.

## Collection keys

Use an empty import to bring a shared `%Key` implementation into scope.
Multiple files can import the same implementation.

| Key | Import | Behaviour |
| --- | --- | --- |
| `i32` | [`&import <lib:key/i32> {}`](lib/key/i32.xlls) | Hash and compare all 32 bits. |
| `%Str` | [`&import <lib:key/str> {}`](lib/key/str.xlls) | Hash and compare the bytes. Keep them live and immutable. |

Import `%Str` separately from `<lib:str>` to name the type.
`%Str` aliases `%Bytes`, so both use the same implementation. If you supply
your own implementation, omit the corresponding provider throughout the
program. [Distinct types](#looking-up-integer-keys) opt in separately.

## Insertion-ordered set

Import [`lib/collections/set.xlls`](lib/collections/set.xlls) with libc
bindings. A zeroed `%Set(K)` owns its dense key array and index. Use
shallow-copyable keys with a stable [`%Key` implementation](#collection-keys).
Keep any referenced backing live, immutable and separate from movable set
storage. Treat the fields as internal and avoid copying a live set.

```llvm
&import "../lib/collections/set.xlls" { %Set, @set.insert, @set.contains, @set.view, @set.destroy }
&import "../lib/key/i32.xlls" {}

define !i1 @example() {
    ~set: %Set(i32) = zeroinitializer
    &defer @set.destroy(~set)
    ~key: i32 = 7
    %added = &try ~set.insert(~key)
    &try ~set.contains(~key)
    %keys = ~set.view()
    &try icmp eq i32 %keys/data[0], 7
    &ret %added
}
```

- `contains` and `insert` borrow a key. Bind a literal to a local first.
  `insert` returns `!i1`. A new key returns true. A duplicate succeeds with
  false before any allocation and keeps the original key and position.
  Use a binding with `&try` to propagate failure or handle it with `&if`
  and an explicit `&else`. Only a miss needs a shallow key snapshot before growth.
- `view()` returns a borrowed `%Slice(&const K)` in first-insertion order.
  Its length is the number of keys. Reacquire the view after successful
  `insert` or `reserve`, including a successful duplicate. Copy a view
  element to a local before passing it back to a mutating operation.
- Import `@set.reserve` to reserve a total key count. Failure of either
  reservation or insertion preserves keys, order and length. The index may
  retain extra capacity. Key storage grows last so an existing key view
  survives failure. Retry with a feasible count or when memory is available.
- `destroy` invalidates all views, releases both allocations and restores
  the reusable zero state. Referenced resources remain the caller's responsibility.

## Insertion-ordered maps

Import [`lib/collections/map.xlls`](lib/collections/map.xlls) with libc
bindings. A zeroed `%Map(K, V)` uses the set's index and dense key positions.
A separate array stores values at those same positions. One length covers
both arrays. Treat the fields as internal and avoid copying a live map.

```llvm
&import "../lib/collections/map.xlls" { %Map, @map.put, @map.get, @map.view, @map.destroy }
&import "../lib/key/i32.xlls" {}

define !i1 @example() {
    ~map: %Map(i32, i64) = zeroinitializer
    &defer @map.destroy(~map)
    ~key: i32 = 7
    %added = &try ~map.put(~key, 0)
    &try %added
    &if %zero = ~map.get(~key) {
        &try icmp eq i64 %zero, 0
    } &else { &ret false }
    %view = ~map.view()
    ~saved: i32 = %view/keys[0]
    ~value: i64 = %view/values[0]
    %inserted = &try ~map.put(~saved, &(add i64 ~value, 1))
    &try !%inserted
    &ret true
}
```

- `put` borrows a key and takes a value by copy. Its `!i1` result distinguishes
  a new pair (true), replacement (successful false) and failure. Replacement
  keeps the original key and position and needs no growth. A miss snapshots
  the key before storage can move. Bind literal keys to locals first.
- `get` returns a shallow `?V` copy. Zero and false are present values.
  `view()` borrows a read-only `%MapView(K, V)`. Traverse `keys[i]` and
  `values[i]` together for indices below `len` in first-insertion order.
  Copy view elements to locals as above before calling `put` to avoid
  `borrow_conflict` on a direct view argument.
- Import `@map.reserve` to reserve a total pair count. If reserve or put
  fails, existing mappings, length and order survive. Capacity may increase
  and keys may move before value growth fails. **Reacquire views after every
  put or reserve, even on failure.** Retry once storage is available.
- Use shallow-copyable keys and values. Keep referenced backing live and
  separate from movable map storage. Keys must stay immutable with stable
  [hash and equality](#looking-up-integer-keys). The caller owns referenced
  resources, including those of replaced values. `destroy` invalidates views,
  releases the arrays and index, and restores the reusable zero state.

## Shared hash index

Import `%HashIndex`, `%HashVacancy` and the operations below from
[`lib/collections/hash_index.xlls`](lib/collections/hash_index.xlls) with libc
bindings. Start with a zeroed index. It owns only the slots. The caller
owns a dense array of `index.len` initialized keys in insertion order.
Keep stored keys and any borrowed backing live and immutable. Equal keys
must have equal hashes under the same [key implementation](#looking-up-integer-keys).

- `@hash_index.find(index, keys, key)` borrows the key and returns its
  zero-based dense position as `?i64`. Pass the base pointer of the keys.
  Linear probing wraps and compares full keys on each hash match.
- For insertion, use `@hash_index.probe(index, keys, key, vacancy)` instead.
  Supply a separate zeroed `%HashVacancy` local. A hit returns the original
  position immediately. Skip reservation and publication on this path.
- On a miss, the vacancy holds the hash, slot and capacity by value. Copy
  any input that aliases movable storage before growing any buffer. A shallow
  copy of a descriptor still needs independent, stable backing.
- `@hash_index.reserve(index, count)` takes a total entry count. Reserve at
  least `index.len + 1` for the index and secure all dense storage before
  committing a miss. Failure preserves the index. Successful growth can
  relocate slots even if later work fails. Reacquire addresses after growth.
- Write the new key at the old `index.len`, then call
  `@hash_index.publish(index, vacancy)` exactly once. This unchecked step
  increments the length without allocating or reading keys. Only reservation
  may change the index between probe and publication. Discard the vacancy
  if another entry is published or the index is destroyed.
- `@hash_index.destroy(index)` frees slots and restores the zero state.
  Release the dense keys and their backing separately. There is no deletion.

Each 16-byte slot holds a cached hash and a dense position plus one. Zero
in the position field marks a vacancy. The first 16 slots admit 12 entries.
Growth doubles capacity until at least one quarter of slots remain vacant
and rebuilds positions from cached hashes.

## Sorted slices

Use `lib/collections/sorted.xlls` for binary search and ordered edits
without allocation. Supply the same `%SortedCompare(T)` to every operation.
It takes two `&const T` arguments and returns a signed `i32` below, equal
to or above zero when the left element sorts before, ties or follows the
right. Compare unsigned keys directly to avoid subtraction overflow.
Keep the order consistent and the comparator free of side effects.

Search a sorted `%Slice(&const T)` containing only initialized elements.
`@sorted.lower_bound(items, key, compare)` returns the first index whose
element does not precede the key, or the slice length.
`@sorted.find(items, key, compare)` returns the first equivalent index or
none. Both take logarithmic time.

Edits take `(storage, len, value, compare)`. Supply a writable `%Slice(T)`
covering capacity and a separate `&ref i64` holding the unsigned length
of the initialized, sorted prefix. Keep the length outside the storage.
All edits reject a length above capacity before searching. Failure and
duplicate rejection preserve both length and storage.

- `@sorted.insert` inserts before equal keys and returns false on invalid
  length or full storage.
- `@sorted.insert_unique` returns `!i1`. Success carries true for insertion
  or false for an existing key, even at capacity. Invalid length or a
  missing key without space causes failure.
- `@sorted.remove` removes the first equivalent element and returns false
  for invalid length or absence. The old tail lies outside the new prefix.

Use only elements safe to shallow-copy without ownership or destruction
hooks. An input may alias a live element. Insertion snapshots it before
shifting. Successful edits can move a linear number of elements. Reacquire
positions and views at or after the edit and rebuild slices with the new
length. For protocols requiring canonical input order, validate order and
duplicates before inserting. Sorted storage cannot prove arrival order.

## Bounded bit set

Import `%BitSet` and the `@bitset` operations from
`lib/collections/bitset.xlls`. Pass a writable `%Slice(i64)` and an unsigned
bit count to `@bitset.from(words, bits)`. It returns none without writing
if the slice is short. Success clears the first ⌈bits / 64⌉ words and
borrows them without allocation. Zero bits accept an empty null slice.
Copies share the words. Keep them live and use the bit set operations
for mutation.

Bit zero is the low bit of word zero and bit 64 starts word one.
`@bitset.contains(set, index)` returns false for absent or out-of-range
bits. `@bitset.set` and `@bitset.unset` succeed even on repeated updates.
They return false without writing for indices at or beyond the bit count.
`@bitset.reset(set)` clears the same words as construction, including high
padding bits. Extra words stay untouched. No wire format is defined.

## Borrowed string index

Import `%Index` and its operations from `lib/collections/index.xlls` with
libc bindings. Start with a zeroed table. Keep each inserted key's bytes
live and immutable until destruction. The table owns its slots and borrows
the bytes, including embedded zeroes.

- `@index.find(table, key)` returns the first ID or `-1` for absence.
- `@index.insert(table, key, id, previous)` accepts IDs from zero through
  `2^63 - 1`. On success it writes `-1` for a new key or the original ID
  for a duplicate. A duplicate retains the original backing bytes, even
  at the growth threshold. Failure preserves the table and `previous`.
- `@index.reserve(table, count)` reserves for a total entry count. Failure
  leaves the table unchanged. Insertion and reservation can move the slots.
- `@index.destroy(table)` releases the slots and restores the zero state.

Slots store the ID plus one so zero means vacant. A lookup probes successive
slots, wrapping at the end and comparing key bytes on a hash match. Growth
keeps at least one quarter of the slots vacant.

## Ordered string set

Import `%StringSet` from `lib/collections/string_set.xlls` with libc bindings.
Start with a zeroed set. Both operations return the first zero-based ID for
a spelling. A duplicate keeps the original bytes and ID without allocating.

- `@string_set.insert(set, key)` borrows the key. Keep its bytes live and
  immutable until the set is destroyed.
- `@string_set.intern(set, arena, key)` copies a new spelling into the
  caller's arena so temporary input can be reused. Interning a duplicate
  of a borrowed key does not extend its lifetime.

Iterate `items/data` up to `items/len` in first-seen order. IDs survive
growth. Reacquire slot addresses after insertion attempts, even on failure.
A failure returns `-1` without publishing an ID but can leave spare capacity
or consume arena space.

Call `@string_set.destroy(set)` before destroying the arena or releasing
borrowed keys. It releases the ordered descriptors and index slots and
restores the set to its zero state.

## Looking up integer keys

`@key.lookup` in `lib/key.xlls` checks one candidate in a direct-mapped
table. Pass a read-only slice of initialized tags and a key of the same
type. Each resident tag must occupy `hash(tag) % len`. The lookup returns
the matching index as `?i64`, including zero. An empty table or a different
tag at that index returns absence. There is no probing or empty-slot marker.

The `%Key` trait requires `hash` and `equal`. Equal keys must hash alike.
`lib/integer.xlls` provides two helpers for 32-bit domains. The hash
zero-extends the bit pattern to `i64` and equality compares all 32 bits.
Each domain opts in explicitly.

```llvm
&import "../lib/integer.xlls" { @i32.hash, @i32.equal }
&import "../lib/key.xlls" { %Key, @key.lookup }
&import "../lib/slice.xlls" { %Slice }

%Slot = &alias(distinct) i32
&impl %Key for %Slot { hash = @i32.hash, equal = @i32.equal }

define ?i64 @find(%Slice(&const %Slot) %tags, &const %Slot ~slot) {
	&ret &try @key.lookup(%tags, ~slot)
}
```

The caller still supplies a `%Slot` to both `~slot.equal(~other)` and
`%Key::equal(~slot, ~other)`. A typed enum can delegate to the same
helpers while keeping its own key type. See [the lookup fixture](tests/key.xlls)
for both implementations and collision cases.

## Typed heap storage

Import `@heap.zero` and `@heap.release` from `lib/memory/heap.xlls` with
[external libc bindings](#optional-libc-fixtures). The supported hosts
are Linux x86-64, Linux arm64 and macOS arm64 with 64-bit pointers and
64-bit `size_t`. Borrowed views require no allocator import.

Pass a fresh or null `ptr(T)` slot to `@heap.zero(~slot, count)`. Success
publishes a caller-owned base with every byte zeroed. Zero count, zero
element size, alignment above 64 bytes, a byte count above 2^63 − 1
or allocation failure returns false and leaves the slot unchanged.
A successful call overwrites the slot without freeing its previous value.
Elements with alignment up to eight bytes use `calloc`. For 16, 32 or
64 bytes, the library clears the entire `aligned_alloc` result with
`memset`. Both paths return a base compatible with `free`.

Release nested resources first. `@heap.release(~slot)` frees the base,
invalidates all views into it and sets the slot to null. Releasing a null
slot does nothing. Never release an interior pointer or arena address.

## Ed25519 verification and SHA-512

With `-I lib=path/to/xllc-lib/lib -I llvm=path/to/bindings/llvm`, import
`@ed25519.verify` from `<lib:crypto/ed25519>`. It takes three borrowed
`%Bytes` views in public key, message, signature order and returns `i1`.
Verification uses ZIP 215 rules and variable-time arithmetic for public
inputs only. See [target selection and source notices](lib/crypto/README.md).

For SHA-512 alone, import `@sha512` from `<lib:hashing/sha512>`.
Pass a `%Bytes` input and a writable `[64 x i8]` output. Both imports use
the same SHA-512 implementation and need no compiler defines.

On AArch64, SHA-512 and Ed25519 verification use the ARM compressor
when Clang defines `__ARM_FEATURE_SHA512`. Otherwise they use the portable
compressor. See [SHA target selection](#sha-target-selection).

## Keccak-256

```llvm
&import <lib:hashing/keccak> { @keccak.256 }
```

Pass a `%Bytes` input and a writable `[32 x i8]` output. This one-shot
function uses the original Keccak padding required by JAM. SHA3-256 uses
a different delimiter and produces a different digest.

For [streaming digests](#streaming-digests), import `%Keccak256` and
`@keccak.init`, `@keccak.update` and `@keccak.finish`, or pass the state
and a list of spans to `@digest.parts`. The state absorbs complete 136-byte
blocks as they arrive. You can reuse the input after each update. Copy the
32-byte result before reusing the state.

The original [implementation](https://github.com/jacogr/ragnarox/blob/4adfa45686207a44b48e7107a3972bd3b509e76c/lib/hash/keccak.xlls)
and [known answers](https://github.com/jacogr/ragnarox/blob/4adfa45686207a44b48e7107a3972bd3b509e76c/tests/hash/keccak.xlls)
come from Ragnaröx under MIT OR Apache-2.0.

## BLAKE2b-256

With the same library and LLVM roots, import `@blake2b.256` from
`<lib:hashing/blake2b>`. Pass a borrowed `%Bytes` input and a separate
writable `[32 x i8]` output. An empty input may use a null pointer.
The function accepts unaligned input, writes all 32 bytes and retains
no references. It configures unkeyed BLAKE2b for a 32-byte digest.
Truncating a 64-byte digest gives a different result.

The [implementation](https://github.com/jacogr/ragnarox/blob/e245c744c489f2f12a2f0cdf440dad3fd10e5caf/lib/hash/blake2b.xlls)
and [known answers](https://github.com/jacogr/ragnarox/blob/e245c744c489f2f12a2f0cdf440dad3fd10e5caf/tests/hash/blake2b.xlls)
come from Ragnaröx under MIT OR Apache-2.0. The original target guards
select four parallel mixes on x86-64 and scalar rounds elsewhere.

## BLAKE3

Import `@blake3` from `<lib:hashing/blake3>` with the library and LLVM
roots above. Pass a borrowed `%Bytes` input and a separate writable
`[32 x i8]` output. This is the ordinary unkeyed 32-byte hash. Keyed
hashing, key derivation and extended output are outside this API.

For streaming, initialize `%Blake3`, supply fewer than 2^64 bytes in total
and finish once. The state retains a 64-byte block and up to 54 subtree
chaining values in fixed storage. An empty update after a complete
1024-byte chunk leaves it pending until more input arrives or the root
is finalized. No CPU-specific flags or heap allocation are required.

The [tests](tests/crypto/blake3.xlls) compare the first 32 bytes of all
35 unkeyed [published test vectors](https://github.com/BLAKE3-team/BLAKE3/blob/5598db50296ffeb363f7fe37e81c99fa5eb35121/test_vectors/test_vectors.json)
and exercise the generic caller on either side of chunk boundaries.

## Streaming digests

Use `lib/hashing/digest.xlls` for one generic operation over borrowed
byte spans. Register the library and LLVM roots as above. Pick a state
according to the required result.

| Import under `lib:hashing/` | State | Result | Direct API |
| --- | --- | --- | --- |
| `keccak` | `%Keccak256` | 32 bytes | `@keccak.256` |
| `sha256` | `%Sha256` | 32 bytes | `@sha256` |
| `sha512` | `%Sha512` | 64 bytes | `@sha512`, `@sha512.parts` |
| `blake2b` | `%Blake2b256` | 32 bytes | `@blake2b.256` |
| `blake3` | `%Blake3` | 32 bytes | `@blake3` |
| `fnv1a_digest` | `%Fnv1a64` | 8 little-endian bytes | `@fnv1a64` in `fnv1a` |

FNV-1a is a non-cryptographic hash. Its direct integer function still
needs no bindings. Use `@load.le64` to read the same integer from the
streaming result. Collection keys continue to use `%Key`.

```llvm
&import <lib:slice> { %Bytes, @slice.from }
&import <lib:hashing/digest> { @digest.parts }
&import <lib:hashing/blake2b> { %Blake2b256 }

define i8 @first_byte(%Bytes %prefix, %Bytes %message) {
    ~parts: [2 x %Bytes] = zeroinitializer
    ~parts[0] = %prefix
    ~parts[1] = %message
    ~state: %Blake2b256
    %hash = @digest.parts(~state, @slice.from<&const %Bytes>(&addr(~parts[0]), 2))
    &ret %hash/data[0]
}
```

`@digest.parts` initializes the state, updates it once per span in order
and finishes once. It hashes the concatenation without allocating a joined
buffer. An empty list hashes the empty message. For incremental input,
use the same three `%Digest` methods directly. Call `init`, then `update`
zero or more times, then `finish` exactly once. After finishing, call
`init` again before another update or finish. Each update borrows its
input only for the call. Input bytes and span descriptors must be
disjoint from the state.
Empty updates add no bytes. BLAKE2b retains the last full block until
another byte arrives or the digest is finished. Its total byte count must
fit in `i64` interpreted as unsigned. SHA-256 requires fewer than 2^64 bits
and SHA-512 requires fewer than 2^128 bits. Both return big-endian words.

For one-shot SHA-256, import `@sha256` from `<lib:hashing/sha256>` and
pass a `%Bytes` input and a mutable `[32 x i8]` output. No defines are required.

On AArch64, one-shot and streaming SHA-256 use the ARM compressor when
Clang defines `__ARM_FEATURE_SHA2`. Otherwise they use the portable compressor.

The result of `finish` is a read-only view into the state. Copy the
bytes before reusing or dropping the state. Every method invalidates
older views, including an empty update. Treat state fields as private.
A raw field write can bypass the lifetime checks. A forwarding wrapper
must preserve both `&ref(invalidate)` on its state and `&borrowed(~state)`
on a returned view. Omitting these annotations can hide a stale view.

Inspect the [lifetime examples](tests/inspect/digest.xlls) without running
them. Compare `@escape` with `@update_stale` and the valid `@fresh` control.

```sh
xllc inspect tests/inspect/digest.xlls -I "llvm=$LLVM_BINDINGS_DIR" --symbol @escape
xllc inspect tests/inspect/digest.xlls -I "llvm=$LLVM_BINDINGS_DIR" --symbol @update_stale
xllc inspect tests/inspect/digest.xlls -I "llvm=$LLVM_BINDINGS_DIR" --symbol @fresh
```

### SHA target selection

Use an XLLC nightly with `&cfg(feature = "...")` support. Both algorithms
select their compressor at compile time from the target’s Clang macros.
No extra flags or runtime CPU check are needed. A generic ARM64 target can
use the portable implementation even on a machine with SHA instructions.

Use matching target and machine options for inspection, builds and later
compilation of saved IR or bitcode. For example, `--clang-arg=-mcpu=generic`
selects the portable implementations on Apple silicon. Clear the working
directory’s `.xllc-cache` after replacing Clang in place or moving a native
build between CPUs.

## Run the fixtures

Install a [published xllc nightly](https://github.com/jacogr/xllc/releases/tag/nightly)
with target feature guards (verified with `0.0.261230.1721-807e077`) and a native
LLVM toolchain with Clang. Run `make test` with `xllc` on
`PATH`, or point Make at a local executable and LLVM tools directory.

```sh
make test XLLC=/path/to/bin/xllc LLVM_BIN=/path/to/llvm/bin
```

On macOS, set `export SDKROOT="$(xcrun --show-sdk-path)"` if Clang needs
the SDK path. Make prints the compiler version. With no catalogue paths,
`make test` runs the core fixtures. `make test-core` always runs them without
import roots. CI checks the core before fetching bindings.

Make builds executable fixtures and compares stdout with the matching
`.stdout` file, skipping the two license lines. For each `denied/` fixture,
Make checks the diagnostic codes in the matching `.codes` file. Outputs stay
in `build/` or the corresponding family subdirectory.

CI uses one bindings revision on Linux x86-64, Linux arm64 and macOS arm64.
To run all suites with the same revision, run these commands from the
library root. For an existing checkout, fetch `origin master` in place of
the clone step.

```sh
git clone https://github.com/jacogr/xllc-bindings.git build/xllc-bindings
git -C build/xllc-bindings switch --detach f0367f0ddda0305786b19904eccb95355c129587
export BINDINGS_DIR="$PWD/build/xllc-bindings/bindings/libc"
export LLVM_BINDINGS_DIR="$PWD/build/xllc-bindings/bindings/llvm"
make test
```

### LLVM fixtures

Set `LLVM_BINDINGS_DIR` as above to include the endian, reader and writer
checks. Each consumer receives only the named LLVM root. These commands
run the suite or one filtered inline test.

```sh
make test-llvm
xllc test lib/reader.xlls -I "llvm=$LLVM_BINDINGS_DIR" --filter "short read" --json
```

The [endian fixture](tests/llvm/endian.xlls) compares loads and stores with
independent byte vectors at offset one. The reader and writer inline tests
run separately from the executable and rejection cases in `tests/llvm/`.

### Optional libc fixtures

Set `BINDINGS_DIR` to include the allocation suite. `make test-libc` runs
inline memory, hash index, set and map tests plus the executable consumers
and rejection cases under `tests/libc/`. The compiler resolves `<stdlib.h>` to `stdlib.h.xlls`
under this root. Consumers using both allocation and cursor modules need
both `-I "$BINDINGS_DIR"` and `-I "llvm=$LLVM_BINDINGS_DIR"`.

CI reads the nightly version pointer once per run. Linux x86-64, Linux
arm64 and macOS arm64 jobs download the matching archives, verify SHA-256
before extraction and check the reported version before testing.

## Benchmarks

Run `make bench LLVM_BINDINGS_DIR=path/to/bindings/llvm` with the same
compiler settings as the LLVM tests. Install Cargo, Python 3, pkg-config
and the OpenSSL 3 and libsodium development files (Homebrew openssl@3,
libsodium and pkgconf on Darwin). CI runs the same target
in independent `Bench` jobs. See [Ed25519 comparisons](lib/crypto/README.md#benchmarks).

On Linux ARM64 the benchmark drivers check the common CPU features in
`/proc/cpuinfo` before using `-march=armv8.2-a+sha3 -mtune=generic` for
XLLC and C and `+crc,+lse,+rdm,+dpb,+sha3` for Rust. Hosts missing those
capabilities use the portable build. Darwin keeps compiler defaults.
Installed libraries retain their own dispatch. This affects benchmarks only.

### BLAKE2b-256 comparisons

Run `make bench-blake2b LLVM_BINDINGS_DIR=path/to/bindings/llvm` for this
benchmark alone. The local Git history must include `3069481`. The harness
builds its one-shot implementation and the working tree with the same
compiler, then loads both into one process. Linux x86-64 uses x86-64-v3
for XLLC and Rust.

The benchmark uses Ragnaröx’s 19 message prefixes from 0 to 65,536 bytes,
at offsets 0 and 1 from a 64-byte boundary. Before timing, the direct,
historical, streaming, blake2b_simd and libsodium paths must all match
Python hashlib’s unkeyed 32-byte digest. The Rust parameters and libsodium
dispatch are initialized once. Each call consumes a complete digest.
The streaming path uses `@digest.parts` and copies the result. It splits
short messages in half and longer messages at 128 bytes, with an empty
update between the two spans.

After one warmup, 20 paired rounds rotate all five paths in both directions.
`build/bench/blake2b/summary.md` reports median ns/hash and medians of
within-round ratios. Bold competitor ratios mark misses of the strict
below-1× target before rounding. Timing is informational. Each row of
`rounds.txt` records size, offset, round, calls and total nanoseconds for
direct, historical, streaming, blake2b_simd and libsodium in that order.

### BLAKE3 comparisons

Run `make bench-blake3 LLVM_BINDINGS_DIR=path/to/bindings/llvm` with
Cargo and Python 3. The locked blake3 1.8.2 crate supplies the upstream
Rust and C implementations. The C build includes upstream x86-64 assembly
or ARM64 NEON on the corresponding CI hosts. Rust uses its normal release
build. Linux x86-64 uses x86-64-v3 for the compiled benchmark and Rust.

All six paths check the unkeyed 32-byte answers from
[the published vector fixture](tests/crypto/blake3.xlls) before timing.
The benchmark uses 23 lengths from 0 to 102,400 bytes at offsets 0 and 1
from a 64-byte boundary. Direct uses one-shot XLLC and Rust and a single
C update. Streaming splits at 1,024 bytes when possible, at 64 bytes
for shorter messages or halfway below 64 bytes. All three implementations
receive an empty update between spans and write the full result.

After warmup, 24 paired rounds rotate all paths in both directions. See
`build/bench/blake3/summary.md` for median ns/hash, paired ratios and
object sizes. Bold competitor ratios mark misses of the strict below-1×
target before rounding. Each `rounds.txt` row records size, offset, round,
calls and total nanoseconds in latency column order.

### FNV-1a-64 comparisons

Run `make bench-fnv1a64 LLVM_BINDINGS_DIR=path/to/bindings/llvm` with
Cargo and Python 3. Compare XLLC against Rust `fnv` 1.0.7 and a local
scalar C implementation. All six paths write eight little-endian bytes.
The direct XLLC path stores the integer from `@fnv1a64`. Streaming uses
`@digest.parts` and copies the result. All streaming paths split at 64
bytes or halfway for shorter inputs and include an empty update.

Python checks the empty and `foobar` answers and supplies expected hashes
for 28 prefixes through 65,536 bytes, including every byte value.
All paths must match at offsets 0 and 1 from a 64-byte boundary before
timing. After warmup, 24 paired rounds rotate all six paths in both
directions. See `build/bench/fnv1a64/summary.md` for median ns/hash,
median paired ratios, toolchains and object sizes. Bold competitor
ratios mark misses of the strict below-1× target before rounding.
Each `rounds.txt` row records size, offset, round, calls and total
nanoseconds in latency column order.

### Keccak-256, SHA-256 and SHA-512 comparisons

Run `make bench-keccak`, `make bench-sha256` or `make bench-sha512` with
`LLVM_BINDINGS_DIR=path/to/bindings/llvm`, Cargo, Python 3 and OpenSSL 3
development files. Each target compares XLLC, RustCrypto and OpenSSL EVP
in one process. SHA-512 also measures `@sha512.parts`, the helper used by
Ed25519. Before timing, every path must match the reference on aligned and
offset-one prefixes. The SHA-2 targets use Python hashlib. Keccak requires
OpenSSL with `openssl dgst -keccak-256` and uses RustCrypto’s `Keccak256`
from the sha3 crate for the independent comparison.

| Digest | Output | Padding boundaries tested | Paths | Paired rounds |
| --- | ---: | --- | ---: | ---: |
| Keccak-256 | 32 bytes | 135–137 and 271–273 bytes | 6 | 24 |
| SHA-256 | 32 bytes | 55–57 and 119–121 bytes | 6 | 24 |
| SHA-512 | 64 bytes | 111–113 and 239–241 bytes | 7 | 28 |

Each target covers 21 lengths through 65,536 bytes, including both sides
of block boundaries. Streaming receives up to 32 bytes, another up to
32 bytes, then the remainder, including empty spans. This matches the
Ed25519 split for inputs of at least 64 bytes. All paths write a separate
result. Generic XLLC streaming includes copying the borrowed digest.
OpenSSL fetches the algorithm once and creates a fresh context per hash.
Linux x86-64 uses x86-64-v3 for the compiled benchmark and RustCrypto.
OpenSSL uses its installed dispatch.

After warmup, paired rounds rotate all paths in both directions. Each
path occupies each timing position four times. See `summary.md` under
`build/bench/keccak/`, `build/bench/sha256/` or `build/bench/sha512/` for median ns/hash, paired
ratios and object sizes for the standalone module and its benchmark bridge.
Bold competitor ratios mark results at or above 1× before rounding.
Each `rounds.txt` row records size, offset, round, calls and total
nanoseconds in the latency table’s column order. Timings are informational.

## Planned modules

- [Generic collections](docs/collections.md) covers the proposed set, map, bitset and sorted helpers.

- `read` and `write` will check slice bounds before using `endian`.

## License

Choose either [MIT](LICENSE-MIT) or [Apache-2.0](LICENSE-APACHE).
