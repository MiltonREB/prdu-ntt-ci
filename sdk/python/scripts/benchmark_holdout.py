import argparse
import hashlib
import itertools
import json
import os
import platform
import random
import statistics
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

from prdu_ntt import UnifiedNTTEngine
from prdu_ntt.engine import _validate


HOLDOUT_SEEDS = tuple(range(160110, 160134))
ARMS = ("n093", "n0921", "n089")
MAX_REGRESSION = 1.10


def append_jsonl(path, record):
    with path.open("a", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(record, sort_keys=True) + "\n")
        stream.flush()
        os.fsync(stream.fileno())


def median(values):
    return float(statistics.median(values))


def balanced_method_orders(length, requested, effective):
    orders = list(itertools.permutations(("candidate", *ARMS)))
    if len(orders) != len(HOLDOUT_SEEDS):
        raise RuntimeError("held-out seeds must cover every four-arm ordering")
    order_rng = random.Random((length << 16) | (requested << 8) | effective)
    order_rng.shuffle(orders)
    return dict(zip(HOLDOUT_SEEDS, orders))


def runtime_environment():
    names = (
        "OMP_DYNAMIC",
        "OMP_NUM_THREADS",
        "OPENBLAS_NUM_THREADS",
        "MKL_NUM_THREADS",
        "PRDU_NTT_THREADS",
        "PRDU_NTT_TABLE_BYTES",
        "PYTHONUTF8",
        "SOURCE_DATE_EPOCH",
    )
    return {name: os.environ.get(name) for name in names}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument("--native", required=True, type=Path)
    parser.add_argument("--calibration", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    raw_path = args.out / "holdout.jsonl"
    if raw_path.exists():
        raise FileExistsError(f"refusing to overwrite evidence: {raw_path}")

    calibration = json.loads(args.calibration.read_text(encoding="utf-8"))
    if calibration.get("status") != "PASS":
        raise RuntimeError("holdout requires a complete passing training calibration")
    policy_path = args.native / "auto-policy.csv"
    policy_sha = hashlib.sha256(policy_path.read_bytes()).hexdigest()
    if policy_sha != calibration.get("policy_sha256"):
        raise RuntimeError("frozen auto-policy does not match training evidence")

    source = args.source.resolve()
    native = args.native.resolve()
    sys.path.insert(0, str(source / "experimental"))
    from n00_common import pattern
    from n05_common import Plan as ReferencePlan, load_n05
    from n089_common import Plan as SmallPlan, load_n089
    from n0921_common import Plan as FastPlan, load_n0921
    from n093_common import Plan as ResidentPlan, load_n093

    libraries = {
        "n089": load_n089(),
        "n0921": load_n0921(),
        "n093": load_n093(),
    }
    plan_types = {
        "n089": SmallPlan,
        "n0921": FastPlan,
        "n093": ResidentPlan,
    }
    selections = {
        (row["length"], row["effective_threads"]): row["selected"]
        for row in calibration["selections"]
    }
    router = native / "thread_router.exe"
    metadata = {
        "schema": "prl06-holdout-v1",
        "repository_commit": os.environ.get("GITHUB_SHA", "local"),
        "run_id": os.environ.get("GITHUB_RUN_ID", "local"),
        "platform_name": platform.system(),
        "source_revision": calibration["source_revision"],
        "python": sys.version,
        "numpy": np.__version__,
        "platform": platform.platform(),
        "processor": platform.processor(),
        "cpu_count": os.cpu_count(),
        "runtime_environment": runtime_environment(),
        "holdout_seeds": HOLDOUT_SEEDS,
        "requested_thread_caps": (1, 2, 4),
        "max_median_regression": MAX_REGRESSION,
        "method_order_schedule": "seeded-balanced-four-arm-permutations-v1",
        "selection_policy_sha256": policy_sha,
        "timer": "perf_counter_ns",
    }
    (args.out / "holdout-environment.json").write_text(
        json.dumps(metadata, indent=2) + "\n", encoding="utf-8"
    )

    reference = load_n05()
    configs = []
    failures = 0
    for selection in calibration["selections"]:
        length = selection["length"]
        effective = selection["effective_threads"]
        for requested in selection["requested_caps"]:
            routed = json.loads(
                subprocess.check_output([str(router), str(requested)], text=True)
            )
            if routed.get("eligible") != effective:
                failures += 1
                append_jsonl(raw_path, {
                    "length": length,
                    "requested_threads": requested,
                    "effective_threads": routed.get("eligible"),
                    "router_output": routed,
                    "status": "FAIL",
                    "error": "router eligibility differs from frozen training",
                })
                continue
            selected = selections[(length, effective)]
            method_orders = balanced_method_orders(length, requested, effective)
            configs.append({
                "length": length,
                "requested_threads": requested,
                "effective_threads": effective,
                "selected_reference": selected,
                "router_output": routed,
            })
            plans = {}
            try:
                for arm in ("n089", "n093"):
                    plans[arm] = (
                        plan_types[arm](libraries[arm], length, effective)
                        if arm == "n093"
                        else plan_types[arm](libraries[arm], length)
                    )

                with ReferencePlan(reference, length) as reference_plan:
                    with UnifiedNTTEngine(
                        requested_threads=requested
                    ) as engine:
                        warm = pattern(length, "random", 160199)
                        expected_warm = reference_plan.call(warm)
                        arm_results = {}
                        for arm in ARMS:
                            _validate(warm)
                            if arm == "n0921":
                                with plan_types[arm](
                                    libraries[arm], length, effective
                                ) as plan:
                                    output = plan.call(warm, effective)
                            else:
                                output = plans[arm].call(warm, effective)
                            arm_results[arm] = np.array_equal(output, expected_warm)
                        _validate(warm)
                        product_warm = engine.correlate(warm, "auto")
                        if not np.array_equal(product_warm, expected_warm) \
                                or not all(arm_results.values()):
                            failures += 1
                            append_jsonl(raw_path, {
                                **configs[-1],
                                "seed": 160199,
                                "status": "FAIL",
                                "phase": "warmup-exactness",
                                "product_exact": bool(np.array_equal(
                                    product_warm, expected_warm
                                )),
                                "arm_exact": arm_results,
                            })
                            continue

                        for seed in HOLDOUT_SEEDS:
                            bits = pattern(length, "random", seed)
                            expected = reference_plan.call(bits)
                            methods = list(method_orders[seed])
                            durations = {}
                            exactness = {}
                            output_hashes = {}
                            errors = {}
                            method_order = list(methods)
                            for method in methods:
                                try:
                                    start = time.perf_counter_ns()
                                    if method == "candidate":
                                        output = engine.correlate(bits, "auto")
                                    else:
                                        _validate(bits)
                                        if method == "n0921":
                                            with plan_types[method](
                                                libraries[method], length, effective
                                            ) as plan:
                                                output = plan.call(bits, effective)
                                        else:
                                            output = plans[method].call(bits, effective)
                                    durations[method] = time.perf_counter_ns() - start
                                    exactness[method] = bool(
                                        np.array_equal(output, expected)
                                    )
                                    output_hashes[method] = hashlib.sha256(
                                        output.tobytes()
                                    ).hexdigest()
                                except Exception as exc:
                                    errors[method] = {
                                        "type": type(exc).__name__,
                                        "message": str(exc),
                                    }
                                    exactness[method] = False

                            selected_duration = durations.get(selected)
                            candidate_duration = durations.get("candidate")
                            ratio = (
                                candidate_duration / selected_duration
                                if candidate_duration and selected_duration else None
                            )
                            record = {
                                **configs[-1],
                                "seed": seed,
                                "method_order": method_order,
                                "status": "PASS" if (
                                    not errors and all(exactness.values()) and ratio is not None
                                ) else "FAIL",
                                "duration_ns": durations,
                                "exact": exactness,
                                "output_sha256": output_hashes,
                                "selected_reference": selected,
                                "paired_ratio": ratio,
                                "output_reference_sha256": hashlib.sha256(
                                    expected.tobytes()
                                ).hexdigest(),
                                "errors": errors,
                            }
                            append_jsonl(raw_path, record)
                            if record["status"] != "PASS":
                                failures += 1
            except Exception as exc:
                failures += 1
                append_jsonl(raw_path, {
                    **configs[-1],
                    "status": "FAIL",
                    "phase": "holdout-setup",
                    "error_type": type(exc).__name__,
                    "error": str(exc),
                })
            finally:
                for plan in plans.values():
                    plan.__exit__(None, None, None)

    rows = []
    if raw_path.is_file():
        for line in raw_path.read_text(encoding="utf-8").splitlines():
            rows.append(json.loads(line))
    summaries = []
    for config in configs:
        key = (
            config["length"],
            config["requested_threads"],
            config["effective_threads"],
        )
        matching = [
            row for row in rows
            if row.get("length") == key[0]
            and row.get("requested_threads") == key[1]
            and row.get("effective_threads") == key[2]
            and "paired_ratio" in row
        ]
        ratios = [row["paired_ratio"] for row in matching if row["paired_ratio"] is not None]
        complete = len(matching) == len(HOLDOUT_SEEDS) and len(ratios) == len(HOLDOUT_SEEDS)
        ratio_median = median(ratios) if ratios else None
        summaries.append({
            **config,
            "pairs": len(matching),
            "median_paired_ratio": ratio_median,
            "status": (
                "PASS" if complete and ratio_median <= MAX_REGRESSION
                and all(row.get("status") == "PASS" for row in matching)
                else "FAIL" if complete else "PENDING"
            ),
        })

    overall = (
        "PASS" if summaries and failures == 0
        and all(row["status"] == "PASS" for row in summaries)
        else "FAIL" if any(row["status"] == "FAIL" for row in summaries)
        else "PENDING"
    )
    result = {
        **metadata,
        "status": overall,
        "failures": failures,
        "configurations": summaries,
    }
    (args.out / "performance-result.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(result, indent=2))
    if overall != "PASS":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
