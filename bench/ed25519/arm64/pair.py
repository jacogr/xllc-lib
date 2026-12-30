# Copyright (c) 2026 xllc contributors
# SPDX-License-Identifier: MIT OR Apache-2.0

"""Build an isolated two-lane copy of the four-lane verifier for #91."""
from pathlib import Path
import re
import shutil

root = Path("build/arm64")
for name in ("lib", "tests", "bench/ed25519"):
    shutil.copytree(name, root / name, dirs_exist_ok=True)
source = root / "lib/crypto/ed25519vector.xlls"
text = source.read_text()
start = text.index("%Ed25519.Wide =")
end = text.index("; Split existing radix-51")
# Use the same operations, constants and carry order in each half.
body = text[start:end]
body = body.replace("Ed25519.Quad", "Ed25519.Pair").replace("Ed25519.Wide", "Ed25519.LongPair")
body = body.replace("<4 x i", "<2 x i")
body = re.sub(r"<(i(?:32|64) [0-9]+), \1, \1, \1>", r"<\1, \1>", body)
body = body.replace("single AVX2", "single NEON")
for op in ("wide", "carry", "mul", "square"):
    body = body.replace("@ed25519." + op + "4", "@ed25519." + op + "2")
body = body.replace("define %Ed25519.Pair", "define private %Ed25519.Pair")
body = body.replace("~b) alwaysinline {", "~b) noinline {").replace("~a) alwaysinline {", "~a) noinline {")
bridge = Path("bench/ed25519/arm64/join.xlls").read_text()
source.write_text(text[:start] + "%Ed25519.Pair = &alias [10 x <2 x i32>]\n" + body + bridge + text[end:])
