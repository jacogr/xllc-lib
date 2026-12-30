// Copyright (c) 2026 xllc contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
use ed25519_zebra::{Signature, VerificationKey};
// Verify one raw input with key preparation inside the timed region.
#[no_mangle]
pub unsafe extern "C" fn zebra(k:*const u8, kl:usize, s:*const u8, sl:usize,m:*const u8,ml:usize)->bool{
 let key=VerificationKey::try_from(std::slice::from_raw_parts(k,kl)).unwrap();
 let sig=Signature::from_slice(std::slice::from_raw_parts(s,sl)).unwrap();
 key.verify(&sig,std::slice::from_raw_parts(m,ml)).is_ok()
}
