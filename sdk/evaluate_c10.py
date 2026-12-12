import argparse
import hashlib
import io
import json
import re
import zipfile
from email.parser import BytesParser
from pathlib import Path


OWNER_AUTHORIZATION = "prl/evidence/PRL06_C10_OWNER_AUTHORIZATION_20261209.json"
OWNER_DECLARATION = "prl/evidence/PRL06_C10_OWNER_IDENTITY_DECLARATION_20261210.md"
OWNER_REVIEW_WAIVER = (
    "prl/evidence/PRL06_C10_OWNER_REVIEW_WAIVER_20261211.json"
)
LINUX_SBOM = "prl/evidence/third-party/PRL06_CANDIDATE_LINUX_SBOM_20261210_V6.json"
WINDOWS_SBOM = "prl/evidence/third-party/PRL06_CANDIDATE_WINDOWS_SBOM_20261211_V2.json"
DOCKER_SBOM = "prl/evidence/third-party/PRL06_CANDIDATE_DOCKER_SBOM_20261211_V2.json"
NOTICES = "prl/evidence/third-party/PRL06_CANDIDATE_THIRD_PARTY_NOTICES_20261210.md"
RUST_ACTIVE_SET = "prl/evidence/third-party/PRL06_PYDANTIC_CORE_ACTIVE_RUST_SET_20261210.json"
RUST_WHEEL_LINKAGE = (
    "prl/evidence/third-party/PRL06_PYDANTIC_CORE_WHEEL_LINKAGE_20261210.json"
)
RUST_LOCK_INVENTORY = (
    "prl/evidence/third-party/PRL06_RUST_LOCK_LICENSE_INVENTORY_20261210.json"
)
WHEEL_INVENTORY = (
    "prl/evidence/third-party/PRL06_PYTHON_WHEEL_NOTICE_INVENTORY_20261210_V2.json"
)
WHEEL_NOTICES = (
    "prl/evidence/third-party/"
    "PRL06_PYTHON_WHEEL_NOTICES_FULL_20261210_V2.md"
)
PYTHON_RUNTIME_INVENTORY = (
    "prl/evidence/third-party/"
    "PRL06_PYTHON_RUNTIME_DEPENDENCY_INVENTORY_20261210_V1.json"
)
SOURCE_WHEEL_INVENTORY = (
    "prl/evidence/third-party/PRL06_PYTHON_WHEEL_NOTICE_INVENTORY_20261210.json"
)
LINUX_LICENSE_RESOLUTION = (
    "prl/evidence/third-party/"
    "PRL06_CANDIDATE_LINUX_LICENSE_RESOLUTION_20261210_V2.json"
)
FROZEN_REVISION = "02f54e6bb4aa5805b11120a7052f0130fc25af27"
RELEASE_APPROVAL = "prl/evidence/PRL06_RELEASE_APPROVAL_20261211.json"
SHA256_PATTERN = re.compile(r"^[0-9a-f]{64}$")
COMMIT_PATTERN = re.compile(r"^[0-9a-f]{40}$")
UUID_PATTERN = re.compile(
    r"^urn:uuid:[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-"
    r"[89ab][0-9a-f]{3}-[0-9a-f]{12}$"
)

SBOMS = {
    "candidate_linux_sbom": (LINUX_SBOM, "Linux x86_64", {"wheel", "cpp_sdk"}),
    "candidate_windows_sbom": (
        WINDOWS_SBOM,
        "Windows x86_64",
        {"wheel", "cpp_sdk"},
    ),
    "candidate_docker_sbom": (
        DOCKER_SBOM,
        "Docker linux/amd64",
        {"docker_image"},
    ),
}


def read_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return None


def sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def resolve_evidence_file(root, relative):
    if not isinstance(relative, str) or not relative.strip():
        return None
    path = Path(relative)
    if path.is_absolute() or ".." in path.parts:
        return None
    resolved = (root / path).resolve()
    if not resolved.is_relative_to(root):
        return None
    return resolved if resolved.is_file() else None


def properties_map(properties):
    if not isinstance(properties, list):
        return {}
    return {
        item.get("name"): item.get("value")
        for item in properties
        if isinstance(item, dict)
        and isinstance(item.get("name"), str)
        and isinstance(item.get("value"), str)
    }


def component_license_is_identified(component):
    licenses = component.get("licenses")
    if not isinstance(licenses, list) or not licenses:
        return False
    for entry in licenses:
        if not isinstance(entry, dict):
            return False
        expression = entry.get("expression")
        if isinstance(expression, str):
            if (
                not re.fullmatch(
                    r"[A-Za-z0-9.+() -]+"
                    r"(?:(?:AND|OR|WITH)[A-Za-z0-9.+() -]+)*",
                    expression,
                )
                or "/"
                in expression
                or any(
                    token.upper() in {"NOASSERTION", "UNKNOWN"}
                    for token in re.findall(
                        r"[A-Za-z0-9][A-Za-z0-9.+-]*", expression
                    )
                )
            ):
                return False
            continue
        license_data = entry.get("license")
        if not isinstance(license_data, dict):
            return False
        name = license_data.get("name")
        identifier = license_data.get("id")
        values = (identifier, name)
        if not any(
            isinstance(value, str)
            and value.strip()
            and value.strip().upper() not in {"NOASSERTION", "UNKNOWN"}
            for value in values
        ):
            return False
    return True


def component_license_values(component):
    values = set()
    licenses = component.get("licenses")
    if not isinstance(licenses, list):
        return values
    for entry in licenses:
        if not isinstance(entry, dict):
            continue
        expression = entry.get("expression")
        if isinstance(expression, str):
            values.update(
                token
                for token in re.findall(r"[A-Za-z0-9][A-Za-z0-9.+-]*", expression)
                if token.upper() not in {"AND", "OR", "WITH"}
            )
            continue
        license_data = entry.get("license", {})
        if not isinstance(license_data, dict):
            continue
        for key in ("id", "name"):
            value = license_data.get(key)
            if isinstance(value, str) and value.strip():
                values.add(value.strip())
    return values


def component_hashes(component):
    return {
        entry.get("content")
        for entry in component.get("hashes", [])
        if isinstance(entry, dict)
        and entry.get("alg") == "SHA-256"
        and isinstance(entry.get("content"), str)
        and SHA256_PATTERN.fullmatch(entry["content"])
    }


def validate_sbom(root, relative, platform, required_roles):
    invalid = (None, set(), set(), False, {})
    path = root / relative
    sbom = read_json(path)
    if not isinstance(sbom, dict):
        return invalid
    if sbom.get("bomFormat") != "CycloneDX" or sbom.get("specVersion") != "1.6":
        return invalid
    if not isinstance(sbom.get("serialNumber"), str) or not UUID_PATTERN.fullmatch(
        sbom["serialNumber"]
    ):
        return invalid

    metadata = sbom.get("metadata")
    metadata_component = (
        metadata.get("component") if isinstance(metadata, dict) else None
    )
    if not isinstance(metadata_component, dict):
        return invalid
    properties = properties_map(metadata_component.get("properties"))
    commit = properties.get("candidate.commit")
    if (
        properties.get("candidate.platform") != platform
        or not isinstance(commit, str)
        or not COMMIT_PATTERN.fullmatch(commit)
        or properties.get("frozen.source.revision") != FROZEN_REVISION
    ):
        return invalid

    artifacts = sbom.get("artifacts")
    if not isinstance(artifacts, list) or not artifacts:
        return invalid
    artifact_hashes = set()
    artifact_roles = set()
    artifact_hashes_by_path = {}
    for artifact in artifacts:
        if not isinstance(artifact, dict):
            return invalid
        role = artifact.get("role")
        digest = artifact.get("sha256")
        artifact_path = resolve_evidence_file(root, artifact.get("path"))
        if (
            not isinstance(role, str)
            or not role.strip()
            or not isinstance(digest, str)
            or not SHA256_PATTERN.fullmatch(digest)
            or artifact_path is None
            or sha256_file(artifact_path) != digest
        ):
            return invalid
        artifact_roles.add(role)
        artifact_hashes.add(digest)
        artifact_hashes_by_path[Path(artifact["path"]).as_posix()] = digest
    if not required_roles.issubset(artifact_roles):
        return invalid

    components = sbom.get("components")
    if not isinstance(components, list) or not components:
        return invalid
    component_refs = set()
    components_by_ref = {}
    licenses_identified = True
    for component in components:
        if not isinstance(component, dict):
            return invalid
        reference = component.get("bom-ref")
        if not isinstance(reference, str) or not reference.strip():
            return invalid
        if reference in component_refs:
            return invalid
        component_refs.add(reference)
        components_by_ref[reference] = component
        licenses_identified = (
            licenses_identified and component_license_is_identified(component)
        )
        component_hashes = component.get("hashes")
        if not isinstance(component_hashes, list):
            return invalid
        sha256_hashes = [
            item.get("content")
            for item in component_hashes
            if isinstance(item, dict) and item.get("alg") == "SHA-256"
        ]
        if not any(
            isinstance(digest, str) and SHA256_PATTERN.fullmatch(digest)
            for digest in sha256_hashes
        ):
            return invalid
        properties = properties_map(component.get("properties"))
        artifact_path = properties.get("artifact.path")
        if artifact_path is not None:
            path = resolve_evidence_file(root, artifact_path)
            digest = next(
                item for item in sha256_hashes
                if isinstance(item, str) and SHA256_PATTERN.fullmatch(item)
            )
            if (
                path is None
                or sha256_file(path) != digest
                or artifact_hashes_by_path.get(Path(artifact_path).as_posix())
                != digest
            ):
                return invalid
    return (
        commit,
        component_refs,
        artifact_hashes,
        licenses_identified,
        components_by_ref,
    )


def validate_owner_authorization(root):
    authorization = read_json(root / OWNER_AUTHORIZATION)
    if not isinstance(authorization, dict):
        return False
    effect = authorization.get("effect")
    return (
        isinstance(effect, dict)
        and effect.get("prior_owner_imposed_commercial_prohibition") == "REVOKED"
        and effect.get("commercial_exploitation") == "AUTHORIZED_WITHIN_RIGHTS_HELD"
        and authorization.get("commercial_release_approved") is False
    )


def validate_owner_review_waiver(root):
    waiver = read_json(root / OWNER_REVIEW_WAIVER)
    return (
        isinstance(waiver, dict)
        and waiver.get("schema") == "prl06-owner-review-waiver-v1"
        and waiver.get("record_id")
        == "PRL06-C10-OWNER-REVIEW-WAIVER-2026-12-11"
        and waiver.get("effective_date") == "2026-12-11"
        and waiver.get("source")
        == "Written owner instruction in the project session"
        and waiver.get("scope")
        == "Mandatory independent human review of PRL-06 gates C01-C12, including C10"
        and waiver.get("decision") == "WAIVED"
        and waiver.get("historical_evidence") == "PRESERVED"
        and waiver.get("technical_evidence_requirements") == "UNCHANGED"
        and waiver.get("third_party_rights_and_license_obligations")
        == "NOT_WAIVED"
        and waiver.get("commercial_release_approved") is False
    )


def normalized_package_name(name):
    return re.sub(r"[-_.]+", "-", name).lower() if isinstance(name, str) else ""


def requirement_hashes(requirements_path, package, version):
    try:
        lines = requirements_path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeError):
        return set()
    hashes = set()
    current_name = None
    current_version = None
    for line in lines:
        requirement = re.match(
            r"^\s*([A-Za-z0-9_.-]+)==([^\s\\]+)", line
        )
        if requirement:
            current_name = normalized_package_name(requirement.group(1))
            current_version = requirement.group(2)
        if current_name == package and current_version == version:
            hashes.update(re.findall(r"--hash=sha256:([0-9a-f]{64})", line))
    return hashes


def validate_wheel_archive_inventory(root):
    inventory_path = resolve_evidence_file(root, WHEEL_INVENTORY)
    source_inventory_path = resolve_evidence_file(root, SOURCE_WHEEL_INVENTORY)
    resolution_path = resolve_evidence_file(root, LINUX_LICENSE_RESOLUTION)
    inventory = read_json(inventory_path) if inventory_path else None
    source_inventory = (
        read_json(source_inventory_path) if source_inventory_path else None
    )
    resolution = read_json(resolution_path) if resolution_path else None
    native_asset_detection = (
        inventory.get("native_asset_detection")
        if isinstance(inventory, dict)
        else None
    )
    if (
        not isinstance(inventory, dict)
        or inventory.get("schema") != "prl06-python-wheel-notice-inventory-v2"
        or inventory.get("all_wheel_hashes_match_lockfile_and_component_inventory")
        is not True
        or not isinstance(native_asset_detection, dict)
        or native_asset_detection.get("complete_archive_scan") is not True
        or not isinstance(source_inventory, dict)
        or source_inventory.get("schema")
        != "prl06-python-wheel-notice-inventory-v1"
        or source_inventory.get(
            "all_wheel_hashes_match_lockfile_and_component_inventory"
        ) is not True
        or not isinstance(resolution, dict)
        or resolution.get("schema")
        != "prl06-candidate-linux-license-resolution-v2"
    ):
        return False

    source_record = inventory.get("source_inventory")
    archive_record = inventory.get("wheel_archive")
    if (
        not isinstance(source_record, dict)
        or source_record.get("path") != SOURCE_WHEEL_INVENTORY
        or source_record.get("sha256") != sha256_file(source_inventory_path)
        or not isinstance(archive_record, dict)
        or not isinstance(resolution.get("evidence"), dict)
    ):
        return False
    resolution_evidence = resolution["evidence"]
    inventory_evidence = resolution_evidence.get("python_wheel_inventory")
    archive_evidence = resolution_evidence.get("private_wheel_archive")
    archive_path = (
        resolve_evidence_file(root, archive_evidence.get("path"))
        if isinstance(archive_evidence, dict)
        else None
    )
    if (
        not isinstance(inventory_evidence, dict)
        or inventory_evidence.get("path") != WHEEL_INVENTORY
        or inventory_evidence.get("sha256") != sha256_file(inventory_path)
        or not isinstance(archive_evidence, dict)
        or archive_path is None
        or archive_record.get("path") != archive_evidence.get("path")
        or archive_record.get("sha256") != archive_evidence.get("sha256")
        or sha256_file(archive_path) != archive_evidence.get("sha256")
    ):
        return False

    source_lockfile = source_inventory.get("source_lockfile")
    lockfile_path = resolve_evidence_file(root, source_lockfile)
    if (
        lockfile_path is None
        or source_inventory.get("source_lockfile_sha256")
        != sha256_file(lockfile_path)
        or inventory.get("source_lockfile") != source_lockfile
        or inventory.get("source_lockfile_sha256")
        != source_inventory.get("source_lockfile_sha256")
    ):
        return False

    locked_packages = {}
    try:
        for line in lockfile_path.read_text(encoding="utf-8").splitlines():
            match = re.match(r"^\s*([A-Za-z0-9_.-]+)==([^\s\\]+)", line)
            if match:
                locked_packages[normalized_package_name(match.group(1))] = (
                    match.group(2)
                )
    except (OSError, UnicodeError):
        return False
    if not locked_packages:
        return False

    platforms = inventory.get("platforms")
    if not isinstance(platforms, dict) or set(platforms) != {"linux", "windows"}:
        return False
    total_assets = 0
    for platform, records in platforms.items():
        if not isinstance(records, list):
            return False
        observed_packages = {}
        for record in records:
            if not isinstance(record, dict):
                return False
            package = normalized_package_name(record.get("name"))
            version = record.get("version")
            wheel_hash = record.get("wheel_sha256")
            if (
                not package
                or not isinstance(version, str)
                or not isinstance(wheel_hash, str)
                or not SHA256_PATTERN.fullmatch(wheel_hash)
                or package in observed_packages
                or wheel_hash not in requirement_hashes(
                    lockfile_path, package, version
                )
            ):
                return False
            observed_packages[package] = version
            assets = record.get("native_assets")
            if not isinstance(assets, list):
                return False
            total_assets += len(assets)
        if observed_packages != locked_packages:
            return False
    if inventory.get("native_asset_count") != total_assets:
        return False

    try:
        from create_prl06_linux_sbom_v4 import verify_wheel_archive

        verify_wheel_archive(inventory, resolution, archive_path)
    except (KeyError, OSError, TypeError, ValueError, zipfile.BadZipFile):
        return False
    return True


def validate_python_runtime_inventory(root, components_by_platform):
    inventory_path = root / PYTHON_RUNTIME_INVENTORY
    inventory = read_json(inventory_path)
    if (
        not isinstance(inventory, dict)
        or inventory.get("schema")
        != "prl06-python-runtime-dependency-inventory-v1"
        or inventory.get("status")
        not in (
            "ARCHIVED_WHEELS_AND_LICENSE_EVIDENCE_VERIFIED; "
            "REST_DOCKER_AND_WINDOWS_CANDIDATE_BUILDS_PENDING",
            "ARCHIVED_WHEELS_AND_LICENSE_EVIDENCE_VERIFIED; "
            "WINDOWS_CANDIDATE_BUILD_VERIFIED; DOCKER_CANDIDATE_BUILD_PENDING",
            "ARCHIVED_WHEELS_AND_LICENSE_EVIDENCE_VERIFIED; "
            "WINDOWS_AND_DOCKER_CANDIDATE_BUILDS_VERIFIED",
        )
    ):
        return False

    sbom = read_json(root / LINUX_SBOM)
    metadata = sbom.get("metadata") if isinstance(sbom, dict) else None
    metadata_component = (
        metadata.get("component") if isinstance(metadata, dict) else None
    )
    metadata_properties = properties_map(
        metadata_component.get("properties")
        if isinstance(metadata_component, dict)
        else None
    )
    if (
        metadata_properties.get("python.runtime.dependency.inventory.path")
        != PYTHON_RUNTIME_INVENTORY
        or metadata_properties.get("python.runtime.dependency.inventory.sha256")
        != sha256_file(inventory_path)
    ):
        return False

    source_evidence = inventory.get("source_evidence")
    if not isinstance(source_evidence, dict):
        return False
    for key, expected_path in (
        ("wheel_inventory", WHEEL_INVENTORY),
        ("requirements_lock", None),
        ("wheel_archive", None),
        ("full_python_notices", WHEEL_NOTICES),
        ("rust_active_set", RUST_ACTIVE_SET),
        ("rust_wheel_linkage", RUST_WHEEL_LINKAGE),
    ):
        record = source_evidence.get(key)
        if not isinstance(record, dict):
            return False
        path_text = record.get("path")
        if expected_path is not None and path_text != expected_path:
            return False
        path = resolve_evidence_file(root, path_text)
        if path is None or sha256_file(path) != record.get("sha256"):
            return False

    wheel_inventory_path = resolve_evidence_file(root, WHEEL_INVENTORY)
    wheel_inventory = (
        read_json(wheel_inventory_path)
        if wheel_inventory_path is not None
        else None
    )
    lockfile_path = resolve_evidence_file(
        root, source_evidence["requirements_lock"].get("path")
    )
    if (
        not isinstance(wheel_inventory, dict)
        or wheel_inventory.get("schema")
        != "prl06-python-wheel-notice-inventory-v2"
        or wheel_inventory.get("native_asset_count")
        != inventory.get("native_asset_count")
        or source_evidence["wheel_inventory"].get("sha256")
        != sha256_file(wheel_inventory_path)
        or lockfile_path is None
        or source_evidence["requirements_lock"].get("sha256")
        != sha256_file(lockfile_path)
        or wheel_inventory.get("source_lockfile") != source_evidence[
            "requirements_lock"
        ].get("path")
        or wheel_inventory.get("source_lockfile_sha256")
        != source_evidence["requirements_lock"].get("sha256")
    ):
        return False

    expected_packages = {}
    try:
        for line in lockfile_path.read_text(encoding="utf-8").splitlines():
            match = re.match(r"^\s*([A-Za-z0-9_.-]+)==([^\s\\]+)", line)
            if match:
                expected_packages[normalized_package_name(match.group(1))] = (
                    match.group(2)
                )
    except (OSError, UnicodeError):
        return False
    packages = inventory.get("packages")
    if (
        not isinstance(packages, list)
        or len(packages) != inventory.get("package_count")
        or len(packages) != len(expected_packages)
        or set(wheel_inventory.get("platforms", {})) != {"linux", "windows"}
    ):
        return False

    inventory_packages = {}
    for package in packages:
        if not isinstance(package, dict):
            return False
        name = normalized_package_name(package.get("name"))
        version = package.get("version")
        reference = package.get("bom_ref")
        expression = package.get("license_expression")
        if (
            name not in expected_packages
            or expected_packages[name] != version
            or reference != ("numpy" if name == "numpy" else f"pypi-{name}")
            or package.get("purl") != f"pkg:pypi/{name}@{version}"
            or not isinstance(expression, str)
            or not expression.strip()
            or expression.upper() in {"NOASSERTION", "UNKNOWN", "UNSPECIFIED"}
            or name in inventory_packages
        ):
            return False
        platform_records = package.get("platforms")
        if not isinstance(platform_records, dict) or set(platform_records) != {
            "linux",
            "windows",
        }:
            return False
        for platform in ("linux", "windows"):
            source_records = wheel_inventory["platforms"].get(platform)
            if not isinstance(source_records, list):
                return False
            matches = [
                item
                for item in source_records
                if normalized_package_name(item.get("name")) == name
                and item.get("version") == version
            ]
            record = platform_records[platform]
            if (
                len(matches) != 1
                or not isinstance(record, dict)
                or record.get("wheel") != matches[0].get("wheel")
                or record.get("wheel_sha256") != matches[0].get("wheel_sha256")
                or not isinstance(record.get("native_assets"), list)
                or not isinstance(record.get("license_files"), list)
            ):
                return False
            expected_assets = {
                (asset.get("path"), asset.get("sha256"), asset.get("size_bytes"))
                for asset in matches[0].get("native_assets", [])
            }
            observed_assets = set()
            for asset in record["native_assets"]:
                if (
                    not isinstance(asset, dict)
                    or asset.get("component_ref") != reference
                    or not isinstance(asset.get("license_review"), str)
                    or not asset["license_review"]
                ):
                    return False
                observed_assets.add((
                    asset.get("path"),
                    asset.get("sha256"),
                    asset.get("size_bytes"),
                ))
            if expected_assets != observed_assets:
                return False

        linux_component = components_by_platform.get(
            "candidate_linux_sbom", {}
        ).get(reference)
        if (
            not isinstance(linux_component, dict)
            or linux_component.get("purl") != package["purl"]
            or linux_component.get("name") != package["name"]
            or linux_component.get("version") != package["version"]
            or component_hashes(linux_component).isdisjoint({
                package["platforms"]["linux"]["wheel_sha256"]
            })
            or component_license_values(linux_component) != {
                token
                for token in re.findall(
                    r"[A-Za-z0-9][A-Za-z0-9.+-]*", expression
                )
                if token.upper() not in {"AND", "OR", "WITH"}
            }
        ):
            return False

        windows_components = components_by_platform.get(
            "candidate_windows_sbom", {}
        )
        if windows_components:
            windows_component = windows_components.get(reference)
            if (
                not isinstance(windows_component, dict)
                or windows_component.get("purl") != package["purl"]
                or windows_component.get("version") != package["version"]
                or component_hashes(windows_component).isdisjoint({
                    package["platforms"]["windows"]["wheel_sha256"]
                })
            ):
                return False
        inventory_packages[name] = package

    if set(inventory_packages) != set(expected_packages):
        return False
    rust_inventory = read_json(root / RUST_ACTIVE_SET)
    rust_linkage = read_json(root / RUST_WHEEL_LINKAGE)
    pydantic = inventory_packages.get("pydantic-core")
    if (
        not isinstance(rust_inventory, dict)
        or rust_inventory.get("package") != "pydantic-core"
        or rust_inventory.get("version") != "2.33.2"
        or not isinstance(rust_inventory.get("active_crates"), list)
        or source_evidence["rust_active_set"].get("active_crate_count")
        != len(rust_inventory["active_crates"])
        or not isinstance(rust_linkage, dict)
        or rust_linkage.get("source_inventory_sha256")
        != source_evidence["rust_active_set"].get("sha256")
        or pydantic is None
        or any(
            rust_linkage.get("platforms", {}).get(platform, {}).get("wheel_sha256")
            != pydantic["platforms"][platform]["wheel_sha256"]
            for platform in ("linux", "windows")
        )
    ):
        return False
    return True


def wheel_identity(wheel_bytes):
    try:
        with zipfile.ZipFile(io.BytesIO(wheel_bytes)) as wheel:
            names = wheel.namelist()
            metadata_paths = [
                name for name in names if name.endswith(".dist-info/METADATA")
            ]
            wheel_paths = [
                name for name in names if name.endswith(".dist-info/WHEEL")
            ]
            if len(metadata_paths) != 1 or len(wheel_paths) != 1:
                return None
            metadata = BytesParser().parsebytes(wheel.read(metadata_paths[0]))
            wheel_metadata = wheel.read(wheel_paths[0]).decode("utf-8")
    except (OSError, UnicodeError, zipfile.BadZipFile, KeyError):
        return None
    tags = {
        line.partition(":")[2].strip()
        for line in wheel_metadata.splitlines()
        if line.startswith("Tag:")
    }
    return (
        normalized_package_name(metadata.get("Name")),
        metadata.get("Version"),
        tags,
    )


def dependency_component_hashes(components):
    matches = [
        component
        for component in components.values()
        if normalized_package_name(component.get("name")) == "pydantic-core"
        and component.get("version") == "2.33.2"
        and component.get("purl") == "pkg:pypi/pydantic-core@2.33.2"
    ]
    if len(matches) != 1:
        return set()
    return {
        entry.get("content")
        for entry in matches[0].get("hashes", [])
        if isinstance(entry, dict)
        and entry.get("alg") == "SHA-256"
        and isinstance(entry.get("content"), str)
        and SHA256_PATTERN.fullmatch(entry["content"])
    }


def validate_rust_inventory(
    root, candidate_commit, linux_components, windows_components
):
    inventory_path = resolve_evidence_file(root, RUST_ACTIVE_SET)
    inventory = read_json(inventory_path) if inventory_path is not None else None
    linkage = read_json(root / RUST_WHEEL_LINKAGE)
    if not isinstance(inventory, dict) or not isinstance(linkage, dict):
        return False
    if (
        inventory.get("schema") != "prl06-pydantic-core-active-rust-set-v1"
        or inventory.get("candidate_commit") != candidate_commit
        or linkage.get("schema") != "prl06-pydantic-core-wheel-linkage-v1"
        or linkage.get("candidate_commit") != candidate_commit
        or linkage.get("source_inventory") != RUST_ACTIVE_SET
        or linkage.get("source_inventory_sha256") != sha256_file(inventory_path)
    ):
        return False
    source = inventory.get("source")
    cargo_lock_sha256 = (
        source.get("cargo_lock_sha256") if isinstance(source, dict) else None
    )
    cargo_lock_inventory_path = (
        resolve_evidence_file(root, source.get("cargo_lock_inventory"))
        if isinstance(source, dict)
        else None
    )
    cargo_lock_inventory = (
        read_json(cargo_lock_inventory_path)
        if cargo_lock_inventory_path is not None
        else None
    )
    cargo_lock_root = (
        cargo_lock_inventory.get("root")
        if isinstance(cargo_lock_inventory, dict)
        else None
    )
    active_crates = inventory.get("active_crates")
    if (
        not isinstance(cargo_lock_sha256, str)
        or not SHA256_PATTERN.fullmatch(cargo_lock_sha256)
        or not isinstance(source.get("archive_sha256"), str)
        or not SHA256_PATTERN.fullmatch(source["archive_sha256"])
        or not isinstance(cargo_lock_inventory, dict)
        or cargo_lock_inventory.get("schema")
        != "prl06-pydantic-core-rust-lock-inventory-v1"
        or not isinstance(cargo_lock_root, dict)
        or cargo_lock_root.get("cargo_lock_sha256") != cargo_lock_sha256
        or cargo_lock_root.get("source_archive_sha256")
        != source["archive_sha256"]
        or cargo_lock_root.get("name") != "pydantic-core"
        or cargo_lock_root.get("version") != "2.33.2"
        or not isinstance(active_crates, list)
        or not active_crates
    ):
        return False
    for crate in active_crates:
        if not isinstance(crate, dict):
            return False
        if (
            not isinstance(crate.get("name"), str)
            or not crate["name"].strip()
            or not isinstance(crate.get("version"), str)
            or not crate["version"].strip()
            or not isinstance(crate.get("license_expression"), str)
            or not crate["license_expression"].strip()
            or crate["license_expression"].upper() in {"NOASSERTION", "UNKNOWN"}
            or not isinstance(crate.get("cargo_checksum_sha256"), str)
            or not SHA256_PATTERN.fullmatch(crate["cargo_checksum_sha256"])
            or not isinstance(crate.get("license_file_hashes"), list)
            or not crate["license_file_hashes"]
            or any(
                not isinstance(digest, str) or not SHA256_PATTERN.fullmatch(digest)
                for digest in crate["license_file_hashes"]
            )
        ):
            return False
    platforms = inventory.get("platforms")
    linkage_platforms = linkage.get("platforms")
    if not isinstance(platforms, dict) or not isinstance(linkage_platforms, dict):
        return False
    wheel_archive = linkage.get("wheel_archive")
    original_wheel_archive = inventory.get("wheel_archive")
    archive_path = (
        resolve_evidence_file(root, wheel_archive.get("path"))
        if isinstance(wheel_archive, dict)
        else None
    )
    if (
        archive_path is None
        or wheel_archive.get("filename") != archive_path.name
        or not isinstance(original_wheel_archive, dict)
        or wheel_archive.get("filename") != original_wheel_archive.get("filename")
        or wheel_archive.get("sha256") != original_wheel_archive.get("sha256")
        or not isinstance(wheel_archive.get("sha256"), str)
        or not SHA256_PATTERN.fullmatch(wheel_archive["sha256"])
        or sha256_file(archive_path) != wheel_archive["sha256"]
    ):
        return False

    wheel_inventory_path = resolve_evidence_file(root, WHEEL_INVENTORY)
    wheel_inventory = (
        read_json(wheel_inventory_path)
        if wheel_inventory_path is not None
        else None
    )
    if (
        not isinstance(wheel_inventory, dict)
        or wheel_inventory.get("schema") != "prl06-python-wheel-notice-inventory-v2"
        or wheel_inventory.get("all_wheel_hashes_match_lockfile_and_component_inventory")
        is not True
    ):
        return False
    native_asset_detection = wheel_inventory.get("native_asset_detection")
    if (
        not isinstance(native_asset_detection, dict)
        or native_asset_detection.get("complete_archive_scan") is not True
    ):
        return False
    wheel_platforms = wheel_inventory.get("platforms")
    if not isinstance(wheel_platforms, dict):
        return False
    requirements_path = resolve_evidence_file(
        root, wheel_inventory.get("source_lockfile")
    )
    if (
        requirements_path is None
        or wheel_inventory.get("source_lockfile_sha256") != sha256_file(requirements_path)
    ):
        return False

    try:
        with zipfile.ZipFile(archive_path) as archive:
            archive_members = archive.namelist()
            expected = {
                "linux": (linux_components, "manylinux"),
                "windows": (windows_components, "win_amd64"),
            }
            for platform, (components, platform_tag) in expected.items():
                record = platforms.get(platform)
                linkage_record = linkage_platforms.get(platform)
                if not isinstance(record, dict) or record.get("status") != "PASS":
                    return False
                if not isinstance(linkage_record, dict):
                    return False
                platform_source = linkage_record.get("source")
                member = record.get("wheel_archive_member")
                digest = record.get("wheel_sha256")
                if (
                    record.get("package") != "pydantic-core"
                    or record.get("version") != "2.33.2"
                    or not isinstance(record.get("license"), str)
                    or not record["license"].strip()
                    or not isinstance(digest, str)
                    or not SHA256_PATTERN.fullmatch(digest)
                    or linkage_record.get("wheel") != record.get("wheel")
                    or linkage_record.get("wheel_sha256") != digest
                    or not isinstance(member, str)
                    or member.startswith("/")
                    or ".." in member.split("/")
                    or archive_members.count(member) != 1
                    or record.get("wheel_archive_sha256") != wheel_archive["sha256"]
                    or not isinstance(platform_source, dict)
                    or platform_source.get("candidate_commit") != candidate_commit
                    or platform_source.get("wheel_inventory") != WHEEL_INVENTORY
                    or platform_source.get("wheel_archive_member") != member
                    or platform_source.get("wheel_archive_sha256")
                    != wheel_archive["sha256"]
                ):
                    return False
                inventory_platform = wheel_platforms.get(platform)
                if not isinstance(inventory_platform, list):
                    return False
                wheel_records = [
                    item
                    for item in inventory_platform
                    if isinstance(item, dict)
                    and normalized_package_name(item.get("name")) == "pydantic-core"
                    and item.get("version") == "2.33.2"
                ]
                if len(wheel_records) != 1:
                    return False
                wheel_record = wheel_records[0]
                wheel_name = record.get("wheel")
                if (
                    not isinstance(wheel_name, str)
                    or wheel_record.get("wheel") != wheel_name
                    or Path(member).name != wheel_name
                    or wheel_record.get("wheel_sha256") != digest
                    or wheel_record.get("license_expression") != record.get("license")
                    or digest not in requirement_hashes(
                        requirements_path, "pydantic-core", "2.33.2"
                    )
                ):
                    return False
                wheel_bytes = archive.read(member)
                if hashlib.sha256(wheel_bytes).hexdigest() != digest:
                    return False
                identity = wheel_identity(wheel_bytes)
                if (
                    identity is None
                    or identity[0] != "pydantic-core"
                    or identity[1] != "2.33.2"
                    or not any(
                        tag.startswith("cp313-cp313-") and platform_tag in tag
                        for tag in identity[2]
                    )
                    or digest not in dependency_component_hashes(components)
                ):
                    return False
    except (OSError, zipfile.BadZipFile, KeyError):
        return False

    return True



def validate_release_approval(root, candidate_commit):
    """La aprobación de release exige decisión del propietario y matriz 12/12."""
    approval_path = resolve_evidence_file(root, RELEASE_APPROVAL)
    approval = read_json(approval_path) if approval_path is not None else None
    if not isinstance(approval, dict):
        return False
    if (
        approval.get("schema") != "prl06-release-approval-v1"
        or approval.get("owner_decision") != "APPROVED"
        or approval.get("candidate_commit") != candidate_commit
        or not isinstance(approval.get("owner"), str)
        or not approval["owner"].strip()
    ):
        return False
    matrix_record = approval.get("gates_matrix")
    if not isinstance(matrix_record, dict):
        return False
    matrix_path = resolve_evidence_file(root, matrix_record.get("path"))
    if matrix_path is None or matrix_record.get("sha256") != sha256_file(matrix_path):
        return False
    matrix = read_json(matrix_path)
    if not isinstance(matrix, dict):
        return False
    gates = matrix.get("gates")
    if not isinstance(gates, list) or len(gates) != 12:
        return False
    if any(gate.get("status") != "PASS" for gate in gates if isinstance(gate, dict)):
        return False
    if any(not isinstance(gate, dict) for gate in gates):
        return False
    identity = matrix.get("candidate_identity")
    if not isinstance(identity, dict):
        return False
    if identity.get("candidate_commit") not in (None, candidate_commit):
        return False
    return True

def evaluate_c10(root):
    root = Path(root).resolve()
    checks = {
        "owner_authorization": validate_owner_authorization(root),
        "owner_identity_declaration": (
            (root / OWNER_DECLARATION).is_file()
            and (root / OWNER_DECLARATION).stat().st_size > 0
        ),
        "owner_review_waiver": validate_owner_review_waiver(root),
    }
    candidate_commits = set()
    component_refs = set()
    components_by_ref = {}
    components_by_platform = {}
    artifacts_by_platform = {}
    candidate_licenses_identified = True
    for name, (relative, platform, roles) in SBOMS.items():
        commit, refs, hashes, licenses_identified, components = validate_sbom(
            root, relative, platform, roles
        )
        checks[name] = commit is not None
        if commit is not None:
            candidate_commits.add(commit)
            component_refs.update(refs)
            components_by_ref.update(components)
            components_by_platform[name] = components
            artifacts_by_platform[name] = hashes
            candidate_licenses_identified = (
                candidate_licenses_identified and licenses_identified
            )
    checks["candidate_licenses_identified"] = (
        len(candidate_commits) == 1
        and candidate_licenses_identified
        and validate_python_runtime_inventory(root, components_by_platform)
    )
    checks["python_wheel_archive_inventory"] = (
        validate_wheel_archive_inventory(root)
        and validate_python_runtime_inventory(root, components_by_platform)
    )

    notices_path = resolve_evidence_file(root, NOTICES)
    try:
        notices_text = (
            notices_path.read_text(encoding="utf-8") if notices_path is not None else ""
        )
    except (OSError, UnicodeError):
        notices_text = ""
    notice_text_lower = notices_text.lower()
    candidate_commit = next(iter(candidate_commits)) if len(candidate_commits) == 1 else ""
    checks["candidate_third_party_notices"] = (
        "Status: COMPLETE" in notices_text
        and "## Component notices" in notices_text
        and "## License texts" in notices_text
        and bool(candidate_commit)
        and candidate_commit in notices_text
        and all(reference in notices_text for reference in component_refs)
        and all(
            value.lower() in notice_text_lower
            for component in components_by_ref.values()
            for value in component_license_values(component)
        )
        and bool(component_refs)
        and checks["candidate_windows_sbom"]
        and checks["candidate_docker_sbom"]
    )
    checks["pydantic_core_active_rust_set"] = (
        len(candidate_commits) == 1
        and validate_rust_inventory(
            root,
            next(iter(candidate_commits)),
            components_by_platform.get("candidate_linux_sbom", {}),
            components_by_platform.get("candidate_windows_sbom", {}),
        )
    )

    if all(checks.values()):
        status = "PASS"
    else:
        status = "BLOCKED"
    release_approved = (
        status == "PASS"
        and len(candidate_commits) == 1
        and validate_release_approval(root, next(iter(candidate_commits)))
    )
    diagnostics = {}
    for name, passed in checks.items():
        if passed:
            diagnostics[name] = {
                "category": "VERIFIED",
                "detail": "Required evidence and its linked hashes validate.",
            }
            continue

        category = "INVALID_EVIDENCE"
        detail = "Evidence exists but does not satisfy the check contract."
        if name in {
            "candidate_linux_sbom",
            "candidate_windows_sbom",
            "candidate_docker_sbom",
        }:
            relative = SBOMS[name][0]
            sbom_path = root / relative
            sbom = read_json(sbom_path)
            if not sbom_path.is_file():
                category = "EVIDENCE_ABSENT"
                detail = f"Required SBOM is absent: {relative}."
            elif isinstance(sbom, dict):
                artifact_mismatch = False
                artifact_missing = False
                for artifact in sbom.get("artifacts", []):
                    if not isinstance(artifact, dict):
                        continue
                    artifact_path = resolve_evidence_file(
                        root, artifact.get("path")
                    )
                    if artifact_path is None:
                        artifact_missing = True
                    elif (
                        isinstance(artifact.get("sha256"), str)
                        and sha256_file(artifact_path) != artifact["sha256"]
                    ):
                        artifact_mismatch = True
                if artifact_mismatch:
                    category = "HASH_MISMATCH"
                    detail = "An SBOM artifact hash does not match its file."
                elif artifact_missing:
                    category = "EVIDENCE_ABSENT"
                    detail = "One or more artifact files referenced by the SBOM are absent."
        elif name == "candidate_licenses_identified":
            runtime_path = root / PYTHON_RUNTIME_INVENTORY
            if not runtime_path.is_file():
                category = "EVIDENCE_ABSENT"
                detail = f"Python runtime inventory is absent: {PYTHON_RUNTIME_INVENTORY}."
            elif any(
                not component_license_is_identified(component)
                for component in components_by_ref.values()
            ):
                detail = "At least one represented component has an unresolved license."
            else:
                category = "COMPONENT_UNREPRESENTED"
                detail = (
                    "The Python runtime inventory and Linux component set do not "
                    "cover the same locked package identities."
                )
        elif name == "python_wheel_archive_inventory":
            archive_path = resolve_evidence_file(
                root, "prl/artifacts/private/C10_Python_Wheels.zip"
            )
            if archive_path is None:
                category = "EVIDENCE_ABSENT"
                detail = "The private archived Python wheels are unavailable."
            else:
                resolution = read_json(root / LINUX_LICENSE_RESOLUTION)
                expected = (
                    resolution.get("evidence", {})
                    .get("private_wheel_archive", {})
                    .get("sha256")
                    if isinstance(resolution, dict)
                    else None
                )
                if isinstance(expected, str) and sha256_file(archive_path) != expected:
                    category = "HASH_MISMATCH"
                    detail = "The private wheel archive hash differs from its resolution record."
                elif not (root / PYTHON_RUNTIME_INVENTORY).is_file():
                    category = "EVIDENCE_ABSENT"
                    detail = "The linked 19-package runtime/native inventory is absent."
                else:
                    category = "COMPONENT_UNREPRESENTED"
                    detail = (
                        "Wheel/native records are not fully represented by linked "
                        "Linux components."
                    )
        elif name == "candidate_third_party_notices":
            if notices_path is None:
                category = "EVIDENCE_ABSENT"
                detail = f"Candidate notice file is absent: {NOTICES}."
            else:
                absent_refs = sorted(
                    reference
                    for reference in component_refs
                    if reference not in notices_text
                )
                missing_platforms = [
                    platform
                    for platform in (
                        "candidate_windows_sbom",
                        "candidate_docker_sbom",
                    )
                    if not checks[platform]
                ]
                if absent_refs:
                    category = "COMPONENT_UNREPRESENTED"
                    detail = (
                        "Notice coverage omits component references: "
                        + ", ".join(absent_refs)
                    )
                else:
                    category = "INCOMPLETE_COVERAGE"
                    detail = (
                        "Notices are not complete; missing candidate SBOMs: "
                        + ", ".join(missing_platforms)
                        + ". The notice document must also say Status: COMPLETE "
                        "after every applicable component is covered."
                    )
        elif name == "pydantic_core_active_rust_set":
            linux_components = components_by_platform.get(
                "candidate_linux_sbom", {}
            )
            if not isinstance(read_json(root / RUST_ACTIVE_SET), dict):
                category = "EVIDENCE_ABSENT"
                detail = "The active Pydantic Core Rust inventory is absent or unreadable."
            elif not any(
                normalized_package_name(component.get("name")) == "pydantic-core"
                and component.get("purl") == "pkg:pypi/pydantic-core@2.33.2"
                for component in linux_components.values()
            ):
                category = "COMPONENT_UNREPRESENTED"
                detail = "The Linux SBOM does not represent pydantic-core 2.33.2."
            elif not checks["candidate_windows_sbom"]:
                category = "EVIDENCE_ABSENT"
                detail = (
                    "Linux wheel linkage is available, but a Windows candidate SBOM "
                    "is required to bind the Windows wheel and native extension."
                )
            else:
                category = "HASH_MISMATCH"
                detail = (
                    "The active Rust set, Cargo.lock, wheel linkage, or wheel "
                    "component hashes do not agree."
                )
        elif name == "owner_review_waiver":
            waiver_path = root / OWNER_REVIEW_WAIVER
            category = (
                "EVIDENCE_ABSENT"
                if not waiver_path.is_file()
                else "INVALID_EVIDENCE"
            )
            detail = (
                "The prospective owner waiver of mandatory independent human "
                "review is absent or invalid."
            )
        else:
            relative = {
                "owner_authorization": OWNER_AUTHORIZATION,
                "owner_identity_declaration": OWNER_DECLARATION,
            }.get(name)
            if relative and not (root / relative).is_file():
                category = "EVIDENCE_ABSENT"
                detail = f"Required evidence is absent: {relative}."
        diagnostics[name] = {"category": category, "detail": detail}

    return {
        "schema": "prl06-c10-evaluation-v4",
        "status": status,
        "commercial_release_approved": release_approved,
        "independent_human_review_requirement": "WAIVED_BY_OWNER",
        "checks": checks,
        "diagnostics": diagnostics,
        "missing": [name for name, passed in checks.items() if not passed],
        "fail_close_rule": (
            "C10 PASS requires verified CycloneDX 1.6 candidate SBOMs, "
            "artifact hashes, identified licenses and notices, active runtime "
            "inventory, owner evidence, and the recorded owner review waiver. "
            "No independent human review is required; technical and third-party "
            "rights evidence remains mandatory."
        ),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    report = evaluate_c10(args.root)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_bytes(
            (json.dumps(report, indent=2) + "\n").encode("utf-8")
        )
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
