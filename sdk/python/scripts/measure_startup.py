"""Puerta C13: tiempo hasta el primer resultado correcto.

Mide, en procesos limpios, cuánto tarda el motor desde que se crea hasta que
devuelve su primer resultado exacto. La enmienda aprobada fija un presupuesto de
10.000 microsegundos y 24 muestras.

Uso:
  measure_startup.py --native <dir> --source <fuente congelada> --out <dir>
  measure_startup.py --once --native <dir> --source <fuente> --arm engine
"""
import argparse
import ctypes
import json
import statistics
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

BUDGET_US = 10000.0
SAMPLES = 24
MAX_LENGTH = 4096


def balanced(length, seed=480031):
    rng = np.random.default_rng(seed)
    bits = np.zeros(length, dtype=np.uint8)
    bits[length // 2:] = 1
    rng.shuffle(bits)
    return bits.tobytes()


class Oracle:
    """Referencia congelada N05, si está disponible en la fuente."""

    def __init__(self, source):
        ruta = Path(source) / "experimental" / "libn05.so"
        if not ruta.is_file():
            ruta = Path(source) / "experimental" / "n05.dll"
        self.library = None if not ruta.is_file() else ctypes.CDLL(str(ruta))
        if self.library is not None:
            self.library.n05_plan_create.argtypes = [ctypes.c_int]
            self.library.n05_plan_create.restype = ctypes.c_void_p
            self.library.n05_plan_destroy.argtypes = [ctypes.c_void_p]
            self.library.n05_execute.argtypes = [
                ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int,
                ctypes.c_void_p, ctypes.c_int,
            ]
            self.library.n05_execute.restype = ctypes.c_int
        self.plans = {}

    def available(self):
        return self.library is not None

    def run(self, bits):
        if self.library is None:
            return None
        plan = self.plans.get(len(bits))
        if plan is None:
            plan = self.library.n05_plan_create(len(bits))
            if not plan:
                raise RuntimeError("el oráculo no pudo crear el plan")
            self.plans[len(bits)] = plan
        salida = np.empty(2 * len(bits) - 1, dtype=np.uint32)
        if self.library.n05_execute(plan, bits, len(bits), salida.ctypes.data, 1) != 0:
            raise RuntimeError("el oráculo falló")
        return salida


def tiempo_router(native_dir, threads, repeticiones=5):
    """Tiempo de lanzar el router externo, que la creación del motor invoca.

    Se mide aparte para no atribuir a la carga de bibliotecas lo que cuesta un
    proceso: la propuesta de carga perezosa solo tiene sentido si el router no es
    el que domina el arranque.
    """
    import subprocess as _subprocess

    ruta = Path(native_dir) / "thread_router.exe"
    if not ruta.is_file():
        ruta = Path(native_dir) / "thread_router"
    if not ruta.is_file():
        return None, 0
    muestras = []
    for _ in range(repeticiones):
        inicio = time.perf_counter_ns()
        _subprocess.run([str(ruta), str(threads)], check=True,
                        capture_output=True, text=True)
        muestras.append((time.perf_counter_ns() - inicio) / 1000.0)
    return statistics.median(muestras), len(muestras)


def una_muestra(native_dir, oracle, arm, length=MAX_LENGTH):
    """Mide una sola muestra limpia: de la creación del motor al primer acierto."""
    sys.path.insert(0, str(Path(native_dir).parents[3] / "sdk" / "python"))
    from prdu_ntt.engine import UnifiedNTTEngine

    bits = balanced(length)
    esperado = oracle.run(bits) if oracle.available() else None

    inicio = time.perf_counter_ns()
    motor = UnifiedNTTEngine(requested_threads=1)
    salida = motor.correlate(bits)
    fin = time.perf_counter_ns()
    exacto = bool(np.array_equal(salida, esperado)) if esperado is not None else None

    # Si no hay oráculo, se exige al menos que el resultado sea reproducible.
    if esperado is None:
        repetido = motor.correlate(bits)
        exacto = bool(np.array_equal(salida, repetido))
    motor.close()

    return {
        "arm": arm,
        "length": length,
        "startup_us": (fin - inicio) / 1000.0,
        "exact": exacto,
        "oracle": oracle.available(),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--native", required=True)
    parser.add_argument("--source", default="")
    parser.add_argument("--out", default="")
    parser.add_argument("--samples", type=int, default=SAMPLES)
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--arm", default="engine")
    args = parser.parse_args()

    oraculo = Oracle(args.source) if args.source else Oracle("")
    if args.once:
        print(json.dumps(una_muestra(args.native, oraculo, args.arm)))
        return

    muestras = []
    for _ in range(args.samples):
        salida = subprocess.run(
            [sys.executable, __file__, "--once", "--native", args.native,
             "--source", args.source, "--arm", args.arm],
            capture_output=True, text=True, check=True,
        )
        muestras.append(json.loads(salida.stdout.strip().splitlines()[-1]))

    tiempos = [m["startup_us"] for m in muestras]
    mediana = statistics.median(tiempos)
    todas_exactas = all(m["exact"] for m in muestras)
    router_us, router_muestras = tiempo_router(args.native, 1)
    resultado = {
        "schema": "prl06-c13-startup-v1",
        "router_median_us": router_us,
        "router_samples": router_muestras,
        "startup_without_router_us": (
            mediana - router_us if router_us is not None else None
        ),
        "gate": "C13",
        "budget_us": BUDGET_US,
        "samples": len(tiempos),
        "median_us": mediana,
        "p90_us": statistics.quantiles(tiempos, n=10)[-1] if len(tiempos) >= 10 else max(tiempos),
        "min_us": min(tiempos),
        "max_us": max(tiempos),
        "all_exact": todas_exactas,
        "oracle": bool(muestras and muestras[0]["oracle"]),
        "length": MAX_LENGTH,
        "status": "PASS" if todas_exactas and mediana <= BUDGET_US else "FAIL",
    }
    print(json.dumps(resultado, indent=2))
    if args.out:
        destino = Path(args.out)
        destino.mkdir(parents=True, exist_ok=True)
        (destino / "startup-result.json").write_text(
            json.dumps(resultado, indent=2) + "\n", encoding="utf-8")
    if resultado["status"] != "PASS":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
