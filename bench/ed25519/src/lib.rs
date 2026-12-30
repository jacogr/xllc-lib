// Copyright (c) 2026 xllc contributors
// SPDX-License-Identifier: MIT OR Apache-2.0

use ed25519_zebra::{Signature, VerificationKey};

/// Verify a raw key inside the timed region.
///
/// # Safety
/// The harness passes live, non-null byte arrays of the supplied lengths.
#[no_mangle]
pub unsafe extern "C" fn zebra_verify(key: *const u8, sig: *const u8, msg: *const u8, n: usize) -> bool {
    let key = VerificationKey::try_from(std::slice::from_raw_parts(key, 32)).unwrap();
    let signature = Signature::from_slice(std::slice::from_raw_parts(sig, 64)).unwrap();
    key.verify(&signature, std::slice::from_raw_parts(msg, n)).is_ok()
}
