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
	@set -e; for src in tests/denied/*.xlls; do \
		name=$$(basename "$$src" .xlls); \
		echo "Checking denied/$$name"; \
		status=0; \
		"$(XLLC)" check "$$src" 2>"build/$$name.stderr" || status=$$?; \
		test "$$status" -eq 1 || { echo "Expected exit 1, got $$status"; cat "build/$$name.stderr"; exit 1; }; \
		sed -n 's/.*error\[\([^]]*\)\].*/\1/p' "build/$$name.stderr" >"build/$$name.codes"; \
		tail -n +3 "tests/denied/$$name.codes" >"build/$$name.expected"; \
		diff -u "build/$$name.expected" "build/$$name.codes" || { cat "build/$$name.stderr"; exit 1; }; \
	done
