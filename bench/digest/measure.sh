#!/bin/bash
# Copyright (c) 2026 xllc contributors
# SPDX-License-Identifier: MIT OR Apache-2.0

set -eo pipefail
name=$1
case "$name" in
	sha256|sha512) algorithm="-DSHA_BITS=${name#sha}"; reference="sha2 0.11.3" ;;
	keccak) algorithm="-DKECCAK"; reference="sha3 0.10.9" ;;
	*) exit 1 ;;
esac
out=build/bench/$name
src=bench/digest
mkdir -p "$out"
export PATH="$LLVM_BIN:$PATH"
opts=()
extra=()
unset CARGO_ENCODED_RUSTFLAGS
export RUSTFLAGS=""
if [[ $(uname -s) == Darwin ]]; then
	prefix=$(brew --prefix openssl@3)
	export PATH="$prefix/bin:$PATH"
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
source bench/linux-arm64.sh
cargo build --manifest-path "$src/Cargo.toml" --target-dir "$out" --release --locked
"$XLLC" build --no-config "$src/$name.xlls" -I "llvm=$LLVM_BINDINGS_DIR" -O3 "${opts[@]}" -o "$out/bridge.o"
"$XLLC" build --no-config "lib/hashing/$name.xlls" -I "llvm=$LLVM_BINDINGS_DIR" -O3 "${opts[@]}" -o "$out/$name.o"
clang -O3 "$algorithm" "${extra[@]}" "$src/compare.c" "$out/bridge.o" "$out/release/libxllc_bench_digest.a" -lcrypto -ldl -lpthread -lm -o "$out/compare"
{
	python3 "$src/measure.py" "$out" "$name"
	echo
	echo "Host $cpu ($(uname -sm)). $("$XLLC" --version) -O3 ${opts[*]}. $(clang --version | head -1)."
	echo "$(rustc --version) --release $RUSTFLAGS. RustCrypto $reference."
	echo
	echo '~~~'
	llvm-size "$out/$name.o" "$out/bridge.o"
	echo '~~~'
	echo
} | tee "$out/summary.md"
