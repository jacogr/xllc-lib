<!--
Copyright (c) 2026 xllc contributors
Copyright (c) 2026 ragnarox contributors
SPDX-License-Identifier: MIT OR Apache-2.0
-->

# Ed25519 public verification

Adapted from [Ragnaröx](https://github.com/jacogr/ragnarox/tree/eda96430f32cc0802f244f5a6bf015ea96d8dbb6/lib/crypto)
with the [earlier scalar and vector selection](https://github.com/jacogr/ragnarox/blob/2769881623404348c5d7c20c56e949fba6581f17/lib/crypto/ed25519window.xlls).
See [LICENSE-ragnarox](LICENSE-ragnarox) for the source and test notices.
The archived [RustCrypto notices](../hashing/LICENSE-RustCrypto) cover the [ARM SHA-512 compressor](../hashing/sha512arm.xlls).

## Target selection

The target architecture and OS select one point loop at compile time.
Linux AArch64 and wasm32 use the scalar projective loop. Darwin AArch64
and x86-64 use four packed lanes. There is no runtime CPU probe. The OS
split reflects measurements on specific hosts and may not suit every CPU.

Import the verifier with the normal library and LLVM roots. The compiler
needs a target profile with architecture and OS information for the guards.
Opaque triples do not provide these properties.

On Darwin AArch64, verification inherits the [Apple M1 instruction
requirement](../../README.md#ed25519-verification-and-sha-512) from
SHA-512, including when generating code from saved IR or bitcode.
All other supported profiles use the portable SHA-512 compressor,
independently of the point loop.

Run `make test-llvm` with `LLVM_BINDINGS_DIR` set to test the selected
implementation at `-O0` and `-O3`. For a same-host comparison, run
`make test-crypto-variants`. That target substitutes each loop in a
temporary library copy and runs the Ed25519 verdict fixtures at both
optimization levels.

## Benchmarks

`make bench-ed25519` runs the default path at `-O3` with x86-64-v3 and
generic tuning on Linux x86-64. It compares ed25519-zebra 4.1.0 (Cargo
release with the [benchmark target settings](../../README.md#benchmarks))
and host OpenSSL in one process. All three prepare the
public key on each call. Every engine must accept 64 generated signatures
per size and reject the corresponding extended messages before timing.
These ordinary valid inputs measure speed only. The libraries can differ
on other inputs.

After warmup, twelve rounds rotate through all six execution orders twice.
Each timing covers 384 calls. The summary shows median times and the
median of paired time ratios. Below 1.0× means XLLC was faster. See
`build/bench/ed25519/rounds.txt` for message length, round and microseconds
per call in XLLC, Zebra, OpenSSL order.

## Ed25519 verification arithmetic

These internal helpers operate on public verification inputs only. They
branch on public values. Do not use them for secret-key operations.

The point and scalar arithmetic follows [TweetNaCl.js 1.0.3, nacl.js](https://github.com/dchest/tweetnacl-js/blob/5bf1ff5fa15e89ae249401b0d5aa54c5c5955041/nacl.js),
ported in 2014 by Dmitry Chestnykh and Devi Mandiri from TweetNaCl
20140427. The upstream code is public domain. See the verbatim
[Unlicense](UNLICENSE).

## Field representation

[ed25519field.xlls](ed25519field.xlls) adapts FieldElement51 from
[curve25519-dalek 4.1.3](https://github.com/dalek-cryptography/curve25519-dalek/blob/5312a0311ec40df95be953eacfa8a11b9a34bc54/curve25519-dalek/src/backend/serial/u64/field.rs).
See [LICENSE-dalek](LICENSE-dalek) for the upstream BSD notices, conditions
and disclaimers. Include these with source and binary distributions.

Five little-endian unsigned limbs use radix R = 2^51 modulo p = R^5 − 19.
Decoding uses overlapping unaligned little-endian loads to keep the low
255 bits. Equality and parity use canonical limbs directly.

Keep multiplication and subtraction inputs below 8R per limb. In each
product, scaling a limb by 19 fits below 2^59. Each folded coefficient
including its incoming carry is below 77 × 2^108 + 2^64 < 2^115,
so the carry after shifting by 51 fits in 64 bits. The final coefficient
has only five unscaled products. Its carry is below 5 × 2^57 + 2^13.
Multiplying this by 19 and adding a digit below R fits in 64 bits.
Carry once more from limb zero into limb one. The result has digits
below R except limb one, which is below R + 8192.

Squaring follows one iteration of FieldElement51::pow2k from the
same serial backend. Five diagonal terms and ten doubled cross terms
produce exactly the coefficients of multiplication with equal inputs.
All terms are nonnegative, so even the doubled intermediate sums are
bounded by their final coefficients. The same 128-bit accumulation
and carry bounds apply. Point decoding uses this operation when
the two factors coincide.

Subtraction adds the digits of p scaled by 16 before subtracting,
so each difference is nonnegative and below 24R. Weak reduction masks
each limb and adds the previous limb's original carry, multiplying the
top carry by 19 on wrap. Each resulting limb is below R + 19 × 23.
For canonicalization even arbitrary unsigned 64-bit inputs reduce to
limbs below R + 19 × 8192, giving a representative h below 2p.
The carry out of h + 19 gives q = floor(h/p). The low 255 bits of
h + 19q represent h − pq.

## Extended points

[ed25519point.xlls](ed25519point.xlls) ports unpackneg, add,
scalarmult and the base point from scalarbase. Coordinates are (X,Y,Z,T)
with x = X/Z, y = Y/Z and XY = ZT. The constants D, D2, I, X and Y
are expressed directly in radix 2^51. Addition takes two immutable points
and returns a fresh point. Field decoding, multiplication
and subtraction return limbs below R + 8192. The unpacked joint result
has limbs below 1.006R, so adding its X and Y limbs stays below 2.012R.
The largest deferred sum is
2Z₁Z₂ + 2dT₁T₂ after the products, so each limb is below
3 × (R + 8192) < 8R. Subtraction reduces before returning.

The square-root exponent uses the fixed addition chain from
[curve25519-dalek 4.1.3 field.rs](https://github.com/dalek-cryptography/curve25519-dalek/blob/5312a0311ec40df95be953eacfa8a11b9a34bc54/curve25519-dalek/src/field.rs)
(pow22501 and pow_p58). See [LICENSE-dalek](LICENSE-dalek).
Starting with x^31, squaring x^(2^m − 1) n times and multiplying by
x^(2^n − 1) gives x^(2^(m+n) − 1). The chain builds exponents with
5, 10, 20, 40, 50, 100, 200 and 250 consecutive one bits. Two final
squares and a multiplication by x give x^(2^252 − 3), including for
zero. Each operation restores the field product bound.

## Public double-scalar multiplication

[ed25519window.xlls](ed25519window.xlls) adapts the variable-time
[serial double-scalar loop](https://github.com/dalek-cryptography/curve25519-dalek/blob/5312a0311ec40df95be953eacfa8a11b9a34bc54/curve25519-dalek/src/backend/serial/scalar_mul/vartime_double_base.rs)
from curve25519-dalek 4.1.3, its scalar.rs non-adjacent form and
backend/serial/curve_models/mod.rs formulas. [ed25519base.xlls](ed25519base.xlls)
uses AFFINE_ODD_MULTIPLES_OF_BASEPOINT from backend/serial/u64/constants.rs
at the same revision. See [LICENSE-dalek](LICENSE-dalek). The original
single-scalar ladder remains available for comparison.

For the negative public key Q, compute [S]B + [h]Q. Width 8 for S uses
64 fixed odd multiples of B in affine Niels form (y+x, y−x, 2dxy).
Width 5 for h uses eight odd multiples of Q in projective Niels form
(Y+X, Y−X, Z, 2dT), built on every call. Starting with Q and adding 2Q
seven times works for small-order inputs too. No inversion is needed.

At position i the remaining integer is floor(k / 2^i) plus a carry
of zero or one. If even, divide by two and retain that carry. If odd,
emit its centered residue modulo 2^w and divide the difference by 2^w.
This skips w−1 zeros and leaves a carry of zero or one. Digit 256
absorbs a final carry for full-width inputs. The largest byte read
is 33 in the zero-padded 34-byte buffer. Nonzero digits are odd with
magnitude at most 127 or 15, so halving the magnitude selects indices
0–63 or 0–7. The last affine coordinate has index 3 × 63 + 2 = 191.
Recoding preserves each integer exactly without a subgroup assumption.

Each shared doubling advances both prefixes. Mixed addition handles
a negative digit by exchanging the two sum and difference coordinates
and reversing the sign of the 2dT term. The packed loop retains an extended
point with one coordinate per lane. Only the final result returns to
radix 2^51 for the cofactored comparison. Branches and table indices
depend on public digits only.

## Four-lane point arithmetic

[ed25519vector.xlls](ed25519vector.xlls) adapts the public point operations in
[edwards.rs](https://github.com/dalek-cryptography/curve25519-dalek/blob/5312a0311ec40df95be953eacfa8a11b9a34bc54/curve25519-dalek/src/backend/vector/avx2/edwards.rs)
and the four-way field arithmetic in
[field.rs](https://github.com/dalek-cryptography/curve25519-dalek/blob/5312a0311ec40df95be953eacfa8a11b9a34bc54/curve25519-dalek/src/backend/vector/avx2/field.rs)
from curve25519-dalek 4.1.3. See [LICENSE-dalek](LICENSE-dalek).
The same portable LLVM vector operations serve both native architectures.
Scalar arithmetic handles decoding, odd table construction and the final check.
Use only for public verification.

Each of ten digits stores four independent 32-bit lanes. The radix Bᵢ
alternates between 2^26 and 2^25 starting at digit zero. The weight is
2^ceil(51i/2). Odd times odd therefore gets a factor of two. Products with
i+j ≥ 10 get a factor of 19. The square doubles off-diagonal terms.

Both kernel inputs must be below 3.1 Bᵢ. Multiplication by 19 fits in
32 bits even at the largest even digit. Doubling an odd digit also fits.
The maximum folded sum at these limits is 5,388,309,235,448,760,258.
One way to check this is to substitute floor(3.1 Bᵢ) for every digit in
the ten nonnegative convolutions. Each incoming carry is below 2^38
before wrapping, so each accumulation stays below 2^63. Carry 0 through
3 and 4 through 7 independently, then 4 and 8, then 9 with factor 19
into 0, then 0 into 1. The wrapped carry fits in 64 bits. Bounding each
masked digit by Bᵢ − 1 gives excess at most 1825 at digit 1 and 1133
at digit 5. All outputs are below 1.005 Bᵢ.

The accumulator starts at (0,1,1,0). Doubling squares at most 2.01 Bᵢ.
Each subtraction adds the corresponding digit of 2p before subtracting
a reduced digit. The largest loose doubling digit is below 5.015 Bᵢ.
One parallel carry pass adds at most 5 to each masked digit, or 95 to
digit zero, restoring the 1.005 Bᵢ bound. Mixed addition uses reduced
inputs in each difference and sum, giving at most 3.005 Bᵢ per digit.
The cached tuple is (Y−X,Y+X,2Z,2dT) with sign applied before packing.
Scalar products, weak subtraction, sums of two reduced fields and fixed
table entries all have limbs below 2.01 times 2^51. Splitting them at
bit 26 thus also respects the kernel bound. Recombining reduced pairs
gives limbs below 1.005 times 2^51 plus 1.005, within the scalar limits.

## Cofactored comparison

Decoding returns the negated point, retaining
the original bytes separately for the challenge. As in unpackneg, a
second square-root candidate is needed only if the first fails.
[ZIP 215](https://zips.z.cash/zip-0215) permits unreduced y and both
signs for x = 0. Check the cofactored difference with three doublings
and X = 0, Y = Z, Z ≠ 0, avoiding inversion and re-encoding.

## Verification

Import `@ed25519.verify` from `<lib:crypto/ed25519>`. Pass the public
key (32 bytes), message and signature (64 bytes) as borrowed `%Bytes`
in that order. The result is a Boolean. Callers supply any protocol
domain prefix as part of the message. There is no signing API.

[ed25519.xlls](ed25519.xlls) implements the plain Ed25519 verification
equation from [RFC 8032 §5.1.7](https://www.rfc-editor.org/rfc/rfc8032#section-5.1.7)
with [ZIP 215](https://zips.z.cash/zip-0215) validation as specified in
[notation.tex](https://github.com/gavofyork/graypaper/blob/b7044addaf48a09f235531f6188c5e7418bed410/text/notation.tex). It checks
S < L and decodes both the public key A and signature point R.
It hashes the original bytes R ‖ A ‖ message using the streaming
[SHA-512](../hashing/sha512.xlls) implementation. With h equal to that
digest reduced modulo L, it accepts exactly when
[8]([S]B − [h]A − R) is the identity. This replaces the upstream
packed-point comparison and avoids copying the message.

[ed25519scalar.xlls](ed25519scalar.xlls) ports reduce and modL.
The signature scalar is compared directly, never reduced. Only the
challenge uses signed byte coefficients. Each high coefficient starts
at most 255 in magnitude. Each folded digit is recentered to [−128,127].
The final carry can reach a given position directly only once, as the
fold moves down one byte at a time. With a coefficient bound of 256,
the product is at most 16 × 256 × 255. Including the incoming carry
and rounding offset keeps the intermediate below 2^21 in magnitude
and the outgoing carry below 8192. The last four order digits in each
fold are zero. Those four carry steps reduce the carry magnitude to
at most one, preserving the bound. The final high-nibble correction
has magnitude at most 16 times a byte. Signed shifts replace floor
division, and the final two passes from modL are combined by propagating
each corrected carry to the next byte before reducing that byte.
