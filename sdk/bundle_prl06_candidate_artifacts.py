import argparse
import hashlib
import io
import json
import os
import re
import stat
import zipfile
from pathlib import Path, PurePosixPath


SBOM_PATH = "prl/evidence/third-party/PRL06_CANDIDATE_LINUX_SBOM_20261210_V4.json"
PRIVATE_DIRECTORY = "prl/artifacts/private"
DEFAULT_BUNDLE = "PRL06_candidate_15bca79_artifacts.zip"
MANIFEST_MEMBER = "PRL06_CANDIDATE_BUNDLE_MANIFEST.json"
CHECKSUMS_MEMBER = "SHA256SUMS"
SCHEMA = "prl06-private-candidate-artifact-bundle-v1"
MAX_ARTIFACT_COUNT = 10
MAX_BUNDLE_UNCOMPRESSED_BYTES = 512 * 1024 * 1024
SHA256_PATTERN = re.compile(r"^[0-9a-f]{64}$")


def sha256_bytes(value):
    return hashlib.sha256(value).hexdigest()


def sha256_file(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _safe_relative_path(value):
    if not isinstance(value, str) or "\\" in value or "\x00" in value:
        raise ValueError(f"invalid candidate artifact path: {value!r}")
    path = PurePosixPath(value)
    if (
        path.is_absolute()
        or not path.parts
        or any(part in ("", ".", "..") for part in path.parts)
        or ":" in path.parts[0]
        or path.as_posix() != value
    ):
        raise ValueError(f"invalid candidate artifact path: {value!r}")
    return path.as_posix()


def _source_sbom(root):
    root = Path(root).resolve()
    path = root / SBOM_PATH
    try:
        raw = path.read_bytes()
        sbom = json.loads(raw.decode("utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"could not read candidate SBOM: {path}") from exc
    if not isinstance(sbom, dict) or not isinstance(sbom.get("artifacts"), list):
        raise ValueError("candidate SBOM has no artifact list")
    artifacts = sbom["artifacts"]
    if len(artifacts) != MAX_ARTIFACT_COUNT:
        raise ValueError(
            f"candidate SBOM must identify exactly {MAX_ARTIFACT_COUNT} artifacts"
        )
    normalized = []
    seen = set()
    candidate_root = "prl06-results/candidate-15bca79/"
    for item in artifacts:
        if not isinstance(item, dict):
            raise ValueError("candidate SBOM artifact entry is not an object")
        path = _safe_relative_path(item.get("path"))
        digest = item.get("sha256")
        if not path.startswith(candidate_root):
            raise ValueError(f"candidate artifact is outside the frozen bundle: {path}")
        if path in seen:
            raise ValueError(f"duplicate candidate artifact path: {path}")
        if not isinstance(digest, str) or not SHA256_PATTERN.fullmatch(digest):
            raise ValueError(f"candidate artifact has an invalid SHA-256: {path}")
        seen.add(path)
        normalized.append({
            "path": path,
            "sha256": digest,
        })
    normalized.sort(key=lambda item: item["path"])
    return root, raw, sbom, normalized


def _manifest(sbom_raw, sbom, artifacts):
    properties = {
        item.get("name"): item.get("value")
        for item in sbom.get("metadata", {}).get("component", {}).get(
            "properties", []
        )
        if isinstance(item, dict)
    }
    for key in ("candidate.commit", "candidate.build.commit", "frozen.source.revision"):
        revision = properties.get(key)
        if (
            not isinstance(revision, str)
            or not re.fullmatch(r"[0-9a-f]{40}", revision)
        ):
            raise ValueError(f"candidate SBOM has invalid {key}")
    return {
        "schema": SCHEMA,
        "source_sbom": {
            "path": SBOM_PATH,
            "sha256": sha256_bytes(sbom_raw),
        },
        "candidate": {
            "packaging_commit": properties.get("candidate.commit"),
            "build_commit": properties.get("candidate.build.commit"),
            "platform": properties.get("candidate.platform"),
            "frozen_source_revision": properties.get("frozen.source.revision"),
        },
        "artifact_count": len(artifacts),
        "artifacts": artifacts,
        "storage_scope": "PRIVATE_LOCAL_EVIDENCE_ONLY",
    }


def _manifest_bytes(manifest):
    return (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode("utf-8")


def _checksums_text(entries):
    return "".join(
        f"{digest}  {path}\n"
        for path, digest in sorted(entries.items())
    )


def _zip_info(name):
    info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
    info.create_system = 3
    info.external_attr = (stat.S_IFREG | 0o644) << 16
    info.compress_type = zipfile.ZIP_STORED
    return info


def _build_bundle(root, sbom_raw, sbom, artifacts):
    members = {}
    manifest_artifacts = []
    for artifact in artifacts:
        source = root / artifact["path"]
        if not source.is_file():
            raise FileNotFoundError(f"candidate artifact is missing: {source}")
        content = source.read_bytes()
        actual_sha = sha256_bytes(content)
        if actual_sha != artifact["sha256"]:
            raise ValueError(f"candidate artifact hash mismatch: {artifact['path']}")
        members[artifact["path"]] = content
        manifest_artifacts.append({
            **artifact,
            "size_bytes": len(content),
        })

    manifest = _manifest(sbom_raw, sbom, manifest_artifacts)
    members[MANIFEST_MEMBER] = _manifest_bytes(manifest)
    checksum_entries = {
        path: sha256_bytes(content) for path, content in members.items()
    }
    members[CHECKSUMS_MEMBER] = _checksums_text(checksum_entries).encode("ascii")
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w", allowZip64=True) as bundle:
        for name in sorted(members):
            bundle.writestr(_zip_info(name), members[name])
    return archive.getvalue(), manifest


def create_candidate_bundle(repository_root):
    root, sbom_raw, sbom, artifacts = _source_sbom(repository_root)
    bundle_bytes, manifest = _build_bundle(root, sbom_raw, sbom, artifacts)
    private_dir = root / PRIVATE_DIRECTORY
    private_dir.mkdir(parents=True, exist_ok=True)
    if not private_dir.resolve().is_relative_to(root):
        raise ValueError("private bundle directory resolves outside repository")
    destination = private_dir / DEFAULT_BUNDLE
    if (
        destination.is_symlink()
        or not destination.resolve().is_relative_to(private_dir.resolve())
    ):
        raise ValueError("private bundle destination resolves outside its directory")
    if destination.exists():
        if sha256_file(destination) != sha256_bytes(bundle_bytes):
            raise FileExistsError("refusing to overwrite a different private bundle")
        return {
            "path": destination.relative_to(root).as_posix(),
            "sha256": sha256_bytes(bundle_bytes),
            "artifact_count": len(artifacts),
            "reused_identical_bundle": True,
            "manifest": manifest,
        }

    created = False
    try:
        with destination.open("xb") as stream:
            created = True
            stream.write(bundle_bytes)
            stream.flush()
            os.fsync(stream.fileno())
    except OSError:
        if created and destination.exists():
            destination.unlink()
        raise
    return {
        "path": destination.relative_to(root).as_posix(),
        "sha256": sha256_bytes(bundle_bytes),
        "artifact_count": len(artifacts),
        "reused_identical_bundle": False,
        "manifest": manifest,
    }


def _read_bundle(bundle_path, sbom_raw, sbom, expected_artifacts):
    expected_artifact_paths = {item["path"] for item in expected_artifacts}
    expected_members = expected_artifact_paths | {MANIFEST_MEMBER, CHECKSUMS_MEMBER}
    try:
        with zipfile.ZipFile(bundle_path) as bundle:
            infos = bundle.infolist()
            names = [item.filename for item in infos]
            if len(names) != len(set(names)) or set(names) != expected_members:
                raise ValueError("private bundle member list does not match the allowlist")
            if sum(item.file_size for item in infos) > MAX_BUNDLE_UNCOMPRESSED_BYTES:
                raise ValueError("private bundle exceeds the recovery size limit")
            for item in infos:
                mode = item.external_attr >> 16
                if (
                    item.flag_bits & 1
                    or item.is_dir()
                    or stat.S_ISLNK(mode)
                ):
                    raise ValueError("private bundle contains an unsupported member")
            contents = {item.filename: bundle.read(item) for item in infos}
    except (OSError, zipfile.BadZipFile, KeyError) as exc:
        raise ValueError("could not read private candidate bundle") from exc

    try:
        manifest = json.loads(contents[MANIFEST_MEMBER].decode("utf-8"))
        checksum_text = contents[CHECKSUMS_MEMBER].decode("ascii")
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError("private bundle manifests are not valid text") from exc
    records = manifest.get("artifacts") if isinstance(manifest, dict) else None
    expected_by_path = {item["path"]: item for item in expected_artifacts}
    if not isinstance(records, list) or len(records) != len(expected_artifacts):
        raise ValueError("private bundle manifest has an invalid artifact list")
    if any(not isinstance(item, dict) for item in records):
        raise ValueError("private bundle manifest contains an invalid artifact record")
    record_by_path = {item.get("path"): item for item in records}
    expected_paths = sorted(expected_by_path)
    if (
        len(record_by_path) != len(records)
        or set(record_by_path) != set(expected_by_path)
        or [item.get("path") for item in records] != expected_paths
    ):
        raise ValueError("private bundle manifest artifact paths do not match the SBOM")
    normalized_records = []
    for path, expected in expected_by_path.items():
        record = record_by_path[path]
        if (
            set(record) != {"path", "sha256", "size_bytes"}
            or record.get("sha256") != expected["sha256"]
            or not isinstance(record.get("size_bytes"), int)
            or record["size_bytes"] < 0
        ):
            raise ValueError(f"private bundle manifest has invalid artifact data: {path}")
        normalized_records.append({
            "path": path,
            "sha256": expected["sha256"],
            "size_bytes": record["size_bytes"],
        })
    expected_manifest = _manifest(sbom_raw, sbom, normalized_records)
    manifest_bytes = _manifest_bytes(expected_manifest)
    if contents[MANIFEST_MEMBER] != manifest_bytes:
        raise ValueError("private bundle manifest does not match the tracked SBOM")
    expected_checksums = {
        MANIFEST_MEMBER: sha256_bytes(manifest_bytes),
        **{item["path"]: item["sha256"] for item in expected_artifacts},
    }
    if checksum_text != _checksums_text(expected_checksums):
        raise ValueError("private bundle SHA256SUMS does not match the manifest")
    for artifact in expected_artifacts:
        content = contents[artifact["path"]]
        record = record_by_path[artifact["path"]]
        if (
            sha256_bytes(content) != artifact["sha256"]
            or len(content) != record["size_bytes"]
        ):
            raise ValueError(f"private bundle artifact integrity failure: {artifact['path']}")
    return contents


def recover_candidate_bundle(bundle_path, repository_root):
    bundle_path = Path(bundle_path).resolve()
    root, sbom_raw, sbom, artifacts = _source_sbom(repository_root)
    if not bundle_path.is_file():
        raise FileNotFoundError(f"private candidate bundle not found: {bundle_path}")

    expected_artifacts = artifacts
    contents = _read_bundle(
        bundle_path,
        sbom_raw,
        sbom,
        expected_artifacts,
    )

    destinations = {}
    for artifact in expected_artifacts:
        destination = root.joinpath(*PurePosixPath(artifact["path"]).parts)
        resolved = destination.resolve()
        if not resolved.is_relative_to(root):
            raise ValueError(f"candidate artifact destination escapes repository: {artifact['path']}")
        if destination.is_symlink():
            raise ValueError(f"candidate artifact destination is a symbolic link: {artifact['path']}")
        if destination.exists() and sha256_file(destination) != artifact["sha256"]:
            raise FileExistsError(
                f"refusing to overwrite a different candidate artifact: {destination}"
            )
        destinations[artifact["path"]] = destination

    created = []
    try:
        for path, destination in destinations.items():
            if destination.exists():
                continue
            destination.parent.mkdir(parents=True, exist_ok=True)
            if not destination.parent.resolve().is_relative_to(root):
                raise ValueError(f"candidate artifact parent escapes repository: {path}")
            with destination.open("xb") as stream:
                created.append(destination)
                stream.write(contents[path])
                stream.flush()
                os.fsync(stream.fileno())
    except (OSError, ValueError):
        for destination in created:
            if destination.exists():
                destination.unlink()
        raise
    return {
        "bundle_sha256": sha256_file(bundle_path),
        "artifact_count": len(expected_artifacts),
        "recovered": [
            path for path, destination in destinations.items()
            if destination in created
        ],
        "already_present": [
            path for path, destination in destinations.items()
            if destination not in created
        ],
    }


def main():
    parser = argparse.ArgumentParser(
        description="Create or recover the private PRL-06 Linux candidate bundle."
    )
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("create", help="create the private bundle from verified artifacts")
    recover = commands.add_parser("recover", help="restore artifacts from a private bundle")
    recover.add_argument("--bundle", type=Path, required=True)
    parser.add_argument(
        "--root",
        type=Path,
        default=Path(__file__).resolve().parents[1],
    )
    args = parser.parse_args()
    try:
        result = (
            create_candidate_bundle(args.root)
            if args.command == "create"
            else recover_candidate_bundle(args.bundle, args.root)
        )
    except (OSError, ValueError, zipfile.BadZipFile) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
