<!--
Copyright (c) 2026 xllc contributors
SPDX-License-Identifier: MIT OR Apache-2.0
-->

# xllc-lib

Optional source libraries for [xllc](https://github.com/jacogr/xllc).
The compiler can bootstrap without this repository.

## Unchecked byte access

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

## Run the fixtures

Install a [published xllc nightly](https://github.com/jacogr/xllc/releases/tag/nightly)
and a native LLVM toolchain with Clang. Run `make test` with `xllc` on
`PATH`, or point Make at a local executable and LLVM tools directory.

```sh
make test XLLC=/path/to/bin/xllc LLVM_BIN=/path/to/llvm/bin
```

On macOS, set `export SDKROOT="$(xcrun --show-sdk-path)"` if Clang needs
the SDK path. Make prints the compiler version, builds each `tests/*.xlls`
as a native executable, runs it and compares stdout with the matching
`.stdout` file. Only the two license lines are skipped in the expected
file. Executables, actual output and comparison files stay in `build/`.

The endian fixture checks loads against fixed bytes and stores against
independent byte vectors at offset one. `lib/smoke.xlls` is a test
provider with no supported API.

CI reads the nightly version pointer once per run. Linux x86-64, Linux
arm64 and macOS arm64 jobs download the matching archives, verify SHA-256
before extraction and check the reported version before testing.

## Planned modules

- `slice` and `str` will describe borrowed ranges of elements and text.
- `read` and `write` will check slice bounds before using `endian`.
- `reader` and `writer` will track a position across sequential operations.

## License

Choose either [MIT](LICENSE-MIT) or [Apache-2.0](LICENSE-APACHE).
