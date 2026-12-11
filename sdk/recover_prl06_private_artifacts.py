import argparse
import hashlib
import json
import re
import zipfile
from pathlib import Path


RUST_ACTIVE_SET = (
    "prl/evidence/third-party/PRL06_PYDANTIC_CORE_ACTIVE_RUST_SET_20261210.json"
)
BUNDLE_ROOT = "PRDU_NTT_C10_Entrega_Agente_20261210"
WHEEL_MEMBER = f"{BUNDLE_ROOT}/01_Originales/C10_Python_Wheels.zip"
CHECKSUMS_MEMBER = f"{BUNDLE_ROOT}/SHA256SUMS"
WHEEL_CHECKSUM_PATH = "01_Originales/C10_Python_Wheels.zip"
PRIVATE_DIRECTORY = "prl/artifacts/private"
WHEEL_FILENAME = "C10_Python_Wheels.zip"
SHA256_PATTERN = re.compile(r"^[0-9a-f]{64}$")
MAX_WHEEL_ARCHIVE_SIZE = 512 * 1024 * 1024


def sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def expected_wheel_sha256(checksums_text):
    matches = []
    for line in checksums_text.splitlines():
        fields = line.strip().split(maxsplit=1)
        if len(fields) != 2:
            continue
        digest, member = fields
        if member.lstrip("*").replace("\\", "/") == WHEEL_CHECKSUM_PATH:
            matches.append(digest)
    if len(matches) != 1 or not SHA256_PATTERN.fullmatch(matches[0]):
        raise ValueError("SHA256SUMS must contain one valid C10 wheel archive entry")
    return matches[0]


def recover_private_wheel_archive(bundle_path, repository_root):
    bundle_path = Path(bundle_path).resolve()
    root = Path(repository_root).resolve()
    if not bundle_path.is_file():
        raise FileNotFoundError(f"source evidence bundle not found: {bundle_path}")

    active_set_path = root / RUST_ACTIVE_SET
    try:
        active_set = json.loads(active_set_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError("could not read the recorded Rust dependency inventory") from exc
    wheel_archive = (
        active_set.get("wheel_archive") if isinstance(active_set, dict) else None
    )
    expected_sha = (
        wheel_archive.get("sha256") if isinstance(wheel_archive, dict) else None
    )
    if not isinstance(expected_sha, str) or not SHA256_PATTERN.fullmatch(expected_sha):
        raise ValueError("the Rust dependency inventory has no valid wheel archive hash")

    bundle_sha = sha256_file(bundle_path)
    try:
        with zipfile.ZipFile(bundle_path) as bundle:
            names = bundle.namelist()
            if names.count(WHEEL_MEMBER) != 1 or names.count(CHECKSUMS_MEMBER) != 1:
                raise ValueError("source bundle must contain one wheel archive and SHA256SUMS")
            wheel_info = bundle.getinfo(WHEEL_MEMBER)
            if wheel_info.flag_bits & 1 or wheel_info.file_size > MAX_WHEEL_ARCHIVE_SIZE:
                raise ValueError("wheel archive is encrypted or exceeds the recovery size limit")
            checksums_text = bundle.read(CHECKSUMS_MEMBER).decode("utf-8")
            checksummed_sha = expected_wheel_sha256(checksums_text)
            wheel_bytes = bundle.read(WHEEL_MEMBER)
    except (OSError, UnicodeError, zipfile.BadZipFile, KeyError) as exc:
        raise ValueError("could not read the source evidence bundle") from exc

    actual_sha = hashlib.sha256(wheel_bytes).hexdigest()
    if actual_sha != checksummed_sha or actual_sha != expected_sha:
        raise ValueError("recovered wheel archive does not match both recorded SHA-256 values")
    if sha256_file(bundle_path) != bundle_sha:
        raise ValueError("source evidence bundle changed during recovery")

    private_dir = root / PRIVATE_DIRECTORY
    private_dir.mkdir(parents=True, exist_ok=True)
    if not private_dir.resolve().is_relative_to(root):
        raise ValueError("private artifact directory resolves outside the repository")
    destination = private_dir / WHEEL_FILENAME
    manifest_path = private_dir / "C10_Python_Wheels.recovery.json"
    if destination.exists() and sha256_file(destination) != expected_sha:
        raise FileExistsError("refusing to overwrite a different private wheel archive")
    manifest = {
        "schema": "prl06-private-artifact-recovery-v1",
        "source_bundle_sha256": bundle_sha,
        "source_manifest_member": CHECKSUMS_MEMBER,
        "source_archive_member": WHEEL_MEMBER,
        "archive_filename": WHEEL_FILENAME,
        "archive_sha256": expected_sha,
        "archive_size_bytes": len(wheel_bytes),
        "destination": f"{PRIVATE_DIRECTORY}/{WHEEL_FILENAME}",
        "storage_scope": "PRIVATE_LOCAL_EVIDENCE_ONLY",
    }
    manifest_text = json.dumps(manifest, indent=2, sort_keys=True) + "\n"
    if manifest_path.exists():
        try:
            existing_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError("existing recovery manifest is unreadable") from exc
        if existing_manifest != manifest:
            raise FileExistsError("refusing to overwrite a different recovery manifest")
    if not destination.exists():
        created_destination = False
        try:
            with destination.open("xb") as stream:
                created_destination = True
                stream.write(wheel_bytes)
        except OSError:
            if created_destination and destination.exists():
                destination.unlink()
            raise
    if not manifest_path.exists():
        created_manifest = False
        try:
            with manifest_path.open("x", encoding="utf-8", newline="\n") as stream:
                created_manifest = True
                stream.write(manifest_text)
        except OSError:
            if created_manifest and manifest_path.exists():
                manifest_path.unlink()
            raise
    return manifest


def main():
    parser = argparse.ArgumentParser(
        description="Recover only the hash-verified private Python wheel archive."
    )
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument(
        "--root", type=Path, default=Path(__file__).resolve().parents[1]
    )
    args = parser.parse_args()
    try:
        result = recover_private_wheel_archive(args.bundle, args.root)
    except (OSError, ValueError, zipfile.BadZipFile) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
