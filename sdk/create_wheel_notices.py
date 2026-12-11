import argparse
import email.parser
import hashlib
import io
import json
from contextlib import nullcontext
from pathlib import Path
import zipfile


def sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def contained_file(root, relative):
    path = Path(relative)
    if path.is_absolute() or ".." in path.parts:
        raise ValueError(f"Unsafe evidence path: {relative}")
    resolved = (root / path).resolve()
    if not resolved.is_relative_to(root.resolve()) or not resolved.is_file():
        raise ValueError(f"Missing or out-of-scope evidence file: {relative}")
    return resolved


def create_notices(evidence_root, manifest_path, wheel_archive=None):
    evidence_root = Path(evidence_root).resolve()
    manifest_path = Path(manifest_path).resolve()
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    wheel_archive = Path(wheel_archive).resolve() if wheel_archive else None
    groups = {}
    wheel_count = 0
    package_records = []

    with (
        zipfile.ZipFile(wheel_archive)
        if wheel_archive
        else nullcontext()
    ) as archive:
        for platform, wheels in sorted(manifest.items()):
            if not isinstance(wheels, list):
                raise ValueError(f"Invalid wheel list for platform {platform}")
            for wheel in wheels:
                if not isinstance(wheel, dict):
                    raise ValueError("Invalid wheel record")
                wheel_name = wheel.get("wheel")
                wheel_hash = wheel.get("sha256")
                license_files = wheel.get("license_files")
                if (
                    not isinstance(wheel_name, str)
                    or not isinstance(wheel_hash, str)
                    or len(wheel_hash) != 64
                    or not isinstance(license_files, list)
                    or not license_files
                    or any(not isinstance(entry, dict) for entry in license_files)
                ):
                    raise ValueError(f"Incomplete wheel record: {wheel}")
                wheel_root = contained_file(
                    evidence_root, f"{platform}/{wheel_name}/METADATA"
                ).parent
                metadata = email.parser.Parser().parsestr(
                    (wheel_root / "METADATA").read_text(
                        encoding="utf-8", errors="replace"
                    )
                )
                name = metadata.get("Name")
                version = metadata.get("Version")
                if not name or not version:
                    raise ValueError(f"Missing package identity in {wheel_name}")
                if archive:
                    member = f"wheels/{platform.lower()}/{wheel_name}"
                    try:
                        wheel_bytes = archive.read(member)
                    except KeyError as error:
                        raise ValueError(
                            f"Wheel is missing from source archive: {member}"
                        ) from error
                    if hashlib.sha256(wheel_bytes).hexdigest() != wheel_hash:
                        raise ValueError(f"Wheel archive hash mismatch: {member}")
                    with zipfile.ZipFile(io.BytesIO(wheel_bytes)) as wheel_zip:
                        for entry in license_files:
                            relative = entry.get("path")
                            try:
                                license_bytes = wheel_zip.read(relative)
                            except KeyError as error:
                                raise ValueError(
                                    f"License file is missing from {member}: {relative}"
                                ) from error
                            if (
                                hashlib.sha256(license_bytes).hexdigest()
                                != entry.get("sha256")
                                or len(license_bytes) != entry.get("size_bytes")
                            ):
                                raise ValueError(
                                    f"Archived license integrity mismatch: "
                                    f"{member}:{relative}"
                                )
                package_records.append({
                    "name": name,
                    "version": version,
                    "platform": platform,
                    "wheel": wheel_name,
                    "wheel_sha256": wheel_hash,
                    "license_expression": metadata.get("License-Expression"),
                    "license": metadata.get("License"),
                })
                wheel_count += 1

                for entry in license_files:
                    if not isinstance(entry, dict):
                        raise ValueError(f"Invalid license entry in {wheel_name}")
                    relative = entry.get("path")
                    expected_hash = entry.get("sha256")
                    expected_size = entry.get("size_bytes")
                    path = contained_file(wheel_root, relative)
                    actual_hash = sha256_file(path)
                    if (
                        actual_hash != expected_hash
                        or path.stat().st_size != expected_size
                    ):
                        raise ValueError(f"License integrity mismatch: {path}")
                    group = groups.setdefault(actual_hash, {
                        "size_bytes": expected_size,
                        "text": path.read_text(encoding="utf-8", errors="replace"),
                        "sources": [],
                    })
                    group["sources"].append(
                        f"{name} {version} ({platform}; {relative}; wheel SHA-256 "
                        f"{wheel_hash})"
                    )

    if not groups:
        raise ValueError("No verified license files were found")

    lines = [
        "# PRL-06 Python Wheel License Texts",
        "",
        "**Status: PARTIAL — NOT RELEASE CLEARANCE.**",
        "",
        "This report reproduces license text content with trailing whitespace "
        "normalized for Markdown presentation; original source file hashes and "
        "sizes match the supplied wheel-license manifest.",
        (
            f"Wheel bytes were independently verified against archive "
            f"`{wheel_archive.name}` (SHA-256 `{sha256_file(wheel_archive)}`), "
            "including each embedded license file."
            if wheel_archive
            else "The manifest records wheel hashes, but the original wheel "
            "archives were not present for independent re-hashing."
        ),
        "This is not a legal compatibility decision and does not cover native "
        "runtime linkage, Docker/base images, active Rust crate subsets, or "
        "a rebuilt Windows candidate.",
        "",
        f"- Wheel records: {wheel_count}",
        f"- Unique license texts by SHA-256: {len(groups)}",
        f"- Manifest SHA-256: {sha256_file(manifest_path)}",
        "",
        "## Wheel inventory",
        "",
        "| Package | Version | Platform | Recorded wheel SHA-256 | Metadata license |",
        "|---|---:|---|---|---|",
    ]
    for record in sorted(
        package_records,
        key=lambda item: (item["name"].lower(), item["version"], item["platform"]),
    ):
        license_metadata = record["license_expression"]
        if not license_metadata:
            raw_license = record["license"]
            license_metadata = (
                raw_license
                if isinstance(raw_license, str)
                and len(raw_license) <= 120
                and "\n" not in raw_license
                else "Free-form metadata; see license texts"
                if raw_license
                else "UNSPECIFIED"
            )
        license_metadata = license_metadata.replace("|", "\\|")
        lines.append(
            f"| {record['name']} | {record['version']} | {record['platform']} | "
            f"`{record['wheel_sha256']}` | {license_metadata} |"
        )

    lines.extend(["", "## Verified license texts", ""])
    for digest, group in sorted(groups.items()):
        lines.extend([
            f"### License text `{digest}`",
            "",
            f"- SHA-256: `{digest}`",
            f"- Size: {group['size_bytes']} bytes",
            "- Source files and package records:",
            *[f"  - {source}" for source in sorted(set(group["sources"]))],
            "",
            "````text",
            "\n".join(
                line.rstrip() for line in group["text"].splitlines()
            ).rstrip(),
            "````",
            "",
        ])
    return "\n".join(lines).rstrip()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--evidence-root", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--wheel-archive", type=Path)
    args = parser.parse_args()
    output = create_notices(
        args.evidence_root, args.manifest, args.wheel_archive
    )
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_bytes((output + "\n").encode("utf-8"))
    print(f"Wrote {args.out} ({len(output.encode('utf-8'))} bytes)")


if __name__ == "__main__":
    main()
