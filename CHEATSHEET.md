<!--
Copyright (c) 2026, 2027 xllc contributors
SPDX-License-Identifier: MIT OR Apache-2.0
-->

# xllc-lib cheat sheet

Pick **one** example, save it as `demo.xlls` in the repository root and run
the command above its group. Each example checks its own result.
For groups that use bindings, put [xllc-bindings](https://github.com/jacogr/xllc-bindings)
beside this checkout. Adjust the two bindings paths if your checkout lives elsewhere.

| I want to… | Examples |
|---|---|
| Handle bytes and text | [Find a separator](#find-a-separator) · [Borrow a checked range](#borrow-a-checked-range) · [Find bytes after a zero](#find-bytes-after-a-zero) · [Advance one UTF-8 character](#advance-one-utf-8-character) · [Convert hex to decimal text](#convert-hex-to-decimal-text) |
| Read and write data | [Write and read a packet](#write-and-read-a-packet) · [Load at an unaligned offset](#load-at-an-unaligned-offset) · [Format into a buffer](#format-into-a-buffer) · [Write JSON](#write-json) · [Read a JSON string](#read-a-json-string) |
| Manage storage | [Check allocation size](#check-allocation-size) · [Allocate typed storage](#allocate-typed-storage) · [Grow an array](#grow-an-array) · [Allocate in an arena](#allocate-in-an-arena) |
| Choose a collection | [Mark a bit](#mark-a-bit) · [Find the first equal item](#find-the-first-equal-item) · [Insert a unique key](#insert-a-unique-key) · [Look up a value](#look-up-a-value) · [Assign a string an ID](#assign-a-string-an-id) · [Index borrowed names](#index-borrowed-names) |
| Hash data | [Hash a byte range](#hash-a-byte-range) · [Hash separate pieces](#hash-separate-pieces) |

## Library only

```sh
xllc test demo.xlls -I lib=lib
```

### Find a separator

```llvm
&import <lib:str> { @str.find_byte, @str.slice, @str.equal }

&test "split a key" {
    %end = @str.find_byte(&"id=42", '=')
    &try icmp eq i64 %end, 2
    &try @str.equal(@str.slice(&"id=42", 0, %end), &"id")
}
```

`@str.slice` takes a start and an exclusive end. Check both bounds yourself. [Run](#library-only) · [Details](README.md#borrowed-slices-and-strings) · [Source](lib/str.xlls)

### Borrow a checked range

```llvm
&import <lib:slice> { @slice.sub, @slice.at }

&test "read the middle byte" {
    %part = &try @slice.sub<&const i8>(&"abc", 1, 1)
    %p = &try @slice.at(%part, 0)
    &try icmp eq i8 %p[], 'b'
    &try(none) @slice.at(%part, 1)
}
```

`@slice.sub` takes a start and a **length**. The backing storage must outlive the view. [Run](#library-only) · [Details](README.md#borrowed-slices-and-strings) · [Source](lib/slice.xlls)

### Find bytes after a zero

```llvm
&import <lib:bytes> { @bytes.find_byte, @bytes.equal }

&test "zero is data" {
    ~p: ptr(&const i8) = &z"a\00b"
    &try icmp eq i64 &(@bytes.find_byte(~p, 3, 'b')), 2
    &try @bytes.equal(~p, 3, &z"a\00b", 3)
}
```

The length counts bytes. A zero inside the range does not end the search. [Run](#library-only) · [Details](README.md#counted-bytes) · [Source](lib/bytes.xlls)

### Advance one UTF-8 character

```llvm
&import <lib:encoding/utf8> { @utf8.next, @utf8.valid }

&test "one character, two bytes" {
    ~pos: i64 = 0
    &try @utf8.next(&z"\C3\A9!", 3, ~pos)
    &try icmp eq i64 ~pos, 2
    &try !@utf8.valid(&z"\C3", 1)
}
```

[Run](#library-only) · [Details](README.md#utf-8-traversal) · [Source](lib/encoding/utf8.xlls)

### Convert hex to decimal text

```llvm
&import <lib:encoding/hex> { @hex.decode_byte }
&import <lib:encoding/decimal> { @decimal.u64 }

&test "2a is 42" {
    ~n: i8 = 0
    &try @hex.decode_byte('2', 'a', ~n)
    ~digits: [20 x i8] = zeroinitializer
    %start = @decimal.u64(~digits, &(zext i8 ~n to i64))
    &try icmp eq i64 %start, 18
    &try icmp eq i8 ~digits[18], '4'
    &try icmp eq i8 ~digits[19], '2'
}
```

Decimal digits end at the right edge of the array. The return value is the first digit’s index. [Run](#library-only) · [Details](README.md#hexadecimal-and-decimal-conversion) · [Source](lib/encoding/hex.xlls)

### Check allocation size

```llvm
&import <lib:size> { &Size.Max, @size.bytes, @size.add }

&test "four words plus a header" {
    ~bytes: i64 = 0
    &try @size.bytes(4, &sizeof(i32), ~bytes)
    &try @size.add(~bytes, 2, ~bytes)
    &try icmp eq i64 ~bytes, 18
    &try !@size.add(&Size.Max, 1, ~bytes)
}
```

[Run](#library-only) · [Details](README.md#checked-sizes) · [Source](lib/size.xlls)

### Mark a bit

```llvm
&import <lib:slice> { @slice.from }
&import <lib:collections/bitset> { @bitset.from, @bitset.set, @bitset.contains }

&test "cross a word boundary" {
    ~words: [2 x i64] = zeroinitializer
    %storage = @slice.from(&addr(~words[0]), 2)
    %flags = &try @bitset.from(%storage, 65)
    &try @bitset.set(%flags, 64)
    &try @bitset.contains(%flags, 64)
    &try !@bitset.contains(%flags, 65)
}
```

[Run](#library-only) · [Details](README.md#bounded-bit-set) · [Source](lib/collections/bitset.xlls)

### Find the first equal item

```llvm
&import <lib:collections/sorted> { @sorted.find }
&import <lib:slice> { @slice.from }

define private i32 @compare(&const i32 ~a, &const i32 ~b) {
    &if icmp slt i32 ~a, ~b { &ret -1 }
    &if icmp sgt i32 ~a, ~b { &ret 1 }
    &ret 0
}

&test "first match" {
    ~items: [3 x i32] = zeroinitializer
    ~items[1] = 7
    ~items[2] = 7
    %view = @slice.from<&const i32>(&addr(~items[0]), 3)
    ~key: i32 = 7
    %i = &try @sorted.find(%view, ~key, @compare)
    &try icmp eq i64 %i, 1
}
```

[Run](#library-only) · [Details](README.md#sorted-slices) · [Source](lib/collections/sorted.xlls)

### Hash a byte range

```llvm
&import <lib:hashing/fnv1a> { @fnv1a64 }

&test "FNV-1a of a" {
    %hash = @fnv1a64(&z"a", 1)
    &try icmp eq i64 %hash, 12638187200555641996
}
```

[Run](#library-only) · [Details](README.md#counted-bytes) · [Source](lib/hashing/fnv1a.xlls)

## With LLVM bindings

```sh
xllc test demo.xlls -I lib=lib -I llvm=../xllc-bindings/bindings/llvm
```

### Write and read a packet

```llvm
&import <lib:writer> { @writer.from_raw, @writer.be16 }
&import <lib:reader> { @reader.from_raw, @reader.be16, @reader.remaining }

&test "big-endian round trip" {
    ~data: [8 x i8] = zeroinitializer
    ~w = @writer.from_raw(&addr(~data[0]), &countof(~data))
    &try @writer.be16(~w, 258)
    &try icmp eq i8 ~data[0], 1
    ~r = @reader.from_raw(&addr(~data[0]), ~w/pos)
    %n = &try @reader.be16(~r)
    &try icmp eq i16 %n, 258
    &try(none) @reader.be16(~r)
    &try icmp eq i64 &(@reader.remaining(~r)), 0
}
```

Give the writer the capacity and the reader the number of bytes actually written. [Run](#with-llvm-bindings) · [Details](README.md#writing-into-a-fixed-buffer) · [Source](lib/writer.xlls)

### Load at an unaligned offset

```llvm
&import <lib:endian> { @store.le32, @load.le32 }

&test "skip the tag byte" {
    ~data: [5 x i8] = zeroinitializer
    %p = &addr(~data[1])
    @store.le32(%p, 42)
    &try icmp eq i32 &(@load.le32(%p)), 42
}
```

These operations assume four accessible bytes here. Use a reader for untrusted lengths. [Run](#with-llvm-bindings) · [Details](README.md#unchecked-byte-access) · [Source](lib/endian.xlls)

### Hash separate pieces

```llvm
&import <lib:hashing/sha256> { %Sha256, @sha256 }
&import <lib:hashing/digest> { @digest.parts }
&import <lib:slice> { %Bytes, @slice.from }
&import <lib:bytes> { @bytes.equal }

&test "two pieces match one input" {
    ~state: %Sha256
    ~parts: [2 x %Bytes] = zeroinitializer
    ~parts[0] = &"a"
    ~parts[1] = &"bc"
    %parts = @slice.from<&const %Bytes>(&addr(~parts[0]), 2)
    %digest = @digest.parts(~state, %parts)
    ~out: [32 x i8] = zeroinitializer
    @sha256(&"abc", ~out)
    &try @bytes.equal(%digest/data, %digest/len, &addr(~out[0]), 32)
}
```

The result borrows the state. Copy it before reusing that state. [Run](#with-llvm-bindings) · [Details](README.md#streaming-digests) · [Source](lib/hashing/digest.xlls)

To try another digest, change the module, state, function and output size together.

| Module under `lib:hashing/` | State | Function | Bytes |
|---|---|---|---:|
| `sha256` | `%Sha256` | `@sha256` | 32 |
| `sha512` | `%Sha512` | `@sha512` | 64 |
| `blake2b` | `%Blake2b256` | `@blake2b.256` | 32 |
| `blake3` | `%Blake3` | `@blake3` | 32 |
| `keccak` | `%Keccak256` | `@keccak.256` | 32 |

## With libc bindings

```sh
xllc test demo.xlls -I lib=lib -I ../xllc-bindings/bindings/libc
```

### Format into a buffer

```llvm
&import <lib:buffer> { %Buffer, @buffer.reset, @buffer.append_decimal, @buffer.view }
&import <lib:fmt> { @fmt.write1, &Fmt::Ok }
&import <lib:str> { @str.equal }

&test "build a label" {
    ~out: %Buffer = zeroinitializer
    &defer @buffer.reset(~out)
    %status = @fmt.write1(~out, &"{}=", &"id")
    &try icmp eq i32 %status, &Fmt::Ok
    &try @buffer.append_decimal(~out, 42)
    &try @str.equal(@buffer.view(~out), &"id=42")
}
```

Take a fresh view after appending. Growth can move the backing bytes. [Run](#with-libc-bindings) · [Details](README.md#formatting-borrowed-bytes) · [Source](lib/fmt.xlls)

### Allocate typed storage

```llvm
&import <lib:memory/heap> { @heap.zero, @heap.release }

&test "zero four words" {
    ~words: ptr(i32) = null
    &try @heap.zero(~words, 4)
    &defer @heap.release(~words)
    &try icmp eq i32 ~words[3], 0
}
```

[Run](#with-libc-bindings) · [Details](README.md#typed-heap-storage) · [Source](lib/memory/heap.xlls)

### Grow an array

```llvm
&import <lib:array> { %Array, @array.reserve }
&import <lib:memory/heap> { @heap.release }

&test "append one item" {
    ~a: %Array(i32) = zeroinitializer
    &defer @heap.release(~a/data)
    &try @array.reserve(~a/data, ~a/cap, ~a/len, 1)
    ~a/data[~a/len] = 42
    ~a/len = add i64 ~a/len, 1
    &try icmp eq i32 ~a/data[0], 42
}
```

Reserve room for extra elements. Increase the length only after writing them. [Run](#with-libc-bindings) · [Details](README.md#growable-arrays) · [Source](lib/array.xlls)

### Allocate in an arena

```llvm
&import <lib:memory/arena> { %Arena, @arena.create, @arena.destroy }

&test "allocate a word" {
    ~arena: %Arena = zeroinitializer
    &defer @arena.destroy(~arena)
    %p = @arena.create<i32>(~arena)
    &try icmp ne ptr %p, null
    %p[] = 42
    &try icmp eq i32 %p[], 42
}
```

[Run](#with-libc-bindings) · [Details](README.md#arena-allocation) · [Source](lib/memory/arena.xlls)

### Insert a unique key

```llvm
&import <lib:collections/set> { %Set, @set.insert, @set.destroy }
&import <lib:key> { %Key }
&import <lib:integer> { @i32.hash, @i32.equal }
&impl %Key for i32 { hash = @i32.hash, equal = @i32.equal }

&test "ignore a duplicate" {
    ~set: %Set(i32) = zeroinitializer
    &defer @set.destroy(~set)
    ~key: i32 = 7
    %added = &try ~set.insert(~key)
    %again = &try ~set.insert(~key)
    &try %added
    &try !%again
}
```

A successful insert returns false for a duplicate. Allocation failure propagates through `&try`. [Run](#with-libc-bindings) · [Details](README.md#insertion-ordered-set) · [Source](lib/collections/set.xlls)

### Look up a value

```llvm
&import <lib:collections/map> { %Map, @map.put, @map.get, @map.destroy }
&import <lib:key> { %Key }
&import <lib:integer> { @i32.hash, @i32.equal }
&impl %Key for i32 { hash = @i32.hash, equal = @i32.equal }

&test "zero is a value" {
    ~map: %Map(i32, i64) = zeroinitializer
    &defer @map.destroy(~map)
    ~key: i32 = 7
    %added = &try ~map.put(~key, 0)
    &try %added
    %value = &try ~map.get(~key)
    &try icmp eq i64 %value, 0
    ~key = 8
    &try(none) ~map.get(~key)
}
```

[Run](#with-libc-bindings) · [Details](README.md#insertion-ordered-maps) · [Source](lib/collections/map.xlls)

### Assign a string an ID

```llvm
&import <lib:collections/string_set> { %StringSet, @string_set.insert, @string_set.destroy }

&test "repeat a name" {
    ~names: %StringSet = zeroinitializer
    &defer @string_set.destroy(~names)
    %first = @string_set.insert(~names, &"red")
    &try icmp eq i64 %first, 0
    &try icmp eq i64 &(@string_set.insert(~names, &"red")), %first
}
```

Insert borrows the key bytes and returns −1 on allocation failure. Use `@string_set.intern` with an arena to copy temporary keys. [Run](#with-libc-bindings) · [Details](README.md#ordered-string-set) · [Source](lib/collections/string_set.xlls)

### Index borrowed names

```llvm
&import <lib:collections/index> { %Index, @index.insert, @index.find, @index.destroy }

&test "choose an ID" {
    ~index: %Index = zeroinitializer
    &defer @index.destroy(~index)
    ~previous: i64 = -1
    &try @index.insert(~index, &"blue", 42, ~previous)
    &try icmp eq i64 &(@index.find(~index, &"blue")), 42
    &try icmp eq i64 &(@index.find(~index, &"red")), -1
}
```

Keep the key bytes alive and unchanged until you destroy the index. [Run](#with-libc-bindings) · [Details](README.md#borrowed-string-index) · [Source](lib/collections/index.xlls)

### Write JSON

```llvm
&import <lib:encoding/json> {
    %Json, @json.object, @json.field.unsigned, @json.end_object,
    @json.finish, @json.destroy
}
&import <lib:buffer> { @buffer.view }
&import <lib:str> { @str.equal }

&test "write one field" {
    ~out: %Json = zeroinitializer
    &defer @json.destroy(~out)
    &try @json.object(~out)
    &try @json.field.unsigned(~out, &"id", 42)
    &try @json.end_object(~out)
    &try @json.finish(~out)
    &try @str.equal(@buffer.view(~out/buffer), &"{\22id\22:42}\0A")
}
```

Finish appends a newline. Discard the writer after any failure. [Run](#with-libc-bindings) · [Details](README.md#json-writer) · [Source](lib/encoding/json.xlls)

## With both bindings

```sh
xllc test demo.xlls -I lib=lib -I ../xllc-bindings/bindings/libc -I llvm=../xllc-bindings/bindings/llvm
```

### Read a JSON string

```llvm
&import <lib:encoding/json_reader> {
    %JsonToken, @json.reader, @json.next, @json.read.finish, &JsonKind::String
}
&import <lib:buffer> { %Buffer, @buffer.reset }
&import <lib:str> { @str.equal }

&test "decode an escape" {
    ~r = @json.reader(&"\22a\5Cnb\22")
    ~scratch: %Buffer = zeroinitializer
    &defer @buffer.reset(~scratch)
    ~t: %JsonToken
    &try @json.next(~r, ~scratch, ~t)
    &try icmp eq i32 ~t/kind, &JsonKind::String
    &try @str.equal(~t/text, &"a\0Ab")
    &try @json.read.finish(~r)
}
```

Consume decoded bytes before reusing scratch. Finish checks the remaining input. [Run](#with-both-bindings) · [Details](README.md#json-token-reader) · [Source](lib/encoding/json_reader.xlls)

## Further examples

- [Integer key lookup](README.md#looking-up-integer-keys) and the [shared hash index](README.md#shared-hash-index)
- [XLLC language cheat sheet](https://github.com/jacogr/xllc/blob/master/CHEATSHEET.md)
