# Copyright (c) 2026 xllc contributors
# SPDX-License-Identifier: MIT OR Apache-2.0

"""Generate trial-only copies in build/. Leave the production library intact."""
from pathlib import Path
import shutil
import sys

out = Path(sys.argv[1])
module = Path("lib/hashing/blake2b.xlls")
source = module.read_text()
needle = "i1 %last) alwaysinline {"
assert source.count(needle) == 1
loop = source[:source.index("\t; A single block needs no streaming loop")] + """	~iv = @blake2b.iv()
	~used: i64 = 0
	; Compress only complete non-final blocks directly from the message.
	&while icmp ugt i64 &(sub i64 %input/len, ~used), 128 {
		%end = add i64 ~used, 128
		@blake2b.compress(~state/h, ~iv, &addr(%input/data[~used]), %end, false)
		~used = %end
	}
	~state/block = zeroinitializer
	%tail = sub i64 %input/len, ~used
	; A zero-length message may have a null pointer.
	&if icmp ne i64 %tail, 0 {
		@llvm.memcpy.p0.p0.i64(&addr(~state/block[0]), &addr(%input/data[~used]), %tail, false)
	}
	@blake2b.compress(~state/h, ~iv, &addr(~state/block[0]), %input/len, true)
	@blake2b.write(~state/h, &addr(~out[0]))
	&ret
}
"""
for name, text in [("shared", source), ("loop", loop), ("forced", loop)]:
    path = out / name
    shutil.copytree("lib", path / "lib", dirs_exist_ok=True)
    if name != "forced":
        text = text.replace(needle, "i1 %last) {")
    (path / module).write_text(text)
