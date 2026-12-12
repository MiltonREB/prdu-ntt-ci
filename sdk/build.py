import argparse
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


EXPECTED_BUNDLE_SHA256 = (
    "18536f1845058ae29b356fbc6392f6ef08e9ab4c200ea885d121aaf78f40dbc4"
)
EXPECTED_SOURCE_REVISION = "02f54e6bb4aa5805b11120a7052f0130fc25af27"
FROZEN_CORES = ("n089", "n0921", "n093")
MAX_RUNTIME_BYTES = 128 * 1024 * 1024
WINDOWS_DLL_IMAGE_BASES = {
    "n089": 0x180000000,
    "n0921": 0x181000000,
    "n093": 0x182000000,
    "n093j": 0x183000000,
    "prdu_ntt": 0x183000000,
    "n05": 0x184000000,
}


def integration_source_hashes(repo):
    source_suffixes = {".cpp", ".h", ".py", ".md", ".toml", ".txt", ".yml"}
    excluded = {
        "build", "consumer-venv", "dist", "dist-repro", "_native",
        "__pycache__", "repro-native",
    }
    files = []
    for path in (repo / "sdk").rglob("*"):
        relative = path.relative_to(repo)
        if path.is_file() and not excluded.intersection(relative.parts) and (
            path.suffix in source_suffixes
            or path.name in ("Dockerfile", ".gitignore")
        ):
            files.append(path)
    files.extend([
        repo / ".github" / "workflows" / "prl-06.yml",
        repo / "prl" / "PRL06_PROTOCOL.md",
        repo / "prl" / "evidence" / "PRL06_C10_LICENSE_AUDIT.md",
        repo / "prl" / "evidence" / "PRL06_C10_OWNER_AUTHORIZATION_20261209.json",
        repo / "prl" / "evidence" / "PRL06_C10_OWNER_DECLARATION_ADDENDUM_02_20261210.md",
        repo / "prl" / "evidence" / "PRL06_C10_COMPONENT_INVENTORY_20261209.json",
        repo / "prl" / "PRL04_PROTOCOL.md",
        repo / "prl" / "PRL041_PROTOCOL.md",
        repo / "prl" / "PRL042_PROTOCOL.md",
        repo / "prl" / "PRL043_PROTOCOL.md",
        repo / "prl" / "PRL044_PROTOCOL.md",
        repo / "prl" / "PRL053_PROTOCOL.md",
        repo / "prl" / "adaptive.py",
        repo / "prl" / "adaptive_ffi.py",
        repo / "prl" / "adaptive_hot.py",
        repo / "prl" / "prl03_selector.py",
        repo / "prl" / "build_workspace.py",
        repo / "prl" / "workspace053.py",
        repo / "prl" / "bench_workspace053.py",
        repo / "prl" / "audit_workspace053.py",
        repo / "prl" / "test_workspace053.py",
        repo / "prl" / "thread_router.cpp",
    ])
    return {
        path.relative_to(repo).as_posix(): sha256(path)
        for path in sorted(files)
    }


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def run(command, **kwargs):
    print("+", subprocess.list2cmdline([str(item) for item in command]), flush=True)
    subprocess.run(command, check=True, **kwargs)


def verify_inputs(repo, source):
    bundle = repo / "archive" / "prdu-ntt-n094-history.bundle"
    if sha256(bundle) != EXPECTED_BUNDLE_SHA256:
        raise RuntimeError("frozen NTT bundle SHA-256 mismatch")
    run(["git", "bundle", "verify", str(bundle)])
    revision = subprocess.check_output(
        ["git", "-C", str(source), "rev-parse", "HEAD"], text=True
    ).strip()
    if revision != EXPECTED_SOURCE_REVISION:
        raise RuntimeError(f"unexpected frozen source revision: {revision}")

    checksums = source / "SHA256SUMS.txt"
    if not checksums.is_file():
        raise RuntimeError("frozen source checksum manifest is missing")
    for line in checksums.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        expected, relative = line.split(maxsplit=1)
        relative = relative.lstrip("* ")
        path = source / relative
        if not path.is_file() or sha256(path) != expected:
            raise RuntimeError(f"frozen source checksum mismatch: {relative}")
    return revision


def compiler_version(compiler):
    return subprocess.check_output([compiler, "--version"], text=True).splitlines()[0]


def image_base_flags(name, is_windows):
    if not is_windows:
        return []
    return ["-Wl,--image-base," + hex(WINDOWS_DLL_IMAGE_BASES[name])]


def stage_frozen_runtime(source, destination, is_windows):
    frozen_dir = source / "experimental"
    suffix = ".dll" if is_windows else ".so"
    prefix = "" if is_windows else "lib"
    for core in FROZEN_CORES:
        library = destination / f"{prefix}{core}{suffix}"
        shutil.copy2(library, frozen_dir / library.name)

    if is_windows:
        for library in destination.glob("*.dll"):
            if library.name.lower() not in {
                f"{core}.dll".lower() for core in FROZEN_CORES
            }:
                shutil.copy2(library, frozen_dir / library.name)
    else:
        runtime = destination / "libgomp.so.1"
        shutil.copy2(runtime, frozen_dir / runtime.name)


def build(source, destination, repo):
    source = source.resolve()
    destination.mkdir(parents=True, exist_ok=True)
    revision = verify_inputs(repo, source)
    compiler = os.environ.get("CXX", "g++")
    cc = os.environ.get("CC", "gcc")
    is_windows = sys.platform == "win32"
    prefix = "" if is_windows else "lib"
    suffix = ".dll" if is_windows else ".so"
    frozen_dir = source / "experimental"

    run([
        sys.executable,
        str(repo / "prl" / "build_workspace.py"),
        "--source",
        str(source),
    ])
    workspace_name = "n093_workspace.dll" if is_windows else "libn093_workspace.so"
    workspace_source = frozen_dir / workspace_name
    workspace_output = destination / workspace_name
    if not workspace_source.is_file():
        raise RuntimeError("PRL-05.3 workspace derivative was not built")
    shutil.copy2(workspace_source, workspace_output)

    if is_windows:
        native_flags = [
            "-shared", "-static", "-static-libgcc", "-static-libstdc++",
            "-Wl,--no-insert-timestamp",
        ]
        runtime_dir = os.environ.get("NTT_FFTW_BIN")
        if not runtime_dir:
            raise RuntimeError("NTT_FFTW_BIN is required for the verified UCRT runtime")
    else:
        native_flags = ["-shared", "-fPIC", "-Wl,-rpath,$ORIGIN"]

    for core in FROZEN_CORES:
        output = destination / f"{prefix}{core}{suffix}"
        run([
            compiler, "-std=c++17", "-O3", "-Wall", "-Wextra", "-fopenmp",
            *native_flags, *image_base_flags(core, is_windows),
            str(frozen_dir / f"{core}.cpp"), "-o", str(output),
        ])

    # Candidato J de PRL-08: mismo ABI que n093, compilado desde sdk/native/j.
    candidate_source = repo / "sdk" / "native" / "j" / "n093j.cpp"
    if candidate_source.is_file():
        run([
            compiler, "-std=c++17", "-O3", "-Wall", "-Wextra", "-fopenmp",
            *native_flags, *image_base_flags("n093j", is_windows),
            str(candidate_source), "-o", str(destination / f"{prefix}n093j{suffix}"),
        ])

    reference_output = frozen_dir / ("n05.dll" if is_windows else "libn05.so")
    reference_flags = (
        [
            "-shared", "-static", "-static-libgcc", "-static-libstdc++",
            "-Wl,--no-insert-timestamp",
        ]
        if is_windows else
        ["-shared", "-fPIC", "-Wl,-rpath,$ORIGIN"]
    )
    run([
        compiler, "-std=c++17", "-O3", *reference_flags,
        *image_base_flags("n05", is_windows),
        str(frozen_dir / "n05.cpp"), "-o", str(reference_output),
    ])

    adapter = repo / "sdk" / "native" / "prdu_ntt.cpp"
    adapter_output = destination / f"{prefix}prdu_ntt{suffix}"
    adapter_flags = (
        [
            "-shared", "-static", "-static-libgcc", "-static-libstdc++",
            "-Wl,--no-insert-timestamp",
        ]
        if is_windows else
        ["-shared", "-fPIC", "-Wl,-rpath,$ORIGIN", "-Wl,-z,relro", "-Wl,-z,now"]
    )
    adapter_linker_flags = (
        ["-Wl,--out-implib," + str(destination / "libprdu_ntt.dll.a")]
        if is_windows else []
    )
    run([
        compiler, "-std=c++17", "-O2", "-Wall", "-Wextra", *adapter_flags,
        *image_base_flags("prdu_ntt", is_windows),
        str(adapter), "-I", str(repo / "sdk" / "native" / "include"),
        "-o", str(adapter_output), *adapter_linker_flags,
        *(["-ldl", "-pthread"] if not is_windows else []),
    ])

    router_output = destination / "thread_router.exe"
    run([
        compiler, "-std=c++17", "-O2", "-Wall", "-Wextra", "-pthread",
        *(
            ["-static", "-static-libgcc", "-static-libstdc++",
             "-Wl,--no-insert-timestamp"]
            if is_windows else []
        ),
        str(repo / "prl" / "thread_router.cpp"), "-o", str(router_output),
    ])

    if is_windows:
        runtime_source = Path(runtime_dir)
        if not (runtime_source / "libgomp-1.dll").is_file():
            raise RuntimeError("verified OpenMP runtime libgomp-1.dll is missing")
        objdump = os.environ.get("OBJDUMP", "objdump")
        pending = list(destination.glob("*.dll"))
        inspected = set()
        while pending:
            library = pending.pop()
            if library.name.lower() in inspected:
                continue
            inspected.add(library.name.lower())
            output = subprocess.check_output(
                [objdump, "-p", str(library)], text=True, errors="replace"
            )
            for name in re.findall(r"(?im)^\s*DLL Name:\s*(\S+)", output):
                dependency = runtime_source / name
                installed = destination / name
                if dependency.is_file() and not installed.exists():
                    shutil.copy2(dependency, installed)
                    pending.append(installed)
    else:
        lookup = subprocess.check_output(
            [compiler, "-print-file-name=libgomp.so.1"], text=True
        ).strip()
        runtime = Path(lookup)
        if not runtime.is_file():
            raise RuntimeError("OpenMP runtime libgomp.so.1 could not be located")
        shutil.copy2(runtime, destination / "libgomp.so.1")

    run([
        cc, "-std=c11", "-Wall", "-Wextra", "-Werror", "-fsyntax-only",
        "-I", str(repo / "sdk" / "native" / "include"),
        str(repo / "sdk" / "native" / "tests" / "test_header.c"),
    ])

    descriptor, test_name = tempfile.mkstemp(
        prefix="prl06-native-test-",
        suffix=".exe" if is_windows else "",
        dir=destination,
    )
    os.close(descriptor)
    test_output = Path(test_name)
    test_output.unlink()
    test_link_flags = (
        ["-L", str(destination), "-lprdu_ntt"]
        if is_windows else
        ["-L", str(destination), "-Wl,-rpath,$ORIGIN", "-lprdu_ntt"]
    )
    try:
        run([
            compiler, "-std=c++17", "-O2", "-Wall", "-Wextra",
            "-I", str(repo / "sdk" / "native" / "include"),
            str(repo / "sdk" / "native" / "tests" / "test_native.cpp"),
            *test_link_flags, "-o", str(test_output),
        ])
        run([str(test_output), str(destination.resolve())])
    finally:
        if test_output.exists():
            test_output.unlink()

    if not is_windows:
        with tempfile.TemporaryDirectory(prefix="prl06-sanitizer-") as directory:
            sanitized_test = Path(directory) / "native-lifecycle-sanitized"
            run([
                compiler, "-std=c++17", "-O1", "-g",
                "-fsanitize=address,undefined", "-fno-omit-frame-pointer",
                "-I", str(repo / "sdk" / "native" / "include"),
                str(repo / "sdk" / "native" / "tests" / "test_native.cpp"),
                str(adapter),
                "-ldl", "-pthread", "-o", str(sanitized_test),
            ])
            sanitizer_environment = os.environ.copy()
            sanitizer_environment["ASAN_OPTIONS"] = (
                "detect_leaks=1:halt_on_error=1"
            )
            sanitizer_environment["UBSAN_OPTIONS"] = "halt_on_error=1"
            run(
                [str(sanitized_test), str(destination.resolve())],
                env=sanitizer_environment,
            )

    stage_frozen_runtime(source, destination, is_windows)

    manifest = {
        "schema": "prl06-native-build-v1",
        "status": "PASS",
        "repository_commit": subprocess.check_output(
            ["git", "-C", str(repo), "rev-parse", "HEAD"], text=True
        ).strip(),
        "run_id": os.environ.get("GITHUB_RUN_ID", "local"),
        "platform_name": platform.system(),
        "repository_clean": not subprocess.check_output(
            [
                "git", "-C", str(repo), "status", "--porcelain",
                "--untracked-files=no",
            ],
            text=True,
        ).strip(),
        "source_revision": revision,
        "bundle_sha256": EXPECTED_BUNDLE_SHA256,
        "os": platform.platform(),
        "architecture": platform.machine(),
        "python": sys.version,
        "compiler": compiler_version(compiler),
        "frozen_core_hashes": {
            f"{core}.cpp": sha256(frozen_dir / f"{core}.cpp") for core in FROZEN_CORES
        },
        "exactness_reference": {
            "revision": revision,
            "source": "experimental/n05.cpp",
            "sha256": sha256(frozen_dir / "n05.cpp"),
        },
        "prl053_workspace_derivative": {
            "source": "experimental/n093_workspace_experimental.cpp",
            "source_sha256": sha256(
                frozen_dir / "n093_workspace_experimental.cpp"
            ),
            "original_n093_sha256": sha256(frozen_dir / "n093.cpp"),
            "binary": workspace_name,
            "binary_sha256": sha256(workspace_output),
        },
        "integration_source_hashes": integration_source_hashes(repo),
        "native_assets": {
            path.name: sha256(path)
            for path in sorted(destination.iterdir())
            if path.is_file()
        },
        "retained_table_budget_max_bytes": MAX_RUNTIME_BYTES,
    }
    (destination / "build-manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(manifest, indent=2))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument(
        "--destination",
        type=Path,
        default=Path(__file__).parent / "python" / "prdu_ntt" / "_native",
    )
    args = parser.parse_args()
    repo = Path(__file__).resolve().parents[1]
    build(args.source, args.destination, repo)


if __name__ == "__main__":
    main()
