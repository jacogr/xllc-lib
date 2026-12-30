// Copyright (c) 2026 xllc contributors
// SPDX-License-Identifier: MIT OR Apache-2.0

#include <dlfcn.h>
#include <openssl/evp.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

typedef unsigned char Byte;
typedef bool (*Hash)(const Byte *, size_t, size_t, size_t, Byte *);
typedef bool (*Verify)(const Byte *, size_t, const Byte *, size_t, const Byte *, size_t);
enum { MAX = 65536, ROWS = 32, LIMIT = 5 };
static Hash hashes[3][LIMIT];
static Verify verify[LIMIT];
static _Alignas(64) Byte data[MAX], shifted[MAX+1];
static Byte keys[ROWS][32], signatures[ROWS][64], messages[ROWS][1025];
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

// Same public fixtures as the existing verification benchmark.
static void sign_cases(size_t n) {
	for (int i = 0; i < ROWS; ++i) {
		Byte seed[32] = {0};
		seed[0] = messages[i][0] = (Byte)i;
		EVP_PKEY *key = EVP_PKEY_new_raw_private_key(EVP_PKEY_ED25519, NULL, seed, 32);
		EVP_MD_CTX *ctx = EVP_MD_CTX_new();
		size_t kl = 32, sl = 64;
		if (!ctx || !key || EVP_PKEY_get_raw_public_key(key, keys[i], &kl) != 1 || kl != 32 ||
		    EVP_DigestSignInit(ctx, NULL, NULL, NULL, key) != 1 ||
		    EVP_DigestSign(ctx, signatures[i], &sl, messages[i], n) != 1 || sl != 64) exit(4);
		EVP_MD_CTX_free(ctx);
		EVP_PKEY_free(key);
	}
}

static void run(int mode, size_t n, int offset, Byte *expected, bool timed) {
	const Byte *p = offset ? shifted+1 : data;
	size_t a = n < 32 ? n : 32, b = n < 64 ? n : 64;
	int calls = mode == 3 ? 128 : 2048 / (n / 128 + 1 + (n % 128 >= 112));
	if (!timed) calls = mode == 3 ? ROWS : 1;
	for (int r = 0; r <= (timed ? 4 * count : 0); ++r) {
		uint64_t times[LIMIT];
		for (int pos = 0; pos < count; ++pos) {
			int j = (r + pos * ((r/count)%2 ? count-1 : 1)) % count;
			Byte digest[64] = {0};
			uint64_t start = timed ? nanos() : 0;
			if (mode == 3) {
				Verify check = verify[j];
				for (int k = 0; k < calls; ++k) {
					int i = k % ROWS;
					if (!check(keys[i], 32, signatures[i], 64, messages[i], n)) exit(5);
					if (!timed && check(keys[i], 32, signatures[i], 64, messages[i], n+1)) exit(6);
				}
			} else {
				Hash hash = hashes[mode][j];
				for (int k = 0; k < calls; ++k)
					if (!hash(p, n, a, b, digest)) exit(7);
			}
			uint64_t end = timed ? nanos() : 0;
			if (timed && end <= start) exit(8);
			times[j] = end-start;
			if (mode != 3 && memcmp(digest, expected, 64)) exit(9);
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
		void *sha = load(argv[2+j], "sha512");
		hashes[0][j] = (Hash)dlsym(sha, "xllc_direct");
		hashes[1][j] = (Hash)dlsym(sha, "xllc_stream");
		hashes[2][j] = (Hash)dlsym(sha, "xllc_parts");
		verify[j] = (Verify)dlsym(load(argv[2+j], "ed25519"), "xllc_verify");
		if (!hashes[0][j] || !hashes[1][j] || !hashes[2][j] || !verify[j]) return 3;
	}
	int cases = argc - count - 2;
	Byte expected[cases][64];
	if (fread(data, 1, MAX, stdin) != MAX || fread(expected, 64, cases, stdin) != (size_t)cases) return 1;
	memcpy(shifted+1, data, MAX);
	const int sizes[] = {0, 32, 128, 1024};
	for (int timed = 0; timed <= 1; ++timed) {
		for (int i = 0; i < cases; ++i) {
			size_t n = strtoul(argv[2+count+i], NULL, 10);
			if (n > MAX) return 1;
			for (int offset = 0; offset < 2; ++offset)
				for (int mode = 0; mode < 3; ++mode)
					run(mode, n, offset, expected[i], timed);
		}
		for (int i = 0; i < 4; ++i) {
			sign_cases(sizes[i]);
			run(3, sizes[i], 0, NULL, timed);
		}
	}
	return 0;
}
