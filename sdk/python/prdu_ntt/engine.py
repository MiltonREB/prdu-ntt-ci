import ctypes
import json
import os
import subprocess
import sys
import threading
from pathlib import Path

import numpy as np

try:  # optional native fast path; absent when the toolchain cannot build it
    from . import _fast as _fast_module
except Exception:  # pragma: no cover
    _fast_module = None

_MAX_LENGTH = 1 << 22
_MAX_TABLE_BYTES = 128 * 1024 * 1024
_MODES = {"auto": 0, "single": 1, "resident": 2, "workspace": 3}


class _Stats(ctypes.Structure):
    _fields_ = [
        ("cached_table_bytes", ctypes.c_size_t),
        ("table_budget_bytes", ctypes.c_size_t),
        ("cached_plans", ctypes.c_size_t),
        ("cache_hits", ctypes.c_uint64),
        ("cache_misses", ctypes.c_uint64),
        ("single_calls", ctypes.c_uint64),
        ("single_fallbacks", ctypes.c_uint64),
        ("eligible_threads", ctypes.c_int),
        ("cached_workspace_bytes", ctypes.c_size_t),
        ("workspace_budget_bytes", ctypes.c_size_t),
    ]


class NTTError(RuntimeError):
    def __init__(self, status, message, native_status=0):
        self.status = status
        self.native_status = native_status
        detail = f"{message} (status {status}"
        if native_status:
            detail += f", native status {native_status}"
        super().__init__(detail + ")")


def _validate_structure(bits):
    if type(bits) is not bytes:
        raise ValueError("input must be bytes")
    if not 2 <= len(bits) <= _MAX_LENGTH or len(bits) % 2:
        raise ValueError("input length must be even and between 2 and 2^22")


def _validate(bits):
    _validate_structure(bits)
    ones = bits.count(1)
    zeros = bits.count(0)
    if ones + zeros != len(bits):
        raise ValueError("input may contain only 0 and 1")
    if ones != len(bits) // 2:
        raise ValueError("input must contain equal numbers of 0 and 1")


class UnifiedNTTEngine:
    """Binary exact correlation using only the frozen PRL NTT native libraries."""

    def __init__(self, requested_threads=4, table_budget_bytes=_MAX_TABLE_BYTES):
        if type(requested_threads) is not int or not 1 <= requested_threads <= 4:
            raise ValueError("requested_threads must be an integer from 1 through 4")
        if (type(table_budget_bytes) is not int
                or not 0 <= table_budget_bytes <= _MAX_TABLE_BYTES):
            raise ValueError("table_budget_bytes must be an integer from 0 through 128 MiB")

        self._native_dir = Path(__file__).resolve().parent / "_native"
        suffix = ".dll" if sys.platform == "win32" else ".so"
        prefix = "" if sys.platform == "win32" else "lib"
        required = [
            self._native_dir / f"{prefix}{name}{suffix}"
            for name in (
                "prdu_ntt", "n089", "n0921", "n093", "n093_workspace"
            )
        ]
        router = self._native_dir / "thread_router.exe"
        missing = [str(path) for path in required + [router] if not path.is_file()]
        if missing:
            raise RuntimeError("native SDK artifacts are missing: " + ", ".join(missing))

        try:
            router_result = subprocess.run(
                [str(router), str(requested_threads)],
                check=True,
                capture_output=True,
                text=True,
            )
            router_info = json.loads(router_result.stdout)
            eligible = router_info["eligible"]
        except (OSError, subprocess.SubprocessError, json.JSONDecodeError, KeyError) as exc:
            raise RuntimeError("native thread router failed to provide eligibility") from exc
        if type(eligible) is not int or not 1 <= eligible <= requested_threads:
            raise RuntimeError("native thread router returned an invalid eligibility value")

        library_path = required[0]
        if sys.platform == "win32":
            self._dll_directory = os.add_dll_directory(str(self._native_dir))
        else:
            self._dll_directory = None
        self._library = ctypes.CDLL(str(library_path))
        self._library.prdu_engine_create.argtypes = [
            ctypes.c_char_p,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_size_t,
            ctypes.POINTER(ctypes.c_void_p),
        ]
        self._library.prdu_engine_create.restype = ctypes.c_int
        self._library.prdu_engine_correlate.argtypes = [
            ctypes.c_void_p,
            ctypes.c_char_p,
            ctypes.c_size_t,
            ctypes.c_void_p,
            ctypes.c_size_t,
            ctypes.POINTER(ctypes.c_size_t),
            ctypes.c_int,
            ctypes.POINTER(ctypes.c_int),
        ]
        self._library.prdu_engine_correlate.restype = ctypes.c_int
        self._library.prdu_engine_get_stats.argtypes = [
            ctypes.c_void_p,
            ctypes.POINTER(_Stats),
        ]
        self._library.prdu_engine_get_stats.restype = ctypes.c_int
        self._library.prdu_engine_destroy.argtypes = [ctypes.c_void_p]
        self._library.prdu_engine_destroy.restype = None
        self._library.prdu_status_message.argtypes = [ctypes.c_int]
        self._library.prdu_status_message.restype = ctypes.c_char_p

        self._engine = ctypes.c_void_p()
        status = self._library.prdu_engine_create(
            str(self._native_dir).encode("utf-8"),
            requested_threads,
            eligible,
            table_budget_bytes,
            ctypes.byref(self._engine),
        )
        if status:
            raise self._error(status)
        self._lock = threading.RLock()
        self._fast_correlate = (
            getattr(_fast_module, "correlate", None) if _fast_module else None
        )
        self._fast_address = (
            ctypes.cast(self._library.prdu_engine_correlate, ctypes.c_void_p).value
            if self._fast_correlate is not None else None
        )

    def _error(self, status, native_status=0):
        raw = self._library.prdu_status_message(status)
        message = raw.decode("utf-8", errors="replace") if raw else "unknown native error"
        return NTTError(status, message, native_status)

    def correlate(self, bits, mode="auto"):
        _validate_structure(bits)
        mode_code = 0 if mode == "auto" else _MODES.get(mode)
        if mode_code is None:
            raise ValueError(
                "mode must be 'auto', 'single', 'resident', or 'workspace'"
            )
        if self._fast_correlate is not None:
            with self._lock:
                if not self._engine:
                    raise RuntimeError("engine is closed")
                return self._fast_correlate(
                    self._fast_address, self._engine.value, bits, mode_code
                )
        output = np.empty(2 * len(bits) - 1, dtype=np.uint32)
        output_length = ctypes.c_size_t()
        native_status = ctypes.c_int()
        with self._lock:
            if not self._engine:
                raise RuntimeError("engine is closed")
            status = self._library.prdu_engine_correlate(
                self._engine,
                bits,
                len(bits),
                output.ctypes.data,
                output.size,
                ctypes.byref(output_length),
                _MODES[mode],
                ctypes.byref(native_status),
            )
        if status == 2:
            raise ValueError(
                "input may contain only 0 and 1 and must contain equal numbers of them"
            )
        if status:
            raise self._error(status, native_status.value)
        if output_length.value != output.size:
            raise NTTError(6, "native SDK returned an unexpected output length")
        return output

    def stats(self):
        with self._lock:
            if not self._engine:
                raise RuntimeError("engine is closed")
            result = _Stats()
            status = self._library.prdu_engine_get_stats(
                self._engine, ctypes.byref(result)
            )
            if status:
                raise self._error(status)
        return {
            "cached_table_bytes": result.cached_table_bytes,
            "table_budget_bytes": result.table_budget_bytes,
            "cached_plans": result.cached_plans,
            "cache_hits": result.cache_hits,
            "cache_misses": result.cache_misses,
            "single_calls": result.single_calls,
            "single_fallbacks": result.single_fallbacks,
            "eligible_threads": result.eligible_threads,
            "cached_workspace_bytes": result.cached_workspace_bytes,
            "workspace_budget_bytes": result.workspace_budget_bytes,
        }

    def close(self):
        with self._lock:
            if self._engine:
                self._library.prdu_engine_destroy(self._engine)
                self._engine = ctypes.c_void_p()
        if self._dll_directory is not None:
            self._dll_directory.close()
            self._dll_directory = None

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()
