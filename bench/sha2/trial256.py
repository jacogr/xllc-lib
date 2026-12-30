# Copyright (c) 2026 xllc contributors
# SPDX-License-Identifier: MIT OR Apache-2.0

"""Build isolated comparison libraries and summarize matched compression trials."""
import hashlib
import os
from pathlib import Path
import platform
import re
import shutil
import statistics
import subprocess

out = Path("build/sha256trial")
out.mkdir(parents=True, exist_ok=True)
src = Path("bench/sha2")
clang = ["clang", "-O3"]
flags = ["--clang-arg=-fPIC"]
link = ["-shared"]
if platform.system() == "Darwin":
    clang.extend(["-isysroot", os.environ["SDKROOT"]])
    link = ["-dynamiclib"]
    extra = []
else:
    extra = ["-ldl"]
    if platform.machine() == "x86_64":
        flags.extend(["--clang-arg=-march=x86-64-v3", "--clang-arg=-mtune=generic"])


def variants(source):
    yield "current", source
    # Equivalent choice and majority expressions.
    boolean = source.replace("xor i32 &(and i32 ~e, ~f), &(and i32 &(xor i32 ~e, -1), ~g)",
                             "xor i32 ~g, &(and i32 ~e, &(xor i32 ~f, ~g))")
    boolean = boolean.replace("xor i32 &(and i32 ~a, ~b), &(and i32 &(xor i32 ~a, ~b), ~c)",
                              "or i32 &(and i32 ~a, ~b), &(and i32 &(or i32 ~a, ~b), ~c)")
    yield "boolean", boolean
    start = source.index("\t\t~w[0] = @sha256.expand")
    stop = source.index("\t\t~i = add i64 ~i, 16", start)
    lines = source[start:stop].splitlines(keepends=True)
    assert len(lines) == 48
    # Expand four words before the corresponding four rounds.
    grouped = []
    for i in range(0, 48, 12):
        grouped.extend(lines[i:i+12:3])
        grouped.extend(lines[i+j] for j in range(12) if j % 3)
    yield "grouped", source[:start] + "".join(grouped) + source[stop:]
    # Remove the three trips of the expansion loop, using constant K indices.
    body = source[start:stop]
    copies = []
    for base in (16, 32, 48):
        block = re.sub(r"%k(\d+)", lambda m: "%k" + str(int(m[1]) + base - 16), body)
        block = re.sub(r"&\(add i64 ~i, (\d+)\)", lambda m: str(base + int(m[1])), block)
        copies.append(block)
    yield "unrolled", source[:source.index("\t; Advance sixteen")] + "".join(copies) + source[source.index("\t~h[0] = add", stop):]


def build(name, source):
    root = out / name
    shutil.copytree("lib", root / "lib", dirs_exist_ok=True)
    (root / "lib/hashing/sha256.xlls").write_text(source)
    sizes = []
    for kind, file in [("module", "lib/hashing/sha256.xlls"), ("sha256", "bench/sha2/sha256.xlls")]:
        if kind != "module":
            (root / file).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(file, root / file)
        obj = root / (kind + ".o")
        subprocess.run([os.environ["XLLC"], "build", "--no-config", root / file, "-O3",
                        "-I", "llvm=" + os.environ["LLVM_BINDINGS_DIR"], *flags, "-o", obj], check=True)
        sizes.append(subprocess.check_output(["llvm-size", obj], text=True).splitlines()[1].split()[0])
        if kind == "module":
            asm = subprocess.check_output(["llvm-objdump", "-d", "--no-show-raw-insn", obj], text=True)
            (root / "code.s").write_text(asm)
            counts = {op:len(re.findall(r"\b" + op + r"\b", asm)) for op in
                      ("ror", "rorxl", "rorl", "andnl", "bic", "eor", "orr", "xorl", "orl",
                       "sha256h", "sha256h2", "sha256rnds2")}
            print("Instructions", name, counts)
        else:
            subprocess.run(clang + link + [obj, "-o", root / (kind + ".so")], check=True)
    print("Text", name, *sizes)


# Inspect the static RustCrypto comparator linked into the standard benchmark.
# Instruction presence alone does not establish which path ran.
binary = Path("build/bench/sha256/compare")
if binary.exists():
    asm = subprocess.check_output(["llvm-objdump", "-d", "--no-show-raw-insn", binary], text=True)
    for symbol in re.split(r"(?m)^[0-9a-f]+ <", asm):
        if "sha256" in symbol.splitlines()[0].lower() and ("sha256h" in symbol or "sha256rnds2" in symbol):
            print("Comparator SHA256 instructions present", symbol.splitlines()[0])
names = []
for name, source in variants(Path("lib/hashing/sha256.xlls").read_text()):
    build(name, source)
    names.append(name)

sizes = (0, 1, 32, 55, 56, 57, 63, 64, 65, 119, 120, 121,
         127, 128, 129, 255, 256, 257, 1024, 4096, 65536)
message = hashlib.shake_256(b"xllc/sha256/v1").digest(max(sizes))
answers = b"".join(hashlib.sha256(message[:n]).digest() for n in sizes)
subprocess.run(clang + [src / "trial256.c", *extra, "-o", out / "compare"], check=True)
cmd = [out / "compare", str(len(names)), *(out / name for name in names), *map(str, sizes)]
raw = subprocess.check_output(cmd, input=message + answers)
(out / "rounds.txt").write_bytes(raw)
samples = {}
for line in raw.splitlines():
    mode, n, offset, r, calls, *ns = map(int, line.split())
    rows = samples.setdefault((mode, n, offset), [])
    assert len(ns) == len(names) and r == len(rows) + 1 and min(ns) > 0
    rows.append([ns[0] / calls] + [v / ns[0] for v in ns[1:]])
assert len(samples) == 84 and all(len(rows) == 4*len(names) for rows in samples.values())

print("Trial parity passed", len(raw.splitlines()), "paired rounds")
print("SHA trial columns: path, bytes, offset, current ns,", *names[1:], "ratios vs current")
for (mode, n, offset), rows in samples.items():
    values = list(map(statistics.median, zip(*rows)))
    print("TRIAL", ["direct", "stream"][mode], n, offset, *(f"{v:.5f}" for v in values))
