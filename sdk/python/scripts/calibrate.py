import argparse
import hashlib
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

from prdu_ntt.engine import _validate


LENGTHS = (4096, 100000, 500000, 4194304)
REQUESTED_THREADS = (1, 2, 4)
TRAINING_SEEDS = tuple(range(260010, 260018))
ARMS = ("n093", "n0921", "n089", "n093_ws")


def load_frozen_policy(path):
    """Lee la política congelada como mapa (transformada, hilos) -> backend."""
    if path is None:
        return {}
    mapa = {}
    for line in Path(path).read_text(encoding="ascii").splitlines()[1:]:
        if not line.strip():
            continue
        transform, threads, backend = line.split(",")
        mapa[(int(transform), int(threads))] = backend
    return mapa


def append_jsonl(path, record):
    with path.open("a", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(record, sort_keys=True) + "\n")
        stream.flush()
        os.fsync(stream.fileno())


def median(values):
    return int(statistics.median(values))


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
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--policy", type=Path, default=None,
                        help="política congelada; se usa tal cual en lugar de la elegida por medianas")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    frozen_policy = load_frozen_policy(args.policy)
    raw_path = args.out / "training.jsonl"
    output_paths = (
        raw_path,
        args.out / "calibration-environment.json",
        args.out / "calibration.json",
    )
    existing = [path for path in output_paths if path.exists()]
    if existing:
        raise FileExistsError(
            "refusing to overwrite evidence: "
            + ", ".join(str(path) for path in existing)
        )

    source = args.source.resolve()
    native = args.native.resolve()
    sys.path.insert(0, str(source / "experimental"))
    sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "prl"))
    from n00_common import pattern
    from n05_common import Plan as ReferencePlan, load_n05
    from n089_common import Plan as SmallPlan, load_n089
    from n0921_common import Plan as FastPlan, load_n0921
    from n093_common import Plan as ResidentPlan, load_n093
    from workspace053 import WorkspacePlan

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
    router = native / "thread_router.exe"
    configurations = {}
    for length in LENGTHS:
        for requested in REQUESTED_THREADS:
            result = json.loads(
                subprocess.check_output([str(router), str(requested)], text=True)
            )
            eligible = result["eligible"]
            if type(eligible) is not int or not 1 <= eligible <= requested:
                raise RuntimeError("thread router returned invalid eligibility")
            configuration = configurations.setdefault(
                (length, eligible),
                {"requested_caps": [], "router_outputs": []},
            )
            configuration["requested_caps"].append(requested)
            configuration["router_outputs"].append({
                "requested_threads": requested,
                "stdout_json": result,
            })

    metadata = {
        "schema": "prl06-calibration-v2",
        "repository_commit": os.environ.get("GITHUB_SHA", "local"),
        "run_id": os.environ.get("GITHUB_RUN_ID", "local"),
        "platform_name": platform.system(),
        "source_revision": subprocess.check_output(
            ["git", "-C", str(source), "rev-parse", "HEAD"], text=True
        ).strip(),
        "python": sys.version,
        "numpy": np.__version__,
        "platform": platform.platform(),
        "processor": platform.processor(),
        "cpu_count": os.cpu_count(),
        "runtime_environment": runtime_environment(),
        "lengths": LENGTHS,
        "requested_thread_caps": REQUESTED_THREADS,
        "training_seeds": TRAINING_SEEDS,
        "tie_order": ARMS,
        "metric": "perf_counter_ns; validation and output allocation included",
    }
    (args.out / "calibration-environment.json").write_text(
        json.dumps(metadata, indent=2) + "\n", encoding="utf-8"
    )

    rows = []
    selections = {}
    failures = 0
    reference = load_n05()

    for (length, threads), router_details in sorted(configurations.items()):
        requested_caps = router_details["requested_caps"]
        plans = {}
        durations = {arm: [] for arm in ARMS}
        try:
            for arm in ARMS:
                if arm == "n093_ws":
                    plan = WorkspacePlan(source, length, threads)
                else:
                    plan = (
                        plan_types[arm](libraries[arm], length, threads)
                        if arm in ("n0921", "n093")
                        else plan_types[arm](libraries[arm], length)
                    )
                plans[arm] = plan

            with ReferencePlan(reference, length) as reference_plan:
                warm_bits = pattern(length, "random", 260099)
                warm_expected = reference_plan.call(warm_bits)
                for arm in ARMS:
                    _validate(warm_bits)
                    warm = plans[arm].call(warm_bits, threads)
                    if not np.array_equal(warm, warm_expected):
                        raise AssertionError(f"{arm} warm-up disagrees with frozen N05")

                order_rng = random.Random((length << 8) | threads)
                for seed in TRAINING_SEEDS:
                    bits = pattern(length, "random", seed)
                    expected = reference_plan.call(bits)
                    arms = list(ARMS)
                    order_rng.shuffle(arms)
                    for arm in arms:
                        record = {
                            "length": length,
                            "effective_threads": threads,
                            "requested_caps": requested_caps,
                            "router_outputs": router_details["router_outputs"],
                            "seed": seed,
                            "arm": arm,
                            "pair_order": arms,
                        }
                        try:
                            start = time.perf_counter_ns()
                            _validate(bits)
                            output = plans[arm].call(bits, threads)
                            elapsed = time.perf_counter_ns() - start
                            exact = bool(np.array_equal(output, expected))
                            record.update({
                                "duration_ns": elapsed,
                                "exact": exact,
                                "status": "PASS" if exact else "FAIL",
                            })
                            if not exact:
                                failures += 1
                            else:
                                durations[arm].append(elapsed)
                        except Exception as exc:
                            record.update({
                                "status": "FAIL",
                                "error_type": type(exc).__name__,
                                "error": str(exc),
                            })
                            failures += 1
                        rows.append(record)
                        append_jsonl(raw_path, record)
        except Exception as exc:
            failures += 1
            record = {
                "length": length,
                "effective_threads": threads,
                "requested_caps": requested_caps,
                "router_outputs": router_details["router_outputs"],
                "status": "FAIL",
                "phase": "training-setup",
                "error_type": type(exc).__name__,
                "error": str(exc),
            }
            rows.append(record)
            append_jsonl(raw_path, record)
        finally:
            for plan in plans.values():
                plan.__exit__(None, None, None)

        if any(len(durations[arm]) != len(TRAINING_SEEDS) for arm in ARMS):
            failures += 1
            continue
        medians = {arm: median(durations[arm]) for arm in ARMS}
        selected = min(ARMS, key=lambda arm: (medians[arm], ARMS.index(arm)))
        transform = 1 << (2 * length - 2).bit_length()
        seleccionado_por_medianas = selected
        congelada = frozen_policy.get((transform, threads))
        if congelada is not None:
            # La referencia se fija con la política congelada para que las dos
            # versiones compitan contra el mismo brazo en la misma configuración.
            selected = congelada
        selections[(transform, threads)] = {
            "length": length,
            "transform_size": transform,
            "effective_threads": threads,
            "requested_caps": requested_caps,
            "router_outputs": router_details["router_outputs"],
            "selected": selected,
            "selected_by_medians": seleccionado_por_medianas,
            "frozen_policy_applied": congelada is not None,
            "training_median_ns": medians,
        }

    status = "PASS" if failures == 0 and selections else "FAIL"
    policy_path = native / "auto-policy.csv"
    policy_source = {"frozen": False}
    if status == "PASS":
        if args.policy is not None:
            # Política congelada: las dos versiones compiten contra la misma
            # referencia, que es la única forma de atribuir la diferencia al
            # producto y no a la elección del día.
            contenido = args.policy.read_bytes()
            temporary = policy_path.with_name("auto-policy.csv.tmp")
            temporary.write_bytes(contenido)
            os.replace(temporary, policy_path)
            policy_source = {
                "frozen": True,
                "path": str(args.policy),
                "sha256": hashlib.sha256(contenido).hexdigest(),
                "rows": len([line for line in contenido.decode("ascii").splitlines() if line]),
            }
        else:
            rows_out = ["transform_size,threads,backend"]
            rows_out.extend(
                f"{transform},{threads},{selection['selected']}"
                for (transform, threads), selection in sorted(selections.items())
            )
            temporary = policy_path.with_name("auto-policy.csv.tmp")
            temporary.write_text("\n".join(rows_out) + "\n", encoding="ascii")
            os.replace(temporary, policy_path)
        build_manifest = native / "build-manifest.json"
        manifest = json.loads(build_manifest.read_text(encoding="utf-8"))
        manifest["native_assets"] = {
            path.name: hashlib.sha256(path.read_bytes()).hexdigest()
            for path in sorted(native.iterdir())
            if path.is_file() and path.name != "build-manifest.json"
        }
        manifest["selection_policy_sha256"] = hashlib.sha256(
            policy_path.read_bytes()
        ).hexdigest()
        build_manifest.write_text(
            json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
        )

    result = {
        **metadata,
        "status": status,
        "training_records": len(rows),
        "failures": failures,
        "selections": list(selections.values()),
        "policy_path": str(policy_path) if status == "PASS" else None,
        "policy_sha256": (
            hashlib.sha256(policy_path.read_bytes()).hexdigest()
            if status == "PASS" else None
        ),
    }
    (args.out / "calibration.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(result, indent=2))
    if status != "PASS":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
