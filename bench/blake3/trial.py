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


def short(s):
    # A fresh one-shot state can buffer the complete final block at once.
    return s.replace("@blake3.update(~s, %input)", """&if icmp ule i64 %input/len, 64 {
		&if icmp ne i64 %input/len, 0 {
			@llvm.memcpy.p0.p0.i64(&addr(~s/block[0]), %input/data, %input/len, false)
		}
		~s/used = %input/len
	} &else {
		@blake3.update(~s, %input)
	}""")


def variants(source):
    yield "current", source
    yield "control", source
    yield "bypass", bypass(source)
    yield "short", short(bypass(source))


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
    print("Text", name, *sizes)


def layout(name, pad):
    root = out / name
    obj = root / "blake3.o"
    lib = root / "blake3.so"
    args = [obj]
    if pad:
        # Keep total padding constant across shifted layouts.
        for where, length in [("before", pad), ("after", 128 - pad)]:
            asm = root / (where + ".s")
            asm.write_text(f".text\n.globl _trial_{where}\n_trial_{where}:\n.space {length}\n")
        args = [root / "before.s", obj, root / "after.s"]
    subprocess.run(clang + link + [*args, "-o", lib], check=True)
    symbols = subprocess.check_output(["llvm-nm", "-n", lib], text=True)
    print("Layout", pad, name, *(line for line in symbols.splitlines()
                                 if line.endswith(("xllc_direct", "blake3.update", "xllc_stream"))))


names = []
for name, source in variants(Path("lib/hashing/blake3.xlls").read_text()):
    build(name, source)
    names.append(name)

fixture = Path("tests/crypto/blake3.xlls").read_text()
pattern = r'@answer\((?:null|%data),\s*(\d+),\s*&s"((?:\\[0-9A-Fa-f]{2}){32})"\)'
answers = {int(n): bytes.fromhex(value.replace("\\", "")) for n, value in re.findall(pattern, fixture)}
sizes = (0, 1, 8, 63, 64, 65, 128, 1024, 4096, 8192, 16384, 31744, 102400)
message = bytes(i % 251 for i in range(max(sizes)))
answers = b"".join(answers[n] for n in sizes)
subprocess.run(clang + [src / "trial.c", *extra, "-o", out / "compare"], check=True)
assert (out / "current/blake3.o").read_bytes() == (out / "control/blake3.o").read_bytes()
print("Trial ratios vs current: control, bypass, short")
for pad in (0, 16, 32, 48):
    for name in names:
        layout(name, pad)
    for rep in range(2):
        order = names[::-1] if rep else names
        cmd = [out / "compare", str(len(names)), *(out / name for name in order), *map(str, sizes)]
        raw = subprocess.check_output(cmd, input=message + answers)
        (out / f"rounds-{pad}-{rep}.txt").write_bytes(raw)
        samples = {}
        for line in raw.splitlines():
            mode, n, offset, r, calls, *ns = map(int, line.split())
            if rep:
                ns.reverse()
            rows = samples.setdefault((mode, n, offset), [])
            assert len(ns) == len(names) and r == len(rows) + 1 and min(ns) > 0
            rows.append([ns[0] / calls] + [v / ns[0] for v in ns[1:]])
        assert len(samples) == 4*len(sizes) and all(len(rows) == 4*len(names) for rows in samples.values())
        print("Trial parity passed", pad, rep, len(raw.splitlines()), "paired rounds")
        for (mode, n, offset), rows in samples.items():
            values = list(map(statistics.median, zip(*rows)))
            print("RECHECK", pad, rep, ["direct", "stream"][mode], n, offset, *(f"{v:.5f}" for v in values))
