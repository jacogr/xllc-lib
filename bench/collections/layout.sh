#!/bin/bash
# Copyright (c) 2026, 2027 xllc contributors
# SPDX-License-Identifier: MIT OR Apache-2.0
set -eo pipefail
export PATH="$LLVM_BIN:$PATH"
base=ecd2d3f739bcfd0996a61f621bb05eef1361218e
candidate=93b3a5dc9134542f6bd7b89c200cda84004f4ca7
out=build/layout
mkdir -p "$out"
opts=()
extra=()
if [[ $(uname -s) == Darwin ]]; then
	extra+=(-isysroot "$SDKROOT")
	cpu=$(sysctl -n machdep.cpu.brand_string 2>/dev/null || uname -m)
else
	cpu=$(LC_ALL=C lscpu | sed -n 's/^Model name: *//p')
fi
if [[ $(uname -m) == x86_64 ]]; then
	opts+=(--clang-arg=-march=x86-64-v3 --clang-arg=-mtune=generic)
	extra+=(-march=x86-64-v3 -mtune=generic)
fi
source bench/linux-arm64.sh
git cat-file -e "$candidate^{commit}" || git fetch origin "$candidate"
git diff --stat "$base" "$candidate" -- lib
git diff --exit-code "$base" -- bench/collections/{batch.xlls,cases.c,measure.py}
clang -O3 "${extra[@]}" -c bench/collections/cases.c -o "$out/cases.o"
for side in base candidate; do
	dir=$out/$side
	mkdir -p "$dir/bench/collections"
	git archive "${!side}" lib | tar -xf - -C "$dir"
	cp bench/collections/batch.xlls "$dir/bench/collections/"
	for variant in regular isolated; do
		src=$dir/bench/collections/batch.xlls
		if [[ $variant == isolated ]]; then
			python3 bench/collections/isolate.py "$src"
		fi
		obj=$dir/$variant.o
		"$XLLC" build --no-config "$src" -I "$BINDINGS_DIR" -O3 "${opts[@]}" -o "$obj"
		llvm-size "$obj"
		for pad in 0 16 32 48; do
			printf '.text\n.space %s\n' "$pad" | clang "${extra[@]}" -x assembler -c - -o "$out/pad.o"
			exe=$dir/$variant-$pad
			clang "${extra[@]}" "$out/cases.o" "$out/pad.o" "$obj" -o "$exe"
			echo "$exe"
			llvm-nm -n "$exe" | grep -E 'bench_strings|bench_lookup'
		done
	done
done
symbol=bench_lookup
if [[ $(uname -s) == Darwin ]]; then symbol=_bench_lookup; fi
for pad in 0 16 32 48; do
	for side in base candidate; do
		llvm-objdump -d --disassemble-symbols="$symbol" "$out/$side/isolated-$pad" | tail -n +3 > "$out/$side.asm"
		grep -q "<$symbol>:" "$out/$side.asm"
	done
	if cmp -s "$out/base.asm" "$out/candidate.asm"; then
		echo "Identical isolated disassembly at $pad"
	else
		echo "Different isolated disassembly at $pad"
		diff -u "$out/base.asm" "$out/candidate.asm" | head -40 || true
	fi
done
{
	echo "Matched $base / $candidate"
	echo "Host $cpu ($(uname -sm)). $("$XLLC" --version) -O3 ${opts[*]}. $(clang --version | head -1)."
	python3 -B bench/collections/paired.py "$out"
} | tee "$out/summary.md"
