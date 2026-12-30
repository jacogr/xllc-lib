// Copyright (c) 2026 xllc contributors
// SPDX-License-Identifier: MIT OR Apache-2.0

use std::slice;

// The driver supplies readable input, a cut within it and separate output.
#[no_mangle]
pub unsafe extern "C" fn rust_direct(p: *const u8, n: usize, _: usize, out: &mut [u8; 32]) {
    *out = *blake3::hash(slice::from_raw_parts(p, n)).as_bytes();
}

#[no_mangle]
pub unsafe extern "C" fn rust_stream(p: *const u8, n: usize, cut: usize, out: &mut [u8; 32]) {
    let input = slice::from_raw_parts(p, n);
    let mut hasher = blake3::Hasher::new();
    hasher.update(&input[..cut]);
    hasher.update(&[]);
    hasher.update(&input[cut..]);
    *out = *hasher.finalize().as_bytes();
}
