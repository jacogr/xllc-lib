# Copyright (c) 2026, 2027 xllc contributors
# SPDX-License-Identifier: MIT OR Apache-2.0

"""Summarize fixture rows, alternating two executables for matched runs."""

import argparse
import statistics
import subprocess


def sample(binary):
    rows = {}
    for line in subprocess.check_output([binary], text=True).splitlines():
        *key, operations, capacity, elapsed = line.split()
        key = (*key, operations)
        if key in rows or min(int(operations), int(capacity), int(elapsed)) <= 0:
            raise ValueError(f"invalid row from {binary}: {line}")
        rows[key] = (int(capacity), int(elapsed) / int(operations))
    if not rows:
        raise ValueError(f"empty fixture output from {binary}")
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline")
    parser.add_argument("candidate", nargs="?")
    parser.add_argument("--reps", type=int, default=10)
    args = parser.parse_args()
    if args.reps < 2:
        parser.error("use at least two repetitions")
    binaries = [args.baseline]
    if args.candidate:
        binaries.append(args.candidate)
    # One discarded warm-up per binary also fixes workload order and shape.
    warm = [sample(binary) for binary in binaries]
    series = [{key: [] for key in warm[0]} for _ in binaries]
    for rep in range(args.reps):
        order = range(len(binaries))
        for i in reversed(order) if rep % 2 else order:
            rows = sample(binaries[i])
            if rows.keys() != warm[0].keys() or rows.keys() != warm[i].keys():
                raise ValueError("workload mismatch")
            for key, (capacity, value) in rows.items():
                if capacity != warm[i][key][0]:
                    raise ValueError(f"unstable capacity for {key}")
                series[i][key].append(value)

    print("## Collections")
    print(f"\nOne warm-up, {args.reps} measured runs per binary. Median ± MAD in ns/op. "
          "Slots are final index capacities. Timings are informational.\n")
    labels = ["Keys", "Operation", "Batch", "Unique", "Ops/run"]
    for role in ["Baseline", "Candidate"][:len(binaries)]:
        labels.extend([role + " slots", role + " ns/op"])
    print("| " + " | ".join(labels) + " |")
    print("|" + "---|" * len(labels))
    for key in warm[0]:
        row = list(key)
        for i, data in enumerate(series):
            median = statistics.median(data[key])
            mad = statistics.median(abs(x - median) for x in data[key])
            row.extend([str(warm[i][key][0]), f"{median:.2f} ± {mad:.2f}"])
        print("| " + " | ".join(row) + " |")


if __name__ == "__main__":
    main()
