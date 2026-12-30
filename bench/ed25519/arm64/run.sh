#!/bin/bash
# Copyright (c) 2026 xllc contributors
# SPDX-License-Identifier: MIT OR Apache-2.0

# Run from the repository root with the usual Bench environment.
set -euo pipefail
export PATH="$LLVM_BIN:$PATH"
out=build/bench/arm64
src=bench/ed25519
mkdir -p "$out"
python3 "$src/arm64/pair.py"
extra=()
if [[ "$(uname -s)" == Darwin ]]; then
	prefix=$(brew --prefix openssl@3)
	extra+=(-I"$prefix/include" -L"$prefix/lib" -isysroot "$SDKROOT" -framework Security -framework CoreFoundation)
	sysctl -n machdep.cpu.brand_string
else
	lscpu
fi
"$XLLC" --version
clang --version
rustc --version
cargo build --manifest-path "$src/Cargo.toml" --target-dir "$out" --release --locked
for mode in scalar vector pair; do
	bridge="$src/bridge.xlls"
	flag=vector
	case "$mode" in
		scalar) flag=scalar ;;
		pair) bridge="build/arm64/$bridge" ;;
	esac
	echo "=== $mode -O3 -Dxllc_ed25519_$flag ==="
	"$XLLC" build --no-config "$bridge" -I "llvm=$LLVM_BINDINGS_DIR" -O3 "-Dxllc_ed25519_$flag" -o "$out/$mode.o"
	llvm-size -A "$out/$mode.o"
	llvm-objdump -d --no-show-raw-insn "$out/$mode.o" > "$out/$mode.asm"
	awk '/<.*>:$/{fn=$2} /umlal|umull/{wide[fn]++} /\[sp/{stack[fn]++} END{for(f in stack)if(f~/point.joint|mul[24]|square[24]|accumulate|double4|mixed4/)print f, "widen",wide[f]+0,"sp",stack[f]}' "$out/$mode.asm"
	grep -Em 3 "umull|umlal" "$out/$mode.asm" || true
	clang -O3 "${extra[@]}" "$src/compare.c" "$src/openssl.c" "$out/$mode.o" "$out/release/libxllc_bench_zebra.a" -lcrypto -ldl -lpthread -lm -o "$out/$mode"
done
# Use the full existing workload, including its warmup and every permutation.
for mode in scalar vector pair; do
	echo "=== $mode timings ==="
	"$out/$mode" | tee "$out/$mode.txt"
	python3 "$src/summary.py" < "$out/$mode.txt"
done
