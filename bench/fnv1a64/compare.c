// Copyright (c) 2026 xllc contributors
// SPDX-License-Identifier: MIT OR Apache-2.0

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

// Local scalar reference. All paths write the same eight little-endian bytes.
static uint64_t feed(uint64_t h, const Byte *p, size_t n) {
	for (size_t i = 0; i < n; ++i) h = (h ^ p[i]) * UINT64_C(1099511628211);
	return h;
}

static void store64(Byte *out, uint64_t h) {
	for (int i = 0; i < 8; ++i) out[i] = (Byte)(h >> (8 * i));
}

static void c_direct(const Byte *p, size_t n, size_t cut, Byte *out) {
	(void)cut;
	store64(out, feed(UINT64_C(14695981039346656037), p, n));
}

static void c_stream(const Byte *p, size_t n, size_t cut, Byte *out) {
	uint64_t h = feed(UINT64_C(14695981039346656037), p, cut);
	h = feed(h, p, 0);
	store64(out, feed(h, p + cut, n - cut));
}

static uint64_t nanos(void) {
	struct timespec t;
	if (clock_gettime(CLOCK_MONOTONIC, &t)) exit(2);
	return (uint64_t)t.tv_sec * 1000000000 + t.tv_nsec;
}

enum { MAX_BYTES = 65536, ARMS = 6, ROUNDS = 4 * ARMS };
static Hash *hashes[ARMS];

static void run(const Byte *p, size_t n, int offset, const Byte *expected, bool timed) {
	size_t cut = n >= 64 ? 64 : n / 2;
	// Bound short-message call count and process about 512 KiB at larger sizes.
	size_t calls = timed ? 524288 / (n < 4 ? 4 : n) : 1;
	for (int r = 0; r <= (timed ? ROUNDS : 0); ++r) {
		uint64_t times[ARMS];
		for (int pos = 0; pos < ARMS; ++pos) {
			int step = (r / ARMS) % 2 ? ARMS - 1 : 1;
			int j = (r + step * pos) % ARMS;
			Hash *hash = hashes[j];
			Byte out[8] = {0};
			uint64_t start = timed ? nanos() : 0;
			for (size_t k = 0; k < calls; ++k) hash(p, n, cut, out);
			uint64_t end = timed ? nanos() : 0;
			if (timed && end <= start) exit(2);
			times[j] = end - start;
			if (memcmp(out, expected, sizeof out)) {
				fprintf(stderr, "FNV-1a-64 mismatch, arm %d, %zu bytes, offset %d\n", j, n, offset);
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
	if (fread(aligned, 1, MAX_BYTES, stdin) != MAX_BYTES) return 1;
	memcpy(shifted + 1, aligned, MAX_BYTES);
	size_t cases = argc - 2;
	Byte (*answers)[8] = calloc(cases, 8);
	if (!answers || fread(answers, 8, cases, stdin) != cases || fgetc(stdin) != EOF || ferror(stdin)) return 1;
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
