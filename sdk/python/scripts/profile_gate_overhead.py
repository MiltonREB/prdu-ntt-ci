"""Desglose del coste por llamada del candidato frente al brazo de referencia.

Mide por separado, para la misma longitud e hilos:
  - candidato: llamada completa, extensión nativa directa y envoltorio Python
  - referencia: llamada completa, asignación de salida y frontera ctypes
  - coste del motor aislado, llamado desde C (si se aporta el binario de sonda)

El objetivo es saber dónde están los microsegundos que separan al candidato de
la referencia en el gate, en lugar de suponerlo.
"""
import argparse
import ctypes
import json
import random
import statistics
import time
from pathlib import Path

import numpy as np


def balanced(length, seed):
    rng = random.Random(seed)
    bits = bytearray([0] * (length // 2) + [1] * (length // 2))
    rng.shuffle(bits)
    return bytes(bits)


def medir_segunda_llamada(crear, bits, semillas):
    """Replica la campaña: plan nuevo por semilla, se cronometra la SEGUNDA llamada."""
    muestras = []
    for semilla in range(semillas):
        datos = balanced(len(bits), 480010 + semilla) if False else bits
        llamada = crear()
        llamada(datos)
        start = time.perf_counter_ns()
        llamada(datos)
        muestras.append(time.perf_counter_ns() - start)
    return statistics.median(muestras)


def medir(fn, repeticiones, rondas):
    muestras = []
    for _ in range(3):
        fn()
    for _ in range(rondas):
        start = time.perf_counter_ns()
        for _ in range(repeticiones):
            fn()
        muestras.append((time.perf_counter_ns() - start) / repeticiones)
    return statistics.median(muestras)


class Referencia:
    """El brazo del gate: plan de workspace por ctypes, como en la campaña."""

    def __init__(self, native_dir, length, threads):
        self.lib = ctypes.CDLL(str(Path(native_dir) / "libn093_workspace.so"))
        self.lib.n093_plan_create_threads.argtypes = [ctypes.c_int, ctypes.c_int]
        self.lib.n093_plan_create_threads.restype = ctypes.c_void_p
        self.lib.n093_workspace_create.argtypes = [ctypes.c_int]
        self.lib.n093_workspace_create.restype = ctypes.c_void_p
        self.lib.n093_execute_ws.argtypes = [
            ctypes.c_void_p, ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int,
            ctypes.c_void_p, ctypes.c_int,
        ]
        self.lib.n093_execute_ws.restype = ctypes.c_int
        self.plan = self.lib.n093_plan_create_threads(length, threads)
        self.ws = self.lib.n093_workspace_create(length)
        if not self.plan or not self.ws:
            raise RuntimeError("la referencia no pudo crear plan y workspace")

    def llamada(self, bits, threads):
        out = np.empty(2 * len(bits) - 1, np.uint32)
        if self.lib.n093_execute_ws(self.plan, self.ws, bits, len(bits),
                                    out.ctypes.data, threads) != 0:
            raise RuntimeError("la referencia falló")
        return out

    def solo_frontera(self, bits, threads, out):
        if self.lib.n093_execute_ws(self.plan, self.ws, bits, len(bits),
                                    out.ctypes.data, threads) != 0:
            raise RuntimeError("la referencia falló")




def una_muestra(native_dir, length, threads, arm, seed):
    """Mide una sola muestra en un proceso limpio: preparación, primera y segunda llamada.

    Devuelve también los fallos de página y el RSS, porque el gate compara dos
    arranques en frío y esa es la parte que se quiere ver.
    """
    import os
    import resource

    def rss_kb():
        with open("/proc/self/status", encoding="ascii") as handle:
            for line in handle:
                if line.startswith("VmRSS:"):
                    return int(line.split()[1])
        return 0

    def fallos():
        uso = resource.getrusage(resource.RUSAGE_SELF)
        return uso.ru_minflt, uso.ru_majflt

    if arm == "candidate":
        import sys as _sys
        _sys.path.insert(0, str(Path(native_dir).parents[3] / "sdk" / "python"))
        from prdu_ntt.engine import UnifiedNTTEngine
        inicio = time.perf_counter_ns()
        plan = UnifiedNTTEngine(requested_threads=threads)
        preparacion = time.perf_counter_ns() - inicio
        llamar = lambda datos: plan.correlate(datos)
    else:
        inicio = time.perf_counter_ns()
        plan = Referencia(native_dir, length, threads)
        preparacion = time.perf_counter_ns() - inicio
        llamar = lambda datos: plan.llamada(datos, threads)

    bits = balanced(length, seed)
    fallos_antes = fallos()
    rss_antes = rss_kb()
    start = time.perf_counter_ns()
    llamar(bits)
    primera = time.perf_counter_ns() - start
    fallos_media = fallos()
    rss_media = rss_kb()
    start = time.perf_counter_ns()
    llamar(bits)
    segunda = time.perf_counter_ns() - start
    fallos_despues = fallos()
    rss_despues = rss_kb()

    return {
        "length": length, "threads": threads, "arm": arm, "seed": seed,
        "setup_us": preparacion / 1000,
        "first_us": primera / 1000,
        "second_us": segunda / 1000,
        "minor_faults_setup": fallos_media[0] - fallos_antes[0],
        "minor_faults_second": fallos_despues[0] - fallos_media[0],
        "rss_after_table_kb": rss_media - rss_antes,
        "rss_after_second_kb": rss_despues - rss_media,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--native", required=True)
    parser.add_argument("--lengths", default="4096,100000")
    parser.add_argument("--threads", default="1,4")
    parser.add_argument("--meseta", type=int, default=0,
                        help="repeticiones por ronda; 0 elige según longitud")
    parser.add_argument("--rondas", type=int, default=9)
    parser.add_argument("--out", default="")
    parser.add_argument("--campaign-like", action="store_true",
                        help="mide la segunda llamada de un plan nuevo, como la campaña")
    parser.add_argument("--semillas", type=int, default=36)
    parser.add_argument("--one-sample", default="",
                        help="mide una sola muestra limpia y la imprime como JSON")
    args = parser.parse_args()

    if args.one_sample:
        arm = args.one_sample
        length = int(args.lengths)
        threads = int(args.threads)
        print(json.dumps(una_muestra(args.native, length, threads, arm, 480031)))
        return

    native = Path(args.native)
    import sys
    sys.path.insert(0, str(native.parents[3] / "sdk" / "python"))
    from prdu_ntt.engine import UnifiedNTTEngine

    if args.campaign_like:
        filas = []
        for length in [int(x) for x in args.lengths.split(",")]:
            bits = balanced(length, 480031)
            for threads in [int(x) for x in args.threads.split(",")]:
                def crear_candidato():
                    motor = UnifiedNTTEngine(requested_threads=threads)
                    return lambda datos: motor.correlate(datos)
                def crear_referencia():
                    referencia = Referencia(native, length, threads)
                    return lambda datos: referencia.llamada(datos, threads)
                cand = medir_segunda_llamada(crear_candidato, bits, args.semillas)
                ref = medir_segunda_llamada(crear_referencia, bits, args.semillas)
                fila = {"length": length, "threads": threads,
                        "campaign_candidate_us": cand / 1000,
                        "campaign_reference_us": ref / 1000,
                        "campaign_ratio": cand / ref}
                filas.append(fila)
                print(f"len={length:<8} hilos={threads}  candidato={fila['campaign_candidate_us']:8.2f} "
                      f"referencia={fila['campaign_reference_us']:8.2f}  ratio={fila['campaign_ratio']:.4f}")
        if args.out:
            Path(args.out).write_text(json.dumps(filas, indent=2) + "\n", encoding="utf-8")
        return

    filas = []
    for length in [int(x) for x in args.lengths.split(",")]:
        bits = balanced(length, 480031)
        repeticiones = args.meseta or (200 if length <= 4096 else 10 if length <= 100000 else 2)
        for threads in [int(x) for x in args.threads.split(",")]:
            engine = UnifiedNTTEngine(requested_threads=threads)
            referencia = Referencia(native, length, threads)
            salida = np.empty(2 * length - 1, np.uint32)

            extension = engine._fast_correlate
            direccion = engine._fast_address
            manejador = engine._engine.value

            total_candidato = medir(lambda: engine.correlate(bits), repeticiones, args.rondas)
            extension_sola = medir(
                lambda: extension(direccion, manejador, bits, 0), repeticiones, args.rondas)
            total_referencia = medir(lambda: referencia.llamada(bits, threads),
                                     repeticiones, args.rondas)
            asignacion = medir(lambda: np.empty(2 * length - 1, np.uint32),
                               repeticiones, args.rondas)
            frontera = medir(lambda: referencia.solo_frontera(bits, threads, salida),
                             repeticiones, args.rondas)

            fila = {
                "length": length,
                "threads": threads,
                "candidate_total_us": total_candidato / 1000,
                "candidate_extension_us": extension_sola / 1000,
                "candidate_wrapper_us": (total_candidato - extension_sola) / 1000,
                "reference_total_us": total_referencia / 1000,
                "reference_allocation_us": asignacion / 1000,
                "reference_boundary_only_us": frontera / 1000,
                "gap_us": (total_candidato - total_referencia) / 1000,
            }
            filas.append(fila)
            print(f"len={length:<8} hilos={threads}  candidato={fila['candidate_total_us']:8.2f} "
                  f"(ext={fila['candidate_extension_us']:7.2f} env={fila['candidate_wrapper_us']:6.2f})  "
                  f"referencia={fila['reference_total_us']:8.2f} "
                  f"(asig={fila['reference_allocation_us']:6.2f} frontera={fila['reference_boundary_only_us']:7.2f})  "
                  f"hueco={fila['gap_us']:6.2f}")
            engine.close()
    if args.out:
        Path(args.out).write_text(json.dumps(filas, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
