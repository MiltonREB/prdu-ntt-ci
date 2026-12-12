"""Verify that a PRL-08 candidate library is exact against the frozen N05 oracle.

Both libraries are loaded in the same process: N05 plans are created per input
and the candidate is exercised through its n093_* plan API, which is the ABI it
was written against. Nothing here measures speed, integration or admission.
"""
import argparse
import ctypes
import itertools
import random

import numpy as np


def load(oracle_path, candidate_path):
    oracle = ctypes.CDLL(str(oracle_path))
    oracle.n05_plan_create.argtypes = [ctypes.c_int]
    oracle.n05_plan_create.restype = ctypes.c_void_p
    oracle.n05_plan_destroy.argtypes = [ctypes.c_void_p]
    oracle.n05_execute.argtypes = [ctypes.c_void_p, ctypes.c_char_p,
                                   ctypes.c_int, ctypes.c_void_p]
    oracle.n05_execute.restype = ctypes.c_int

    candidate = ctypes.CDLL(str(candidate_path))
    candidate.n093_plan_create_threads.argtypes = [ctypes.c_int, ctypes.c_int]
    candidate.n093_plan_create_threads.restype = ctypes.c_void_p
    candidate.n093_plan_destroy.argtypes = [ctypes.c_void_p]
    candidate.n093_execute.argtypes = [ctypes.c_void_p, ctypes.c_char_p,
                                       ctypes.c_int, ctypes.c_void_p, ctypes.c_int]
    candidate.n093_execute.restype = ctypes.c_int
    return oracle, candidate


def reference(oracle, bits):
    output = np.empty(2 * len(bits) - 1, dtype=np.uint32)
    plan = oracle.n05_plan_create(len(bits))
    if not plan:
        raise RuntimeError("the oracle refused to create a plan")
    try:
        status = oracle.n05_execute(plan, bits, len(bits), output.ctypes.data)
    finally:
        oracle.n05_plan_destroy(plan)
    if status:
        raise RuntimeError(f"oracle status {status}")
    return output


def candidate_output(candidate, plan, bits, threads):
    output = np.empty(2 * len(bits) - 1, dtype=np.uint32)
    status = candidate.n093_execute(plan, bits, len(bits), output.ctypes.data, threads)
    if status:
        raise RuntimeError(f"candidate status {status}")
    return output


def balanced_all(length):
    for positions in itertools.combinations(range(length), length // 2):
        bits = bytearray(length)
        for position in positions:
            bits[position] = 1
        yield bytes(bits)


def balanced_random(length, seed):
    rng = random.Random(seed)
    bits = bytearray([0] * (length // 2) + [1] * (length // 2))
    rng.shuffle(bits)
    return bytes(bits)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--oracle", required=True)
    parser.add_argument("--candidate", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--large-lengths", default="4096,100000,500000,4194304")
    parser.add_argument("--large-repetitions", type=int, default=0,
                        help="0 uses 400/40/12/3 per length")
    args = parser.parse_args()

    oracle, candidate = load(args.oracle, args.candidate)
    counts = {"exhaustive": 0, "large": 0}
    failures = []

    for length in range(2, 17, 2):
        plan = candidate.n093_plan_create_threads(length, 1)
        if not plan:
            failures.append({"length": length, "reason": "plan rejected"})
            continue
        for bits in balanced_all(length):
            counts["exhaustive"] += 1
            if not np.array_equal(reference(oracle, bits),
                                  candidate_output(candidate, plan, bits, 1)):
                failures.append({"length": length, "bits": bits.hex()})
        candidate.n093_plan_destroy(plan)

    default_repetitions = (400, 40, 12, 3)
    lengths = [int(item) for item in args.large_lengths.split(",")]
    for index, length in enumerate(lengths):
        repetitions = args.large_repetitions or default_repetitions[index]
        plan = candidate.n093_plan_create_threads(length, 4)
        if not plan:
            failures.append({"length": length, "reason": "plan rejected"})
            continue
        for seed_index in range(repetitions):
            bits = balanced_random(length, 480000 + seed_index)
            counts["large"] += 1
            if not np.array_equal(reference(oracle, bits),
                                  candidate_output(candidate, plan, bits, 4)):
                failures.append({"length": length, "seed": 480000 + seed_index})
        candidate.n093_plan_destroy(plan)

    report = {
        "schema": "prl08-candidate-exactness-v1",
        "oracle": str(args.oracle),
        "candidate": str(args.candidate),
        "cases": counts,
        "total": counts["exhaustive"] + counts["large"],
        "failures": len(failures),
        "failure_examples": failures[:5],
        "status": "EXACT" if not failures else "FAIL",
        "scope": (
            "Exactness against the frozen N05 oracle only. It says nothing about speed, "
            "integration, admission or certification of the candidate."
        ),
    }
    import json
    from pathlib import Path
    Path(args.out).write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("cases", "total", "failures", "status")},
                     indent=2))


if __name__ == "__main__":
    main()
