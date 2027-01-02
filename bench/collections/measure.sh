#!/bin/bash
# Copyright (c) 2026, 2027 xllc contributors
# SPDX-License-Identifier: MIT OR Apache-2.0

set -eo pipefail
out=build/bench/collections
src=bench/collections
mkdir -p "$out"
export PATH="$LLVM_BIN:$PATH"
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
"$XLLC" build --no-config "$src/batch.xlls" -I "${BINDINGS_DIR:?set BINDINGS_DIR to libc bindings}" -O3 "${opts[@]}" -o "$out/batch.o"
clang -O3 "${extra[@]}" "$src/cases.c" "$out/batch.o" -o "$out/run"
{
	python3 "$src/measure.py" "$out/run"
	echo
	echo "Host $cpu ($(uname -sm)). $("$XLLC" --version) -O3 ${opts[*]}. $(clang --version | head -1)."
	echo
} | tee "$out/summary.md"
