# Copyright (c) 2026, 2027 xllc contributors
# SPDX-License-Identifier: MIT OR Apache-2.0

from pathlib import Path
import sys

path = Path(sys.argv[1])
s = path.read_text()
a = s.index("\t~i = 0\n\t%start")
b = s.index("\t; Verify dense", a)
c = s.index("; The fixture")
helper = """define i64 @bench_lookup(&ref %StringSet ~set, ptr(%Str) %stream, ptr(i64) %ids, i64 %count) noinline {
	~i: i64 = 0
	%start = @bench_clock()
	&while icmp ult i64 ~i, %count {
		%ids[~i] = @index.find(~set/index, %stream[~i])
		~i = add i64 ~i, 1
	}
	&ret sub i64 &(@bench_clock()), %start
}

"""
s = s[:c] + helper + s[c:a] + """	~duration: i64
	&if icmp eq i64 %mode, 2 {
		~duration = @bench_lookup(~set, %stream, %ids, %count)
	} &else {
""" + s[a:b].replace("%elapsed =", "~duration =") + "\t}\n" + s[b:].replace("&ret %elapsed", "&ret ~duration", 1)
path.write_text(s)
