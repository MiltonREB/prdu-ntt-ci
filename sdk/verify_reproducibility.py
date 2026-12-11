import argparse
import hashlib
import json
import os
import platform
from pathlib import Path


def hashes(directory):
    return {
        path.name: hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(directory.iterdir())
        if path.is_file()
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--left", required=True, type=Path)
    parser.add_argument("--right", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    left = hashes(args.left)
    right = hashes(args.right)
    result = {
        "schema": "prl06-reproducibility-check-v1",
        "status": "PASS" if left == right else "FAIL",
        "repository_commit": os.environ.get("GITHUB_SHA", "local"),
        "run_id": os.environ.get("GITHUB_RUN_ID", "local"),
        "platform_name": platform.system(),
        "left": str(args.left),
        "right": str(args.right),
        "left_hashes": left,
        "right_hashes": right,
        "missing_from_right": sorted(set(left) - set(right)),
        "missing_from_left": sorted(set(right) - set(left)),
        "mismatched": sorted(
            name for name in set(left) & set(right) if left[name] != right[name]
        ),
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))
    if result["status"] != "PASS":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
