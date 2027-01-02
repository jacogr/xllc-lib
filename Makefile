# Copyright (c) 2026, 2027 xllc contributors
# SPDX-License-Identifier: MIT OR Apache-2.0

XLLC ?= xllc
BINDINGS_DIR ?=
LLVM_BINDINGS_DIR ?=
export LLVM_BIN

.PHONY: test test-core test-libc test-llvm test-json-reader version
test: test-core
ifneq ($(strip $(BINDINGS_DIR)),)
test: test-libc
endif
ifneq ($(strip $(LLVM_BINDINGS_DIR)),)
test: test-llvm
ifneq ($(strip $(BINDINGS_DIR)),)
test: test-json-reader
endif
endif

# The JSON cursor uses the LLVM reader and libc-backed escape storage.
test-json-reader: version
	"$(XLLC)" test lib/encoding/json_reader.xlls -I "$(BINDINGS_DIR)" -I "llvm=$(LLVM_BINDINGS_DIR)"

version:
	"$(XLLC)" --version

# Keep executable discovery and output checks identical for all suites.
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
	"$(XLLC)" test lib/collections/hash_index.xlls -I "$(BINDINGS_DIR)"
	"$(XLLC)" test lib/collections/set.xlls -I "$(BINDINGS_DIR)"
	"$(XLLC)" test lib/collections/map.xlls -I "$(BINDINGS_DIR)"
	@mkdir -p build/libc
	$(call run_tests,tests/libc,build/libc,-I "$(BINDINGS_DIR)")
	$(call run_denied,tests/libc,build/libc,-I "$(BINDINGS_DIR)")

define run_denied
	@set -e; for src in $(1)/denied/*.xlls; do \
		name=$$(basename "$$src" .xlls); \
		echo "Checking denied/$$name"; \
		status=0; \
		"$(XLLC)" check "$$src" $(3) 2>"$(2)/$$name.stderr" || status=$$?; \
		test "$$status" -eq 1 || { echo "Expected exit 1, got $$status"; cat "$(2)/$$name.stderr"; exit 1; }; \
		sed -n 's/.*error\[\([^]]*\)\].*/\1/p' "$(2)/$$name.stderr" >"$(2)/$$name.codes"; \
		tail -n +3 "$(1)/denied/$$name.codes" >"$(2)/$$name.expected"; \
		diff -u "$(2)/$$name.expected" "$(2)/$$name.codes" || { cat "$(2)/$$name.stderr"; exit 1; }; \
	done
endef

test-core: version
	"$(XLLC)" test lib/slice.xlls
	"$(XLLC)" test lib/collections/bitset.xlls
	"$(XLLC)" test lib/collections/sorted.xlls
	@mkdir -p build
	$(call run_tests,tests,build)
	$(call run_denied,tests,build)

test-llvm: version
	@test -n "$(LLVM_BINDINGS_DIR)" && test -d "$(LLVM_BINDINGS_DIR)" || { echo "Set LLVM_BINDINGS_DIR to the LLVM bindings directory" >&2; exit 1; }
	"$(XLLC)" test lib/reader.xlls -I "llvm=$(LLVM_BINDINGS_DIR)"
	"$(XLLC)" test lib/writer.xlls -I "llvm=$(LLVM_BINDINGS_DIR)"
	"$(XLLC)" test tests/crypto -O0 -I "llvm=$(LLVM_BINDINGS_DIR)"
	"$(XLLC)" test tests/crypto -O3 -I "llvm=$(LLVM_BINDINGS_DIR)"
	@mkdir -p build/llvm
	@set -e; while read -r symbol expected; do \
		case "$$symbol" in '#'*) continue ;; esac; \
		out=build/llvm/digest.$$symbol; \
		"$(XLLC)" inspect tests/inspect/digest.xlls -I "llvm=$(LLVM_BINDINGS_DIR)" --symbol "@$$symbol" > "$$out"; \
		found=$$(sed -n 's/.*finding\[\([^]]*\)\].*/\1/p' "$$out"); \
		test "$${found:-none}" = "$$expected" || { echo "@$$symbol expected $$expected"; cat "$$out"; exit 1; }; \
	done < tests/inspect/digest.codes
	$(call run_tests,tests/llvm,build/llvm,-I "llvm=$(LLVM_BINDINGS_DIR)")
	$(call run_denied,tests/llvm,build/llvm,-I "llvm=$(LLVM_BINDINGS_DIR)")

# Exercise both point loops on one host without changing consumer imports.
.PHONY: test-crypto-variants
test-crypto-variants: version
	@mkdir -p build
	@set -e; dir=$$(mktemp -d build/crypto.XXXXXX); \
	trap 'rm -rf "$$dir"' EXIT; \
	mkdir "$$dir/tests"; \
	cp -R lib "$$dir/lib"; \
	cp -R tests/crypto "$$dir/tests/crypto"; \
	for loop in projective packed; do \
		echo "Testing $$loop"; \
		printf '&include "ed25519%s.xlls"\n' "$$loop" > "$$dir/lib/crypto/ed25519target.xlls"; \
		for opt in 0 3; do \
			"$(XLLC)" test "$$dir/tests/crypto/ed25519.xlls" -O$$opt -I "llvm=$(LLVM_BINDINGS_DIR)"; \
		done; \
	done

.PHONY: bench bench-collections bench-ed25519 bench-blake2b bench-blake3 bench-fnv1a64 bench-sha256 bench-sha512 bench-keccak
bench: bench-collections bench-ed25519 bench-blake2b bench-blake3 bench-fnv1a64 bench-sha256 bench-sha512 bench-keccak

bench-ed25519: version
	XLLC="$(XLLC)" LLVM_BINDINGS_DIR="$(LLVM_BINDINGS_DIR)" bash bench/ed25519/measure.sh

bench-blake2b: version
	XLLC="$(XLLC)" LLVM_BINDINGS_DIR="$(LLVM_BINDINGS_DIR)" bash bench/blake2b/measure.sh

bench-blake3: version
	XLLC="$(XLLC)" LLVM_BINDINGS_DIR="$(LLVM_BINDINGS_DIR)" bash bench/blake3/measure.sh

bench-fnv1a64: version
	XLLC="$(XLLC)" LLVM_BINDINGS_DIR="$(LLVM_BINDINGS_DIR)" bash bench/fnv1a64/measure.sh

bench-sha256 bench-sha512 bench-keccak: version
	XLLC="$(XLLC)" LLVM_BINDINGS_DIR="$(LLVM_BINDINGS_DIR)" bash bench/digest/measure.sh $(@:bench-%=%)

bench-collections: version
	XLLC="$(XLLC)" BINDINGS_DIR="$(BINDINGS_DIR)" bash bench/collections/measure.sh
