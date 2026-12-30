// Copyright (c) 2026 xllc contributors
// SPDX-License-Identifier: MIT OR Apache-2.0

use sha2::{Digest, Sha256, Sha512};
use sha3::{Digest as _, Keccak256};
use std::slice;

// The driver supplies a readable non-null input, ordered cut points within
// that input and a separate writable output of the selected size for every call.
macro_rules! adapters {
    ($hash:ty, $size:literal, $direct:ident, $stream:ident) => {
        #[no_mangle]
        pub unsafe extern "C" fn $direct(
            p: *const u8,
            n: usize,
            _: usize,
            _: usize,
            out: &mut [u8; $size],
        ) -> bool {
            *out = <$hash>::digest(slice::from_raw_parts(p, n)).into();
            true
        }

        #[no_mangle]
        pub unsafe extern "C" fn $stream(
            p: *const u8,
            n: usize,
            a: usize,
            b: usize,
            out: &mut [u8; $size],
        ) -> bool {
            let bytes = slice::from_raw_parts(p, n);
            let mut hash = <$hash>::new();
            hash.update(&bytes[..a]);
            hash.update(&bytes[a..b]);
            hash.update(&bytes[b..]);
            *out = hash.finalize().into();
            true
        }
    };
}

adapters!(Sha256, 32, rust256_direct, rust256_stream);
adapters!(Sha512, 64, rust512_direct, rust512_stream);
adapters!(Keccak256, 32, keccak_direct, keccak_stream);
