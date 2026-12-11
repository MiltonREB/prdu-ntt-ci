import argparse
import ctypes
import hashlib
import json
import platform
import random
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

import prdu_ntt.engine as engine_module
from prdu_ntt import UnifiedNTTEngine


NOOP_C_SOURCE = """
#include <stddef.h>
#include <stdint.h>

int adapter_noop(void* engine, const uint8_t* bits, size_t input_length,
    uint32_t* output, size_t output_capacity, size_t* output_length,
    int mode, int* native_status) {
    (void)engine;
    (void)bits;
    (void)input_length;
    (void)output;
    (void)mode;
    if (!output_length || !native_status) return 1;
    *output_length = output_capacity;
    *native_status = 0;
    return 0;
}
"""

NOOP_ARGUMENT_TYPES = [
    ctypes.c_void_p,
    ctypes.c_char_p,
    ctypes.c_size_t,
    ctypes.c_void_p,
    ctypes.c_size_t,
    ctypes.POINTER(ctypes.c_size_t),
    ctypes.c_int,
    ctypes.POINTER(ctypes.c_int),
]


def sha256_file(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def balanced_input(length, seed):
    values = np.concatenate((
        np.zeros(length // 2, dtype=np.uint8),
        np.ones(length // 2, dtype=np.uint8),
    ))
    np.random.default_rng(seed).shuffle(values)
    return values.tobytes()


def create_noop_library(directory):
    source = directory / "adapter_noop.c"
    library = directory / "libadapter_noop.so"
    source.write_text(NOOP_C_SOURCE, encoding="utf-8")
    subprocess.run(
        ["gcc", "-O2", "-shared", "-fPIC", str(source), "-o", str(library)],
        check=True,
        capture_output=True,
        text=True,
    )
    result = ctypes.CDLL(str(library))
    result.adapter_noop.argtypes = NOOP_ARGUMENT_TYPES
    result.adapter_noop.restype = ctypes.c_int
    return result


def direct_workspace_call(library, plan, workspace, bits):
    engine_module._validate(bits)
    output = np.empty(2 * len(bits) - 1, dtype=np.uint32)
    status = library.n093_execute_ws(
        plan,
        workspace,
        bits,
        len(bits),
        output.ctypes.data,
        1,
    )
    if status:
        raise RuntimeError(f"direct N09.3 workspace call failed: {status}")
    return output


def measure_functions(functions, iterations, rounds, seed):
    results = {name: [] for name in functions}
    for round_index in range(rounds):
        order = list(functions)
        random.Random(seed + round_index).shuffle(order)
        for name in order:
            start = time.perf_counter_ns()
            for _ in range(iterations):
                functions[name]()
            elapsed = time.perf_counter_ns() - start
            results[name].append({
                "round": round_index + 1,
                "elapsed_ns": elapsed,
                "ns_per_call": elapsed / iterations,
            })
    return {
        name: {
            "median_ns_per_call": statistics.median(
                item["ns_per_call"] for item in samples
            ),
            "rounds": samples,
        }
        for name, samples in results.items()
    }


def run_benchmark(
    iterations,
    rounds,
    seed,
    candidate_wheel_sha256,
    adapter_source_status,
    optimization_evaluation,
):
    if sys.platform != "linux":
        raise RuntimeError("the adapter benchmark currently requires Linux")
    if iterations < 1 or rounds < 3:
        raise ValueError("use at least one iteration and three measurement rounds")
    if candidate_wheel_sha256 and (
        len(candidate_wheel_sha256) != 64
        or any(character not in "0123456789abcdef" for character in candidate_wheel_sha256)
    ):
        raise ValueError("candidate wheel SHA-256 must be 64 lowercase hex characters")

    bits = balanced_input(4096, seed)
    with tempfile.TemporaryDirectory(prefix="prl06-adapter-noop-") as temporary:
        noop_library = create_noop_library(Path(temporary))
        workspace_library = ctypes.CDLL(
            str(Path(engine_module.__file__).resolve().parent
                / "_native" / "libn093_workspace.so")
        )
        workspace_library.n093_plan_create_threads.argtypes = [
            ctypes.c_int,
            ctypes.c_int,
        ]
        workspace_library.n093_plan_create_threads.restype = ctypes.c_void_p
        workspace_library.n093_plan_destroy.argtypes = [ctypes.c_void_p]
        workspace_library.n093_plan_destroy.restype = None
        workspace_library.n093_workspace_create.argtypes = [ctypes.c_int]
        workspace_library.n093_workspace_create.restype = ctypes.c_void_p
        workspace_library.n093_workspace_destroy.argtypes = [ctypes.c_void_p]
        workspace_library.n093_workspace_destroy.restype = None
        workspace_library.n093_execute_ws.argtypes = [
            ctypes.c_void_p,
            ctypes.c_void_p,
            ctypes.c_char_p,
            ctypes.c_int,
            ctypes.c_void_p,
            ctypes.c_int,
        ]
        workspace_library.n093_execute_ws.restype = ctypes.c_int

        with UnifiedNTTEngine(requested_threads=1) as engine:
            plan = workspace_library.n093_plan_create_threads(len(bits), 1)
            workspace = workspace_library.n093_workspace_create(len(bits))
            if not plan or not workspace:
                raise MemoryError("could not create direct N09.3 benchmark resources")
            try:
                expected = engine.correlate(bits, "workspace")
                direct = direct_workspace_call(
                    workspace_library,
                    plan,
                    workspace,
                    bits,
                )
                np.testing.assert_array_equal(direct, expected)

                correlate_attribute = (
                    "_correlate_native"
                    if hasattr(engine, "_correlate_native")
                    else "_library"
                )
                if correlate_attribute == "_library":
                    actual_correlate = engine._library.prdu_engine_correlate

                    def set_correlate(function):
                        engine._library.prdu_engine_correlate = function
                else:
                    actual_correlate = engine._correlate_native

                    def set_correlate(function):
                        engine._correlate_native = function
                noop_correlate = noop_library.adapter_noop
                scenarios = {
                    "candidate_engine_workspace": (
                        lambda: engine.correlate(bits, "workspace")
                    ),
                    "direct_n093_workspace_with_python_validation": (
                        lambda: direct_workspace_call(
                            workspace_library,
                            plan,
                            workspace,
                            bits,
                        )
                    ),
                    "candidate_adapter_with_native_noop": (
                        lambda: engine.correlate(bits, "workspace")
                    ),
                }
                for _ in range(100):
                    scenarios["candidate_engine_workspace"]()
                    scenarios[
                        "direct_n093_workspace_with_python_validation"
                    ]()
                set_correlate(noop_correlate)
                for _ in range(100):
                    scenarios["candidate_adapter_with_native_noop"]()
                set_correlate(actual_correlate)

                raw = {}
                scenario_names = list(scenarios)
                for round_index in range(rounds):
                    order = scenario_names.copy()
                    random.Random(seed + round_index).shuffle(order)
                    for name in order:
                        set_correlate(
                            noop_correlate
                            if name == "candidate_adapter_with_native_noop"
                            else actual_correlate
                        )
                        if name not in raw:
                            raw[name] = []
                        start = time.perf_counter_ns()
                        for _ in range(iterations):
                            scenarios[name]()
                        elapsed = time.perf_counter_ns() - start
                        raw[name].append({
                            "round": round_index + 1,
                            "elapsed_ns": elapsed,
                            "ns_per_call": elapsed / iterations,
                        })
                measurements = {}
                for name, samples in raw.items():
                    values = [item["ns_per_call"] for item in samples]
                    measurements[name] = {
                        "median_ns_per_call": statistics.median(values),
                        "minimum_ns_per_call": min(values),
                        "maximum_ns_per_call": max(values),
                        "rounds": samples,
                    }

                component_output = np.empty(
                    2 * len(bits) - 1,
                    dtype=np.uint32,
                )
                component_output_length = ctypes.c_size_t()
                component_native_status = ctypes.c_int()
                component_function = noop_library.adapter_noop

                def invoke_component(output_pointer, output_length, native_status):
                    return component_function(
                        engine._engine,
                        bits,
                        len(bits),
                        output_pointer,
                        component_output.size,
                        output_length,
                        3,
                        native_status,
                    )

                component_comparisons = {
                    "O1_pointer_cast": {
                        "before": lambda: invoke_component(
                            component_output.ctypes.data_as(
                                ctypes.POINTER(ctypes.c_uint32)
                            ),
                            ctypes.byref(component_output_length),
                            ctypes.byref(component_native_status),
                        ),
                        "after": lambda: invoke_component(
                            component_output.ctypes.data,
                            ctypes.byref(component_output_length),
                            ctypes.byref(component_native_status),
                        ),
                    },
                    "O2_cached_function": {
                        "before": lambda: noop_library.adapter_noop(
                            engine._engine,
                            bits,
                            len(bits),
                            component_output.ctypes.data,
                            component_output.size,
                            ctypes.byref(component_output_length),
                            3,
                            ctypes.byref(component_native_status),
                        ),
                        "after": lambda: component_function(
                            engine._engine,
                            bits,
                            len(bits),
                            component_output.ctypes.data,
                            component_output.size,
                            ctypes.byref(component_output_length),
                            3,
                            ctypes.byref(component_native_status),
                        ),
                    },
                    "O3_ctypes_state_reuse": {
                        "before": lambda: invoke_component(
                            component_output.ctypes.data,
                            ctypes.byref(ctypes.c_size_t()),
                            ctypes.byref(ctypes.c_int()),
                        ),
                        "after": lambda: invoke_component(
                            component_output.ctypes.data,
                            component_output_length,
                            component_native_status,
                        ),
                    },
                    "O4_direct_ctypes_instances": {
                        "before": lambda: invoke_component(
                            component_output.ctypes.data,
                            ctypes.byref(component_output_length),
                            ctypes.byref(component_native_status),
                        ),
                        "after": lambda: invoke_component(
                            component_output.ctypes.data,
                            component_output_length,
                            component_native_status,
                        ),
                    },
                }
                isolated_comparisons = {}
                for index, (name, variants) in enumerate(
                    component_comparisons.items()
                ):
                    measured = measure_functions(
                        variants,
                        iterations,
                        rounds,
                        seed + 1000 + index * rounds,
                    )
                    before = measured["before"]["median_ns_per_call"]
                    after = measured["after"]["median_ns_per_call"]
                    isolated_comparisons[name] = {
                        "before": measured["before"],
                        "after": measured["after"],
                        "estimated_saving_ns_per_call": before - after,
                    }
            finally:
                workspace_library.n093_workspace_destroy(workspace)
                workspace_library.n093_plan_destroy(plan)

    native_dir = Path(engine_module.__file__).resolve().parent / "_native"
    return {
        "schema": "prl06-python-adapter-microbenchmark-v1",
        "status": "MEASURED_MICROBENCHMARK_ONLY_NOT_C08",
        "scope": {
            "input_length": len(bits),
            "input_seed": seed,
            "requested_threads": 1,
            "iterations_per_round": iterations,
            "round_count": rounds,
            "warmup_calls_per_scenario": 100,
            "validation_included": True,
            "no_op_native_call": "gcc-built ABI-compatible no-op in a temporary directory",
            "not_a_preregistered_holdout": True,
        },
        "candidate": {
            "wheel_sha256": candidate_wheel_sha256 or None,
            "adapter_source_status": adapter_source_status,
            "python_engine_sha256": sha256_file(engine_module.__file__),
            "native_sha256": {
                name: sha256_file(native_dir / name)
                for name in ("libprdu_ntt.so", "libn093_workspace.so")
            },
        },
        "optimization_evaluation": optimization_evaluation,
        "environment": {
            "python": sys.version,
            "numpy": np.__version__,
            "platform": platform.platform(),
            "machine": platform.machine(),
            "processor": platform.processor(),
            "compiler": subprocess.run(
                ["gcc", "--version"],
                check=True,
                capture_output=True,
                text=True,
            ).stdout.splitlines()[0],
        },
        "measurements": measurements,
        "isolated_operation_comparisons": isolated_comparisons,
        "interpretation": (
            "The no-op scenario estimates Python/ctypes fixed overhead, while "
            "direct N09.3 and candidate-engine timings include native work. "
            "This microbenchmark cannot pass or replace C08."
        ),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--iterations", type=int, default=20000)
    parser.add_argument("--rounds", type=int, default=7)
    parser.add_argument("--seed", type=int, default=990010)
    parser.add_argument("--candidate-wheel-sha256", default="")
    parser.add_argument(
        "--adapter-source-status",
        default="BUILT_CANDIDATE_WHEEL",
    )
    parser.add_argument("--optimization-evaluation", default="baseline")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    report = run_benchmark(
        args.iterations,
        args.rounds,
        args.seed,
        args.candidate_wheel_sha256,
        args.adapter_source_status,
        args.optimization_evaluation,
    )
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
