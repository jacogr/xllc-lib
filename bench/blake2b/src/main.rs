// Copyright (c) 2026 xllc contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
// Adapted from Ragnaröx. Copyright (c) 2026 ragnarox contributors.

use blake2b_simd::Params;
use std::ffi::{c_char, CStr, CString};
use std::hint::black_box;
use std::io::{self, Read};
use std::time::Instant;

type Digest = [u8; 32];
type Hash = unsafe extern "C" fn(*const u8, u64, *mut u8);

#[link(name = "sodium")]
extern "C" {
    fn sodium_init() -> i32;
    fn sodium_version_string() -> *const c_char;
    fn crypto_generichash_blake2b(
        out: *mut u8,
        len: usize,
        input: *const u8,
        n: u64,
        key: *const u8,
        key_len: usize,
    ) -> i32;
}

// Load each revision locally so their identically named symbols stay separate.
// Both bridges use Hash's ABI. Keep the libraries loaded until process exit.
unsafe fn bridge(path: &str, name: &CStr) -> Hash {
    let path = CString::new(path).unwrap();
    let handle = libc::dlopen(path.as_ptr(), libc::RTLD_LOCAL | libc::RTLD_NOW);
    assert!(!handle.is_null(), "cannot load {path:?}");
    let symbol = libc::dlsym(handle, name.as_ptr());
    assert!(!symbol.is_null(), "missing {name:?}");
    std::mem::transmute::<*mut libc::c_void, Hash>(symbol)
}

fn native(hash: Hash, input: &[u8]) -> Digest {
    let mut out = [0; 32];
    unsafe { hash(input.as_ptr(), input.len() as u64, out.as_mut_ptr()) };
    out
}

fn sodium(input: &[u8]) -> Digest {
    let mut out = [0; 32];
    let rc = unsafe {
        crypto_generichash_blake2b(
            out.as_mut_ptr(),
            out.len(),
            input.as_ptr(),
            input.len() as u64,
            std::ptr::null(),
            0,
        )
    };
    assert_eq!(rc, 0);
    out
}

fn measure(input: &[u8], calls: usize, hash: impl Fn(&[u8]) -> Digest) -> u128 {
    let start = Instant::now();
    for _ in 0..calls {
        black_box(hash(black_box(input)));
    }
    let elapsed = start.elapsed().as_nanos();
    assert!(elapsed > 0);
    elapsed
}

fn main() {
    let args: Vec<_> = std::env::args().skip(1).collect();
    let (direct, old, stream) = unsafe {
        assert!(sodium_init() >= 0);
        eprintln!(
            "libsodium {}",
            CStr::from_ptr(sodium_version_string()).to_str().unwrap()
        );
        (
            bridge(&args[0], c"direct"),
            bridge(&args[1], c"direct"),
            bridge(&args[0], c"stream"),
        )
    };
    let [shared, shared_stream, loop_direct, forced, loop_stream] = unsafe {
        [
            bridge(&args[2], c"direct"),
            bridge(&args[2], c"stream"),
            bridge(&args[3], c"direct"),
            bridge(&args[4], c"direct"),
            bridge(&args[3], c"stream"),
        ]
    };
    let mut params = Params::new();
    params.hash_length(32);
    let simd = |input: &[u8]| -> Digest { params.hash(input).as_bytes().try_into().unwrap() };

    // Validate the entire inventory before timing any implementation.
    let mut stdin = io::stdin().lock();
    let mut cases = Vec::new();
    for arg in &args[5..] {
        let n: usize = arg.parse().unwrap();
        let mut expected = [0; 32];
        let mut bytes = vec![0; n];
        stdin.read_exact(&mut expected).unwrap();
        stdin.read_exact(&mut bytes).unwrap();
        for offset in 0..=1 {
            let mut storage = vec![0; n + 65];
            let start = storage.as_ptr().align_offset(64) + offset;
            let input = &mut storage[start..start + n];
            input.copy_from_slice(&bytes);
            for hash in [
                direct,
                old,
                stream,
                shared,
                shared_stream,
                loop_direct,
                forced,
                loop_stream,
            ] {
                assert_eq!(native(hash, input), expected, "{n} bytes offset {offset}");
            }
            assert_eq!(simd(input), expected);
            assert_eq!(sodium(input), expected);
            cases.push((storage, start, n, offset));
        }
    }
    assert!(!cases.is_empty() && stdin.bytes().next().is_none());

    for (storage, start, n, offset) in cases {
        let input = &storage[start..start + n];
        let calls = 8192 / n.div_ceil(128).max(1);
        // Warm up once, then rotate all ten positions forward and backward.
        for round in 0..=20 {
            let mut times = [0; 10];
            for pos in 0..10 {
                let step = if round % 20 < 10 { 1 } else { 9 };
                let arm = (round + step * pos) % 10;
                times[arm] = match arm {
                    0 => measure(input, calls, |b| native(direct, b)),
                    1 => measure(input, calls, |b| native(old, b)),
                    2 => measure(input, calls, |b| native(stream, b)),
                    3 => measure(input, calls, simd),
                    4 => measure(input, calls, sodium),
                    5 => measure(input, calls, |b| native(shared, b)),
                    6 => measure(input, calls, |b| native(shared_stream, b)),
                    7 => measure(input, calls, |b| native(loop_direct, b)),
                    8 => measure(input, calls, |b| native(forced, b)),
                    _ => measure(input, calls, |b| native(loop_stream, b)),
                };
            }
            if round > 0 {
                let [x, o, t, b, s, h, u, l, f, v] = times;
                println!("{n} {offset} {round} {calls} {x} {o} {t} {b} {s} {h} {u} {l} {f} {v}");
            }
        }
    }
}
