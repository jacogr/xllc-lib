# Copyright (c) 2026 xllc contributors
# SPDX-License-Identifier: MIT OR Apache-2.0

"""Vary only link placement of the unmodified benchmark bridge."""
from pathlib import Path
import re
import statistics
import subprocess
import sys

out = Path(sys.argv[1])
rust = Path(sys.argv[2])
exe = out / "compare"
src = Path(__file__).parent
sizes = (0, 1, 8, 16, 32, 64, 1024)
message = b"foobar" + bytes(i % 256 for i in range(65536 - 6))
payload = bytearray(message)
for n in sizes:
    h = 14695981039346656037
    for byte in message[:n]:
        h = (h ^ byte) * 1099511628211 % (1 << 64)
    payload.extend(h.to_bytes(8, "little"))


def dump(binary, symbol, show=True):
    asm = subprocess.check_output(["llvm-objdump", "-d", "--disassemble-symbols=" + symbol,
                                   binary], text=True)
    words = re.findall(r"^\s*([0-9a-f]+):\s+([0-9a-f]{8})\s", asm, re.M)
    if not words:
        raise ValueError(symbol)
    if show:
        print(asm)
    return int(words[0][0], 16), [w for _, w in words]


x, code = dump(exe, "xllc_direct")
c, ccode = dump(exe, "c_direct")
r, rcode = dump(rust, "rust_direct")
dump(exe, "fnv1a64")
dump(exe, "xllc_stream")
dump(exe, "c_stream")
dump(rust, "rust_stream")
print("ENTRY", x % 64, c % 64, r % 64, "same C/Rust", code == ccode, code == rcode)
driver = subprocess.check_output(["llvm-objdump", "-d", "--no-show-raw-insn", exe], text=True)
for window in re.findall(r"(?:.*\n){4}.*\bblr\s+x\d+.*\n(?:.*\n){4}", driver):
    print("CALL", window)


def measure(program, tag):
    xp, xwords = dump(program, "xllc_direct", False)
    cp, cwords = dump(program, "c_direct", False)
    assert xwords == code and cwords == ccode
    raw = subprocess.check_output([program, rust, *map(str, sizes)], input=payload)
    (out / f"layout-{tag}.txt").write_bytes(raw)
    samples = {(n, offset): [] for n in sizes for offset in range(2)}
    for line in raw.splitlines():
        n, offset, rnd, count, a, b, d, *stream = map(int, line.split())
        rows = samples[n, offset]
        assert rnd == len(rows) + 1 and len(stream) == 3
        rows.append((a/count, b/count, d/count, a/b, a/d, (a-b)/count, (a-d)/count))
    for (n, offset), rows in samples.items():
        assert len(rows) == 24
        print("LAYOUT", tag, xp % 64, cp % 64, r % 64, n, offset,
              *(f"{statistics.median(v):.5f}" for v in zip(*rows)))


measure(exe, "original")
pad = out / "layout.s"
program = out / "placed"
# Complementary positions alternate. The driver precedes the padding.
for i in range(16):
    shift = (i * 28) % 64
    pad.write_text(f'.text\n.balign 64\n.space {shift}\n.section .note.GNU-stack,"",%progbits\n')
    subprocess.run(["clang", "-O3", src / "compare.c", pad, out / "bridge.o", "-ldl",
                    "-o", program], check=True)
    measure(program, shift)
measure(exe, "repeat")
