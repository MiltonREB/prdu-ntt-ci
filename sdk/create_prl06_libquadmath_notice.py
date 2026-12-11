import argparse
import hashlib
import os
from pathlib import Path
import subprocess


def read_evidence(path):
    evidence_path = Path(path)
    if evidence_path.is_file():
        return evidence_path.read_bytes()
    if os.name == "nt" and path.startswith("/"):
        return subprocess.run(
            ["wsl.exe", "--exec", "cat", path],
            check=True,
            stdout=subprocess.PIPE,
        ).stdout
    raise FileNotFoundError(f"License evidence file not found: {path}")


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def create_notice(gcc_copyright_path, lgpl2_path, lgpl21_path):
    gcc_bytes = read_evidence(gcc_copyright_path)
    lgpl2_bytes = read_evidence(lgpl2_path)
    lgpl21_bytes = read_evidence(lgpl21_path)
    gcc_text = gcc_bytes.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")
    start = gcc_text.find("libquadmath/\n")
    end = gcc_text.find("\ngcc/go/gofrontend, libgo:", start)
    if start < 0 or end < 0:
        raise ValueError("GCC copyright file has no bounded libquadmath section")
    quadmath_text = "\n".join(
        line.rstrip() for line in gcc_text[start:end].splitlines()
    ).rstrip()
    lines = [
        "# PRL-06 NumPy libquadmath Notice Evidence",
        "",
        "**Status: TECHNICAL NOTICE EVIDENCE — NOT RELEASE CLEARANCE.**",
        "",
        "This record covers the libquadmath shared library bundled in the "
        "hash-verified Linux NumPy wheel. It preserves the package copyright "
        "declarations and full LGPL texts used for technical identification. "
        "The compiled binary's exact source-file composition and final customer "
        "notice placement remain technical evidence only. The owner waived "
        "mandatory independent human review; this record does not determine "
        "license compatibility or approve redistribution.",
        "",
        f"- GCC copyright source: `{gcc_copyright_path}`",
        f"- GCC copyright SHA-256: `{sha256(gcc_bytes)}`",
        "- Extracted libquadmath section SHA-256 "
        f"(trailing whitespace normalized): "
        f"`{sha256(quadmath_text.encode('utf-8'))}`",
        f"- LGPL-2 text SHA-256: `{sha256(lgpl2_bytes)}`",
        f"- LGPL-2.1 text SHA-256: `{sha256(lgpl21_bytes)}`",
        "",
        "## GCC libquadmath copyright declarations",
        "",
        "````text",
        quadmath_text,
        "````",
        "",
        "## GNU Lesser General Public License, version 2",
        "",
        "````text",
        lgpl2_bytes.decode("utf-8").rstrip(),
        "````",
        "",
        "## GNU Lesser General Public License, version 2.1",
        "",
        "````text",
        lgpl21_bytes.decode("utf-8").rstrip(),
        "````",
        "",
    ]
    return "\n".join(lines).rstrip()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--gcc-copyright", required=True)
    parser.add_argument("--lgpl2", required=True)
    parser.add_argument("--lgpl21", required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    output = create_notice(args.gcc_copyright, args.lgpl2, args.lgpl21)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_bytes((output + "\n").encode("utf-8"))
    print(f"Wrote {args.out} ({len(output.encode('utf-8'))} bytes)")


if __name__ == "__main__":
    main()
