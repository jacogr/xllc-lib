// Copyright (c) 2026 xllc contributors
// SPDX-License-Identifier: MIT OR Apache-2.0

use fnv::FnvHasher;
use std::{hash::Hasher, slice};

// The driver supplies readable input, a cut within it and separate output.
#[no_mangle]
pub unsafe extern "C" fn rust_direct(p: *const u8, n: usize, _: usize, out: &mut [u8; 8]) {
    let mut hasher = FnvHasher::default();
    hasher.write(slice::from_raw_parts(p, n));
    *out = hasher.finish().to_le_bytes();
}

#[no_mangle]
pub unsafe extern "C" fn rust_stream(p: *const u8, n: usize, cut: usize, out: &mut [u8; 8]) {
    let input = slice::from_raw_parts(p, n);
    let mut hasher = FnvHasher::default();
    hasher.write(&input[..cut]);
    hasher.write(&[]);
    hasher.write(&input[cut..]);
    *out = hasher.finish().to_le_bytes();
}
