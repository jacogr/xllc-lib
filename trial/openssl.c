// Copyright (c) 2026 ragnarox contributors
// SPDX-License-Identifier: MIT OR Apache-2.0

#include <openssl/evp.h>

// Benchmark only. Each verification includes a fresh raw key and context.
int openssl_verify(const unsigned char key[32], const unsigned char sig[64],
                   const unsigned char *msg, size_t len) {
	EVP_PKEY *pub = EVP_PKEY_new_raw_public_key_ex(NULL, "ED25519", NULL, key, 32);
	EVP_MD_CTX *ctx = EVP_MD_CTX_new();
	int result = -1;
	// Only verify after successful allocation and initialization. Setup errors stay fatal.
	if (pub && ctx && EVP_DigestVerifyInit(ctx, NULL, NULL, NULL, pub) == 1)
		result = EVP_DigestVerify(ctx, sig, 64, msg, len);
	EVP_MD_CTX_free(ctx);
	EVP_PKEY_free(pub);
	return result;
}

// Report the library actually linked into the runner.
const char *openssl_version(void) {
	return OpenSSL_version(OPENSSL_VERSION);
}

// Distinguish the system library build from the local shim compiler flags.
const char *openssl_flags(void) {
	return OpenSSL_version(OPENSSL_CFLAGS);
}
