#!/bin/bash
# Copyright (c) 2026 xllc contributors
# SPDX-License-Identifier: MIT OR Apache-2.0

set -eo pipefail
out=build/bench/blake3
src=bench/blake3
mkdir -p "$out"
export PATH="$LLVM_BIN:$PATH"
opts=()
extra=()
unset CARGO_ENCODED_RUSTFLAGS
export RUSTFLAGS=""
suffix=so
if [[ $(uname -s) == Darwin ]]; then
	suffix=dylib
	extra+=(-isysroot "$SDKROOT")
	cpu=$(sysctl -n machdep.cpu.brand_string 2>/dev/null || uname -m)
else
	cpu=$(LC_ALL=C lscpu | sed -n 's/^Model name: *//p')
fi
if [[ $(uname -m) == x86_64 ]]; then
	opts+=(--clang-arg=-march=x86-64-v3 --clang-arg=-mtune=generic)
	extra+=(-march=x86-64-v3 -mtune=generic)
	RUSTFLAGS="-C target-cpu=x86-64-v3"
fi
cargo build --manifest-path "$src/Cargo.toml" --target-dir "$out" --release --locked
# Both upstream implementations come from the same locked crate.
c=$(cargo metadata --manifest-path "$src/Cargo.toml" --format-version 1 --offline --locked |
	python3 -c 'import json, pathlib, sys
p, = [pkg for pkg in json.load(sys.stdin)["packages"] if pkg["name"] == "blake3"]
print(pathlib.Path(p["manifest_path"]).parent / "c")')
case $(uname -m) in
	x86_64) simd=("$c"/blake3_{sse2,sse41,avx2,avx512}_x86-64_unix.S) ;;
	arm64|aarch64) simd=("$c/blake3_neon.c") ;;
	*) simd=() ;;
esac
"$XLLC" build --no-config "$src/bridge.xlls" -I "llvm=$LLVM_BINDINGS_DIR" -O3 "${opts[@]}" -o "$out/bridge.o"
"$XLLC" build --no-config lib/hashing/blake3.xlls -I "llvm=$LLVM_BINDINGS_DIR" -O3 "${opts[@]}" -o "$out/blake3.o"
clang -O3 "${extra[@]}" -I"$c" "$src/compare.c" "$out/bridge.o" "$c"/blake3{,_dispatch,_portable}.c \
	"${simd[@]}" -ldl -o "$out/compare"
{
	python3 "$src/measure.py" "$out" "$out/release/libxllc_bench_blake3.$suffix"
	echo
	echo "Host $cpu ($(uname -sm)). $("$XLLC" --version) -O3 ${opts[*]}. $(clang --version | head -1)."
	echo "$(rustc --version) --release $RUSTFLAGS. BLAKE3 Rust and C 1.8.2."
	echo
	echo '~~~'
	llvm-size "$out/blake3.o" "$out/bridge.o"
	echo '~~~'
	echo
} | tee "$out/summary.md"

# Trial only. Keep the candidate measurements separate from the benchmark.
python3 -u "$src/trial.py" | tee "$out/trial.log"
