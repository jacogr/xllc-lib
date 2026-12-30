// Copyright (c) 2026 xllc contributors
// SPDX-License-Identifier: MIT OR Apache-2.0

#include <openssl/evp.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

typedef unsigned char Byte;
typedef bool Hash(const Byte *, size_t, size_t, size_t, Byte *);
extern Hash xllc_direct, xllc_stream, xllc_parts, rust_direct, rust_stream;
static EVP_MD *sha512;

static bool openssl_direct(const Byte *p, size_t n, size_t a, size_t b, Byte *out) {
	(void)a;
	(void)b;
	unsigned len = 0;
	return EVP_Digest(p, n, out, &len, sha512, NULL) == 1 && len == 64;
}

static bool openssl_stream(const Byte *p, size_t n, size_t a, size_t b, Byte *out) {
	EVP_MD_CTX *ctx = EVP_MD_CTX_new();
	unsigned len = 0;
	bool ok = ctx && EVP_DigestInit_ex(ctx, sha512, NULL) == 1 &&
		EVP_DigestUpdate(ctx, p, a) == 1 &&
		EVP_DigestUpdate(ctx, p + a, b - a) == 1 &&
		EVP_DigestUpdate(ctx, p + b, n - b) == 1 &&
		EVP_DigestFinal_ex(ctx, out, &len) == 1 && len == 64;
	EVP_MD_CTX_free(ctx);
	return ok;
}

static uint64_t nanos(void) {
	struct timespec t;
	if (clock_gettime(CLOCK_MONOTONIC, &t)) exit(2);
	return (uint64_t)t.tv_sec * 1000000000 + t.tv_nsec;
}

enum { MAX_BYTES = 65536, ARMS = 7, ROUNDS = 28 };
static Hash *const hashes[ARMS] = {
	xllc_direct, rust_direct, openssl_direct, xllc_stream, rust_stream, openssl_stream, xllc_parts
};

static int run_case(const Byte *p, size_t n, int offset, const Byte *expected, bool timed) {
	size_t a = n < 32 ? n : 32, b = n < 64 ? n : 64;
	// Include the padding block(s) in the work budget.
	size_t calls = timed ? 4096 / (n / 128 + 1 + (n % 128 >= 112)) : 1;
	// Round zero warms up. Each arm occupies each position four times.
	for (int r = 0; r <= (timed ? ROUNDS : 0); ++r) {
		uint64_t times[ARMS];
		for (int pos = 0; pos < ARMS; ++pos) {
			int step = (r / ARMS) % 2 ? ARMS - 1 : 1;
			int j = (r + step * pos) % ARMS;
			Hash *hash = hashes[j];
			Byte out[64];
			memset(out, 0, sizeof out);
			uint64_t start = timed ? nanos() : 0;
			for (size_t k = 0; k < calls; ++k)
				if (!hash(p, n, a, b, out)) return 3;
			uint64_t end = timed ? nanos() : 0;
			if (timed && end <= start) return 2;
			times[j] = end - start;
			if (memcmp(out, expected, 64)) {
				fprintf(stderr, "SHA-512 mismatch, arm %d, %zu bytes, offset %d\n", j, n, offset);
				return 4;
			}
		}
		if (r) {
			printf("%zu %d %d %zu", n, offset, r, calls);
			for (int j = 0; j < ARMS; ++j) printf(" %llu", (unsigned long long)times[j]);
			putchar('\n');
		}
	}
	return 0;
}

// Validate every path, size and alignment before starting any timer.
int main(int argc, char **argv) {
	static _Alignas(64) Byte aligned[MAX_BYTES], shifted[MAX_BYTES + 1];
	sha512 = EVP_MD_fetch(NULL, "SHA512", NULL);
	if (!sha512 || argc < 2 || fread(aligned, 1, MAX_BYTES, stdin) != MAX_BYTES) return 1;
	memcpy(shifted + 1, aligned, MAX_BYTES);
	Byte (*expected)[64] = calloc(argc, 64);
	if (!expected || fread(expected + 1, 64, argc - 1, stdin) != (size_t)argc - 1 ||
	    fgetc(stdin) != EOF || ferror(stdin)) return 1;
	printf("%s\n", OpenSSL_version(OPENSSL_VERSION));
	for (int timed = 0; timed <= 1; ++timed) {
		for (int i = 1; i < argc; ++i) {
			size_t n = strtoul(argv[i], NULL, 10);
			if (n > MAX_BYTES) return 1;
			for (int offset = 0; offset <= 1; ++offset) {
				const Byte *p = offset ? shifted + 1 : aligned;
				int status = run_case(p, n, offset, expected[i], timed);
				if (status) return status;
			}
		}
	}
	free(expected);
	EVP_MD_free(sha512);
	return 0;
}
