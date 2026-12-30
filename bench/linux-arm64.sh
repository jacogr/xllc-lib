# Copyright (c) 2026 xllc contributors
# SPDX-License-Identifier: MIT OR Apache-2.0

# Sourced by the native benchmark drivers before compiling any contenders.
[[ $(uname -s) == Linux && $(uname -m) == aarch64 ]] || return 0
# Linux exposes the common userspace capabilities in each Features line.
if awk '
	/^Features[[:space:]]*:/ {
		n++
		split("asimd crc32 atomics asimdrdm dcpop sha1 sha2 sha3 sha512", required)
		for (i in required)
			if (!index(" " $0 " ", " " required[i] " ")) missing = 1
	}
	END { exit !(n && !missing) }
' /proc/cpuinfo; then
	opts+=(--clang-arg=-march=armv8.2-a+sha3 --clang-arg=-mtune=generic)
	extra+=(-march=armv8.2-a+sha3 -mtune=generic)
	export RUSTFLAGS="${RUSTFLAGS:+$RUSTFLAGS }-C target-feature=+crc,+lse,+rdm,+dpb,+sha3"
else
	cpu+=" (portable ARM64)"
fi
