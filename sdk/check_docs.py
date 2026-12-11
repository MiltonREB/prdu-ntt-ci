import argparse
import json
import os
import platform
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    required = {
        "sdk/README.md": (
            "native_directory",
            "PRDU_NTT_API_TOKEN",
            "commercial redistribution",
        ),
        "sdk/python/README.md": (
            "little-endian",
            "6 MiB",
            "Authorization: Bearer",
            "healthz",
            "32 printable ASCII characters",
            "workspace",
            "bounded queue",
        ),
        "prl/PRL06_PROTOCOL.md": (
            "C01",
            "C12",
            "160110",
            "606010",
            "BLOCKED",
            "1.10",
            "PRL-05.3",
            "260010",
            "260110",
            "PRL-04.4",
            "setup process CPU time",
            "n093_ws",
        ),
    }
    checks = []
    for relative, phrases in required.items():
        path = root / relative
        text = path.read_text(encoding="utf-8") if path.is_file() else ""
        lowered = text.casefold()
        missing = [phrase for phrase in phrases if phrase.casefold() not in lowered]
        checks.append({
            "path": relative.replace("\\", "/"),
            "status": "PASS" if not missing else "FAIL",
            "missing_phrases": missing,
        })
    result = {
        "schema": "prl06-documentation-check-v1",
        "repository_commit": os.environ.get("GITHUB_SHA", "local"),
        "run_id": os.environ.get("GITHUB_RUN_ID", "local"),
        "platform_name": platform.system(),
        "status": "PASS" if all(row["status"] == "PASS" for row in checks) else "FAIL",
        "checks": checks,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))
    if result["status"] != "PASS":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
