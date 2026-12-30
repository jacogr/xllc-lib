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
typedef bool (*Hash)(const Byte *, size_t, size_t, size_t, Byte *);
enum { MAX = 65536, LIMIT = 4 };
static Hash hashes[2][LIMIT];
static _Alignas(64) Byte data[MAX], shifted[MAX+1];
static int count;

static uint64_t nanos(void) {
	struct timespec t;
	if (clock_gettime(CLOCK_MONOTONIC, &t)) exit(2);
	return (uint64_t)t.tv_sec * 1000000000 + t.tv_nsec;
}

static void *load(const char *dir, const char *name) {
	char path[512];
	snprintf(path, sizeof path, "%s/%s.so", dir, name);
	void *lib = dlopen(path, RTLD_LOCAL | RTLD_NOW);
	if (!lib) { fprintf(stderr, "%s\n", dlerror()); exit(3); }
	return lib;
}

static void run(int mode, size_t n, int offset, Byte *expected, bool timed) {
	const Byte *p = offset ? shifted+1 : data;
	size_t a = n < 32 ? n : 32, b = n < 64 ? n : 64;
	int calls = 4096 / (n / 64 + 1 + (n % 64 >= 56));
	if (!timed) calls = 1;
	for (int r = 0; r <= (timed ? 4 * count : 0); ++r) {
		uint64_t times[LIMIT];
		for (int pos = 0; pos < count; ++pos) {
			int j = (r + pos * ((r/count)%2 ? count-1 : 1)) % count;
			Byte digest[32] = {0};
			uint64_t start = timed ? nanos() : 0;
			Hash hash = hashes[mode][j];
			for (int k = 0; k < calls; ++k)
				if (!hash(p, n, a, b, digest)) exit(7);
			uint64_t end = timed ? nanos() : 0;
			if (timed && end <= start) exit(8);
			times[j] = end-start;
			if (memcmp(digest, expected, 32)) exit(9);
		}
		if (r) {
			printf("%d %zu %d %d %d", mode, n, offset, r, calls);
			for (int j = 0; j < count; ++j) printf(" %llu", (unsigned long long)times[j]);
			putchar('\n');
		}
	}
}

int main(int argc, char **argv) {
	count = atoi(argv[1]);
	if (count < 2 || count > LIMIT || argc <= count+2) return 1;
	for (int j = 0; j < count; ++j) {
		void *sha = load(argv[2+j], "sha256");
		hashes[0][j] = (Hash)dlsym(sha, "xllc_direct");
		hashes[1][j] = (Hash)dlsym(sha, "xllc_stream");
		if (!hashes[0][j] || !hashes[1][j]) return 3;
	}
	int cases = argc - count - 2;
	Byte expected[cases][32];
	if (fread(data, 1, MAX, stdin) != MAX || fread(expected, 32, cases, stdin) != (size_t)cases) return 1;
	memcpy(shifted+1, data, MAX);
	for (int timed = 0; timed <= 1; ++timed) {
		for (int i = 0; i < cases; ++i) {
			size_t n = strtoul(argv[2+count+i], NULL, 10);
			if (n > MAX) return 1;
			for (int offset = 0; offset < 2; ++offset)
				for (int mode = 0; mode < 2; ++mode)
					run(mode, n, offset, expected[i], timed);
		}
	}
	return 0;
}
