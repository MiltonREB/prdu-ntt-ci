import argparse
import hashlib
import json
import os
import platform
import subprocess
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()

    source = args.source.resolve() / "experimental" / "fftw_reference.cpp"
    if not source.is_file():
        raise FileNotFoundError(f"frozen FFTW comparator source is missing: {source}")
    output = (
        source.parent / "fftw_reference.dll"
        if os.name == "nt"
        else source.parent / "libfftw_reference.so"
    )
    compiler = os.environ.get("CXX", "g++")
    command = [compiler, "-std=c++17", "-O3", "-shared", str(source)]
    if os.name == "nt":
        command.extend([
            "-static-libgcc", "-static-libstdc++",
            "-Wl,--export-all-symbols", "-Wl,--no-insert-timestamp",
        ])
    else:
        command.extend(["-fPIC", "-Wl,-z,relro", "-Wl,-z,now"])
    command.extend(["-lfftw3_threads", "-lfftw3", "-o", str(output)])
    version = subprocess.check_output(
        [compiler, "--version"], text=True, stderr=subprocess.STDOUT
    ).splitlines()[0]
    subprocess.run(command, check=True)
    digest = hashlib.sha256(output.read_bytes()).hexdigest()

    evidence = {
        "schema": "prl06-fftw-audit-build-v1",
        "platform_name": platform.system(),
        "source": "experimental/fftw_reference.cpp",
        "source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
        "compiler": compiler,
        "compiler_version": version,
        "command": command,
        "output_name": output.name,
        "output_sha256": digest,
        "output_size_bytes": output.stat().st_size,
        "audit_only": True,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(evidence, indent=2))


if __name__ == "__main__":
    main()
