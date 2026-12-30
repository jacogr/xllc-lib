#!/bin/bash
# Copyright (c) 2026 xllc contributors
# SPDX-License-Identifier: MIT OR Apache-2.0

# Draft-only Linux experiment. The normal Bench and verification jobs stay intact.
set -euo pipefail
[[ $(uname -sm) == 'Linux x86_64' ]]
export PATH="$LLVM_BIN:$PATH"
out=build/epyc
src=bench/ed25519
python3 bench/epyc/prepare.py
lscpu | grep -E '^Model name:|^CPU family:|^Model:|^Stepping:|^Hypervisor vendor:'
"$XLLC" --version
clang --version
rustc -Vv
cargo --version
cargo build --manifest-path "$src/Cargo.toml" --target-dir "$out" --release --locked
opts=(-I "llvm=$LLVM_BINDINGS_DIR" -O3 --clang-arg=-march=x86-64-v3 --clang-arg=-mtune=generic)
echo "xllc build --no-config ${opts[*]}"
for mode in baseline candidate; do
    root=.
    if [[ $mode == candidate ]]; then root=$out; fi
    obj="$out/$mode.o"
    "$XLLC" build --no-config "$root/$src/bridge.xlls" "${opts[@]}" -o "$obj"
    echo "$mode"
    llvm-size "$obj"
    llvm-nm --print-size --radix=d "$obj" | grep -E 'ed25519\.(point.joint|mixed4|double4)$'
    llvm-objdump -dr --no-show-raw-insn "$obj" > "$out/$mode.asm"
    awk '/<ed25519.point.joint>:/ {p=1; next} /^$/ {p=0}
        p && /vpmul(u)?dq/ {mul++}
        p && /\(%rsp/ {stack++}
        p && /ed25519.mixed4/ {print}
        END {print "joint packed widening products", mul+0, "rsp references", stack+0}' "$out/$mode.asm"
    # Localize all library symbols so the two objects cannot share implementations.
    llvm-objcopy --keep-global-symbol=xllc_verify "$obj" "$out/$mode.local.o"
done
llvm-objcopy --redefine-sym=xllc_verify=candidate_verify "$out/candidate.local.o" "$out/renamed.o"
# Check the stock three-engine layout on this exact host too. Moving the
# Rust archive when adding another verifier can change the reference time.
link() {
    local program=$1
    shift
    clang -O3 "$@" "$out/release/libxllc_bench_zebra.a" -lcrypto -ldl -lpthread -lm -o "$out/$program"
    echo "layout $program"
    llvm-nm -n "$out/$program" | grep -E ' (xllc_verify|candidate_verify|zebra_verify|ed25519.point.joint)$'
    "$out/$program" | tee "$out/$program.txt"
}
# Keep each process on the same allowed logical CPU through the controls.
cpu=$(python3 -c 'import os; print(min(os.sched_getaffinity(0)))')
taskset -pc "$cpu" "$$"
echo 'bytes round baseline zebra openssl (us/call)'
link stock "$src/compare.c" "$src/openssl.c" "$out/baseline.o"
echo 'bytes round baseline zebra openssl candidate (us/call)'
link paired "$out/paired.c" "$src/openssl.c" "$out/baseline.local.o" "$out/renamed.o"
link reversed "$out/paired.c" "$src/openssl.c" "$out/renamed.o" "$out/baseline.local.o"
# Same implementation twice at different addresses to estimate placement noise.
llvm-objcopy --redefine-sym=xllc_verify=candidate_verify "$out/baseline.local.o" "$out/twin.o"
link identical "$out/paired.c" "$src/openssl.c" "$out/baseline.local.o" "$out/twin.o"
for opt in 0 3; do
    "$XLLC" test "$out/tests/crypto" -I "llvm=$LLVM_BINDINGS_DIR" -O"$opt"
done
