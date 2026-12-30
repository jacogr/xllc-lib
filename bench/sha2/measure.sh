#!/bin/bash
# Copyright (c) 2026 xllc contributors
# SPDX-License-Identifier: MIT OR Apache-2.0

set -eo pipefail
bits=$1
case "$bits" in 256|512) ;; *) exit 1 ;; esac
out=build/bench/sha$bits
src=bench/sha2
mkdir -p "$out"
export PATH="$LLVM_BIN:$PATH"
opts=()
extra=()
unset CARGO_ENCODED_RUSTFLAGS
export RUSTFLAGS=""
if [[ $(uname -s) == Darwin ]]; then
	prefix=$(brew --prefix openssl@3)
	extra+=(-I"$prefix/include" -L"$prefix/lib" -isysroot "$SDKROOT" -framework Security -framework CoreFoundation)
	cpu=$(sysctl -n machdep.cpu.brand_string 2>/dev/null || uname -m)
else
	cpu=$(LC_ALL=C lscpu | sed -n 's/^Model name: *//p')
	if [[ $(uname -m) == x86_64 ]]; then
		opts+=(--clang-arg=-march=x86-64-v3 --clang-arg=-mtune=generic)
		extra+=(-march=x86-64-v3 -mtune=generic)
		RUSTFLAGS="-C target-cpu=x86-64-v3"
	fi
fi
cargo build --manifest-path "$src/Cargo.toml" --target-dir "$out" --release --locked
"$XLLC" build --no-config "$src/sha$bits.xlls" -I "llvm=$LLVM_BINDINGS_DIR" -O3 "${opts[@]}" -o "$out/bridge.o"
"$XLLC" build --no-config "lib/hashing/sha$bits.xlls" -I "llvm=$LLVM_BINDINGS_DIR" -O3 "${opts[@]}" -o "$out/sha$bits.o"
clang -O3 -DSHA_BITS="$bits" "${extra[@]}" "$src/compare.c" "$out/bridge.o" "$out/release/libxllc_bench_sha2.a" -lcrypto -ldl -lpthread -lm -o "$out/compare"
{
	python3 "$src/measure.py" "$out" "$bits"
	echo
	echo "Host $cpu ($(uname -sm)). $("$XLLC" --version) -O3 ${opts[*]}. $(clang --version | head -1)."
	echo "$(rustc --version) --release $RUSTFLAGS. RustCrypto sha2 0.11.3."
	echo
	echo '~~~'
	llvm-size "$out/sha$bits.o" "$out/bridge.o"
	echo '~~~'
	echo
} | tee "$out/summary.md"

# Trial only. Keep the paired compression variants out of the regular report.
if [[ $bits == 256 ]]; then
	python3 -u "$src/trial256.py" | tee "$out/trial.log"
fi
