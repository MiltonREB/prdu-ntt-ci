import argparse
import hashlib
import itertools
import json
import math
import os
import platform
import sys
import time
from pathlib import Path

import numpy as np

from prdu_ntt import UnifiedNTTEngine


LENGTHS = (2, 6, 8, 64, 126, 128, 510, 512, 1024, 4096,
           20000, 100000, 500000, 4194304)
MODES = ("auto", "single", "resident", "workspace")
EXHAUSTIVE_LENGTHS = tuple(range(2, 17, 2))
EXHAUSTIVE_INPUTS = sum(
    math.comb(length, length // 2) for length in EXHAUSTIVE_LENGTHS
)


def exhaustive_balanced_inputs(length):
    for enumeration_index, one_positions in enumerate(
        itertools.combinations(range(length), length // 2)
    ):
        mutable = bytearray(length)
        for position in one_positions:
            mutable[position] = 1
        yield enumeration_index, bytes(mutable)


def append_jsonl(path, record):
    with path.open("a", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(record, sort_keys=True) + "\n")
        stream.flush()
        os.fsync(stream.fileno())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    raw_path = args.out / "exactness.jsonl"
    if raw_path.exists():
        raise FileExistsError(f"refusing to overwrite evidence: {raw_path}")

    source = args.source.resolve()
    sys.path.insert(0, str(source / "experimental"))
    from n00_common import pattern
    from n05_common import Plan, load_n05

    reference = load_n05()
    records = 0
    failures = 0
    exhaustive_inputs = 0
    exhaustive_engine_comparisons = 0
    started = time.time()
    metadata = {
        "schema": "prl06-exactness-v1",
        "repository_commit": os.environ.get("GITHUB_SHA", "local"),
        "run_id": os.environ.get("GITHUB_RUN_ID", "local"),
        "source_revision": os.environ.get("PRL06_SOURCE_REVISION", "unrecorded"),
        "platform_name": platform.system(),
        "python": sys.version,
        "numpy": np.__version__,
        "platform": platform.platform(),
        "processor": platform.processor(),
        "cpu_count": os.cpu_count(),
        "runtime_environment": {
            name: os.environ.get(name)
            for name in (
                "OMP_DYNAMIC", "OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS",
                "MKL_NUM_THREADS", "PRDU_NTT_THREADS", "PRDU_NTT_TABLE_BYTES",
                "PYTHONUTF8", "SOURCE_DATE_EPOCH",
            )
        },
        "lengths": LENGTHS,
        "exhaustive_balanced_lengths": EXHAUSTIVE_LENGTHS,
        "exhaustive_balanced_inputs_expected": EXHAUSTIVE_INPUTS,
        "random_seeds": (606010, 606011, 606012),
        "modes": MODES,
        "frozen_reference": "N05",
    }
    (args.out / "exactness-environment.json").write_text(
        json.dumps(metadata, indent=2) + "\n", encoding="utf-8"
    )

    try:
        with UnifiedNTTEngine(requested_threads=4) as engine:
            for length in LENGTHS:
                cases = [
                    ("grouped", 606000),
                    ("alternating", 606001),
                    *(("random", seed) for seed in (606010, 606011, 606012)),
                ]
                with Plan(reference, length) as reference_plan:
                    for kind, seed in cases:
                        bits = pattern(length, kind, seed)
                        reference_error = None
                        try:
                            expected = reference_plan.call(bits)
                        except Exception as exc:
                            expected = None
                            reference_error = {
                                "error_type": type(exc).__name__,
                                "error": str(exc),
                            }
                            failures += 1
                            append_jsonl(raw_path, {
                                "length": length,
                                "pattern": kind,
                                "seed": seed,
                                "mode": "n05",
                                "status": "FAIL",
                                **reference_error,
                            })
                        if length <= 128:
                            values = np.frombuffer(bits, dtype=np.uint8).astype(np.int64)
                            brute = np.correlate(values, 1 - values, mode="full")
                            if expected is not None and not np.array_equal(expected, brute):
                                failures += 1
                                append_jsonl(raw_path, {
                                    "length": length,
                                    "pattern": kind,
                                    "seed": seed,
                                    "mode": "n05-vs-bruteforce",
                                    "status": "FAIL",
                                    "detail": "frozen N05 disagrees with direct integer oracle",
                                })
                        for mode in MODES:
                            record = {
                                "length": length,
                                "pattern": kind,
                                "seed": seed,
                                "mode": mode,
                            }
                            try:
                                actual = engine.correlate(bits, mode)
                                equal = (
                                    expected is not None
                                    and np.array_equal(actual, expected)
                                )
                                if length <= 128:
                                    brute_match = np.array_equal(actual, brute)
                                    equal = equal and brute_match
                                    record["brute_force_match"] = bool(brute_match)
                                record.update({
                                    "status": "PASS" if equal else "FAIL",
                                    "output_sha256": hashlib.sha256(
                                        actual.tobytes()
                                    ).hexdigest(),
                                })
                                if expected is not None:
                                    record["reference_sha256"] = hashlib.sha256(
                                        expected.tobytes()
                                    ).hexdigest()
                                if reference_error is not None:
                                    record["reference_error"] = reference_error
                                if not equal:
                                    failures += 1
                            except Exception as exc:
                                record.update({
                                    "status": "FAIL",
                                    "error_type": type(exc).__name__,
                                    "error": str(exc),
                                })
                                failures += 1
                            append_jsonl(raw_path, record)
                            records += 1

            for length in EXHAUSTIVE_LENGTHS:
                with Plan(reference, length) as reference_plan:
                    for enumeration_index, bits in exhaustive_balanced_inputs(length):
                        reference_error = None
                        try:
                            expected = reference_plan.call(bits)
                        except Exception as exc:
                            expected = None
                            reference_error = {
                                "error_type": type(exc).__name__,
                                "error": str(exc),
                            }
                            failures += 1
                            append_jsonl(raw_path, {
                                "campaign": "exhaustive-balanced-lengths-2-through-16-v1",
                                "length": length,
                                "enumeration_index": enumeration_index,
                                "input_sha256": hashlib.sha256(bits).hexdigest(),
                                "mode": "n05",
                                "status": "FAIL",
                                **reference_error,
                            })
                        values = np.frombuffer(bits, dtype=np.uint8).astype(np.int64)
                        brute = np.correlate(values, 1 - values, mode="full")
                        input_sha256 = hashlib.sha256(bits).hexdigest()
                        exhaustive_inputs += 1
                        if expected is not None and not np.array_equal(expected, brute):
                            failures += 1
                            append_jsonl(raw_path, {
                                "campaign": "exhaustive-balanced-lengths-2-through-16-v1",
                                "length": length,
                                "enumeration_index": enumeration_index,
                                "input_sha256": input_sha256,
                                "mode": "n05-vs-bruteforce",
                                "status": "FAIL",
                                "detail": "frozen N05 disagrees with direct integer oracle",
                            })
                        for mode in MODES:
                            record = {
                                "campaign": "exhaustive-balanced-lengths-2-through-16-v1",
                                "length": length,
                                "enumeration_index": enumeration_index,
                                "input_sha256": input_sha256,
                                "mode": mode,
                            }
                            try:
                                actual = engine.correlate(bits, mode)
                                equal = (
                                    expected is not None
                                    and np.array_equal(actual, expected)
                                    and np.array_equal(actual, brute)
                                )
                                record.update({
                                    "status": "PASS" if equal else "FAIL",
                                    "output_sha256": hashlib.sha256(
                                        actual.tobytes()
                                    ).hexdigest(),
                                })
                                record["brute_force_match"] = bool(
                                    np.array_equal(actual, brute)
                                )
                                if expected is not None:
                                    record["reference_sha256"] = hashlib.sha256(
                                        expected.tobytes()
                                    ).hexdigest()
                                if reference_error is not None:
                                    record["reference_error"] = reference_error
                                if not equal:
                                    failures += 1
                            except Exception as exc:
                                record.update({
                                    "status": "FAIL",
                                    "error_type": type(exc).__name__,
                                    "error": str(exc),
                                })
                                failures += 1
                            append_jsonl(raw_path, record)
                            records += 1
                            exhaustive_engine_comparisons += 1
    except Exception as exc:
        failures += 1
        append_jsonl(raw_path, {
            "status": "FAIL",
            "phase": "campaign-setup",
            "error_type": type(exc).__name__,
            "error": str(exc),
        })

    result = {
        "schema": metadata["schema"],
        "repository_commit": metadata["repository_commit"],
        "run_id": metadata["run_id"],
        "source_revision": metadata["source_revision"],
        "platform_name": metadata["platform_name"],
        "status": "PASS" if failures == 0 and records else "FAIL",
        "cases_recorded": records,
        "exhaustive_balanced_inputs_expected": EXHAUSTIVE_INPUTS,
        "exhaustive_balanced_inputs_recorded": exhaustive_inputs,
        "exhaustive_balanced_lengths": EXHAUSTIVE_LENGTHS,
        "exhaustive_engine_comparisons_expected": EXHAUSTIVE_INPUTS * len(MODES),
        "exhaustive_engine_comparisons_recorded": exhaustive_engine_comparisons,
        "failures": failures,
        "duration_seconds": round(time.time() - started, 3),
    }
    if (
        exhaustive_inputs != EXHAUSTIVE_INPUTS
        or exhaustive_engine_comparisons != EXHAUSTIVE_INPUTS * len(MODES)
    ):
        result["status"] = "FAIL"
        result["failures"] += 1
    (args.out / "exactness-result.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(result, indent=2))
    if result["status"] != "PASS":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
