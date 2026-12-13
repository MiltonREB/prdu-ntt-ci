import ctypes
import json
import os
import subprocess
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import shutil
import tempfile
from unittest.mock import patch

import numpy as np

from prdu_ntt import UnifiedNTTEngine
import prdu_ntt.engine as engine_module


def balanced_bytes(length, seed):
    values = np.array([0] * (length // 2) + [1] * (length // 2), dtype=np.uint8)
    np.random.default_rng(seed).shuffle(values)
    return values.tobytes()


def direct_correlation(bits):
    values = np.frombuffer(bits, dtype=np.uint8).astype(np.int64)
    return np.correlate(values, 1 - values, mode="full")


class UnifiedEngineTests(unittest.TestCase):
    def test_auto_n0921_plan_reuse_budget_and_single_mode(self):
        temporary = os.environ.get("PRL06_TEST_N0921_ROOT")
        if temporary is None:
            source = Path(engine_module.__file__).resolve().parent / "_native"
            with tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                shutil.copytree(source, root / "_native")
                (root / "_native" / "auto-policy.csv").write_text(
                    "transform_size,threads,backend\n256,1,n0921\n512,1,n0921\n",
                    encoding="utf-8",
                )
                environment = os.environ.copy()
                environment["PRL06_TEST_N0921_ROOT"] = temporary
                environment["PYTHONPATH"] = os.pathsep.join(filter(None, (
                    str(Path(engine_module.__file__).resolve().parents[1]),
                    environment.get("PYTHONPATH", ""),
                )))
                subprocess.run([
                    sys.executable, "-m", "unittest",
                    "test_engine.UnifiedEngineTests."
                    "test_auto_n0921_plan_reuse_budget_and_single_mode",
                ], cwd=Path(__file__).resolve().parent, env=environment, check=True)
            return

        root = Path(temporary)
        with patch.object(engine_module, "__file__", str(root / "engine.py")):
            bits = balanced_bytes(128, 42)
            expected = direct_correlation(bits)
            with UnifiedNTTEngine(requested_threads=1) as engine:
                for _ in range(2):
                    np.testing.assert_array_equal(engine.correlate(bits), expected)
                stats = engine.stats()
                self.assertEqual(stats["cached_plans"], 1)
                self.assertEqual(stats["cache_misses"], 1)
                self.assertEqual(stats["cache_hits"], 1)
                self.assertEqual(stats["single_calls"], 0)
                plan_bytes = stats["cached_table_bytes"]
                self.assertGreater(plan_bytes, 0)
                np.testing.assert_array_equal(engine.correlate(bits, "single"), expected)
                self.assertEqual(engine.stats()["single_calls"], 1)
                self.assertEqual(engine.stats()["cached_plans"], 1)
                with ThreadPoolExecutor(max_workers=4) as pool:
                    outputs = list(pool.map(lambda _: engine.correlate(bits), range(4)))
                for output in outputs:
                    np.testing.assert_array_equal(output, expected)

            with UnifiedNTTEngine(requested_threads=1) as engine:
                engine.correlate(balanced_bytes(256, 256))
                larger_plan_bytes = engine.stats()["cached_table_bytes"]
            with UnifiedNTTEngine(
                requested_threads=1, table_budget_bytes=larger_plan_bytes
            ) as engine:
                for length in (128, 256, 128):
                    data = balanced_bytes(length, length)
                    np.testing.assert_array_equal(
                        engine.correlate(data), direct_correlation(data)
                    )
                stats = engine.stats()
                self.assertEqual(stats["cached_plans"], 1)
                self.assertEqual(stats["cache_misses"], 3)
                self.assertLessEqual(stats["cached_table_bytes"], larger_plan_bytes)

            with UnifiedNTTEngine(
                requested_threads=1, table_budget_bytes=plan_bytes
            ) as engine:
                for length in (128, 256, 128):
                    data = balanced_bytes(length, length)
                    np.testing.assert_array_equal(
                        engine.correlate(data), direct_correlation(data)
                    )
                stats = engine.stats()
                self.assertEqual(stats["cached_plans"], 1)
                self.assertEqual(stats["cache_hits"], 1)
                self.assertEqual(stats["single_fallbacks"], 1)
                self.assertLessEqual(stats["cached_table_bytes"], plan_bytes)

            with UnifiedNTTEngine(
                requested_threads=1, table_budget_bytes=0
            ) as engine:
                np.testing.assert_array_equal(engine.correlate(bits), expected)
                self.assertEqual(engine.stats()["single_fallbacks"], 1)
                self.assertEqual(engine.stats()["cached_plans"], 0)

    def test_exactness_modes_and_owned_outputs(self):
        with UnifiedNTTEngine(requested_threads=2) as engine:
            for length in (2, 6, 8, 64, 126, 128, 510, 512, 1024, 4096):
                bits = balanced_bytes(length, 606010 + length)
                for mode in ("auto", "single", "resident", "workspace"):
                    actual = engine.correlate(bits, mode)
                    np.testing.assert_array_equal(actual, direct_correlation(bits))
                    self.assertEqual(actual.dtype, np.dtype("uint32"))
                    self.assertEqual(actual.size, 2 * length - 1)
            first = engine.correlate(balanced_bytes(128, 9))
            second = engine.correlate(balanced_bytes(128, 10))
            self.assertFalse(np.shares_memory(first, second))

    def test_rejects_malformed_inputs_and_modes(self):
        with UnifiedNTTEngine(requested_threads=1) as engine:
            for invalid in (None, bytearray(b"\x00\x01"), b"", b"\x00",
                            b"\x00\x00", b"\x00\x02", b"\x00\x01\x00"):
                with self.subTest(invalid=invalid):
                    with self.assertRaises(ValueError):
                        engine.correlate(invalid)
            with self.assertRaises(ValueError):
                engine_module._validate(bytes([1, 1, 2, 2]))
            with self.assertRaises(ValueError):
                engine.correlate(b"\x00\x01", "unsupported")

    def test_reentrant_adapter_calls_keep_output_lengths_isolated(self):
        callback_type = ctypes.CFUNCTYPE(
            ctypes.c_int,
            ctypes.c_void_p,
            ctypes.c_char_p,
            ctypes.c_size_t,
            ctypes.c_void_p,
            ctypes.c_size_t,
            ctypes.POINTER(ctypes.c_size_t),
            ctypes.c_int,
            ctypes.POINTER(ctypes.c_int),
        )
        with UnifiedNTTEngine(requested_threads=1) as engine:
            # This test exercises the ctypes transport, whose per-call
            # output_length must not be shared between nested calls. When the
            # native fast path is built it keeps that state on the C stack, so
            # force the fallback to test the code that actually owns the risk.
            engine._fast_correlate = None
            depth = [0]
            nested_sizes = []

            def reentrant_native_call(
                _engine,
                _bits,
                _input_length,
                _output,
                output_capacity,
                output_length,
                _mode,
                native_status,
            ):
                output_length[0] = output_capacity
                native_status[0] = 0
                if depth[0] == 0:
                    depth[0] = 1
                    try:
                        nested_sizes.append(
                            engine.correlate(b"\x00\x01", "workspace").size
                        )
                    finally:
                        depth[0] = 0
                return 0

            engine._library.prdu_engine_correlate = callback_type(
                reentrant_native_call
            )
            result = engine.correlate(b"\x00\x01\x01\x00", "workspace")

            self.assertEqual(result.size, 7)
            self.assertEqual(nested_sizes, [3])

    def test_binary_input_with_embedded_and_trailing_zeroes(self):
        bits = b"\x00\x01\x01\x00"
        with UnifiedNTTEngine(requested_threads=1) as engine:
            np.testing.assert_array_equal(engine.correlate(bits), direct_correlation(bits))

    def test_resource_fallback_concurrency_and_close(self):
        with UnifiedNTTEngine(requested_threads=2, table_budget_bytes=0) as engine:
            bits = balanced_bytes(4096, 606019)
            expected = direct_correlation(bits)
            with ThreadPoolExecutor(max_workers=4) as pool:
                outputs = list(pool.map(lambda _: engine.correlate(bits), range(4)))
            for output in outputs:
                np.testing.assert_array_equal(output, expected)
            stats = engine.stats()
            self.assertEqual(stats["cached_table_bytes"], 0)
            self.assertEqual(stats["cached_plans"], 0)
            self.assertEqual(stats["single_fallbacks"], 4)
            self.assertEqual(stats["single_calls"], 4)
            self.assertEqual(stats["cached_workspace_bytes"], 0)
            self.assertLessEqual(
                stats["workspace_budget_bytes"], 32 * 1024 * 1024
            )
        engine.close()
        engine.close()
        with self.assertRaises(RuntimeError):
            engine.correlate(b"\x00\x01")

    def test_lru_eviction_respects_table_budget_and_recovers_after_rejection(self):
        with UnifiedNTTEngine(requested_threads=1) as probe:
            probe.correlate(balanced_bytes(128, 606228))
            smaller_plan_bytes = probe.stats()["cached_table_bytes"]
            probe.correlate(balanced_bytes(256, 606356))
            larger_plan_bytes = (
                probe.stats()["cached_table_bytes"] - smaller_plan_bytes
            )
        self.assertGreater(larger_plan_bytes, 0)

        with UnifiedNTTEngine(
            requested_threads=1, table_budget_bytes=larger_plan_bytes
        ) as engine:
            for length in (128, 256, 128):
                bits = balanced_bytes(length, 606100 + length)
                np.testing.assert_array_equal(
                    engine.correlate(bits), direct_correlation(bits)
                )
            stats = engine.stats()
            self.assertLessEqual(
                stats["cached_table_bytes"], larger_plan_bytes
            )
            self.assertEqual(stats["cached_plans"], 1)
            self.assertEqual(stats["cache_misses"], 3)
            with self.assertRaises(ValueError):
                engine.correlate(b"\x00\x00")
            np.testing.assert_array_equal(
                engine.correlate(balanced_bytes(128, 1)),
                direct_correlation(balanced_bytes(128, 1)),
            )

    def test_thread_and_budget_configuration_validation(self):
        for kwargs in (
            {"requested_threads": True},
            {"requested_threads": 5},
            {"table_budget_bytes": -1},
            {"table_budget_bytes": 128 * 1024 * 1024 + 1},
        ):
            with self.subTest(kwargs=kwargs):
                with self.assertRaises(ValueError):
                    UnifiedNTTEngine(**kwargs)


if __name__ == "__main__":
    unittest.main()

class ThreadEligibilityTests(unittest.TestCase):
    """La elegibilidad de la biblioteca debe coincidir con la del ejecutable.

    El ejecutable sigue en el paquete como oráculo de validación: si la lógica en
    proceso se separa de él, esta prueba lo dice en cada campaña.
    """

    def _native_dir(self):
        return Path(engine_module.__file__).resolve().parent / "_native"

    def test_library_eligibility_matches_the_executable(self):
        native = self._native_dir()
        suffix = ".dll" if sys.platform == "win32" else ".so"
        prefix = "" if sys.platform == "win32" else "lib"
        library_path = native / f"{prefix}prdu_ntt{suffix}"
        router = native / "thread_router.exe"
        if not library_path.is_file() or not router.is_file():
            self.skipTest("native artifacts are not present")

        library = ctypes.CDLL(str(library_path))
        library.prdu_engine_eligible_threads.argtypes = [ctypes.c_int]
        library.prdu_engine_eligible_threads.restype = ctypes.c_int

        for requested in (1, 2, 3, 4):
            ejecutable = json.loads(subprocess.run(
                [str(router), str(requested)],
                check=True, capture_output=True, text=True,
            ).stdout)["eligible"]
            biblioteca = library.prdu_engine_eligible_threads(requested)
            self.assertEqual(
                biblioteca, ejecutable,
                f"eligibility differs for {requested} threads: "
                f"library {biblioteca} against executable {ejecutable}",
            )

    def test_library_eligibility_is_within_the_requested_range(self):
        native = self._native_dir()
        suffix = ".dll" if sys.platform == "win32" else ".so"
        prefix = "" if sys.platform == "win32" else "lib"
        library_path = native / f"{prefix}prdu_ntt{suffix}"
        if not library_path.is_file():
            self.skipTest("native artifacts are not present")
        library = ctypes.CDLL(str(library_path))
        library.prdu_engine_eligible_threads.argtypes = [ctypes.c_int]
        library.prdu_engine_eligible_threads.restype = ctypes.c_int
        for requested in (1, 2, 3, 4):
            eligible = library.prdu_engine_eligible_threads(requested)
            self.assertGreaterEqual(eligible, 1)
            self.assertLessEqual(eligible, requested)

