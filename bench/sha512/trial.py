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
import sys
import textwrap

out = Path("build/sha512trial")
out.mkdir(parents=True, exist_ok=True)
src = Path("bench/sha512")
clang = ["clang", "-O3"]
flags = ["--clang-arg=-fPIC"]
link = ["-shared"]
if platform.system() == "Darwin":
    prefix = subprocess.check_output(["brew", "--prefix", "openssl@3"], text=True).strip()
    clang.extend(["-isysroot", os.environ["SDKROOT"]])
    link = ["-dynamiclib"]
    crypto = [f"-I{prefix}/include", f"-L{prefix}/lib", "-lcrypto"]
else:
    crypto = ["-lcrypto", "-ldl"]
    if platform.machine() == "x86_64":
        flags.extend(["--clang-arg=-march=x86-64-v3", "--clang-arg=-mtune=generic"])


def arm_capable():
    # Build-time admission only. A missing or unreadable feature means skip.
    if platform.machine() not in ("arm64", "aarch64"):
        return False
    if platform.system() == "Darwin":
        for feature in ["sha512", "sha3"]:
            for key in ["hw.optional.arm.FEAT_" + feature.upper(), "hw.optional.armv8_2_" + feature]:
                probe = subprocess.run(["sysctl", "-n", key], capture_output=True, text=True)
                if probe.returncode == 0:
                    print(key, probe.stdout.strip())
                    if probe.stdout.strip() != "1":
                        return False
                    break
            else:
                return False
        return True
    if platform.system() == "Linux":
        probe = out / "probe"
        subprocess.run(clang + ["-x", "c", "-", "-o", probe], input=b"""
#include <sys/auxv.h>
#include <asm/hwcap.h>
#include <stdio.h>
int main(void) {
    unsigned long caps = getauxval(AT_HWCAP);
    printf("AT_HWCAP SHA512=%d SHA3=%d\\n", !!(caps & HWCAP_SHA512), !!(caps & HWCAP_SHA3));
    return !(caps & HWCAP_SHA512) || !(caps & HWCAP_SHA3);
}
""", check=True)
        return subprocess.run([probe]).returncode == 0
    return False


def variants(source):
    yield "current", source
    # Equivalent choice and majority expressions.
    boolean = source.replace("xor i64 &(and i64 ~e, ~f), &(and i64 &(xor i64 ~e, -1), ~g)",
                             "xor i64 ~g, &(and i64 ~e, &(xor i64 ~f, ~g))")
    boolean = boolean.replace("xor i64 &(and i64 ~a, ~b), &(and i64 &(xor i64 ~a, ~b), ~c)",
                              "or i64 &(and i64 ~a, ~b), &(and i64 &(or i64 ~a, ~b), ~c)")
    yield "boolean", boolean
    start = source.index("\t\t~w[0] = @sha512.expand")
    stop = source.index("\t\t~i = add i64 ~i, 16", start)
    lines = source[start:stop].splitlines(keepends=True)
    assert len(lines) == 48
    # Expand four words before the corresponding four rounds.
    grouped = []
    for i in range(0, 48, 12):
        grouped.extend(lines[i:i+12:3])
        grouped.extend(lines[i+j] for j in range(12) if j % 3)
    yield "grouped", source[:start] + "".join(grouped) + source[stop:]
    # Remove the four trips of the expansion loop, using constant K indices.
    body = source[start:stop]
    copies = []
    for base in (16, 32, 48, 64):
        block = re.sub(r"%k(\d+)", lambda m: "%k" + str(int(m[1]) + base - 16), body)
        block = re.sub(r"&\(add i64 ~i, (\d+)\)", lambda m: str(base + int(m[1])), block)
        copies.append(block)
    yield "unrolled", source[:source.index("\t; Advance sixteen")] + "".join(copies) + source[source.index("\t~h[0] = add", stop):]
    if arm_capable():
        old = subprocess.check_output(["git", "show", "41a14bf362e1e2122288e64ac789769d74e33012:lib/hashing/sha512.xlls"], text=True)
        arm = old.split('&cfg(define = "xllc_sha512_arm") {\n', 1)[1].split("\n}\n", 1)[0]
        yield "arm", source[:source.index("; Rotate a 64-bit")] + textwrap.dedent(arm) + "\n\n" + source[source.index("; Reset the byte count"):]
    else:
        print("ARM control skipped, no positive SHA512 + SHA3 confirmation")


def build(name, source):
    root = out / name
    shutil.copytree("lib", root / "lib", dirs_exist_ok=True)
    (root / "lib/hashing/sha512.xlls").write_text(source)
    sizes = []
    for kind, file in [("module", "lib/hashing/sha512.xlls"), ("sha512", "bench/sha512/bridge.xlls"), ("ed25519", "bench/ed25519/bridge.xlls")]:
        if kind != "module":
            (root / file).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(file, root / file)
        obj = root / (kind + ".o")
        subprocess.run([os.environ["XLLC"], "build", "--no-config", root / file, "-O3",
                        "-I", "llvm=" + os.environ["LLVM_BINDINGS_DIR"], *flags, "-o", obj], check=True)
        sizes.append(subprocess.check_output(["llvm-size", obj], text=True).splitlines()[1].split()[0])
        if kind == "module":
            decode = ["--mattr=+sha3"] if name == "arm" else []
            asm = subprocess.check_output(["llvm-objdump", "-d", "--no-show-raw-insn", *decode, obj], text=True)
            (root / "code.s").write_text(asm)
            counts = {op:len(re.findall(r"\b" + op + r"\b", asm)) for op in
                      ("ror", "rorxq", "rorq", "andnq", "bic", "eor", "orr", "xorq", "orq", "sha512h", "sha512h2", "sha512su0", "sha512su1")}
            print("Instructions", name, counts)
            assert bool(counts["sha512h"]) == (name == "arm")
        else:
            subprocess.run(clang + link + [obj, "-o", root / (kind + ".so")], check=True)
    print("Text", name, *sizes)


# Inspect the static RustCrypto comparator linked into the standard benchmark.
# Instruction presence alone does not establish which path ran.
binary = Path("build/bench/sha512/compare")
if binary.exists():
    asm = subprocess.check_output(["llvm-objdump", "-d", "--no-show-raw-insn", binary], text=True)
    for symbol in re.split(r"(?m)^[0-9a-f]+ <", asm):
        if "sha512" in symbol.splitlines()[0].lower() and "sha512h" in symbol:
            print("Comparator SHA512H present", symbol.splitlines()[0])
names = []
for name, source in variants(Path("lib/hashing/sha512.xlls").read_text()):
    build(name, source)
    names.append(name)
if "--build-only" in sys.argv:
    sys.exit(0)

sizes = (0, 1, 32, 63, 64, 65, 111, 112, 113, 127, 128, 129,
         239, 240, 241, 255, 256, 257, 1024, 4096, 65536)
message = hashlib.shake_256(b"xllc/sha512/v1").digest(max(sizes))
answers = b"".join(hashlib.sha512(message[:n]).digest() for n in sizes)
subprocess.run(clang + [src / "trial.c", *crypto, "-o", out / "compare"], check=True)
cmd = [out / "compare", str(len(names)), *(out / name for name in names), *map(str, sizes)]
raw = subprocess.check_output(cmd, input=message + answers)
(out / "rounds.txt").write_bytes(raw)
samples = {}
for line in raw.splitlines():
    mode, n, offset, r, calls, *ns = map(int, line.split())
    rows = samples.setdefault((mode, n, offset), [])
    assert len(ns) == len(names) and r == len(rows) + 1 and min(ns) > 0
    rows.append([ns[0] / calls] + [v / ns[0] for v in ns[1:]])
assert len(samples) == 130 and all(len(rows) == 4*len(names) for rows in samples.values())

print("Trial parity passed", len(raw.splitlines()), "paired rounds")
print("SHA trial columns: path, bytes, offset, current ns,", *names[1:], "ratios vs current")
for (mode, n, offset), rows in samples.items():
    values = list(map(statistics.median, zip(*rows)))
    print("TRIAL", ["direct", "stream", "parts", "verify"][mode], n, offset, *(f"{v:.5f}" for v in values))
