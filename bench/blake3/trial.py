# Copyright (c) 2026 xllc contributors
# SPDX-License-Identifier: MIT OR Apache-2.0

"""Build isolated comparison libraries and summarize matched compression trials."""
import os
from pathlib import Path
import platform
import re
import shutil
import statistics
import subprocess

out = Path("build/blake3trial")
out.mkdir(parents=True, exist_ok=True)
src = Path("bench/blake3")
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


def bypass(s):
    # Read a whole non-final block directly when no prefix is buffered.
    s = s.replace('~s, i32 %flags) {', '~s, i32 %flags, ptr(&const i8) %data) {')
    s = s.replace('@load.le32(&addr(~s/block[', '@load.le32(&addr(%data[')
    s = s.replace('@blake3.advance(&ref %Blake3 ~s)', '@blake3.advance(&ref %Blake3 ~s, ptr(&const i8) %data)')
    for flag in ('0','2'):
        s = s.replace(f'@blake3.leaf(~s, {flag})', f'@blake3.leaf(~s, {flag}, %data)')
    s = s.replace('@blake3.leaf(~s, %flags)', '@blake3.leaf(~s, %flags, &addr(~s/block[0]))')
    s = s.replace('@blake3.advance(~s)', '@blake3.advance(~s, &addr(~s/block[0]))')
    return s.replace('\t\t%room = sub i64 64, ~s/used', '''		&if and i1 &(icmp eq i64 ~s/used, 0), &(icmp ugt i64 &(sub i64 %part/len, ~i), 64) {
			~s/used = 64
			@blake3.advance(~s, &addr(%part/data[~i]))
			~i = add i64 ~i, 64
			&continue
		}
		%room = sub i64 64, ~s/used''')


def vector(s):
    # Adapt the existing four-lane BLAKE2b schedule to BLAKE3 word widths and rotations.
    b = Path("lib/hashing/blake2b.xlls").read_text()
    b = b[b.index("\t; Construct a row"):b.index("\n}\n\n; Every input fits")]
    b = b.replace("blake2b", "blake3").replace("i64", "i32")
    b = re.sub(r"i32 %i(\d+)", r"i64 %i\1", b)
    shifts = iter([16,16,12,20,8,24,7,25])
    b = re.sub(r"<i32 \d+, i32 \d+, i32 \d+, i32 \d+>",
               lambda m: "<" + ", ".join(["i32 " + str(next(shifts))] * 4) + ">",
               b[:b.index("; Keep B stationary")]) + b[b.index("; Keep B stationary"):]
    a = s[:s.index('; G mixes')] + b + "\n\n"
    a += s[s.index('; The first eight output'):s.index('\t~v: [16 x i32]')]
    a += """	~v: [4 x <4 x i32>]
	~v[0] = @blake3.pack(~cv[0], ~cv[1], ~cv[2], ~cv[3])
	~v[1] = @blake3.pack(~cv[4], ~cv[5], ~cv[6], ~cv[7])
	~v[2] = @blake3.pack(u0x6A09E667, u0xBB67AE85, u0x3C6EF372, u0xA54FF53A)
	%lo = trunc i64 %counter to i32
	%hi = trunc i64 &(lshr i64 %counter, 32) to i32
	~v[3] = @blake3.pack(%lo, %hi, %len, %flags)
"""
    a += s[s.index('\t; Apply the BLAKE3'):s.index('\t~i = 0\n\t; Fold')]
    for j in range(2):
        a += f"\t%row{j} = xor <4 x i32> ~v[{j}], ~v[{j+2}]\n"
        for k in range(4):
            a += f"\t~cv[{4*j+k}] = extractelement <4 x i32> %row{j}, i32 {k}\n"
    return a + s[s.index('\t&ret\n}', s.index('; Fold the upper')):]


def variants(source):
    yield "current", source
    yield "bypass", bypass(source)
    yield "vector", vector(source)
    yield "combined", bypass(vector(source))


def build(name, source):
    root = out / name
    shutil.copytree("lib", root / "lib", dirs_exist_ok=True)
    (root / "lib/hashing/blake3.xlls").write_text(source)
    sizes = []
    for kind, file in [("module", "lib/hashing/blake3.xlls"), ("blake3", "bench/blake3/bridge.xlls")]:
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
                      ("ror", "rorxl", "vpshufb", "vpaddd", "add.4s", "rev32", "ext", "ushr.4s", "eor.16b")}
            print("Instructions", name, counts)
        else:
            subprocess.run(clang + link + [obj, "-o", root / (kind + ".so")], check=True)
    print("Text", name, *sizes)


names = []
for name, source in variants(Path("lib/hashing/blake3.xlls").read_text()):
    build(name, source)
    names.append(name)

fixture = Path("tests/crypto/blake3.xlls").read_text()
pattern = r'@answer\((?:null|%data),\s*(\d+),\s*&s"((?:\\[0-9A-Fa-f]{2}){32})"\)'
answers = {int(n): bytes.fromhex(value.replace("\\", "")) for n, value in re.findall(pattern, fixture)}
sizes = (0, 1, 8, 63, 64, 65, 127, 128, 129, 1023, 1024, 1025, 2048, 2049,
         3072, 3073, 4096, 4097, 8192, 8193, 16384, 31744, 102400)
message = bytes(i % 251 for i in range(max(sizes)))
answers = b"".join(answers[n] for n in sizes)
subprocess.run(clang + [src / "trial.c", *extra, "-o", out / "compare"], check=True)
cmd = [out / "compare", str(len(names)), *(out / name for name in names), *map(str, sizes)]
raw = subprocess.check_output(cmd, input=message + answers)
(out / "rounds.txt").write_bytes(raw)
samples = {}
for line in raw.splitlines():
    mode, n, offset, r, calls, *ns = map(int, line.split())
    rows = samples.setdefault((mode, n, offset), [])
    assert len(ns) == len(names) and r == len(rows) + 1 and min(ns) > 0
    rows.append([ns[0] / calls] + [v / ns[0] for v in ns[1:]])
assert len(samples) == 92 and all(len(rows) == 4*len(names) for rows in samples.values())

print("Trial parity passed", len(raw.splitlines()), "paired rounds")
print("BLAKE3 trial columns: path, bytes, offset, current ns,", *names[1:], "ratios vs current")
for (mode, n, offset), rows in samples.items():
    values = list(map(statistics.median, zip(*rows)))
    print("TRIAL", ["direct", "stream"][mode], n, offset, *(f"{v:.5f}" for v in values))
