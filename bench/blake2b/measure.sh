#!/bin/bash
# Copyright (c) 2026 xllc contributors
# SPDX-License-Identifier: MIT OR Apache-2.0

set -eo pipefail
out=build/bench/blake2b
src=bench/blake2b
old=3069481ff727341e722f4638368a6491e8f9cf62
mkdir -p "$out/original"
git archive "$old" lib | tar -x -C "$out/original"
export PATH="$LLVM_BIN:$PATH"
opts=(--clang-arg=-fPIC)
link=(-shared)
export RUSTFLAGS="-L native=$(pkg-config --variable=libdir libsodium)"
unset CARGO_ENCODED_RUSTFLAGS
if [[ $(uname -s) == Darwin ]]; then
	link=(-dynamiclib -isysroot "$SDKROOT")
	cpu=$(sysctl -n machdep.cpu.brand_string 2>/dev/null || uname -m)
else
	cpu=$(LC_ALL=C lscpu | sed -n 's/^Model name: *//p')
	if [[ $(uname -m) == x86_64 ]]; then
		opts+=(--clang-arg=-march=x86-64-v3 --clang-arg=-mtune=generic)
		RUSTFLAGS+=" -C target-cpu=x86-64-v3"
	fi
fi

build_bridge() {
	"$XLLC" build --no-config "$src/$1.xlls" -I "lib=$2" -I "llvm=$LLVM_BINDINGS_DIR" -O3 "${opts[@]}" -o "$out/$3.o"
	clang "${link[@]}" "$out/$3.o" -o "$out/$3.so"
}
build_bridge direct "$PWD/$out/original/lib" old
build_bridge bridge "$PWD/lib" current
python3 "$src/trial.py" "$out"
for variant in shared loop forced; do
	build_bridge bridge "$PWD/$out/$variant/lib" "$variant"
done
cargo build --manifest-path "$src/Cargo.toml" --target-dir "$out" --release --locked
{
	python3 "$src/measure.py" "$out"
	echo
	echo "Host $cpu ($(uname -sm)). $("$XLLC" --version) -O3 ${opts[*]}. $(clang --version | head -1)."
	echo "$(rustc --version) --release $RUSTFLAGS. blake2b_simd 1.0.5. libsodium $(pkg-config --modversion libsodium)."
	echo
	echo '~~~'
	llvm-size "$out/"{old,current,shared,loop,forced}.o
	echo '~~~'
	echo
} | tee "$out/summary.md"

# Keep code generation evidence in the job log, outside the Markdown tables.
for name in old current shared loop forced; do
	echo "::group::Generated code $name"
	llvm-objdump -dr --no-show-raw-insn "$out/$name.o" > "$out/$name.asm"
	awk '/^[[:xdigit:]]+ <.*>:/ { print; next }
	     /[[:space:]](callq?|bl|memcpy|memset|cmp[qwl]?|b.hi|ja|jbe)[[:space:]]|R_X86_64_PLT32|R_AARCH64_CALL26/ { print }' "$out/$name.asm"
	echo "::endgroup::"
done
