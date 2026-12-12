import copy
import hashlib
import json
import os
import platform
import subprocess
import sys
import tempfile
import types
import unittest
from collections import Counter
from pathlib import Path
from unittest.mock import Mock, patch

import numpy as np

SDK_PYTHON = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SDK_PYTHON))

from scripts.audit_expanded import (  # noqa: E402
    COMPARATORS as AUDIT_COMPARATORS,
    has_balanced_method_order,
    valid_memory,
    valid_measurements,
)
from scripts.benchmark_expanded import (  # noqa: E402
    COMPARATORS,
    HOLDOUT_SEEDS,
    MEMORY_CHECKPOINTS,
    METHODS,
    balanced_method_orders,
    invoke,
    process_resident_bytes,
)
from scripts.validate_exactness import (  # noqa: E402
    EXHAUSTIVE_INPUTS,
    EXHAUSTIVE_LENGTHS,
    exhaustive_balanced_inputs,
)
from scripts import audit_expanded, benchmark_expanded, independent_holdout  # noqa: E402


class ExpandedHoldoutTests(unittest.TestCase):
    def test_independent_holdout_requires_new_complete_preregistered_seeds(self):
        registration = json.loads(
            independent_holdout.REGISTRATION.read_text(encoding="utf-8")
        )
        calibration = {"training_seeds": registration["training_seeds"]}
        seeds = independent_holdout.validate_registration(registration, calibration)
        with patch.object(benchmark_expanded, "HOLDOUT_SEEDS", seeds), patch.object(
            audit_expanded, "HOLDOUT_SEEDS", set(seeds)
        ):
            orders = benchmark_expanded.balanced_method_orders(100000, 2, 2)
            self.assertTrue(audit_expanded.has_balanced_method_order([
                {"seed": seed, "method_order": list(order)}
                for seed, order in orders.items()
            ]))
        for invalid_seed in (
            registration["training_seeds"][0],
            registration["previous_expanded_holdout_seeds"][0],
            seeds[1],
        ):
            invalid = copy.deepcopy(registration)
            invalid["holdout_seeds"][0] = invalid_seed
            with self.subTest(seed=invalid_seed), self.assertRaises(ValueError):
                independent_holdout.validate_registration(invalid, calibration)

        invalid = copy.deepcopy(registration)
        invalid["threshold"] = 1.11
        with self.assertRaises(ValueError):
            independent_holdout.validate_registration(invalid, calibration)

    def test_exactness_result_has_schema_accepted_by_platform_report(self):
        from scripts import validate_exactness

        def direct(bits):
            values = np.frombuffer(bits, dtype=np.uint8).astype(np.int64)
            return np.correlate(values, 1 - values, mode="full")

        class FakePlan:
            def __init__(self, _reference, _length):
                pass

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                pass

            def call(self, bits):
                return direct(bits)

        class FakeEngine:
            def __init__(self, requested_threads):
                self.requested_threads = requested_threads

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                pass

            def correlate(self, bits, _mode):
                return direct(bits)

        fake_modules = {
            "n00_common": types.SimpleNamespace(
                pattern=lambda _length, _kind, _seed: b"\x00\x01"
            ),
            "n05_common": types.SimpleNamespace(
                Plan=FakePlan, load_n05=lambda: object()
            ),
        }
        with tempfile.TemporaryDirectory() as temporary, patch.dict(
            sys.modules, fake_modules
        ), patch.object(sys, "path", list(sys.path)), patch.object(
            sys, "argv",
            ["validate_exactness.py", "--source", temporary, "--out", temporary],
        ), patch.multiple(
            validate_exactness,
            LENGTHS=(2,),
            EXHAUSTIVE_LENGTHS=(2,),
            EXHAUSTIVE_INPUTS=2,
            UnifiedNTTEngine=FakeEngine,
        ):
            validate_exactness.main()
            result = json.loads(
                (Path(temporary) / "exactness-result.json").read_text(
                    encoding="utf-8"
                )
            )
        self.assertEqual(result["schema"], "prl06-exactness-v1")
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["exhaustive_engine_comparisons_recorded"], 8)

    def test_invoke_never_validates_inside_the_timed_region(self):
        # The input is validated once per seed, outside the timed region. If
        # invoke() validated again, every direct arm would pay a full Python
        # scan while the candidate delegates it to the C engine, and the paired
        # ratio would be biased by 8 us at 4096 up to 38 ms at 4 MB.
        bits = b"\x00\x01"
        for method in METHODS:
            plan = Mock()
            with self.subTest(method=method), patch(
                "scripts.benchmark_expanded._validate"
            ) as validate:
                invoke(method, plan, bits, 1)
                self.assertEqual(validate.call_count, 0)

    def test_nine_arm_schedule_balances_positions_and_pairwise_order(self):
        assignments = balanced_method_orders(100000, 2, 2)
        rows = [
            {"seed": seed, "method_order": list(order)}
            for seed, order in assignments.items()
        ]
        self.assertEqual(tuple(assignments), HOLDOUT_SEEDS)
        self.assertEqual(len(COMPARATORS), 8)
        self.assertEqual(len(METHODS), 9)
        self.assertTrue(has_balanced_method_order(rows))

        for method in METHODS:
            positions = Counter(
                order.index(method) for order in assignments.values()
            )
            self.assertEqual(set(positions.values()), {4})
            for other in METHODS:
                if method == other:
                    continue
                before = sum(
                    order.index(method) < order.index(other)
                    for order in assignments.values()
                )
                self.assertEqual(before, 18)

        rows[-1]["method_order"] = rows[0]["method_order"]
        self.assertFalse(has_balanced_method_order(rows))

    def test_all_six_measurements_are_required(self):
        row = {
            "measurements_ns": {
                method: {
                    phase: {"wall_ns": 10, "cpu_ns": 5}
                    for phase in ("setup", "first", "warm")
                }
                for method in METHODS
            }
        }
        self.assertTrue(valid_measurements(row))
        row["measurements_ns"]["fftw"]["warm"]["cpu_ns"] = 0
        self.assertTrue(valid_measurements(row))
        row["measurements_ns"]["fftw"]["warm"]["cpu_ns"] = -1
        self.assertFalse(valid_measurements(row))
        del row["measurements_ns"]["fftw"]["warm"]
        self.assertFalse(valid_measurements(row))

    def test_exhaustive_enumerator_covers_every_balanced_input_to_length_16(self):
        total = 0
        for length in EXHAUSTIVE_LENGTHS:
            values = [
                bits for _, bits in exhaustive_balanced_inputs(length)
            ]
            self.assertEqual(len(values), len(set(values)))
            self.assertTrue(all(bits.count(1) == length // 2 for bits in values))
            self.assertTrue(all(len(bits) == length for bits in values))
            total += len(values)
        self.assertEqual(total, EXHAUSTIVE_INPUTS)
        self.assertEqual(total, 17576)

    def test_process_resident_memory_probe_returns_positive_bytes(self):
        self.assertGreater(process_resident_bytes(), 0)

    def test_all_memory_checkpoints_are_required(self):
        row = {
            "memory_measurement": "process_resident_bytes",
            "memory_source": (
                "Windows PSAPI GetProcessMemoryInfo WorkingSetSize"
                if platform.system() == "Windows"
                else "/proc/self/status VmRSS"
            ),
            "memory_checkpoints": list(MEMORY_CHECKPOINTS),
            "memory_errors": {},
            "memory": {
                method: {
                    "metric": "process_resident_bytes",
                    "source": (
                        "Windows PSAPI GetProcessMemoryInfo WorkingSetSize"
                        if platform.system() == "Windows"
                        else "/proc/self/status VmRSS"
                    ),
                    "snapshots_bytes": {
                        checkpoint: 1000 for checkpoint in MEMORY_CHECKPOINTS
                    },
                }
                for method in METHODS
            },
        }
        self.assertTrue(valid_memory(row))
        del row["memory"]["fftw"]["snapshots_bytes"]["after_close"]
        self.assertFalse(valid_memory(row))

    def test_independent_audit_rechecks_provenance_exactness_and_threshold(self):
        audit_script = SDK_PYTHON / "scripts" / "audit_expanded.py"
        policy_bytes = b"transform_size,threads,backend\n8192,1,n093\n"
        policy_sha = hashlib.sha256(policy_bytes).hexdigest()
        source_revision = "02f54e6bb4aa5805b11120a7052f0130fc25af27"

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            native = root / "native"
            native.mkdir()
            (native / "auto-policy.csv").write_bytes(policy_bytes)
            calibration = root / "calibration.json"
            calibration.write_text(json.dumps({
                "schema": "prl06-calibration-v2",
                "status": "PASS",
                "failures": 0,
                "repository_commit": "local",
                "run_id": "local",
                "platform_name": platform.system(),
                "source_revision": source_revision,
                "policy_sha256": policy_sha,
                "selections": [{
                    "length": 4096,
                    "transform_size": 8192,
                    "effective_threads": 1,
                    "requested_caps": [1],
                    "selected": "n093",
                }],
            }), encoding="utf-8")

            for candidate_wall_ns, expected_status in ((1050, "PASS"), (1200, "FAIL")):
                holdout = root / f"holdout-{candidate_wall_ns}"
                holdout.mkdir()
                rows = []
                orders = balanced_method_orders(4096, 1, 1)
                for seed, order in orders.items():
                    warm_wall = {
                        method: 1000 + index * 100
                        for index, method in enumerate(METHODS)
                    }
                    warm_wall["n093"] = 1000
                    warm_wall["candidate"] = candidate_wall_ns
                    measurements = {
                        method: {
                            phase: {
                                "wall_ns": 200 if phase == "setup" else (
                                    warm_wall[method] if phase == "warm" else 300
                                ),
                                "cpu_ns": 100 if phase == "setup" else 150,
                            }
                            for phase in ("setup", "first", "warm")
                        }
                        for method in METHODS
                    }
                    measurements["n093"]["warm"]["cpu_ns"] = 0
                    reference_hash = "a" * 64
                    rows.append({
                        "schema": "prl06-expanded-holdout-v3",
                        "repository_commit": "local",
                        "run_id": "local",
                        "platform_name": platform.system(),
                        "source_revision": source_revision,
                        "selection_policy_sha256": policy_sha,
                        "length": 4096,
                        "requested_threads": 1,
                        "effective_threads": 1,
                        "seed": seed,
                        "method_order": list(order),
                        "selected_reference": "n093",
                        "status": "PASS",
                        "errors": {},
                        "measurements_ns": measurements,
                        "duration_ns": warm_wall,
                        "paired_ratio": candidate_wall_ns / 1000,
                        "comparator_ratios": {
                            method: candidate_wall_ns / warm_wall[method]
                            for method in AUDIT_COMPARATORS
                        },
                        "exact": {method: True for method in METHODS},
                        "first_exact": {method: True for method in METHODS},
                        "warm_exact": {method: True for method in METHODS},
                        "first_output_sha256": {
                            method: reference_hash for method in METHODS
                        },
                        "output_sha256": {
                            method: reference_hash for method in METHODS
                        },
                        "output_reference_sha256": reference_hash,
                        "memory_measurement": "process_resident_bytes",
                        "memory_source": (
                            "Windows PSAPI GetProcessMemoryInfo WorkingSetSize"
                            if platform.system() == "Windows"
                            else "/proc/self/status VmRSS"
                        ),
                        "memory_checkpoints": list(MEMORY_CHECKPOINTS),
                        "memory_errors": {},
                        "memory": {
                            method: {
                                "metric": "process_resident_bytes",
                                "source": (
                                    "Windows PSAPI GetProcessMemoryInfo WorkingSetSize"
                                    if platform.system() == "Windows"
                                    else "/proc/self/status VmRSS"
                                ),
                                "snapshots_bytes": {
                                    "before_setup": 1000,
                                    "after_setup": 1200,
                                    "after_first": 1300,
                                    "after_warm": 1300,
                                    "after_close": 1050,
                                },
                            }
                            for method in METHODS
                        },
                    })
                (holdout / "expanded-holdout.jsonl").write_text(
                    "".join(json.dumps(row) + "\n" for row in rows),
                    encoding="utf-8",
                )
                output = root / f"audit-{candidate_wall_ns}"
                environment = os.environ.copy()
                environment["GITHUB_SHA"] = "local"
                environment["GITHUB_RUN_ID"] = "local"
                completed = subprocess.run([
                    sys.executable,
                    str(audit_script),
                    "--calibration", str(calibration),
                    "--holdout", str(holdout),
                    "--native", str(native),
                    "--out", str(output),
                ], env=environment, capture_output=True, text=True)
                result = json.loads((output / "audit.json").read_text(
                    encoding="utf-8"
                ))
                self.assertEqual(result["status"], expected_status)
                self.assertEqual(
                    result["schema"], "prl06-independent-performance-audit-v3"
                )
                self.assertEqual(
                    completed.returncode, 0 if expected_status == "PASS" else 1
                )
                self.assertAlmostEqual(
                    result["configurations"][0][
                        "median_comparator_speedup_percent"
                    ]["n093"],
                    (1.0 - candidate_wall_ns / 1000.0) * 100.0,
                )


if __name__ == "__main__":
    unittest.main()


class SamplingAmendmentTests(unittest.TestCase):
    """Enmienda de muestreo aprobada el 2026-12-12, revisión 3."""

    def test_batch_sizes_are_the_approved_ones(self):
        from scripts.benchmark_expanded import BATCH_BY_LENGTH, WARM_UP_CALLS, batch_size
        self.assertEqual(WARM_UP_CALLS, 3)
        self.assertEqual(batch_size(4096), 50)
        self.assertEqual(batch_size(100000), 20)
        self.assertEqual(batch_size(500000), 5)
        self.assertEqual(batch_size(4194304), 5)
        self.assertEqual(set(BATCH_BY_LENGTH), {4096, 100000, 500000, 4194304})

    def test_batch_size_rejects_lengths_outside_the_amendment(self):
        from scripts.benchmark_expanded import batch_size
        with self.assertRaises(ValueError):
            batch_size(2048)

    def test_percentiles_report_p10_p50_p90(self):
        from scripts.benchmark_expanded import percentiles
        resultado = percentiles(list(range(1, 51)))
        self.assertEqual(resultado["count"], 50)
        self.assertAlmostEqual(resultado["p10_ns"], 5.9, places=6)
        self.assertAlmostEqual(resultado["p50_ns"], 25.5, places=6)
        self.assertAlmostEqual(resultado["p90_ns"], 45.1, places=6)

    def test_amendment_pairs_ratios_not_medians(self):
        """La agregación real del arnés usa ratios pareados, no medianas globales."""
        from scripts.benchmark_expanded import aggregate_paired_ratios
        filas = [
            {"paired_ratio": 10.0 / 9.0,
             "measurements_ns": {"candidate": {"warm": {"wall_ns": 100}},
                                 "n093": {"warm": {"wall_ns": 90}}}},
            {"paired_ratio": 0.5,
             "measurements_ns": {"candidate": {"warm": {"wall_ns": 100}},
                                 "n093": {"warm": {"wall_ns": 200}}}},
            {"paired_ratio": 10.0,
             "measurements_ns": {"candidate": {"warm": {"wall_ns": 1000}},
                                 "n093": {"warm": {"wall_ns": 100}}}},
        ]
        mediana, intervalo = aggregate_paired_ratios(filas, seed_count=3)
        # mediana de [10/9, 0.5, 10] es 10/9; el cociente de medianas sería 1.0
        self.assertAlmostEqual(mediana, 10.0 / 9.0, places=9)
        self.assertNotAlmostEqual(mediana, 1.0, places=3)
        self.assertIsNotNone(intervalo)

    def test_aggregation_returns_no_interval_with_incomplete_pairs(self):
        from scripts.benchmark_expanded import aggregate_paired_ratios
        filas = [{"paired_ratio": 1.0 + 0.001 * i} for i in range(10)]
        mediana, intervalo = aggregate_paired_ratios(filas, seed_count=36)
        self.assertIsNotNone(mediana)
        self.assertIsNone(intervalo)

    def test_bootstrap_interval_brackets_the_median(self):
        from scripts.benchmark_expanded import bootstrap_interval
        intervalo = bootstrap_interval([100, 101, 99, 102, 98, 100, 101, 99])
        self.assertEqual(intervalo["level"], 0.95)
        self.assertLessEqual(intervalo["low"], 100.0)
        self.assertGreaterEqual(intervalo["high"], 100.0)
        self.assertEqual(intervalo["iterations"], 2000)


class PairedRatioIntervalTests(unittest.TestCase):
    """El intervalo de C08 va sobre los ratios pareados, no sobre las llamadas."""

    def test_paired_ratio_interval_brackets_the_median_ratio(self):
        from scripts.benchmark_expanded import bootstrap_interval
        ratios = [0.98, 1.01, 1.03, 0.99, 1.02, 1.00] * 6
        intervalo = bootstrap_interval(ratios)
        self.assertIsNotNone(intervalo)
        self.assertEqual(intervalo["level"], 0.95)
        self.assertLessEqual(intervalo["low"], 1.02)
        self.assertGreaterEqual(intervalo["high"], 0.98)

    def test_paired_ratio_interval_requires_the_full_seed_set(self):
        """Con menos de 36 pares no se publica intervalo: la cifra no está completa."""
        from scripts.benchmark_expanded import bootstrap_interval
        self.assertIsNone(bootstrap_interval([1.0]))


class AffinityTests(unittest.TestCase):
    """La afinidad depende de la cantidad de hilos y se verifica contra el kernel."""

    def test_affinity_verifies_the_effective_mask(self):
        from scripts.benchmark_expanded import apply_affinity
        if sys.platform != "linux":
            self.skipTest("afinidad medida en Linux")
        resultado = apply_affinity(1)
        self.assertTrue(resultado["applied"])
        self.assertEqual(resultado["effective"], sorted(os.sched_getaffinity(0)))
        self.assertEqual(len(resultado["effective"]), 1)

    def test_affinity_does_not_shrink_across_configurations(self):
        """Fijar una configuración no puede dejar sin núcleos a la siguiente."""
        from scripts.benchmark_expanded import apply_affinity
        if sys.platform != "linux":
            self.skipTest("afinidad medida en Linux")
        disponible = sorted(os.sched_getaffinity(0))
        primero = apply_affinity(1)
        segundo = apply_affinity(min(2, len(disponible)))
        self.assertTrue(primero["applied"])
        self.assertTrue(segundo["applied"])
        self.assertGreaterEqual(len(segundo["effective"]), min(2, len(disponible)))

    def test_affinity_records_the_physical_cores_used(self):
        from scripts.benchmark_expanded import apply_affinity
        if sys.platform != "linux":
            self.skipTest("afinidad medida en Linux")
        resultado = apply_affinity(1)
        self.assertIn("physical_cores_used", resultado)
        self.assertIn("topology_available", resultado)
        self.assertGreaterEqual(resultado["physical_cores_used"], 1)

    def test_affinity_reports_when_the_platform_cannot_apply_it(self):
        from scripts.benchmark_expanded import apply_affinity
        with patch.object(sys, "platform", "win32"):
            resultado = apply_affinity(2)
        self.assertFalse(resultado["applied"])
        self.assertEqual(resultado["reason"], "platform")

    def test_the_configuration_actually_carries_the_affinity(self):
        """La función se usa en el camino real, no solo en las pruebas."""
        from scripts.benchmark_expanded import make_config
        selection = {"length": 4096, "transform_size": 8192}
        config = make_config(selection, 2, {"eligible": 2}, 2, "n093_ws")
        self.assertIn("affinity", config)
        self.assertIn("applied", config["affinity"])
        self.assertEqual(config["length"], 4096)
        self.assertEqual(config["selected_reference"], "n093_ws")


class HistoricalCompatibilityTests(unittest.TestCase):
    """Los campos nuevos no pueden romper al auditor de las evidencias."""

    def test_new_fields_do_not_break_the_auditor(self):
        from scripts.audit_expanded import METHODS, valid_measurements
        phases = {phase: {"wall_ns": 1000, "cpu_ns": 900}
                  for phase in ("setup", "first", "warm")}
        row = {
            "measurements_ns": {method: {k: dict(v) for k, v in phases.items()}
                               for method in METHODS},
            # campos nuevos, todos fuera de measurements_ns
            "warm_samples": {method: [{"wall_ns": 1000, "cpu_ns": 900}]
                            for method in METHODS},
            "warm_percentiles": {method: {"p10_ns": 1, "p50_ns": 2, "p90_ns": 3,
                                          "count": 1} for method in METHODS},
            "warm_interval": {method: {"level": 0.95, "low": 1, "high": 3,
                                       "iterations": 2000} for method in METHODS},
        }
        self.assertTrue(valid_measurements(row))

    def test_measurements_reject_unknown_phases(self):
        """Si alguien mete los campos dentro de measurements, el auditor lo rechaza."""
        from scripts.audit_expanded import METHODS, valid_measurements
        phases = {phase: {"wall_ns": 1000, "cpu_ns": 900}
                  for phase in ("setup", "first", "warm")}
        phases["warm_samples"] = [1000]
        row = {"measurements_ns": {method: dict(phases) for method in METHODS}}
        self.assertFalse(valid_measurements(row))


class AffinityIsolationTests(unittest.TestCase):
    """La afinidad de una prueba no puede filtrarse al router de hilos."""

    def test_affinity_does_not_leak_into_the_router(self):
        from scripts.benchmark_expanded import apply_affinity, initial_affinity, reset_affinity
        if sys.platform != "linux":
            self.skipTest("afinidad medida en Linux")
        inicial = sorted(initial_affinity())
        apply_affinity(1)
        ajustada = sorted(os.sched_getaffinity(0))
        self.assertEqual(len(ajustada), 1)
        reset_affinity()
        self.assertEqual(sorted(os.sched_getaffinity(0)), inicial)

    def test_reset_is_safe_without_affinity_support(self):
        from scripts.benchmark_expanded import reset_affinity
        with patch.object(sys, "platform", "win32"):
            reset_affinity()  # no debe lanzar
