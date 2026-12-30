// Copyright (c) 2026 xllc contributors
// SPDX-License-Identifier: MIT OR Apache-2.0

#include "blake3.h"
#include <dlfcn.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

typedef unsigned char Byte;
typedef void Hash(const Byte *, size_t, size_t, Byte *);
extern Hash xllc_direct, xllc_stream;

// The upstream C API takes one update for contiguous input.
static void c_direct(const Byte *p, size_t n, size_t cut, Byte *out) {
	(void)cut;
	blake3_hasher h;
	blake3_hasher_init(&h);
	blake3_hasher_update(&h, p, n);
	blake3_hasher_finalize(&h, out, 32);
}

static void c_stream(const Byte *p, size_t n, size_t cut, Byte *out) {
	blake3_hasher h;
	blake3_hasher_init(&h);
	blake3_hasher_update(&h, p, cut);
	blake3_hasher_update(&h, p, 0);
	blake3_hasher_update(&h, p + cut, n - cut);
	blake3_hasher_finalize(&h, out, 32);
}

static uint64_t nanos(void) {
	struct timespec t;
	if (clock_gettime(CLOCK_MONOTONIC, &t)) exit(2);
	return (uint64_t)t.tv_sec * 1000000000 + t.tv_nsec;
}

enum { MAX_BYTES = 102400, ARMS = 6, ROUNDS = 4 * ARMS };
static Hash *hashes[ARMS];

static void run(const Byte *p, size_t n, int offset, const Byte *expected, bool timed) {
	size_t cut = n >= 1024 ? 1024 : n >= 64 ? 64 : n / 2;
	// Budget one compression for each leaf block and each parent.
	size_t blocks = n ? (n + 63) / 64 + (n - 1) / 1024 : 1;
	size_t calls = timed ? 8192 / blocks : 1;
	for (int r = 0; r <= (timed ? ROUNDS : 0); ++r) {
		uint64_t times[ARMS];
		for (int pos = 0; pos < ARMS; ++pos) {
			int step = (r / ARMS) % 2 ? ARMS - 1 : 1;
			int j = (r + step * pos) % ARMS;
			Hash *hash = hashes[j];
			Byte out[32] = {0};
			uint64_t start = timed ? nanos() : 0;
			for (size_t k = 0; k < calls; ++k) hash(p, n, cut, out);
			uint64_t end = timed ? nanos() : 0;
			if (timed && end <= start) exit(2);
			times[j] = end - start;
			if (memcmp(out, expected, sizeof out)) {
				fprintf(stderr, "BLAKE3 mismatch, arm %d, %zu bytes, offset %d\n", j, n, offset);
				exit(3);
			}
		}
		if (r) {
			printf("%zu %d %d %zu", n, offset, r, calls);
			for (int j = 0; j < ARMS; ++j) printf(" %llu", (unsigned long long)times[j]);
			putchar('\n');
		}
	}
}

int main(int argc, char **argv) {
	if (argc < 3) return 1;
	// Keep the Rust library's private SIMD symbols separate from the C ones.
	void *lib = dlopen(argv[1], RTLD_LOCAL | RTLD_NOW);
	if (!lib) { fprintf(stderr, "%s\n", dlerror()); return 1; }
	hashes[0] = xllc_direct;
	hashes[1] = (Hash *)dlsym(lib, "rust_direct");
	hashes[2] = c_direct;
	hashes[3] = xllc_stream;
	hashes[4] = (Hash *)dlsym(lib, "rust_stream");
	hashes[5] = c_stream;
	if (!hashes[1] || !hashes[4]) return 1;

	static _Alignas(64) Byte aligned[MAX_BYTES], shifted[MAX_BYTES + 1];
	for (size_t i = 0; i < MAX_BYTES; ++i) aligned[i] = i % 251;
	memcpy(shifted + 1, aligned, MAX_BYTES);
	size_t cases = argc - 2;
	Byte (*answers)[32] = calloc(cases, 32);
	if (!answers || fread(answers, 32, cases, stdin) != cases || fgetc(stdin) != EOF || ferror(stdin)) return 1;
	// Validate the full inventory on all six paths before the first timer.
	for (int timed = 0; timed <= 1; ++timed) {
		for (size_t i = 0; i < cases; ++i) {
			size_t n = strtoul(argv[i+2], NULL, 10);
			if (n > MAX_BYTES) return 1;
			run(aligned, n, 0, answers[i], timed);
			run(shifted + 1, n, 1, answers[i], timed);
		}
	}
	free(answers);
	dlclose(lib);
	return 0;
}
