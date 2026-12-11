import argparse
import hashlib
import json
import sys
from pathlib import Path

from scripts import audit_expanded, benchmark_expanded, calibrate


REGISTRATION = Path(__file__).with_name("independent-holdout-preregistration.json")


def validate_registration(registration, calibration):
    seeds = registration.get("holdout_seeds")
    training = calibration.get("training_seeds")
    if (
        registration.get("schema") != "prl06-independent-holdout-preregistration-v1"
        or registration.get("lengths") != list(benchmark_expanded.LENGTHS)
        or registration.get("requested_threads") != list(benchmark_expanded.REQUESTED_THREADS)
        or registration.get("comparators") != list(benchmark_expanded.COMPARATORS)
        or registration.get("threshold") != benchmark_expanded.MAX_REGRESSION
        or registration.get("threshold") != audit_expanded.MAX_REGRESSION
        or registration.get("training_seeds") != list(calibrate.TRAINING_SEEDS)
        or training != registration.get("training_seeds")
        or registration.get("previous_expanded_holdout_seeds")
        != list(benchmark_expanded.HOLDOUT_SEEDS)
        or not isinstance(seeds, list)
        or len(seeds) != 36
        or any(type(seed) is not int or seed < 0 for seed in seeds)
        or len(set(seeds)) != len(seeds)
        or set(seeds) & set(training)
        or set(seeds) & set(registration["previous_expanded_holdout_seeds"])
    ):
        raise ValueError("invalid or non-independent holdout preregistration")
    return tuple(seeds)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("phase", choices=("benchmark", "audit"))
    parser.add_argument("--source", type=Path)
    parser.add_argument("--native", required=True, type=Path)
    parser.add_argument("--calibration", required=True, type=Path)
    parser.add_argument("--holdout", required=True, type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.phase == "benchmark" and args.source is None:
        parser.error("--source is required for benchmark")
    if args.phase == "audit" and args.out is None:
        parser.error("--out is required for audit")

    raw_registration = REGISTRATION.read_bytes()
    registration = json.loads(raw_registration)
    calibration = json.loads(args.calibration.read_text(encoding="utf-8"))
    seeds = validate_registration(registration, calibration)
    registration_copy = args.holdout / "preregistration.json"
    if args.phase == "benchmark":
        args.holdout.mkdir(parents=True, exist_ok=True)
        with registration_copy.open("xb") as stream:
            stream.write(raw_registration)
        (args.holdout / "preregistration.sha256").write_text(
            hashlib.sha256(raw_registration).hexdigest() + "  preregistration.json\n",
            encoding="ascii",
        )
        benchmark_expanded.HOLDOUT_SEEDS = seeds
        sys.argv = [
            "benchmark_expanded", "--source", str(args.source), "--native", str(args.native),
            "--calibration", str(args.calibration), "--out", str(args.holdout),
        ]
        benchmark_expanded.main()
    else:
        if registration_copy.read_bytes() != raw_registration:
            raise ValueError("holdout preregistration differs from committed protocol")
        audit_expanded.HOLDOUT_SEEDS = set(seeds)
        sys.argv = [
            "audit_expanded", "--native", str(args.native), "--calibration",
            str(args.calibration), "--holdout", str(args.holdout), "--out", str(args.out),
        ]
        audit_expanded.main()


if __name__ == "__main__":
    main()
