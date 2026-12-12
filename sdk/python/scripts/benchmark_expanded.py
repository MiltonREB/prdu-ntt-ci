import argparse
import ctypes
import gc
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

from prdu_ntt import UnifiedNTTEngine
from prdu_ntt.engine import _validate


LENGTHS = (4096, 100000, 500000, 4194304)
REQUESTED_THREADS = (1, 2, 4)
HOLDOUT_SEEDS = tuple(range(260410, 260446))
COMPARATORS = (
    "n05", "n089", "n0921", "n093", "prl03", "prl044", "n093_ws", "fftw",
)
METHODS = ("candidate", *COMPARATORS)
MEASUREMENTS = ("setup", "first", "warm")
MAX_REGRESSION = 1.10
# Enmienda de muestreo aprobada el 2026-12-12, revisión 3.
WARM_UP_CALLS = 3
BATCH_BY_LENGTH = {4096: 50, 100000: 20, 500000: 5, 4194304: 5}
CONFIDENCE_LEVEL = 0.95

FROZEN_SOURCE_REVISION = "02f54e6bb4aa5805b11120a7052f0130fc25af27"
MEMORY_CHECKPOINTS = (
    "before_setup", "after_setup", "after_first", "after_warm", "after_close",
)




def aggregate_paired_ratios(rows, seed_count):
    """Mediana de los ratios pareados por semilla y su intervalo.

    Es la cifra de C08. No es el cociente de las medianas globales: si alguien
    cambiara esta funcion para usar las medianas por brazo, la prueba sintetica
    de la enmienda fallaria, porque ambos valores difieren en esos datos.
    """
    ratios = [
        row["paired_ratio"] for row in rows
        if row.get("paired_ratio") is not None
    ]
    if not ratios:
        return None, None
    intervalo = bootstrap_interval(ratios) if len(ratios) == seed_count else None
    return median(ratios), intervalo


_INITIAL_AFFINITY = None


def initial_affinity():
    """Máscara con la que arrancó el proceso, para no encogerla configuración a configuración.

    Sin esto, fijar un hilo a un núcleo dejaría al resto de configuraciones sin
    acceso a los demás: la afinidad se acumula.
    """
    global _INITIAL_AFFINITY
    if _INITIAL_AFFINITY is None:
        try:
            _INITIAL_AFFINITY = sorted(os.sched_getaffinity(0))
        except (AttributeError, OSError):
            _INITIAL_AFFINITY = []
    return _INITIAL_AFFINITY


def physical_core_groups():
    """Un grupo por nucleo fisico, con sus CPU logicos.

    Los identificadores logicos consecutivos no tienen por que ser nucleos
    fisicos distintos: con hyperthreading, cpu0 y cpu1 pueden compartir nucleo.
    /sys/devices/system/cpu/cpuN/topology lo dice sin suposiciones.
    """
    base = Path("/sys/devices/system/cpu")
    grupos = {}
    for cpu in sorted(base.glob("cpu[0-9]*")):
        topologia = cpu / "topology"
        try:
            paquete = (topologia / "physical_package_id").read_text(encoding="ascii").strip()
            nucleo = (topologia / "core_id").read_text(encoding="ascii").strip()
            logico = int(cpu.name[3:])
        except (OSError, ValueError):
            continue
        grupos.setdefault((paquete, nucleo), []).append(logico)
    return [sorted(valores) for _, valores in sorted(grupos.items())]


def make_config(selection, requested, routed, effective, selected):
    """Configuración de una medición, con la afinidad aplicada y registrada."""
    return {
        "length": selection["length"],
        "transform_size": selection["transform_size"],
        "requested_threads": requested,
        "effective_threads": effective,
        "selected_reference": selected,
        "router_output": routed,
        "affinity": apply_affinity(effective),
    }


def reset_affinity():
    """Devuelve el proceso a la máscara con la que arrancó.

    El router de hilos deduce la elegibilidad de la máquina desde la afinidad del
    proceso. Si se le pasa la máscara de la prueba anterior, informa otra cosa y
    la campaña lo rechaza por no coincidir con el entrenamiento congelado.
    """
    if sys.platform != "linux":
        return
    inicial = initial_affinity()
    if inicial:
        try:
            os.sched_setaffinity(0, inicial)
        except (AttributeError, OSError, ValueError):
            pass


def apply_affinity(threads):
    """Fija el proceso a `threads` nucleos fisicos distintos y verifica la mascara.

    La enmienda aprobada pide afinidad segun la cantidad de hilos, nunca un
    nucleo unico para las pruebas de dos y cuatro hilos, y using nucleos fisicos
    distintos, no identificadores logicos consecutivos.
    """
    if sys.platform != "linux":
        return {"applied": False, "reason": "platform", "threads": threads}
    grupos = physical_core_groups()
    disponibles = set(initial_affinity() or os.sched_getaffinity(0))
    seleccion = []
    for grupo in grupos:
        for logico in grupo:
            if logico in disponibles:
                seleccion.append(logico)
                break
        if len(seleccion) == threads:
            break
    topologia_disponible = bool(grupos) and len(seleccion) >= threads
    if not topologia_disponible:
        seleccion = sorted(disponibles)[:threads]
    try:
        os.sched_setaffinity(0, seleccion)
    except (OSError, ValueError) as exc:
        return {"applied": False, "reason": type(exc).__name__, "threads": threads}
    efectiva = sorted(os.sched_getaffinity(0))
    return {
        "applied": True,
        "threads": threads,
        "requested": seleccion,
        "effective": efectiva,
        "physical_cores_used": len(seleccion),
        "topology_available": topologia_disponible,
    }


def batch_size(length):
    """Numero de llamadas cronometradas por muestra segun la enmienda."""
    if length not in BATCH_BY_LENGTH:
        raise ValueError(f"length sin lote definido en la enmienda: {length}")
    return BATCH_BY_LENGTH[length]


def percentiles(samples):
    """p10, p50 y p90 de una muestra. Diagnostico, no estimacion de colas."""
    if not samples:
        return None
    ordenados = sorted(samples)
    def posicion(fraccion):
        indice = fraccion * (len(ordenados) - 1)
        bajo = int(indice)
        alto = min(bajo + 1, len(ordenados) - 1)
        peso = indice - bajo
        return ordenados[bajo] * (1.0 - peso) + ordenados[alto] * peso
    return {
        "p10_ns": posicion(0.10),
        "p50_ns": posicion(0.50),
        "p90_ns": posicion(0.90),
        "count": len(ordenados),
    }


def bootstrap_interval(values, level=CONFIDENCE_LEVEL, iterations=2000, seed=480031):
    """Intervalo de confianza de la mediana por remuestreo. Informativo."""
    if len(values) < 2:
        return None
    import random
    generador = random.Random(seed)
    medianas = []
    for _ in range(iterations):
        muestra = [values[generador.randrange(len(values))] for _ in range(len(values))]
        medianas.append(median(muestra))
    medianas.sort()
    alfa = (1.0 - level) / 2.0
    bajo = medianas[int(alfa * (len(medianas) - 1))]
    alto = medianas[int((1.0 - alfa) * (len(medianas) - 1))]
    return {"level": level, "low": bajo, "high": alto, "iterations": iterations}


def append_jsonl(path, record):
    with path.open("a", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(record, sort_keys=True) + "\n")
        stream.flush()
        os.fsync(stream.fileno())


def balanced_method_orders(length, requested, effective):
    base = list(METHODS)
    random.Random((length << 16) | (requested << 8) | effective).shuffle(base)
    orders = []
    count = len(base)
    for direction in (1, -1):
        for shift in range(count):
            order = tuple(base[(shift + direction * index) % count] for index in range(count))
            orders.extend((order, order))
    random.Random((length << 24) | (requested << 12) | effective).shuffle(orders)
    if len(orders) != len(HOLDOUT_SEEDS):
        raise RuntimeError("holdout seeds do not cover the balanced nine-arm schedule")
    return dict(zip(HOLDOUT_SEEDS, orders))


def timed(call):
    wall_start = time.perf_counter_ns()
    cpu_start = time.process_time_ns()
    result = call()
    return result, {
        "wall_ns": time.perf_counter_ns() - wall_start,
        "cpu_ns": time.process_time_ns() - cpu_start,
    }


class FFTWPlan:
    def __init__(self, library, length, threads):
        transform = 1 << (2 * length - 2).bit_length()
        self.library = library
        self.pointer = library.ref_create(length, transform, threads)
        if not self.pointer:
            raise RuntimeError("FFTW comparison plan creation failed")

    def call(self, bits):
        source = np.frombuffer(bits, dtype=np.uint8)
        output = np.empty(2 * len(bits) - 1, dtype=np.uint32)
        residual = ctypes.c_double()
        status = self.library.ref_execute(
            self.pointer,
            source.ctypes.data_as(ctypes.POINTER(ctypes.c_uint8)),
            len(bits),
            output.ctypes.data_as(ctypes.POINTER(ctypes.c_uint32)),
            ctypes.byref(residual),
        )
        if status:
            raise RuntimeError(
                f"FFTW comparison returned status {status}, residual {residual.value}"
            )
        return output

    def close(self):
        if self.pointer:
            self.library.ref_destroy(self.pointer)
            self.pointer = None


def load_fftw(source):
    dll_directory = None
    if sys.platform == "win32":
        runtime = os.environ.get("NTT_FFTW_BIN")
        if not runtime:
            raise RuntimeError("NTT_FFTW_BIN is required for the Windows FFTW comparator")
        dll_directory = os.add_dll_directory(runtime)
        path = source / "experimental" / "fftw_reference.dll"
    else:
        path = source / "experimental" / "libfftw_reference.so"
    if not path.is_file():
        raise FileNotFoundError(f"FFTW comparison library is missing: {path}")
    library = ctypes.CDLL(str(path))
    library.ref_create.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_int]
    library.ref_create.restype = ctypes.c_void_p
    library.ref_destroy.argtypes = [ctypes.c_void_p]
    library.ref_destroy.restype = None
    library.ref_execute.argtypes = [
        ctypes.c_void_p,
        ctypes.POINTER(ctypes.c_uint8),
        ctypes.c_int,
        ctypes.POINTER(ctypes.c_uint32),
        ctypes.POINTER(ctypes.c_double),
    ]
    library.ref_execute.restype = ctypes.c_int
    return library, dll_directory


def create_method(
    method, length, requested, threads, source, native, libraries, plan_types,
    router, fftw_library, workspace_plan, adaptive, hot_adaptive,
):
    if method == "candidate":
        return UnifiedNTTEngine(requested_threads=requested)
    if method == "n05":
        return plan_types[method](libraries[method], length)
    if method == "n089":
        return plan_types[method](libraries[method], length)
    if method == "n0921":
        return plan_types[method](libraries[method], length, threads)
    if method == "n093":
        return plan_types[method](libraries[method], length, threads)
    if method == "prl03":
        return adaptive(source, router, requested=requested)
    if method == "prl044":
        return hot_adaptive(source, router, requested=requested)
    if method == "n093_ws":
        return workspace_plan(source, length, threads)
    if method == "fftw":
        return FFTWPlan(fftw_library, length, threads)
    raise ValueError(f"unknown comparison arm: {method}")


def invoke(method, plan, bits, threads):
    if method == "candidate":
        return plan.correlate(bits, "auto")
    if method in ("n05", "fftw"):
        return plan.call(bits)
    if method in ("n089", "n0921", "n093"):
        return plan.call(bits, threads)
    if method in ("prl03", "prl044"):
        return plan.correlate(bits, "resident")
    if method == "n093_ws":
        return plan.call(bits, threads)
    raise ValueError(f"unknown comparison arm: {method}")


def close_method(plan):
    close = getattr(plan, "close", None)
    if close is not None:
        close()
        return
    exit_method = getattr(plan, "__exit__", None)
    if exit_method is not None:
        exit_method(None, None, None)


def median(values):
    return float(statistics.median(values))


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


def process_resident_bytes():
    if sys.platform == "win32":
        class ProcessMemoryCounters(ctypes.Structure):
            _fields_ = [
                ("cb", ctypes.c_ulong),
                ("page_fault_count", ctypes.c_ulong),
                ("peak_working_set_size", ctypes.c_size_t),
                ("working_set_size", ctypes.c_size_t),
                ("quota_peak_paged_pool_usage", ctypes.c_size_t),
                ("quota_paged_pool_usage", ctypes.c_size_t),
                ("quota_peak_non_paged_pool_usage", ctypes.c_size_t),
                ("quota_non_paged_pool_usage", ctypes.c_size_t),
                ("pagefile_usage", ctypes.c_size_t),
                ("peak_pagefile_usage", ctypes.c_size_t),
                ("private_usage", ctypes.c_size_t),
            ]

        process = ctypes.WinDLL("kernel32", use_last_error=True).GetCurrentProcess
        process.argtypes = []
        process.restype = ctypes.c_void_p
        counters = ProcessMemoryCounters()
        counters.cb = ctypes.sizeof(counters)
        query = ctypes.WinDLL("psapi", use_last_error=True).GetProcessMemoryInfo
        query.argtypes = [
            ctypes.c_void_p,
            ctypes.POINTER(ProcessMemoryCounters),
            ctypes.c_ulong,
        ]
        query.restype = ctypes.c_int
        if not query(process(), ctypes.byref(counters), counters.cb):
            raise ctypes.WinError(ctypes.get_last_error())
        return int(counters.working_set_size)

    if sys.platform.startswith("linux"):
        for line in Path("/proc/self/status").read_text(
            encoding="ascii"
        ).splitlines():
            if line.startswith("VmRSS:"):
                return int(line.split()[1]) * 1024
        raise RuntimeError("/proc/self/status did not contain VmRSS")
    raise RuntimeError(f"unsupported resident-memory measurement platform: {sys.platform}")


def memory_source():
    return (
        "Windows PSAPI GetProcessMemoryInfo WorkingSetSize"
        if sys.platform == "win32"
        else "/proc/self/status VmRSS"
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument("--native", required=True, type=Path)
    parser.add_argument("--calibration", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    raw_path = args.out / "expanded-holdout.jsonl"
    output_paths = (
        raw_path,
        args.out / "expanded-holdout-environment.json",
        args.out / "performance-result.json",
    )
    existing = [path for path in output_paths if path.exists()]
    if existing:
        raise FileExistsError(
            "refusing to overwrite evidence: "
            + ", ".join(str(path) for path in existing)
        )

    calibration = json.loads(args.calibration.read_text(encoding="utf-8"))
    repository_commit = os.environ.get("GITHUB_SHA", "local")
    run_id = os.environ.get("GITHUB_RUN_ID", "local")
    if calibration.get("status") != "PASS":
        raise RuntimeError("expanded holdout requires a passing training calibration")
    if (
        calibration.get("schema") != "prl06-calibration-v2"
        or calibration.get("repository_commit") != repository_commit
        or calibration.get("run_id") != run_id
        or calibration.get("platform_name") != platform.system()
        or calibration.get("source_revision") != FROZEN_SOURCE_REVISION
    ):
        raise RuntimeError("training calibration provenance does not match this run")

    source = args.source.resolve()
    native = args.native.resolve()
    policy_path = native / "auto-policy.csv"
    policy_sha = hashlib.sha256(policy_path.read_bytes()).hexdigest()
    if policy_sha != calibration.get("policy_sha256"):
        raise RuntimeError("frozen policy differs from training evidence")

    sys.path.insert(0, str(source / "experimental"))
    sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "prl"))
    from n00_common import pattern
    from n05_common import Plan as ReferencePlan, load_n05
    from n089_common import Plan as SmallPlan, load_n089
    from n0921_common import Plan as FastPlan, load_n0921
    from n093_common import Plan as ResidentPlan, load_n093
    from adaptive import AdaptiveVerifier
    from adaptive_hot import HotAdaptiveVerifier
    from workspace053 import WorkspacePlan

    libraries = {
        "n05": load_n05(),
        "n089": load_n089(),
        "n0921": load_n0921(),
        "n093": load_n093(),
    }
    plan_types = {
        "n05": ReferencePlan,
        "n089": SmallPlan,
        "n0921": FastPlan,
        "n093": ResidentPlan,
    }
    router = native / "thread_router.exe"
    fftw_library, fftw_dll_directory = load_fftw(source)
    selections = {
        (row["length"], row["effective_threads"]): row["selected"]
        for row in calibration["selections"]
    }
    metadata = {
        "schema": "prl06-expanded-holdout-v3",
        "repository_commit": repository_commit,
        "run_id": run_id,
        "platform_name": platform.system(),
        "source_revision": calibration["source_revision"],
        "python": sys.version,
        "numpy": np.__version__,
        "platform": platform.platform(),
        "processor": platform.processor(),
        "cpu_count": os.cpu_count(),
        "runtime_environment": runtime_environment(),
        "lengths": LENGTHS,
        "requested_thread_caps": REQUESTED_THREADS,
        "holdout_seeds": HOLDOUT_SEEDS,
        "comparators": COMPARATORS,
        "methods": METHODS,
        "measurement_fields": (
            "setup_wall_ns", "setup_cpu_ns", "first_wall_ns",
            "first_cpu_ns", "warm_wall_ns", "warm_cpu_ns",
        ),
        "memory_measurement": "process_resident_bytes",
        "memory_source": memory_source(),
        "memory_checkpoints": MEMORY_CHECKPOINTS,
        "max_median_regression": MAX_REGRESSION,
        "method_order_schedule": "balanced-nine-arm-positions-and-pairs-v2",
        "selection_policy_sha256": policy_sha,
    }
    (args.out / "expanded-holdout-environment.json").write_text(
        json.dumps(metadata, indent=2) + "\n", encoding="utf-8"
    )

    reference = libraries["n05"]
    configs = []
    failures = 0
    for selection in calibration["selections"]:
        length = selection["length"]
        effective = selection["effective_threads"]
        selected = selection["selected"]
        for requested in selection["requested_caps"]:
            # El router debe ver la máquina completa, no la afinidad de la
            # configuración anterior.
            reset_affinity()
            routed = json.loads(
                subprocess.check_output([str(router), str(requested)], text=True)
            )
            config = make_config(selection, requested, routed, effective, selected)
            configs.append(config)
            if routed.get("eligible") != effective:
                failures += 1
                append_jsonl(raw_path, {
                    **metadata, **config,
                    "status": "FAIL",
                    "error": "router eligibility differs from frozen training",
                })
                continue
            orders = balanced_method_orders(length, requested, effective)
            config_rows = []
            with ReferencePlan(reference, length) as oracle:
                for seed in HOLDOUT_SEEDS:
                    bits = pattern(length, "random", seed)
                    # Validate once, outside the timed region: the arms must be
                    # compared on the native call alone, not on a Python scan
                    # that the candidate now delegates to the C engine.
                    _validate(bits)
                    order = orders[seed]
                    try:
                        expected = oracle.call(bits)
                    except Exception as exc:
                        row = {
                            **metadata,
                            **config,
                            "seed": seed,
                            "method_order": list(order),
                            "selected_reference": selected,
                            "status": "FAIL",
                            "phase": "oracle",
                            "errors": {
                                "n05": {
                                    "type": type(exc).__name__,
                                    "message": str(exc),
                                },
                            },
                        }
                        append_jsonl(raw_path, row)
                        config_rows.append(row)
                        failures += 1
                        continue
                    reference_hash = hashlib.sha256(expected.tobytes()).hexdigest()
                    measurements = {}
                    first_exact = {method: False for method in METHODS}
                    warm_exact = {method: False for method in METHODS}
                    warm_series = {}
                    warm_p50_p90 = {}
                    warm_intervals = {}
                    first_hashes = {}
                    output_hashes = {}
                    errors = {}
                    memory = {}
                    memory_errors = {}
                    for method in order:
                        snapshots = {}
                        memory[method] = {
                            "metric": "process_resident_bytes",
                            "source": memory_source(),
                            "snapshots_bytes": snapshots,
                        }

                        def capture_memory(checkpoint):
                            try:
                                snapshots[checkpoint] = process_resident_bytes()
                            except Exception as exc:
                                memory_errors.setdefault(method, []).append({
                                    "checkpoint": checkpoint,
                                    "type": type(exc).__name__,
                                    "message": str(exc),
                                })

                        capture_memory("before_setup")
                        plan = None
                        output = None
                        try:
                            plan, setup_time = timed(lambda: create_method(
                                method, length, requested, effective, source,
                                native, libraries, plan_types, router,
                                fftw_library, WorkspacePlan,
                                AdaptiveVerifier, HotAdaptiveVerifier,
                            ))
                            measurements[method] = {"setup": setup_time}
                        except Exception as exc:
                            errors[method] = {
                                "phase": "setup",
                                "type": type(exc).__name__,
                                "message": str(exc),
                            }
                        capture_memory("after_setup")
                        if plan is not None:
                            try:
                                output, first_time = timed(
                                    lambda: invoke(method, plan, bits, effective)
                                )
                                first_exact[method] = bool(
                                    np.array_equal(output, expected)
                                )
                                first_hashes[method] = hashlib.sha256(
                                    output.tobytes()
                                ).hexdigest()
                                measurements[method]["first"] = first_time
                            except Exception as exc:
                                errors[method] = {
                                    **errors.get(method, {}),
                                    "first_type": type(exc).__name__,
                                    "first_message": str(exc),
                                }
                            capture_memory("after_first")
                            try:
                                # Enmienda de muestreo: tres llamadas de
                                # calentamiento y K llamadas cronometradas. La
                                # clave warm conserva la mediana y su forma para
                                # no romper lectores ni evidencias anteriores.
                                for _ in range(WARM_UP_CALLS):
                                    invoke(method, plan, bits, effective)
                                series = []
                                # Exactitud de TODAS las llamadas del lote. La
                                # comprobacion va fuera del intervalo medido, y
                                # cuesta lo mismo en todos los brazos, asi que no
                                # introduce ventaja de cache para ninguno.
                                inexactas = []
                                for posicion in range(batch_size(length)):
                                    output, warm_time = timed(
                                        lambda: invoke(method, plan, bits, effective)
                                    )
                                    series.append(warm_time)
                                    if not np.array_equal(output, expected):
                                        inexactas.append(posicion)
                                warm_wall = [item["wall_ns"] for item in series]
                                warm_cpu = [item["cpu_ns"] for item in series]
                                warm_exact[method] = not inexactas
                                if inexactas:
                                    errors[method] = {
                                        **errors.get(method, {}),
                                        "inexact_calls": inexactas,
                                    }
                                output_hashes[method] = hashlib.sha256(
                                    output.tobytes()
                                ).hexdigest()
                                measurements[method]["warm"] = {
                                    "wall_ns": int(median(warm_wall)),
                                    "cpu_ns": int(median(warm_cpu)),
                                }
                                # Los detalles van a la fila, no dentro de
                                # measurements: el auditor exige exactamente las
                                # fases setup, first y warm, y asi se conserva la
                                # compatibilidad con las evidencias anteriores.
                                warm_series[method] = series
                                warm_p50_p90[method] = percentiles(warm_wall)
                                warm_intervals[method] = bootstrap_interval(warm_wall)
                            except Exception as exc:
                                errors[method] = {
                                    **errors.get(method, {}),
                                    "warm_type": type(exc).__name__,
                                    "warm_message": str(exc),
                                }
                            capture_memory("after_warm")
                            try:
                                close_method(plan)
                            except Exception as exc:
                                errors[method] = {
                                    **errors.get(method, {}),
                                    "close_type": type(exc).__name__,
                                    "close_message": str(exc),
                                }
                            finally:
                                plan = None
                                output = None
                                gc.collect()
                        capture_memory("after_close")

                    duration_ns = {
                        method: values["warm"]["wall_ns"]
                        for method, values in measurements.items()
                        if "warm" in values
                    }
                    candidate_duration = duration_ns.get("candidate")
                    reference_duration = duration_ns.get(selected)
                    paired_ratio = (
                        candidate_duration / reference_duration
                        if candidate_duration and reference_duration else None
                    )
                    comparator_ratios = {
                        method: candidate_duration / duration_ns[method]
                        for method in COMPARATORS
                        if candidate_duration and duration_ns.get(method)
                    }
                    complete_measurements = all(
                        method in measurements
                        and all(
                            phase in measurements[method]
                            and set(measurements[method][phase]) == {"wall_ns", "cpu_ns"}
                            for phase in MEASUREMENTS
                        )
                        for method in METHODS
                    )
                    row = {
                        **metadata,
                        **config,
                        "seed": seed,
                        "method_order": list(order),
                        "measurements_ns": measurements,
                        "duration_ns": duration_ns,
                        "first_exact": first_exact,
                        "warm_exact": warm_exact,
                        "warm_samples": warm_series,
                        "warm_percentiles": warm_p50_p90,
                        "warm_interval": warm_intervals,
                        "exact": {
                            method: first_exact[method] and warm_exact[method]
                            for method in METHODS
                        },
                        "first_output_sha256": first_hashes,
                        "output_sha256": output_hashes,
                        "output_reference_sha256": reference_hash,
                        "selected_reference": selected,
                        "paired_ratio": paired_ratio,
                        "comparator_ratios": comparator_ratios,
                        "memory": memory,
                        "memory_errors": memory_errors,
                        "errors": errors,
                        "status": "PASS" if (
                            complete_measurements
                            and not errors
                            and not memory_errors
                            and all(
                                set(memory[method]["snapshots_bytes"])
                                == set(MEMORY_CHECKPOINTS)
                                for method in METHODS
                            )
                            and all(first_exact.values())
                            and all(warm_exact.values())
                            and paired_ratio is not None
                        ) else "FAIL",
                    }
                    append_jsonl(raw_path, row)
                    config_rows.append(row)
                    if row["status"] != "PASS":
                        failures += 1

            ratios = [
                row["paired_ratio"] for row in config_rows
                if row.get("paired_ratio") is not None
            ]
            ratio_median, ratio_interval = aggregate_paired_ratios(
                config_rows, len(HOLDOUT_SEEDS)
            )
            six_ratios = {}
            for phase in MEASUREMENTS:
                for metric in ("wall_ns", "cpu_ns"):
                    values = []
                    for row in config_rows:
                        candidate = row.get("measurements_ns", {}).get(
                            "candidate", {}
                        ).get(phase, {}).get(metric)
                        baseline = row.get("measurements_ns", {}).get(
                            selected, {}
                        ).get(phase, {}).get(metric)
                        if candidate is not None and baseline:
                            values.append(candidate / baseline)
                    six_ratios[f"{phase}_{metric}"] = median(values) if values else None
            comparator_medians = {}
            for method in COMPARATORS:
                values = [
                    row.get("comparator_ratios", {}).get(method)
                    for row in config_rows
                    if row.get("comparator_ratios", {}).get(method) is not None
                ]
                comparator_medians[method] = median(values) if values else None
            median_method_measurements = {
                method: {
                    f"{phase}_{metric}": median([
                        row["measurements_ns"][method][phase][metric]
                        for row in config_rows
                        if method in row.get("measurements_ns", {})
                        and phase in row["measurements_ns"][method]
                        and metric in row["measurements_ns"][method][phase]
                    ]) if any(
                        method in row.get("measurements_ns", {})
                        and phase in row["measurements_ns"][method]
                        and metric in row["measurements_ns"][method][phase]
                        for row in config_rows
                    ) else None
                    for phase in MEASUREMENTS
                    for metric in ("wall_ns", "cpu_ns")
                }
                for method in METHODS
            }
            median_memory = {}
            for method in METHODS:
                increments = []
                post_close_deltas = []
                for row in config_rows:
                    snapshots = (
                        row.get("memory", {}).get(method, {})
                        .get("snapshots_bytes", {})
                    )
                    if all(name in snapshots for name in MEMORY_CHECKPOINTS):
                        baseline_memory = snapshots["before_setup"]
                        increments.append(max(
                            0,
                            max(snapshots[name] for name in MEMORY_CHECKPOINTS)
                            - baseline_memory,
                        ))
                        post_close_deltas.append(
                            snapshots["after_close"] - baseline_memory
                        )
                median_memory[method] = {
                    "median_peak_resident_increment_bytes": (
                        median(increments) if increments else None
                    ),
                    "median_post_close_resident_delta_bytes": (
                        median(post_close_deltas) if post_close_deltas else None
                    ),
                }
            complete = len(config_rows) == len(HOLDOUT_SEEDS)
            config["pairs"] = len(config_rows)
            config["median_paired_ratio"] = ratio_median
            # Intervalo del 95 % sobre la mediana de ratios pareados, que es la
            # cifra de C08. Informativo: no interviene en la condicion de aprobacion.
            config["paired_ratio_interval"] = ratio_interval
            config["median_six_measurement_ratios"] = six_ratios
            config["median_comparator_warm_wall_ratios"] = comparator_medians
            config["median_comparator_speedup_percent"] = {
                method: (
                    round((1.0 - ratio) * 100.0, 6)
                    if ratio is not None else None
                )
                for method, ratio in comparator_medians.items()
            }
            config["median_method_measurements_ns"] = median_method_measurements
            config["median_process_resident_memory"] = median_memory
            config["status"] = (
                "PASS" if complete and ratio_median is not None
                and ratio_median <= MAX_REGRESSION
                and all(row["status"] == "PASS" for row in config_rows)
                else "FAIL" if complete else "PENDING"
            )

    overall = (
        "PASS" if configs and failures == 0
        and all(config.get("status") == "PASS" for config in configs)
        else "FAIL" if any(config.get("status") == "FAIL" for config in configs)
        else "PENDING"
    )
    result = {
        **metadata,
        "status": overall,
        "failures": failures,
        "configurations": configs,
        # Declaracion exigida por la enmienda: como se muestreo y como se proceso.
        "process_policy": "one fresh process per seed, thirty six seeds",
        "sampling_amendment": {
            "revision": 3,
            "document": "PRL06_PROTOCOL_AMENDMENT_20261212_SAMPLING",
            "warm_up_calls": WARM_UP_CALLS,
            "batch_by_length": {str(k): v for k, v in BATCH_BY_LENGTH.items()},
            "aggregation": "median of paired per seed ratios",
            "interval": "ninety five percent bootstrap over the paired ratios, informative",
            "affinity": "one logical cpu per physical core, verified with sched_getaffinity",
            "percentiles": "p10, p50 and p90 per sample, diagnostic",
            "individual_times": "retained in full in warm_samples",
        },
    }
    (args.out / "performance-result.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf-8"
    )
    if fftw_dll_directory is not None:
        fftw_dll_directory.close()
    print(json.dumps(result, indent=2))
    if overall != "PASS":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
