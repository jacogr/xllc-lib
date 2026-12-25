<!--
Copyright (c) 2026 xllc contributors
SPDX-License-Identifier: MIT OR Apache-2.0
-->

# xllc-lib

Optional source libraries for [xllc](https://github.com/jacogr/xllc).
The compiler can bootstrap without this repository. This first revision
only tests a file import and native execution. The smoke provider in
`lib/smoke.xlls` is a fixture with no supported API.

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

The smoke consumer selects one symbol from a file relative to the consumer.

```llvm
&import "../lib/smoke.xlls" { @smoke.message }
```

CI reads the nightly version pointer once per run. Linux x86-64, Linux
arm64 and macOS arm64 jobs download the matching archives, verify SHA-256
before extraction and check the reported version before testing.

## Planned modules

- `slice` and `str` will describe borrowed ranges of elements and text.
- `endian`, `read` and `write` will handle byte order and values at offsets
  in byte slices.
- `reader` and `writer` will track a position across sequential operations.

## License

Choose either [MIT](LICENSE-MIT) or [Apache-2.0](LICENSE-APACHE).
