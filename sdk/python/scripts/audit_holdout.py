import argparse
import hashlib
import itertools
import json
import os
import statistics
import sys
from pathlib import Path


HOLDOUT_SEEDS = set(range(160110, 160134))
MAX_REGRESSION = 1.10
ARMS = {"n089", "n0921", "n093"}
METHODS = {"candidate"} | ARMS


def has_balanced_method_order(rows):
    orders = [
        tuple(row.get("method_order", ()))
        for row in rows
    ]
    expected = set(itertools.permutations(METHODS))
    return len(orders) == len(expected) and set(orders) == expected


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--calibration", required=True, type=Path)
    parser.add_argument("--holdout", required=True, type=Path)
    parser.add_argument("--native", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()

    calibration = json.loads(args.calibration.read_text(encoding="utf-8"))
    raw_path = args.holdout / "holdout.jsonl"
    policy_path = args.native / "auto-policy.csv"
    policy_sha = hashlib.sha256(policy_path.read_bytes()).hexdigest()
    rows = [
        json.loads(line)
        for line in raw_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    valid_rows = [row for row in rows if "paired_ratio" in row]
    configs = []
    seen = set()
    failed_records = [
        row for row in rows
        if row.get("status") == "FAIL"
    ]

    for selection in calibration.get("selections", []):
        length = selection["length"]
        effective = selection["effective_threads"]
        selected = selection["selected"]
        transform = selection["transform_size"]
        for requested in selection["requested_caps"]:
            key = (length, requested, effective)
            if key in seen:
                continue
            seen.add(key)
            matching = [
                row for row in valid_rows
                if (row.get("length"), row.get("requested_threads"),
                    row.get("effective_threads")) == key
            ]
            seeds = [row.get("seed") for row in matching]
            row_errors = []
            ratios = []
            order_schedule_passed = has_balanced_method_order(matching)
            if not order_schedule_passed:
                row_errors.append("method-order-schedule")
            for row in matching:
                times = row.get("duration_ns", {})
                candidate = times.get("candidate")
                reference = times.get(selected)
                if (row.get("selected_reference") != selected
                        or row.get("status") != "PASS"
                        or set(row.get("exact", {})) != ARMS | {"candidate"}
                        or not all(row["exact"].values())
                        or set(row.get("output_sha256", {})) != ARMS | {"candidate"}
                        or not candidate or not reference):
                    row_errors.append(row.get("seed"))
                    continue
                reference_hash = row.get("output_reference_sha256")
                if any(
                    digest != reference_hash
                    for digest in row["output_sha256"].values()
                ):
                    row_errors.append(row.get("seed"))
                    continue
                ratio = candidate / reference
                if abs(ratio - row["paired_ratio"]) > 1e-12:
                    row_errors.append(row.get("seed"))
                    continue
                ratios.append(ratio)

            complete = set(seeds) == HOLDOUT_SEEDS and len(seeds) == len(HOLDOUT_SEEDS)
            ratio_median = float(statistics.median(ratios)) if ratios else None
            status = (
                "PASS" if complete and not row_errors and ratio_median is not None
                and ratio_median <= MAX_REGRESSION
                else "FAIL" if row_errors or (
                    complete and ratio_median is not None
                    and ratio_median > MAX_REGRESSION
                )
                else "PENDING"
            )
            configs.append({
                "length": length,
                "transform_size": transform,
                "requested_threads": requested,
                "effective_threads": effective,
                "selected_reference": selected,
                "pairs": len(matching),
                "unique_seeds": len(set(seeds)),
                "median_paired_ratio": ratio_median,
                "row_errors": row_errors,
                "order_schedule_passed": order_schedule_passed,
                "status": status,
            })

    if calibration.get("status") != "PASS" or policy_sha != calibration.get("policy_sha256"):
        overall = "FAIL"
        failed_records.append({"phase": "calibration-policy-integrity"})
    elif any(config["status"] == "FAIL" for config in configs) or failed_records:
        overall = "FAIL"
    elif not configs or any(config["status"] == "PENDING" for config in configs):
        overall = "PENDING"
    else:
        overall = "PASS"

    result = {
        "schema": "prl06-independent-performance-audit-v1",
        "repository_commit": os.environ.get("GITHUB_SHA", "local"),
        "run_id": os.environ.get("GITHUB_RUN_ID", "local"),
        "platform_name": calibration.get("platform_name"),
        "source_revision": calibration.get("source_revision"),
        "status": overall,
        "threshold": MAX_REGRESSION,
        "selection_policy_sha256": policy_sha,
        "configurations": configs,
        "failed_records": failed_records,
        "raw_rows": len(rows),
    }
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "audit.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(result, indent=2))
    if overall != "PASS":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
