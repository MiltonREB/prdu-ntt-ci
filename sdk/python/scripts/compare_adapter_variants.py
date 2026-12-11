import argparse
from datetime import datetime, timezone
import hashlib
import importlib.metadata
import importlib.util
import json
import os
import platform
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

import prdu_ntt.engine as installed_engine


NATIVE_FILES = (
    "libgomp.so.1",
    "libn089.so",
    "libn0921.so",
    "libn093.so",
    "libn093_workspace.so",
    "libprdu_ntt.so",
    "thread_router.exe",
)


def sha256_file(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def percentile(values, percentile_value):
    ordered = sorted(values)
    if not ordered:
        raise ValueError("percentile requires at least one observation")
    position = (len(ordered) - 1) * percentile_value
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    fraction = position - lower
    return ordered[lower] * (1 - fraction) + ordered[upper] * fraction


def balanced_input(length, seed):
    if type(length) is not int or length < 2 or length % 2:
        raise ValueError("length must be an even integer greater than one")
    values = np.concatenate((
        np.zeros(length // 2, dtype=np.uint8),
        np.ones(length // 2, dtype=np.uint8),
    ))
    np.random.default_rng(seed + length).shuffle(values)
    return values.tobytes()


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"could not load adapter module from {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def validate_candidate(
    candidate_wheel,
    expected_wheel_sha256,
    candidate_site_packages,
    native_dir,
    native_manifest_path,
    optimized_engine_path,
    expected_baseline_sha256,
    expected_optimized_sha256,
):
    candidate_wheel_sha256 = sha256_file(candidate_wheel)
    baseline_engine_path = Path(installed_engine.__file__).resolve()
    baseline_engine_sha256 = sha256_file(baseline_engine_path)
    optimized_engine_sha256 = sha256_file(optimized_engine_path)
    manifest = json.loads(native_manifest_path.read_text(encoding="utf-8"))
    installed_native_dir = baseline_engine_path.parent / "_native"
    native_assets = manifest.get("native_assets")
    candidate_site_packages = Path(candidate_site_packages).resolve()

    if candidate_wheel_sha256 != expected_wheel_sha256:
        raise ValueError("original candidate wheel SHA-256 does not match")
    if baseline_engine_sha256 != expected_baseline_sha256:
        raise ValueError("installed baseline adapter SHA-256 does not match")
    if optimized_engine_sha256 != expected_optimized_sha256:
        raise ValueError("workspace O1 adapter SHA-256 does not match")
    if (
        manifest.get("repository_commit")
        != "15bca791daffcc6b5334b18fc4e77d2666b2bce4"
        or not isinstance(native_assets, dict)
    ):
        raise ValueError("native build manifest is not the expected candidate")
    if importlib.metadata.version("prdu-ntt-unified") != "0.1.0":
        raise ValueError("installed baseline package version is not 0.1.0")
    if not baseline_engine_path.is_relative_to(candidate_site_packages):
        raise ValueError("baseline adapter is not imported from candidate site-packages")

    manifest_integration = manifest.get("integration_source_hashes", {})
    if manifest_integration.get("sdk/python/prdu_ntt/engine.py") != (
        baseline_engine_sha256
    ):
        raise ValueError("installed baseline adapter differs from build manifest")

    observed_native = {}
    for name in NATIVE_FILES:
        expected = native_assets.get(name)
        installed_path = installed_native_dir / name
        candidate_path = native_dir / name
        if (
            not isinstance(expected, str)
            or sha256_file(installed_path) != expected
            or sha256_file(candidate_path) != expected
        ):
            raise ValueError(f"native candidate identity mismatch: {name}")
        observed_native[name] = expected

    router = installed_native_dir / "thread_router.exe"
    if router.read_bytes()[:4] != b"\x7fELF":
        raise ValueError("candidate thread router is not a Linux ELF executable")

    return {
        "candidate_wheel_sha256": candidate_wheel_sha256,
        "baseline_adapter": {
            "path": str(baseline_engine_path),
            "sha256": baseline_engine_sha256,
        },
        "candidate_site_packages": str(candidate_site_packages),
        "optimized_adapter": {
            "path": str(Path(optimized_engine_path).resolve()),
            "sha256": optimized_engine_sha256,
            "runtime_module_native_resolution": str(
                baseline_engine_path.parent / "_native"
            ),
        },
        "candidate_build_commit": manifest["repository_commit"],
        "frozen_source_revision": manifest["source_revision"],
        "native_manifest_sha256": sha256_file(native_manifest_path),
        "native_directory": str(installed_native_dir),
        "native_assets_sha256": observed_native,
        "candidate_package_version": importlib.metadata.version(
            "prdu-ntt-unified"
        ),
    }


def timed_batch(engine, bits, call_count):
    wall_start = time.perf_counter_ns()
    cpu_start = time.process_time_ns()
    outputs = [
        engine.correlate(bits, mode="workspace")
        for _ in range(call_count)
    ]
    return outputs, {
        "wall_ns": (time.perf_counter_ns() - wall_start) / call_count,
        "cpu_ns": (time.process_time_ns() - cpu_start) / call_count,
    }


def summarize(samples):
    baseline_wall = [item["baseline"]["wall_ns"] for item in samples]
    optimized_wall = [item["optimized"]["wall_ns"] for item in samples]
    baseline_cpu = [item["baseline"]["cpu_ns"] for item in samples]
    optimized_cpu = [item["optimized"]["cpu_ns"] for item in samples]
    ratios = [item["paired_ratio"] for item in samples]
    baseline_median = statistics.median(baseline_wall)
    optimized_median = statistics.median(optimized_wall)
    paired_ratio = statistics.median(ratios)
    ratio_q1 = percentile(ratios, 0.25)
    ratio_q3 = percentile(ratios, 0.75)
    return {
        "pair_count": len(samples),
        "baseline_median_wall_us": baseline_median / 1000,
        "optimized_median_wall_us": optimized_median / 1000,
        "baseline_median_cpu_us": statistics.median(baseline_cpu) / 1000,
        "optimized_median_cpu_us": statistics.median(optimized_cpu) / 1000,
        "median_paired_wall_ratio_optimized_over_baseline": paired_ratio,
        "paired_ratio_p05": percentile(ratios, 0.05),
        "paired_ratio_p95": percentile(ratios, 0.95),
        "paired_ratio_iqr": ratio_q3 - ratio_q1,
        "paired_ratio_mad": statistics.median(
            [abs(value - paired_ratio) for value in ratios]
        ),
        "absolute_median_wall_saving_us": (
            baseline_median - optimized_median
        ) / 1000,
        "median_wall_improvement_percent": (1 - paired_ratio) * 100,
        "ratio_of_medians": optimized_median / baseline_median,
    }


def run(args):
    if sys.platform != "linux":
        raise RuntimeError("paired adapter benchmark requires Linux")
    if (
        args.rounds < 2
        or args.pairs_per_round < 1
        or args.warmups < 1
        or args.calls_per_observation < 1
    ):
        raise ValueError(
            "rounds, pairs_per_round, warmups, and calls per observation must be positive"
        )
    if not args.lengths or any(length < 2 or length % 2 for length in args.lengths):
        raise ValueError("all measured lengths must be positive even integers")
    if args.out.exists():
        raise FileExistsError(f"refusing to overwrite evidence: {args.out}")

    started_at = datetime.now(timezone.utc)
    repo_root = args.repo_root.resolve()
    optimized_engine_path = args.optimized_engine.resolve()
    native_dir = args.native_dir.resolve()
    native_manifest_path = args.native_manifest.resolve()
    identity = validate_candidate(
        args.candidate_wheel.resolve(),
        args.expected_wheel_sha256,
        args.candidate_site_packages.resolve(),
        native_dir,
        native_manifest_path,
        optimized_engine_path,
        args.expected_baseline_sha256,
        args.expected_optimized_sha256,
    )

    affinity = (
        sorted(os.sched_getaffinity(0))
        if hasattr(os, "sched_getaffinity")
        else None
    )
    with tempfile.TemporaryDirectory(
        prefix="prl06-o1-paired-",
        dir=str(args.temp_root.resolve()),
    ) as temporary:
        shadow_engine = Path(temporary) / "engine_o1.py"
        shutil.copy2(optimized_engine_path, shadow_engine)
        optimized_module = load_module(
            "prdu_ntt._adapter_o1_comparison",
            shadow_engine,
        )
        optimized_module.__file__ = str(
            Path(installed_engine.__file__).resolve()
        )

        baseline = installed_engine.UnifiedNTTEngine(requested_threads=1)
        optimized = optimized_module.UnifiedNTTEngine(requested_threads=1)
        if (
            baseline._native_dir.resolve()
            != (Path(installed_engine.__file__).resolve().parent / "_native").resolve()
            or optimized._native_dir.resolve()
            != baseline._native_dir.resolve()
        ):
            baseline.close()
            optimized.close()
            raise RuntimeError(
                "benchmark adapters did not resolve the same native directory"
            )

        configurations = []
        try:
            for length in args.lengths:
                bits = balanced_input(length, args.seed)
                cache_before = {
                    "baseline": baseline.stats(),
                    "optimized": optimized.stats(),
                }

                warmup_digest = None
                for warmup_index in range(args.warmups):
                    if warmup_index % 2 == 0:
                        baseline_output = baseline.correlate(bits, mode="workspace")
                        optimized_output = optimized.correlate(bits, mode="workspace")
                    else:
                        optimized_output = optimized.correlate(bits, mode="workspace")
                        baseline_output = baseline.correlate(bits, mode="workspace")
                    if not np.array_equal(baseline_output, optimized_output):
                        raise AssertionError(
                            f"baseline and O1 outputs differ at length {length}"
                        )
                    warmup_digest = hashlib.sha256(
                        baseline_output.tobytes()
                    ).hexdigest()

                cache_after_warmup = {
                    "baseline": baseline.stats(),
                    "optimized": optimized.stats(),
                }
                samples = []
                pair_index = 0
                for round_index in range(args.rounds):
                    for _ in range(args.pairs_per_round):
                        if pair_index % 2 == 0:
                            baseline_outputs, baseline_time = timed_batch(
                                baseline,
                                bits,
                                args.calls_per_observation,
                            )
                            optimized_outputs, optimized_time = timed_batch(
                                optimized,
                                bits,
                                args.calls_per_observation,
                            )
                        else:
                            optimized_outputs, optimized_time = timed_batch(
                                optimized,
                                bits,
                                args.calls_per_observation,
                            )
                            baseline_outputs, baseline_time = timed_batch(
                                baseline,
                                bits,
                                args.calls_per_observation,
                            )
                        if any(
                            not np.array_equal(baseline_output, optimized_output)
                            for baseline_output, optimized_output in zip(
                                baseline_outputs,
                                optimized_outputs,
                            )
                        ):
                            raise AssertionError(
                                f"baseline and O1 outputs differ at length {length}, "
                                f"pair {pair_index}"
                            )
                        samples.append({
                            "round": round_index + 1,
                            "pair_index": pair_index + 1,
                            "first_variant": (
                                "baseline" if pair_index % 2 == 0 else "optimized"
                            ),
                            "baseline": baseline_time,
                            "optimized": optimized_time,
                            "paired_ratio": (
                                optimized_time["wall_ns"]
                                / baseline_time["wall_ns"]
                            ),
                        })
                        pair_index += 1

                configurations.append({
                    "length": length,
                    "requested_threads": 1,
                    "reference_backend": "n093_workspace",
                    "mode": "workspace",
                    "input_seed": args.seed + length,
                    "input_sha256": hashlib.sha256(bits).hexdigest(),
                    "output_sha256": warmup_digest,
                    "all_outputs_equal": True,
                    "cache_before": cache_before,
                    "cache_after_warmup": cache_after_warmup,
                    "cache_after_measurement": {
                        "baseline": baseline.stats(),
                        "optimized": optimized.stats(),
                    },
                    "summary": summarize(samples),
                    "paired_samples": samples,
                })
        finally:
            baseline.close()
            optimized.close()

    compiler = subprocess.run(
        ["gcc", "--version"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.splitlines()[0]
    return {
        "schema": "prl06-adapter-paired-diagnostic-v1",
        "status": "MEASURED_LOCAL_DIAGNOSTIC_NOT_C08",
        "repository_commit": subprocess.check_output(
            ["git", "-C", str(repo_root), "rev-parse", "HEAD"],
            text=True,
        ).strip(),
        "started_at_utc": started_at.isoformat(),
        "completed_at_utc": datetime.now(timezone.utc).isoformat(),
        "scope": {
            "purpose": "paired original-wheel adapter versus workspace O1 adapter",
            "reference_backend": "n093_workspace",
            "mode": "workspace",
            "requested_threads": 1,
            "lengths": args.lengths,
            "seed": args.seed,
            "rounds": args.rounds,
            "pairs_per_round": args.pairs_per_round,
            "calls_per_paired_observation": args.calls_per_observation,
            "warmups_per_variant_per_length": args.warmups,
            "pair_order": "strictly counterbalanced baseline-first / O1-first",
            "validation_and_output_allocation_included": True,
            "outputs_compared_for_every_pair": True,
            "reserved_480010_480045_seeds_used": False,
            "not_a_preregistered_holdout": True,
        },
        "identity": identity,
        "benchmark_script": {
            "path": str(Path(__file__).resolve()),
            "sha256": sha256_file(__file__),
        },
        "environment": {
            "python": sys.version,
            "python_prefix": sys.prefix,
            "numpy": np.__version__,
            "scipy": importlib.metadata.version("scipy"),
            "pyfftw": importlib.metadata.version("pyFFTW"),
            "platform": platform.platform(),
            "machine": platform.machine(),
            "processor": platform.processor(),
            "cpu_count": os.cpu_count(),
            "cpu_affinity": affinity,
            "compiler": compiler,
            "thread_environment": {
                name: os.environ.get(name)
                for name in (
                    "OMP_DYNAMIC",
                    "OMP_NUM_THREADS",
                    "OPENBLAS_NUM_THREADS",
                    "MKL_NUM_THREADS",
                    "PRDU_NTT_THREADS",
                )
            },
        },
        "configurations": configurations,
        "interpretation": (
            "This compares the original installed wheel adapter with the "
            "workspace O1 adapter against byte-identical native assets. It is "
            "an end-to-end local diagnostic, not the preregistered C08 "
            "campaign and not commercial certification."
        ),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo-root", type=Path, default=Path.cwd())
    parser.add_argument("--candidate-wheel", type=Path, required=True)
    parser.add_argument("--expected-wheel-sha256", required=True)
    parser.add_argument("--candidate-site-packages", type=Path, required=True)
    parser.add_argument("--native-dir", type=Path, required=True)
    parser.add_argument("--native-manifest", type=Path, required=True)
    parser.add_argument("--optimized-engine", type=Path, required=True)
    parser.add_argument("--expected-baseline-sha256", required=True)
    parser.add_argument("--expected-optimized-sha256", required=True)
    parser.add_argument("--temp-root", type=Path, default=Path("/tmp"))
    parser.add_argument("--lengths", type=int, nargs="+", default=(4096, 16384, 65536))
    parser.add_argument("--rounds", type=int, default=20)
    parser.add_argument("--pairs-per-round", type=int, default=25)
    parser.add_argument("--calls-per-observation", type=int, default=10)
    parser.add_argument("--warmups", type=int, default=20)
    parser.add_argument("--seed", type=int, default=990011)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    report = run(args)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(json.dumps({
        "status": report["status"],
        "repository_commit": report["repository_commit"],
        "identity": report["identity"],
        "configurations": [
            {
                "length": item["length"],
                "summary": item["summary"],
                "cache_after_measurement": item["cache_after_measurement"],
            }
            for item in report["configurations"]
        ],
        "output": str(args.out),
    }, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
