import argparse
import hashlib
import json
import os
import platform
import sys
from pathlib import Path


def record(path, root):
    path = path.resolve()
    root = root.resolve()
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    return {
        "path": str(path.relative_to(root)).replace("\\", "/"),
        "size_bytes": path.stat().st_size,
        "sha256": digest,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", required=True, type=Path)
    parser.add_argument("--native", required=True, type=Path)
    parser.add_argument("--wheel-dir", required=True, type=Path)
    parser.add_argument("--container", type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    repo = args.repo.resolve()
    wheels = sorted(args.wheel_dir.glob("*.whl"))
    if len(wheels) != 1:
        raise RuntimeError(f"expected exactly one platform wheel, found {len(wheels)}")
    files = [*wheels, *args.native.resolve().iterdir()]
    files.extend(sorted(args.wheel_dir.glob("*.zip")))
    if args.container is not None and args.container.is_file():
        files.append(args.container)
    files.extend([
        repo / "sdk" / "native" / "include" / "prdu_ntt.h",
        repo / "sdk" / "native" / "prdu_ntt.cpp",
        repo / "sdk" / "README.md",
        repo / "sdk" / "python" / "README.md",
        repo / "sdk" / "python" / "Dockerfile",
        repo / "sdk" / "python" / "requirements-api.txt",
        repo / "prl" / "PRL06_PROTOCOL.md",
        repo / "prl" / "evidence" / "PRL06_C10_LICENSE_AUDIT.md",
        repo / "prl" / "evidence" / "PRL06_C10_OWNER_AUTHORIZATION_20261209.json",
        repo / "prl" / "evidence" / "PRL06_C10_OWNER_DECLARATION_ADDENDUM_02_20261210.md",
        repo / "prl" / "evidence" / "PRL06_C10_COMPONENT_INVENTORY_20261209.json",
    ])
    artifacts = [
        record(path, repo)
        for path in sorted(files)
        if path.is_file()
    ]
    manifest = {
        "schema": "prl06-distribution-sha256-v1",
        "status": "PASS",
        "repository_commit": os.environ.get("GITHUB_SHA", "local"),
        "run_id": os.environ.get("GITHUB_RUN_ID", "local"),
        "platform_name": platform.system(),
        "python": sys.version,
        "artifacts": artifacts,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
