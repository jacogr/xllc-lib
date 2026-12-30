#!/bin/bash
# Copyright (c) 2026 xllc contributors
# SPDX-License-Identifier: MIT OR Apache-2.0
set -eo pipefail
export PATH="$LLVM_BIN:$PATH"
opts=()
extra=()
if [[ "$(uname -s)" == Darwin ]];then
  prefix=$(brew --prefix openssl@3)
  extra+=(-I"$prefix/include" -L"$prefix/lib" -isysroot "$SDKROOT" -framework Security -framework CoreFoundation)
  opts+=(-isysroot "$SDKROOT")
  sysctl -n machdep.cpu.brand_string || :
else
  lscpu | sed -n "1,23p"
  if [[ "$(uname -m)" == x86_64 ]];then
    opts+=(-march=x86-64-v3 -mtune=generic)
  fi
fi
cargo build --manifest-path trial/Cargo.toml --release --locked
clang -O3 "${extra[@]}" trial/compare.c trial/openssl.c trial/target/release/libragnarox_ed25519_oracle.a -lcrypto -ldl -lpthread -lm -o build/compare
for mode in vector scalar;do
 args=()
 if [[ $mode == vector ]];then args+=(-Dxllc_ed25519_vector);fi
 "$XLLC" expand --no-config trial/bridge.xlls -I llvm="$LLVM_BINDINGS_DIR" "${args[@]}" -o build/$mode.ll
done
# Isolate code generation choices on the same host and benchmark process.
for variant in vector scalar inline square double fused sfield sfold; do
 src=vector
 case $variant in
 vector) re=NONE;;
 scalar) src=scalar; re=NONE;;
 inline) re='(square4|mul4|mixed4|double4)';;
 square) re='(square4|mul4)';;
 double) re='(double4|mixed4|square4)';;
 fused) re='(square4|mul4|mixed4|double4|carry4|weak4|fe.mul|fe.square|fe.add|fe.sub)';;
 sfield) src=scalar; re='(fe.mul|fe.square|fe.add|fe.sub|double|mixed|extend|window.project)';;
 sfold) src=scalar; re='(fe.add|fe.sub|double|mixed|extend|window.project)';;
 esac
 sed -E "/^define .*@ed25519\\.$re\\(/s/\\) \\{/\\) alwaysinline {/" build/$src.ll > build/$variant-opt.ll
 clang -O3 -fPIC -shared "${opts[@]}" build/$variant-opt.ll -o build/$variant.so
done
build/compare build/{vector,scalar,inline,square,double,fused,sfield,sfold}.so >build/times.txt
python3 trial/summary.py
