// Copyright (c) 2026 xllc contributors
// SPDX-License-Identifier: MIT OR Apache-2.0

#include <openssl/evp.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>

typedef unsigned char Byte;
typedef bool (*Verify)(const Byte *, const Byte *, const Byte *, size_t);
extern bool xllc_verify(const Byte *, uint64_t, const Byte *, uint64_t, const Byte *, uint64_t);
extern bool zebra_verify(const Byte *, const Byte *, const Byte *, size_t);
extern int openssl_verify(const Byte *, const Byte *, const Byte *, size_t);
enum { ROWS = 64, CALLS = 384, ROUNDS = 12 };
static Byte keys[ROWS][32], signatures[ROWS][64], messages[ROWS][1025];

// Pass each public input to the XLLC slice adapter with its exact size.
static bool native(const Byte *key, const Byte *sig, const Byte *msg, size_t n) {
	return xllc_verify(key, 32, sig, 64, msg, n);
}

// Require a successful verification, including raw EVP key setup.
static bool openssl(const Byte *key, const Byte *sig, const Byte *msg, size_t n) {
	int result = openssl_verify(key, sig, msg, n);
	// An EVP error cannot count as a successful negative control.
	if (result < 0) exit(4);
	return result == 1;
}

// Construct reproducible public fixtures outside the timing loop.
static bool prepare(size_t i, size_t n) {
	Byte seed[32] = {0};
	seed[0] = messages[i][0] = (Byte)i;
	EVP_PKEY *k = EVP_PKEY_new_raw_private_key(EVP_PKEY_ED25519, NULL, seed, sizeof seed);
	EVP_MD_CTX *ctx = EVP_MD_CTX_new();
	size_t kl = sizeof keys[i], sl = sizeof signatures[i];
	bool ok = k && ctx && EVP_PKEY_get_raw_public_key(k, keys[i], &kl) == 1 &&
		kl == sizeof keys[i] && EVP_DigestSignInit(ctx, NULL, NULL, NULL, k) == 1 &&
		EVP_DigestSign(ctx, signatures[i], &sl, messages[i], n) == 1 && sl == sizeof signatures[i];
	EVP_MD_CTX_free(ctx);
	EVP_PKEY_free(k);
	return ok;
}

// Use a monotonic wall clock. Reject clock failures in the caller.
static int64_t nanos(void) {
	struct timespec t;
	if (clock_gettime(CLOCK_MONOTONIC, &t)) return -1;
	return (int64_t)t.tv_sec * 1000000000 + t.tv_nsec;
}

// Include each permutation twice after warmup. Keep every result observable.
int main(void) {
	const size_t lengths[] = {0, 32, 128, 1024};
	const Verify verify[] = {native, zebra_verify, openssl};
	const int order[6][3] = {{0,1,2},{1,2,0},{2,0,1},{2,1,0},{1,0,2},{0,2,1}};
	fprintf(stderr, "%s\n", OpenSSL_version(OPENSSL_VERSION));
	for (size_t z = 0; z < sizeof lengths / sizeof lengths[0]; ++z) {
		size_t n = lengths[z];
		for (size_t i = 0; i < ROWS; ++i) {
			// Check valid and altered messages on all three engines before timing.
			if (!prepare(i, n)) return 1;
			for (int j = 0; j < 3; ++j) {
				if (!verify[j](keys[i], signatures[i], messages[i], n) ||
				    verify[j](keys[i], signatures[i], messages[i], n + 1)) return 2;
			}
		}
		for (int r = 0; r <= ROUNDS; ++r) {
			double us[3];
			for (int a = 0; a < 3; ++a) {
				int j = order[r % 6][a], accepted = 0;
				int64_t start = nanos();
				for (int k = 0; k < CALLS; ++k) {
					int i = k % ROWS;
					accepted += verify[j](keys[i], signatures[i], messages[i], n);
				}
				int64_t end = nanos();
				// Stop on invalid timings or any different verdict.
				if (accepted != CALLS || start < 0 || end <= start) return 3;
				us[j] = (double)(end - start) / (1000 * CALLS);
			}
			// Exclude only the warmup.
			if (r) printf("%zu %d %.6f %.6f %.6f\n", n, r, us[0], us[1], us[2]);
		}
	}
	return 0;
}
