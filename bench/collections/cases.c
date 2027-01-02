// Copyright (c) 2026, 2027 xllc contributors
// SPDX-License-Identifier: MIT OR Apache-2.0

#ifndef __APPLE__
#define _POSIX_C_SOURCE 200809L
#endif
#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>

// Pass descriptors by pointer to avoid platform-specific aggregate returns.
typedef struct { const char *data; uint64_t len; } Str;
extern uint64_t bench_hash(const Str *);
extern uint64_t bench_strings(const Str *, const Str *, int64_t *, uint64_t,
                              uint64_t, uint64_t, uint64_t *);
extern uint64_t bench_numbers(const int64_t *, int64_t *, uint64_t, uint64_t *);

uint64_t bench_clock(void) {
#ifdef __APPLE__
    return clock_gettime_nsec_np(CLOCK_UPTIME_RAW);
#else
    struct timespec t;
    if (clock_gettime(CLOCK_MONOTONIC, &t)) abort();
    return (uint64_t)t.tv_sec * 1000000000 + t.tv_nsec;
#endif
}

enum { large = 8192, operations = 32768 };
static char storage[2 * large][160];
static Str keys[2 * large], stream[large];
static int64_t numbers[large], ids[large], expected[large];

static void generate(int n, int paths, int collide) {
    unsigned candidate = 0;
    for (int i = 0; i < 2 * n; ++i) {
        do {
            int len = snprintf(storage[i], sizeof storage[i], paths
                ? "/workspace/compiler/stage-2/module/collections/implementation/generated/source_%08x.xlls"
                : "tmp_%08x", candidate++ * 2654435761u);
            if (len <= 0 || (size_t)len >= sizeof storage[i]) abort();
            keys[i] = (Str){ storage[i], (uint64_t)len };
        } while (collide && (bench_hash(&keys[i]) & 15) != 15);
    }
}

enum mode { borrow, intern, lookup, integer };

static void sample(const char *kind, const char *name, enum mode mode,
                   int n, int duplicates, int miss, int control) {
    int unique = n / duplicates;
    for (int i = 0; i < n; ++i) {
        // Eight passes over the same dense prefix for duplicate-heavy runs.
        numbers[i] = i;
        expected[i] = miss ? -1 : i % unique;
        stream[i] = keys[i % unique + (miss ? n : 0)];
    }
    uint64_t total = 0, cap = 0;
    for (int batch = 0; batch < operations / n; ++batch) {
        for (int i = 0; i < n; ++i) ids[i] = -2;
        uint64_t elapsed = mode == integer
            ? bench_numbers(numbers, ids, n, &cap)
            : bench_strings(keys, stream, ids, n, unique, mode, &cap);
        if (!elapsed || cap < (uint64_t)unique || (control && cap <= 16)) {
            fprintf(stderr, "%s %s n=%d failed invariant or clock check\n", kind, name, n);
            exit(1);
        }
        total += elapsed;
        for (int i = 0; i < n; ++i) {
            if (ids[i] != expected[i]) {
                fprintf(stderr, "%s %s n=%d op=%d expected %" PRId64 " got %" PRId64 "\n",
                        kind, name, n, i, expected[i], ids[i]);
                exit(1);
            }
        }
    }
    if (!control)
        printf("%s %s %d %d %d %" PRIu64 " %" PRIu64 "\n",
               kind, name, n, unique, operations, cap, total);
}

int main(void) {
    // All keys initially probe the last slot, wrapping before the first resize.
    generate(32, 0, 1);
    sample("wrap", "insert", borrow, 32, 1, 0, 1);
    sample("wrap", "intern", intern, 32, 1, 0, 1);
    for (int n = 64; n <= large; n *= 128) {
        sample("i64", "insert", integer, n, 1, 0, 0);
        for (int paths = 0; paths <= 1; ++paths) {
            const char *kind = paths ? "path" : "ident";
            generate(n, paths, 0);
            sample(kind, "insert", borrow, n, 1, 0, 0);
            sample(kind, "intern", intern, n, 1, 0, 0);
            sample(kind, "insert-mix", borrow, n, 8, 0, 0);
            sample(kind, "intern-mix", intern, n, 8, 0, 0);
            sample(kind, "hit", lookup, n, 1, 0, 0);
            sample(kind, "miss", lookup, n, 1, 1, 0);
        }
    }
    return 0;
}
