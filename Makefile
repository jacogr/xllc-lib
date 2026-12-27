# Copyright (c) 2026 xllc contributors
# SPDX-License-Identifier: MIT OR Apache-2.0

XLLC ?= xllc
BINDINGS_DIR ?=
export LLVM_BIN

.PHONY: test test-core test-libc version
test: test-core
ifneq ($(strip $(BINDINGS_DIR)),)
test: test-libc
endif

version:
	"$(XLLC)" --version

# Keep executable discovery and output checks identical for both suites.
define run_tests
	@set -e; for src in $(1)/*.xlls; do \
		name=$$(basename "$$src" .xlls); \
		echo "Testing $$name"; \
		"$(XLLC)" build "$$src" $(3) -o "$(2)/$$name"; \
		"$(2)/$$name" >"$(2)/$$name.stdout"; \
		tail -n +3 "$(1)/$$name.stdout" >"$(2)/$$name.expected"; \
		diff -u "$(2)/$$name.expected" "$(2)/$$name.stdout"; \
	done
endef

test-libc: version
	@test -n "$(BINDINGS_DIR)" && test -d "$(BINDINGS_DIR)" || { echo "Set BINDINGS_DIR to the libc bindings directory" >&2; exit 1; }
	"$(XLLC)" test lib/memory -I "$(BINDINGS_DIR)"
	@mkdir -p build/libc
	$(call run_tests,tests/libc,build/libc,-I "$(BINDINGS_DIR)")

test-core: version
	"$(XLLC)" test lib/reader.xlls
	"$(XLLC)" test lib/writer.xlls
	@mkdir -p build
	$(call run_tests,tests,build)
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
