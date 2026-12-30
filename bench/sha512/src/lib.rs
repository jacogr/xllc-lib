// Copyright (c) 2026 xllc contributors
// SPDX-License-Identifier: MIT OR Apache-2.0

use sha2::{Digest, Sha512};
use std::slice;

// The driver supplies a readable non-null input, ordered cut points within
// that input and a separate writable 64-byte output for every call.
#[no_mangle]
pub unsafe extern "C" fn rust_direct(
    p: *const u8,
    n: usize,
    _: usize,
    _: usize,
    out: &mut [u8; 64],
) -> bool {
    *out = Sha512::digest(slice::from_raw_parts(p, n)).into();
    true
}

#[no_mangle]
pub unsafe extern "C" fn rust_stream(
    p: *const u8,
    n: usize,
    a: usize,
    b: usize,
    out: &mut [u8; 64],
) -> bool {
    let bytes = slice::from_raw_parts(p, n);
    let mut hash = Sha512::new();
    hash.update(&bytes[..a]);
    hash.update(&bytes[a..b]);
    hash.update(&bytes[b..]);
    *out = hash.finalize().into();
    true
}
