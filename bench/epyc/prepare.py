# Copyright (c) 2026 xllc contributors
# SPDX-License-Identifier: MIT OR Apache-2.0

"""Build an isolated copy with a single inlining change and pair the Bench calls."""
import itertools
from pathlib import Path
import shutil

out = Path("build/epyc")
out.mkdir(parents=True, exist_ok=True)
for path in ("lib", "tests/crypto", "bench/ed25519"):
    shutil.copytree(path, out / path, dirs_exist_ok=True)

vector = out / "lib/crypto/ed25519vector.xlls"
lines = vector.read_text().splitlines(keepends=True)
matches = [i for i, line in enumerate(lines) if " @ed25519.mixed4(" in line and "alwaysinline" in line]
assert len(matches) == 1
i = matches[0]
lines[i] = lines[i].replace("alwaysinline", "noinline")
vector.write_text("".join(lines))

# Balance all four positions. Every pair also runs in both orders six times.
orders = ["3012", "2103", "0321", "1230", "3102", "2013",
          "1320", "0231", "3201", "1023", "2310", "0132"]
assert all(column.count(k) == 3 for column in zip(*orders) for k in "0123")
for a, b in itertools.combinations("0123", 2):
    assert sum(row.index(a) < row.index(b) for row in orders) == 6
for perm in itertools.permutations("012"):
    assert sum(row.replace("3", "") == "".join(perm) for row in orders) == 2

source = Path("bench/ed25519/compare.c").read_text()
adapter = source[source.index("static bool native"):source.index("// Require")]
decl = next(line for line in source.splitlines() if line.startswith("extern bool xllc_verify"))
extra = (decl + "\n" + adapter).replace("xllc_verify", "candidate_verify").replace("native(", "candidate(")
order = next(line for line in source.splitlines() if "const int order" in line)
for old, new in [
    (adapter, adapter + extra),
    ("native, zebra_verify, openssl}", "native, zebra_verify, openssl, candidate}"),
    (order, "\tconst int order[12][4] = {" + ",".join("{" + ",".join(row) + "}" for row in orders) + "};"),
    ("j < 3", "j < 4"), ("a < 3", "a < 4"), ("double us[3]", "double us[4]"),
    ("r % 6", "r % 12"), ("%.6f\\n", "%.6f %.6f\\n"), ("us[1], us[2]", "us[1], us[2], us[3]"),
]:
    assert source.count(old) == 1, old
    source = source.replace(old, new)
(out / "paired.c").write_text(source)
