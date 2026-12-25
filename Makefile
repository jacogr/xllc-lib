# Copyright (c) 2026 xllc contributors
# SPDX-License-Identifier: MIT OR Apache-2.0

XLLC ?= xllc
export LLVM_BIN

.PHONY: test
test:
	"$(XLLC)" --version
	@mkdir -p build
	@set -e; for src in tests/*.xlls; do \
		name=$$(basename "$$src" .xlls); \
		echo "Testing $$name"; \
		"$(XLLC)" build "$$src" -o "build/$$name"; \
		"build/$$name" >"build/$$name.stdout"; \
		tail -n +3 "tests/$$name.stdout" >"build/$$name.expected"; \
		diff -u "build/$$name.expected" "build/$$name.stdout"; \
	done
