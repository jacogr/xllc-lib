#!/bin/bash
# Copyright (c) 2026 xllc contributors
# SPDX-License-Identifier: MIT OR Apache-2.0

set -eo pipefail
out=build/bench/fnv1a64
src=bench/fnv1a64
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
"$XLLC" build --no-config "$src/bridge.xlls" -I "llvm=$LLVM_BINDINGS_DIR" -O3 "${opts[@]}" -o "$out/bridge.o"
"$XLLC" build --no-config lib/hashing/fnv1a.xlls -I "llvm=$LLVM_BINDINGS_DIR" -O3 "${opts[@]}" -o "$out/fnv1a64.o"
clang -O3 "${extra[@]}" "$src/compare.c" "$out/bridge.o" -ldl -o "$out/compare"
{
	python3 "$src/measure.py" "$out" "$out/release/libxllc_bench_fnv1a64.$suffix"
	echo
	echo "Host $cpu ($(uname -sm)). $("$XLLC" --version) -O3 ${opts[*]}. $(clang --version | head -1)."
	echo "$(rustc --version) --release $RUSTFLAGS. fnv 1.0.7 and local scalar C."
	echo
	echo '~~~'
	llvm-size "$out/fnv1a64.o" "$out/bridge.o"
	echo '~~~'
	echo
} | tee "$out/summary.md"

# Measurement only. Inspect the existing Linux ARM binaries before relinking.
if [[ $(uname -sm) == "Linux aarch64" ]]; then
	python3 -u "$src/layout.py" "$out" "$out/release/libxllc_bench_fnv1a64.$suffix"
fi
