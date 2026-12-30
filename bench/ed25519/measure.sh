#!/bin/bash
# Copyright (c) 2026 xllc contributors
# SPDX-License-Identifier: MIT OR Apache-2.0

# Run from the repository root. Cargo and OpenSSL are benchmark-only dependencies.
set -eo pipefail
out=build/bench/ed25519
src=bench/ed25519
mkdir -p "$out"
export PATH="$LLVM_BIN:$PATH"
opts=()
extra=()
if [[ "$(uname -s)" == Darwin ]]; then
	# Homebrew provides the same OpenSSL API as the Linux runner.
	prefix=$(brew --prefix openssl@3)
	extra+=(-I"$prefix/include" -L"$prefix/lib" -isysroot "$SDKROOT" -framework Security -framework CoreFoundation)
	cpu=$(sysctl -n machdep.cpu.brand_string || uname -m)
else
	# Keep the deployed x86 baseline independent of runner model.
	cpu=$(LC_ALL=C lscpu | sed -n 's/^Model name: *//p')
	if [[ "$(uname -m)" == x86_64 ]]; then
		opts+=(--clang-arg=-march=x86-64-v3 --clang-arg=-mtune=generic)
	fi
fi
if [[ $(uname -s) == Linux && $(uname -m) == aarch64 ]]; then
	unset CARGO_ENCODED_RUSTFLAGS RUSTFLAGS
fi
source bench/linux-arm64.sh
cargo build --manifest-path "$src/Cargo.toml" --target-dir "$out" --release --locked
"$XLLC" build --no-config "$src/bridge.xlls" -I "llvm=$LLVM_BINDINGS_DIR" -O3 "${opts[@]}" -o "$out/verify.o"
clang -O3 "${extra[@]}" "$src/compare.c" "$src/openssl.c" "$out/verify.o" "$out/release/libxllc_bench_zebra.a" -lcrypto -ldl -lpthread -lm -o "$out/compare"
"$out/compare" | tee "$out/rounds.txt"
{
	python3 "$src/summary.py" < "$out/rounds.txt"
	echo
	echo "Host $cpu. $("$XLLC" --version) -O3 ${opts[*]}. $(clang --version | head -1). $(rustc --version)."
} | tee "$out/summary.md"
