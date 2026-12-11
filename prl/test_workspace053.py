"""Verify PRL-05.3 workspace ownership, reuse, release, and exactness."""

import argparse
import concurrent.futures
import json
import os
import pathlib
import platform
import subprocess
import sys

import numpy as np

from workspace053 import WorkspacePlan


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", required=True)
    parser.add_argument("--router", required=True)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    output = pathlib.Path(args.out)
    output.mkdir(exist_ok=True, parents=True)
    result_path = output / "contracts.json"
    if result_path.exists():
        raise FileExistsError(f"refusing to overwrite evidence: {result_path}")

    source = pathlib.Path(args.source).resolve()
    router = pathlib.Path(args.router).resolve()
    sys.path.insert(0, str(source / "experimental"))
    from n00_common import pattern
    from n05_common import Plan, load_n05

    eligible = json.loads(subprocess.check_output(
        [str(router), "4"], text=True
    ))["eligible"]
    checks = []
    reference = load_n05()

    def reject(function, exception=ValueError):
        try:
            function()
        except exception:
            return
        raise AssertionError("expected input or lifecycle rejection")

    for engine_size, lengths in (
        (128, (66, 126, 128, 66)),
        (4096, (2050, 3072, 4096, 2050)),
    ):
        with WorkspacePlan(source, engine_size, eligible) as workspace:
            with WorkspacePlan(source, engine_size, eligible) as independent:
                assert independent.ws != workspace.ws, (
                    "separate plans must own distinct workspaces"
                )

            for length in lengths:
                for kind in ("grouped", "alternating", "random"):
                    bits = pattern(length, kind, 116001 + length)
                    with Plan(reference, length) as oracle:
                        expected = oracle.call(bits)
                    for threads in range(1, eligible + 1):
                        ordinary = workspace.call(bits, threads, False)
                        reused = workspace.call(bits, threads, True)
                        assert (
                            np.array_equal(ordinary, expected)
                            and np.array_equal(reused, expected)
                            and ordinary.ctypes.data != reused.ctypes.data
                        ), "workspace output differs from N05 or aliases its peer"
                        if engine_size == 128:
                            values = np.frombuffer(bits, np.uint8).astype(np.int64)
                            brute = np.correlate(values, 1 - values, mode="full")
                            assert np.array_equal(reused, brute), (
                                "workspace output differs from brute-force oracle"
                            )
                        checks.append({
                            "length": length,
                            "kind": kind,
                            "threads": threads,
                        })

            bits = pattern(engine_size, "random", 116099)
            expected = workspace.call(bits)
            independent_output = expected.copy()
            invalid_inputs = (
                bytes(engine_size),
                bytes([2]) * engine_size,
                b"01" * (engine_size // 2),
                bytes([0, 1]),
                bytearray(bits),
            )
            for invalid in invalid_inputs:
                reject(lambda invalid=invalid: workspace.call(invalid))
                assert np.array_equal(
                    workspace.call(bits), independent_output
                ), "rejected input corrupted later workspace output"

            with concurrent.futures.ThreadPoolExecutor(2) as pool:
                futures = [
                    pool.submit(workspace.call, bits, 1, True)
                    for _ in range(4)
                ]
                assert all(
                    np.array_equal(future.result(), independent_output)
                    for future in futures
                ), "serialized concurrent calls changed workspace output"

            assert np.array_equal(expected, independent_output)
            workspace.close()
            assert workspace.ws is None and workspace.ptr is None, (
                "close must release workspace and plan handles"
            )
            reject(lambda: workspace.call(bits), RuntimeError)
            workspace.close()

    source_revision = subprocess.check_output(
        ["git", "-C", str(source), "rev-parse", "HEAD"], text=True
    ).strip()
    result = {
        "schema": "prl06-workspace-contracts-v1",
        "repository_commit": os.environ.get("GITHUB_SHA", "local"),
        "run_id": os.environ.get("GITHUB_RUN_ID", "local"),
        "platform_name": platform.system(),
        "source_revision": source_revision,
        "status": "PASS",
        "exact_pairs": len(checks),
        "eligible": eligible,
        "rows": checks,
        "exclusive_workspace_ownership": True,
        "reuse": True,
        "error_recovery": True,
        "concurrent_calls_serialized": True,
        "output_ownership": True,
        "close_and_release": True,
    }
    result_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print("Workspace contracts PASS", len(checks))


if __name__ == "__main__":
    main()
