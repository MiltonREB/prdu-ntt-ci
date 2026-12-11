import argparse
import hashlib
import json
import math
import os
import platform
import statistics
from pathlib import Path


HOLDOUT_SEEDS = set(range(260410, 260446))
COMPARATORS = {
    "n05", "n089", "n0921", "n093", "prl03", "prl044", "n093_ws", "fftw",
}
METHODS = COMPARATORS | {"candidate"}
PHASES = {"setup", "first", "warm"}
METRICS = {"wall_ns", "cpu_ns"}
MEMORY_CHECKPOINTS = (
    "before_setup", "after_setup", "after_first", "after_warm", "after_close",
)
MAX_REGRESSION = 1.10


def has_balanced_method_order(rows):
    if len(rows) != len(HOLDOUT_SEEDS):
        return False
    position_counts = {
        method: [0] * len(METHODS) for method in METHODS
    }
    pair_counts = {
        (left, right): 0 for left in METHODS for right in METHODS if left != right
    }
    seen_seeds = set()
    for row in rows:
        seed = row.get("seed")
        order = row.get("method_order")
        if (
            type(seed) is not int
            or seed not in HOLDOUT_SEEDS
            or seed in seen_seeds
            or not isinstance(order, list)
            or len(order) != len(METHODS)
            or any(not isinstance(method, str) for method in order)
            or set(order) != METHODS
        ):
            return False
        seen_seeds.add(seed)
        for position, method in enumerate(order):
            position_counts[method][position] += 1
        for index, method in enumerate(order):
            for other in order[index + 1:]:
                pair_counts[(method, other)] += 1
    if seen_seeds != HOLDOUT_SEEDS:
        return False
    expected_positions = len(HOLDOUT_SEEDS) // len(METHODS)
    if any(
        count != expected_positions
        for positions in position_counts.values()
        for count in positions
    ):
        return False
    expected_pairs = len(HOLDOUT_SEEDS) // 2
    return all(count == expected_pairs for count in pair_counts.values())


def valid_measurements(row):
    measurements = row.get("measurements_ns")
    if not isinstance(measurements, dict) or set(measurements) != METHODS:
        return False
    for method in METHODS:
        phases = measurements.get(method)
        if not isinstance(phases, dict) or set(phases) != PHASES:
            return False
        for phase in PHASES:
            values = phases.get(phase)
            if not isinstance(values, dict) or set(values) != METRICS:
                return False
            if (
                type(values["wall_ns"]) is not int
                or values["wall_ns"] <= 0
                or type(values["cpu_ns"]) is not int
                or values["cpu_ns"] < 0
            ):
                return False
    return True


def valid_memory(row):
    memory = row.get("memory")
    if not isinstance(memory, dict) or set(memory) != METHODS:
        return False
    expected_source = row.get("memory_source")
    checkpoints = row.get("memory_checkpoints")
    if (
        row.get("memory_measurement") != "process_resident_bytes"
        or not isinstance(expected_source, str)
        or not expected_source
        or not isinstance(checkpoints, list)
        or tuple(checkpoints) != MEMORY_CHECKPOINTS
    ):
        return False
    for method in METHODS:
        record = memory[method]
        snapshots = record.get("snapshots_bytes") if isinstance(record, dict) else None
        if (
            not isinstance(record, dict)
            or record.get("metric") != "process_resident_bytes"
            or record.get("source") != expected_source
            or not isinstance(snapshots, dict)
            or set(snapshots) != set(MEMORY_CHECKPOINTS)
            or any(
                type(value) is not int or value < 0
                for value in snapshots.values()
            )
        ):
            return False
    return row.get("memory_errors") == {}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--calibration", required=True, type=Path)
    parser.add_argument("--holdout", required=True, type=Path)
    parser.add_argument("--native", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    audit_path = args.out / "audit.json"
    if audit_path.exists():
        raise FileExistsError(f"refusing to overwrite audit evidence: {audit_path}")

    calibration = json.loads(args.calibration.read_text(encoding="utf-8"))
    raw_path = args.holdout / "expanded-holdout.jsonl"
    policy_path = args.native / "auto-policy.csv"
    policy_sha = hashlib.sha256(policy_path.read_bytes()).hexdigest()
    rows = [
        json.loads(line)
        for line in raw_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    failed_records = [row for row in rows if row.get("status") == "FAIL"]
    configs = []

    for selection in calibration.get("selections", []):
        length = selection["length"]
        selected = selection["selected"]
        effective = selection["effective_threads"]
        for requested in selection["requested_caps"]:
            matching = [
                row for row in rows
                if (row.get("length"), row.get("requested_threads"),
                    row.get("effective_threads")) == (length, requested, effective)
                and "seed" in row
            ]
            row_errors = []
            seeds = [row.get("seed") for row in matching]
            valid_seed_values = all(type(seed) is int for seed in seeds)
            unique_seeds = set(seeds) if valid_seed_values else set()
            complete = (
                valid_seed_values
                and len(matching) == len(HOLDOUT_SEEDS)
                and unique_seeds == HOLDOUT_SEEDS
            )
            order_schedule_passed = (
                complete and has_balanced_method_order(matching)
            )
            if (
                not valid_seed_values
                or len(unique_seeds) != len(seeds)
                or any(seed not in HOLDOUT_SEEDS for seed in seeds)
                or len(matching) > len(HOLDOUT_SEEDS)
            ):
                row_errors.append("duplicate-or-invalid-seed")
            elif complete and not order_schedule_passed:
                row_errors.append("method-order-schedule")
            ratios = []
            six_ratios = {
                f"{phase}_{metric}": []
                for phase in PHASES for metric in METRICS
            }
            absolute_measurements = {
                method: {
                    f"{phase}_{metric}": []
                    for phase in PHASES for metric in METRICS
                }
                for method in METHODS
            }
            memory_increments = {method: [] for method in METHODS}
            memory_post_close_deltas = {method: [] for method in METHODS}
            comparator_ratios = {method: [] for method in COMPARATORS}
            for row in matching:
                measurements = row.get("measurements_ns", {})
                exact = row.get("exact", {})
                first_exact = row.get("first_exact", {})
                warm_exact = row.get("warm_exact", {})
                first_hashes = row.get("first_output_sha256", {})
                hashes = row.get("output_sha256", {})
                if (
                    row.get("status") != "PASS"
                    or row.get("schema") != "prl06-expanded-holdout-v3"
                    or row.get("selected_reference") != selected
                    or row.get("repository_commit")
                    != os.environ.get("GITHUB_SHA", "local")
                    or row.get("run_id") != os.environ.get("GITHUB_RUN_ID", "local")
                    or row.get("platform_name") != platform.system()
                    or row.get("source_revision") != calibration.get("source_revision")
                    or row.get("selection_policy_sha256") != policy_sha
                    or row.get("errors") != {}
                    or not isinstance(exact, dict)
                    or set(exact) != METHODS
                    or not all(value is True for value in exact.values())
                    or not isinstance(first_exact, dict)
                    or set(first_exact) != METHODS
                    or not all(value is True for value in first_exact.values())
                    or not isinstance(warm_exact, dict)
                    or set(warm_exact) != METHODS
                    or not all(value is True for value in warm_exact.values())
                    or not isinstance(first_hashes, dict)
                    or set(first_hashes) != METHODS
                    or not isinstance(hashes, dict)
                    or set(hashes) != METHODS
                    or not isinstance(row.get("comparator_ratios"), dict)
                    or set(row["comparator_ratios"]) != COMPARATORS
                    or not valid_measurements(row)
                    or not valid_memory(row)
                ):
                    row_errors.append(row.get("seed"))
                    continue
                reference_hash = row.get("output_reference_sha256")
                all_hashes = list(first_hashes.values()) + list(hashes.values())
                if (
                    not isinstance(reference_hash, str)
                    or len(reference_hash) != 64
                    or any(char not in "0123456789abcdef" for char in reference_hash)
                    or any(
                        digest != reference_hash
                        or not isinstance(digest, str)
                        or len(digest) != 64
                        or any(char not in "0123456789abcdef" for char in digest)
                        for digest in all_hashes
                    )
                ):
                    row_errors.append(row.get("seed"))
                    continue
                candidate = measurements["candidate"]
                baseline = measurements[selected]
                ratio = candidate["warm"]["wall_ns"] / baseline["warm"]["wall_ns"]
                durations = row.get("duration_ns", {})
                if (
                    not isinstance(durations, dict)
                    or set(durations) != METHODS
                    or any(
                        durations.get(method) != measurements[method]["warm"]["wall_ns"]
                        for method in METHODS
                    )
                    or row.get("paired_ratio") is None
                    or type(row.get("paired_ratio")) is not float
                    or not math.isfinite(row["paired_ratio"])
                    or abs(ratio - row["paired_ratio"]) > 1e-12
                ):
                    row_errors.append(row.get("seed"))
                    continue
                ratios.append(ratio)
                for phase in PHASES:
                    for metric in METRICS:
                        if baseline[phase][metric] != 0:
                            six_ratios[f"{phase}_{metric}"].append(
                                candidate[phase][metric] / baseline[phase][metric]
                            )
                        for method in METHODS:
                            absolute_measurements[method][
                                f"{phase}_{metric}"
                            ].append(measurements[method][phase][metric])
                for method in METHODS:
                    snapshots = row["memory"][method]["snapshots_bytes"]
                    baseline_memory = snapshots["before_setup"]
                    memory_increments[method].append(max(
                        0,
                        max(snapshots.values()) - baseline_memory,
                    ))
                    memory_post_close_deltas[method].append(
                        snapshots["after_close"] - baseline_memory
                    )
                for method in COMPARATORS:
                    measured_ratio = (
                        candidate["warm"]["wall_ns"]
                        / measurements[method]["warm"]["wall_ns"]
                    )
                    recorded_ratio = row["comparator_ratios"].get(method)
                    if (
                        type(recorded_ratio) is not float
                        or not math.isfinite(recorded_ratio)
                        or abs(measured_ratio - recorded_ratio) > 1e-12
                    ):
                        row_errors.append(row.get("seed"))
                        break
                    comparator_ratios[method].append(measured_ratio)

            median_ratio = statistics.median(ratios) if ratios else None
            status = (
                "PASS" if complete and not row_errors and median_ratio is not None
                and median_ratio <= MAX_REGRESSION
                else "FAIL" if row_errors or (
                    complete and median_ratio is not None
                    and median_ratio > MAX_REGRESSION
                )
                else "PENDING"
            )
            configs.append({
                "length": length,
                "transform_size": selection["transform_size"],
                "requested_threads": requested,
                "effective_threads": effective,
                "selected_reference": selected,
                "pairs": len(matching),
                "unique_seeds": len(unique_seeds),
                "median_paired_ratio": median_ratio,
                "median_six_measurement_ratios": {
                    key: statistics.median(values) if values else None
                    for key, values in six_ratios.items()
                },
                "median_comparator_warm_wall_ratios": {
                    key: statistics.median(values) if values else None
                    for key, values in comparator_ratios.items()
                },
                "median_comparator_speedup_percent": {
                    key: (
                        round((1.0 - statistics.median(values)) * 100.0, 6)
                        if values else None
                    )
                    for key, values in comparator_ratios.items()
                },
                "median_method_measurements_ns": {
                    method: {
                        key: statistics.median(values) if values else None
                        for key, values in phase_values.items()
                    }
                    for method, phase_values in absolute_measurements.items()
                },
                "median_process_resident_memory": {
                    method: {
                        "median_max_sampled_resident_increment_bytes": (
                            statistics.median(memory_increments[method])
                            if memory_increments[method] else None
                        ),
                        "median_post_close_resident_delta_bytes": (
                            statistics.median(memory_post_close_deltas[method])
                            if memory_post_close_deltas[method] else None
                        ),
                    }
                    for method in METHODS
                },
                "row_errors": row_errors,
                "order_schedule_passed": order_schedule_passed,
                "status": status,
            })

    if (
        calibration.get("schema") != "prl06-calibration-v2"
        or calibration.get("source_revision")
        != "02f54e6bb4aa5805b11120a7052f0130fc25af27"
        or calibration.get("status") != "PASS"
        or calibration.get("failures") != 0
        or policy_sha != calibration.get("policy_sha256")
        or calibration.get("repository_commit")
        != os.environ.get("GITHUB_SHA", "local")
        or calibration.get("run_id") != os.environ.get("GITHUB_RUN_ID", "local")
        or calibration.get("platform_name") != platform.system()
    ):
        overall = "FAIL"
        failed_records.append({"phase": "calibration-policy-integrity"})
    elif any(config["status"] == "FAIL" for config in configs) or failed_records:
        overall = "FAIL"
    elif not configs or any(config["status"] == "PENDING" for config in configs):
        overall = "PENDING"
    else:
        overall = "PASS"

    result = {
        "schema": "prl06-independent-performance-audit-v3",
        "repository_commit": os.environ.get("GITHUB_SHA", "local"),
        "run_id": os.environ.get("GITHUB_RUN_ID", "local"),
        "platform_name": platform.system(),
        "source_revision": calibration.get("source_revision"),
        "status": overall,
        "threshold": MAX_REGRESSION,
        "comparators": sorted(COMPARATORS),
        "measurement_modes": sorted(
            f"{phase}_{metric}" for phase in PHASES for metric in METRICS
        ),
        "memory_measurement": "process_resident_bytes",
        "memory_checkpoints": sorted(MEMORY_CHECKPOINTS),
        "selection_policy_sha256": policy_sha,
        "configurations": configs,
        "failed_records": failed_records,
        "raw_rows": len(rows),
    }
    args.out.mkdir(parents=True, exist_ok=True)
    audit_path.write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(result, indent=2))
    if overall != "PASS":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
