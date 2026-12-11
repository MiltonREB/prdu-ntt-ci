import argparse
import copy
import hashlib
import io
import json
from pathlib import Path
import zipfile


SOURCE_SCHEMA = "prl06-python-wheel-notice-inventory-v1"
OUTPUT_SCHEMA = "prl06-python-wheel-notice-inventory-v2"
NATIVE_SUFFIXES = (".dll", ".dylib", ".pyd", ".so")


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def is_native_asset(path):
    basename = path.rsplit("/", 1)[-1].lower()
    return basename.endswith(NATIVE_SUFFIXES) or ".so." in basename


def create_inventory(evidence_root, source_inventory, wheel_archive):
    root = Path(evidence_root).resolve()
    source_path = (root / source_inventory).resolve()
    archive_path = (root / wheel_archive).resolve()
    if not source_path.is_relative_to(root) or not source_path.is_file():
        raise ValueError(f"Source inventory is missing or out of scope: {source_inventory}")
    if not archive_path.is_relative_to(root) or not archive_path.is_file():
        raise ValueError(f"Wheel archive is missing or out of scope: {wheel_archive}")

    source = json.loads(source_path.read_text(encoding="utf-8"))
    if (
        source.get("schema") != SOURCE_SCHEMA
        or source.get("all_wheel_hashes_match_lockfile_and_component_inventory")
        is not True
    ):
        raise ValueError("Source wheel inventory is not verified")
    lockfile_path = (root / source.get("source_lockfile", "")).resolve()
    if (
        not lockfile_path.is_relative_to(root)
        or not lockfile_path.is_file()
        or sha256_file(lockfile_path) != source.get("source_lockfile_sha256")
    ):
        raise ValueError("Source lockfile is missing or its hash does not match")

    result = copy.deepcopy(source)
    result["schema"] = OUTPUT_SCHEMA
    result["record_id"] = "PRL06-PYTHON-WHEEL-NOTICES-2026-12-10-V2"
    result["source_inventory"] = {
        "path": str(source_path.relative_to(root)).replace("\\", "/"),
        "sha256": sha256_file(source_path),
    }
    result["wheel_archive"] = {
        "path": str(archive_path.relative_to(root)).replace("\\", "/"),
        "sha256": sha256_file(archive_path),
    }
    result["native_asset_detection"] = {
        "matched_names": [".dll", ".dylib", ".pyd", ".so", ".so.*"],
        "complete_archive_scan": True,
    }

    total_assets = 0
    with zipfile.ZipFile(archive_path) as archive:
        for platform, packages in result.get("platforms", {}).items():
            for package in packages:
                member = f"wheels/{platform}/{package['wheel']}"
                wheel_bytes = archive.read(member)
                if sha256(wheel_bytes) != package["wheel_sha256"]:
                    raise ValueError(
                        f"{platform} wheel archive hash mismatch for "
                        f"{package['name']}"
                    )
                with zipfile.ZipFile(io.BytesIO(wheel_bytes)) as wheel:
                    for license_file in package["license_files"]:
                        license_bytes = wheel.read(license_file["path"])
                        if (
                            sha256(license_bytes) != license_file["sha256"]
                            or len(license_bytes) != license_file["size_bytes"]
                        ):
                            raise ValueError(
                                f"{platform} license file hash mismatch for "
                                f"{package['name']}: {license_file['path']}"
                            )
                    assets = []
                    for path in sorted(
                        name for name in wheel.namelist()
                        if is_native_asset(name)
                    ):
                        asset_bytes = wheel.read(path)
                        assets.append({
                            "path": path,
                            "sha256": sha256(asset_bytes),
                            "size_bytes": len(asset_bytes),
                        })
                    package["native_assets"] = assets
                    total_assets += len(assets)

    result["native_asset_count"] = total_assets
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--evidence-root", type=Path, required=True)
    parser.add_argument("--source-inventory", required=True)
    parser.add_argument("--wheel-archive", required=True)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    result = create_inventory(
        args.evidence_root,
        args.source_inventory,
        args.wheel_archive,
    )
    output = (args.evidence_root.resolve() / args.out).resolve()
    if not output.is_relative_to(args.evidence_root.resolve()):
        raise ValueError("Output path is out of scope")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(
        (json.dumps(result, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    )
    print(
        f"Wrote {output} ({result['native_asset_count']} native assets; "
        f"archive SHA-256 {result['wheel_archive']['sha256']})"
    )


if __name__ == "__main__":
    main()
