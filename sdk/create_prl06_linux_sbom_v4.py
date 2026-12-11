import argparse
import copy
import hashlib
import io
import json
import re
import uuid
import zipfile
from pathlib import Path

from create_prl06_wheel_inventory_v2 import is_native_asset


SOURCE_SBOM = (
    "prl/evidence/third-party/"
    "PRL06_CANDIDATE_LINUX_SBOM_20261210_V2.json"
)
LICENSE_RESOLUTION = (
    "prl/evidence/third-party/"
    "PRL06_CANDIDATE_LINUX_LICENSE_RESOLUTION_20261210_V2.json"
)
RUNTIME_LINKAGE = (
    "prl/evidence/third-party/"
    "PRL06_CANDIDATE_LINUX_RUNTIME_LINKAGE_20261210.json"
)
WHEEL_INVENTORY = (
    "prl/evidence/third-party/"
    "PRL06_PYTHON_WHEEL_NOTICE_INVENTORY_20261210_V2.json"
)
WHEEL_NOTICES = (
    "prl/evidence/third-party/"
    "PRL06_PYTHON_WHEEL_NOTICES_FULL_20261210_V2.md"
)
LIBQUADMATH_NOTICE = (
    "prl/evidence/third-party/"
    "PRL06_LIBQUADMATH_NOTICE_EVIDENCE_20261210.md"
)
WHEEL_ARCHIVE = "prl/artifacts/private/C10_Python_Wheels.zip"
OUTPUT_SBOM = (
    "prl/evidence/third-party/"
    "PRL06_CANDIDATE_LINUX_SBOM_20261210_V4.json"
)
OUTPUT_SBOM_V5 = (
    "prl/evidence/third-party/"
    "PRL06_CANDIDATE_LINUX_SBOM_20261210_V5.json"
)
PYTHON_RUNTIME_INVENTORY = (
    "prl/evidence/third-party/"
    "PRL06_PYTHON_RUNTIME_DEPENDENCY_INVENTORY_20261210_V1.json"
)
RUST_ACTIVE_SET = (
    "prl/evidence/third-party/"
    "PRL06_PYDANTIC_CORE_ACTIVE_RUST_SET_20261210.json"
)
RUST_WHEEL_LINKAGE = (
    "prl/evidence/third-party/"
    "PRL06_PYDANTIC_CORE_WHEEL_LINKAGE_20261210.json"
)


def normalized_package_name(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def component_sha256(component):
    for entry in component.get("hashes", []):
        if entry.get("alg") == "SHA-256":
            return entry.get("content")
    return None


def add_or_replace_property(component, name, value):
    properties = component.setdefault("properties", [])
    for entry in properties:
        if entry.get("name") == name:
            entry["value"] = value
            return
    properties.append({"name": name, "value": value})


def apply_license_resolutions(
    sbom, resolutions, evidence_path, evidence_sha256, version=4
):
    components = {component["bom-ref"]: component for component in sbom["components"]}
    noassertion_refs = {
        component["bom-ref"]
        for component in sbom["components"]
        if any(
            license_choice.get("license", {}).get("name") == "NOASSERTION"
            for license_choice in component.get("licenses", [])
        )
    }
    resolution_refs = {entry["bom_ref"] for entry in resolutions}
    if not resolution_refs or resolution_refs != noassertion_refs:
        raise ValueError(
            "license resolutions must cover exactly the SBOM NOASSERTION components"
        )

    for entry in resolutions:
        component = components[entry["bom_ref"]]
        if (
            component.get("name") != entry["name"]
            or component.get("version") != entry["version"]
            or component_sha256(component) != entry["sha256"]
        ):
            raise ValueError(
                f"SBOM identity or artifact hash mismatch for {entry['bom_ref']}"
            )
        expression = entry["license_expression"]
        if not isinstance(expression, str) or not re.fullmatch(
            r"[A-Za-z0-9.+() -]+(?:(?:AND|OR|WITH)[A-Za-z0-9.+() -]+)*",
            expression,
        ):
            raise ValueError(f"Invalid SPDX license expression for {entry['bom_ref']}")
        component["licenses"] = [{"expression": expression}]
        add_or_replace_property(
            component,
            "license.evidence.path",
            "; ".join(entry["evidence"]),
        )
        add_or_replace_property(
            component,
            "license.evidence.status",
            "identified; independent human review waived by owner",
        )
        add_or_replace_property(
            component,
            "license.evidence.sha256",
            json.dumps(entry.get("evidence_sha256", [])),
        )
        add_or_replace_property(
            component,
            "distribution.scope",
            entry["distribution_scope"],
        )
        add_or_replace_property(
            component, "license.resolution.status", entry["status"]
        )
        if entry.get("qualification"):
            add_or_replace_property(
                component, "license.qualification", entry["qualification"]
            )
        if entry["bom_ref"] == "numpy":
            add_or_replace_property(
                component,
                "artifact.hash.status",
                "Verified from the recovered wheel archive and license-file hashes",
            )
            add_or_replace_property(
                component,
                "license.evidence",
                "PRL06_PYTHON_WHEEL_NOTICES_FULL_20261210_V2.md",
            )

    sbom["version"] = version
    serial_material = (
        f"{sbom['serialNumber']}:{evidence_sha256}"
        if version == 3
        else f"{sbom['serialNumber']}:v{version}:{evidence_sha256}"
    )
    sbom["serialNumber"] = (
        "urn:uuid:"
        + str(uuid.uuid5(
            uuid.NAMESPACE_URL,
            serial_material,
        ))
    )
    metadata_properties = sbom["metadata"]["component"].setdefault(
        "properties", []
    )
    for name, value in (
        ("license.resolution.evidence", evidence_path),
        ("license.resolution.sha256", evidence_sha256),
        (
            "c10.status",
            "BLOCKED: technical license identifiers were resolved, but complete "
            "platform clearance remains pending; independent human review was "
            "waived by the owner",
        ),
    ):
        add_or_replace_property(
            sbom["metadata"]["component"], name, value
        )
    return sbom


def verify_wheel_archive(wheel_inventory, resolution, archive_path):
    with zipfile.ZipFile(archive_path) as archive:
        wheel_hashes_by_platform = {}
        for platform, packages in wheel_inventory["platforms"].items():
            wheel_hashes_by_platform[platform] = {}
            for package in packages:
                if (
                    not isinstance(package.get("license_files"), list)
                    or not package["license_files"]
                    or not isinstance(package.get("native_assets"), list)
                ):
                    raise ValueError(
                        f"Incomplete wheel license or native inventory for "
                        f"{platform} {package.get('name')}"
                    )
                wheel_bytes = archive.read(
                    f"wheels/{platform}/{package['wheel']}"
                )
                if sha256(wheel_bytes) != package["wheel_sha256"]:
                    raise ValueError(
                        f"{platform} wheel archive hash mismatch for "
                        f"{package['name']}"
                    )
                wheel_hashes_by_platform[platform][package["name"]] = (
                    package["wheel_sha256"]
                )
                with zipfile.ZipFile(io.BytesIO(wheel_bytes)) as wheel:
                    actual_assets = {
                        path for path in wheel.namelist()
                        if is_native_asset(path)
                    }
                    recorded_assets = {
                        asset["path"] for asset in package["native_assets"]
                    }
                    if actual_assets != recorded_assets:
                        raise ValueError(
                            f"{platform} native asset inventory coverage mismatch "
                            f"for {package['name']}: "
                            f"unlisted={sorted(actual_assets - recorded_assets)}, "
                            f"not_in_wheel={sorted(recorded_assets - actual_assets)}"
                        )
                    for license_file in package["license_files"]:
                        license_bytes = wheel.read(license_file["path"])
                        if (
                            sha256(license_bytes) != license_file["sha256"]
                            or len(license_bytes) != license_file["size_bytes"]
                        ):
                            raise ValueError(
                                f"{platform} license file hash mismatch for "
                                f"{package['name']}"
                            )
                    for asset in package["native_assets"]:
                        asset_bytes = wheel.read(asset["path"])
                        if (
                            sha256(asset_bytes) != asset["sha256"]
                            or len(asset_bytes) != asset["size_bytes"]
                        ):
                            raise ValueError(
                                f"{platform} native asset hash mismatch for "
                                f"{package['name']}: {asset['path']}"
                            )

        for package in resolution["python_wheel_license_resolutions"]:
            for platform in ("linux", "windows"):
                item = next(
                    (
                        record
                        for record in wheel_inventory["platforms"][platform]
                        if record["name"] == package["name"]
                        and record["version"] == package["version"]
                    ),
                    None,
                )
                if not item:
                    raise ValueError(
                        f"Missing {platform} wheel evidence for {package['name']}"
                    )
                expected_hash = package[f"{platform}_wheel_sha256"]
                if (
                    item["wheel_sha256"] != expected_hash
                    or wheel_hashes_by_platform[platform][package["name"]]
                    != expected_hash
                ):
                    raise ValueError(
                        f"{platform} wheel inventory mismatch for {package['name']}"
                    )
                wheel_bytes = archive.read(
                    f"wheels/{platform}/{item['wheel']}"
                )
                if sha256(wheel_bytes) != expected_hash:
                    raise ValueError(
                        f"{platform} wheel archive hash mismatch for {package['name']}"
                    )
                with zipfile.ZipFile(io.BytesIO(wheel_bytes)) as wheel:
                    license_files = item["license_files"]
                    if not license_files:
                        raise ValueError(
                            f"No license files recorded for {package['name']}"
                        )
                    for license_file in license_files:
                        license_bytes = wheel.read(license_file["path"])
                        if (
                            sha256(license_bytes) != license_file["sha256"]
                            or len(license_bytes) != license_file["size_bytes"]
                        ):
                            raise ValueError(
                                f"License file hash mismatch for {package['name']}"
                            )
                if (
                    package["license_file_sha256_by_platform"][platform]
                    not in {record["sha256"] for record in item["license_files"]}
                ):
                    raise ValueError(
                        f"Resolved license file is not in the {platform} inventory "
                        f"for {package['name']}"
                    )
                if package["name"] == "numpy":
                    sbom_numpy = next(
                        entry
                        for entry in resolution["sbom_noassertion_resolutions"]
                        if entry["bom_ref"] == "numpy"
                    )
                    if package["license_expression"] != sbom_numpy["license_expression"]:
                        raise ValueError("NumPy license expressions do not match")
                if package["name"] == "numpy" and platform == "linux":
                    sbom_numpy = next(
                        entry
                        for entry in resolution["sbom_noassertion_resolutions"]
                        if entry["bom_ref"] == "numpy"
                    )
                    if sbom_numpy["sha256"] != item["wheel_sha256"]:
                        raise ValueError(
                            "NumPy wheel hash does not match the candidate SBOM"
                        )


def verify_runtime_resolutions(runtime_linkage, resolutions):
    observed = {}
    for entry in runtime_linkage["runtime_files"]:
        name = entry["name"]
        if name == "libc.so.6 and libm.so.6":
            for library, digest in entry["sha256"].items():
                observed[library] = (entry["version"], digest)
        else:
            observed[name] = (entry["version"], entry["sha256"])
    by_name = {entry["name"]: entry for entry in resolutions}
    for name, ref in (
        ("libgomp.so.1", "libgomp"),
        ("libstdc++.so.6", "libstdcxx"),
        ("libgcc_s.so.1", "libgcc-s"),
        ("libc.so.6", "libc"),
        ("libm.so.6", "libm"),
    ):
        entry = by_name[name]
        if observed.get(name) != (entry["version"], entry["sha256"]):
            raise ValueError(f"Runtime package evidence mismatch for {ref}")


def verify_source_evidence(root, resolution):
    evidence = resolution["evidence"]
    expected_files = (
        (SOURCE_SBOM, resolution["candidate"]["source_sbom"]["sha256"]),
        (RUNTIME_LINKAGE, evidence["runtime_linkage"]["sha256"]),
        (WHEEL_INVENTORY, evidence["python_wheel_inventory"]["sha256"]),
        (WHEEL_NOTICES, evidence["python_wheel_full_notices"]["sha256"]),
        (
            LIBQUADMATH_NOTICE,
            evidence["numpy_libquadmath_notice"]["sha256"],
        ),
        (WHEEL_ARCHIVE, evidence["private_wheel_archive"]["sha256"]),
    )
    for relative, expected_hash in expected_files:
        path = root / relative
        if not path.is_file() or sha256_file(path) != expected_hash:
            raise ValueError(f"Source evidence hash mismatch: {relative}")
    if evidence["private_wheel_archive"]["path"] != WHEEL_ARCHIVE:
        raise ValueError("Unexpected private wheel archive path")
    if resolution["candidate"]["source_sbom"]["path"] != SOURCE_SBOM:
        raise ValueError("Unexpected source SBOM path")
    if evidence["runtime_linkage"]["path"] != RUNTIME_LINKAGE:
        raise ValueError("Unexpected runtime linkage evidence path")
    if evidence["python_wheel_inventory"]["path"] != WHEEL_INVENTORY:
        raise ValueError("Unexpected Python wheel inventory path")
    if evidence["python_wheel_full_notices"]["path"] != WHEEL_NOTICES:
        raise ValueError("Unexpected Python wheel notice report path")
    if evidence["numpy_libquadmath_notice"]["path"] != LIBQUADMATH_NOTICE:
        raise ValueError("Unexpected libquadmath notice evidence path")


def add_numpy_native_assets(sbom, wheel_inventory, resolution):
    numpy_records = [
        record
        for record in wheel_inventory["platforms"].get("linux", [])
        if record.get("name") == "numpy" and record.get("version") == "2.3.5"
    ]
    if len(numpy_records) != 1:
        raise ValueError("Expected one Linux NumPy 2.3.5 wheel record")

    numpy_record = numpy_records[0]
    archive_record = wheel_inventory["wheel_archive"]
    native_resolutions = {
        entry["asset_path"]: entry
        for entry in resolution["numpy_bundled_native_asset_licenses"]
    }
    bundled_paths = {
        asset["path"]
        for asset in numpy_record["native_assets"]
        if asset["path"].startswith("numpy.libs/")
        and "openblas" not in asset["path"].rsplit("/", 1)[-1].lower()
    }
    if set(native_resolutions) != bundled_paths:
        raise ValueError(
            "NumPy bundled native asset resolutions do not exactly match "
            "the Linux wheel inventory"
        )
    components = {component["bom-ref"]: component for component in sbom["components"]}
    dependency = next(
        (item for item in sbom["dependencies"] if item.get("ref") == "numpy"),
        None,
    )
    if dependency is None:
        raise ValueError("Candidate SBOM is missing the NumPy dependency graph")
    dependency_refs = set(dependency.get("dependsOn", []))

    for asset in numpy_record["native_assets"]:
        path = asset["path"]
        if not path.startswith("numpy.libs/"):
            continue
        basename = path.rsplit("/", 1)[-1]
        if "openblas" in basename.lower():
            component = components.get("numpy-openblas")
            if component is None or component_sha256(component) != asset["sha256"]:
                raise ValueError("NumPy OpenBLAS component does not match wheel bytes")
            dependency_refs.add("numpy-openblas")
            continue

        resolution_entry = native_resolutions.get(path)
        if (
            resolution_entry is None
            or resolution_entry.get("asset_sha256") != asset["sha256"]
        ):
            raise ValueError(f"Missing license resolution for NumPy asset {path}")
        ref = resolution_entry["bom_ref"]
        component = {
            "type": "library",
            "bom-ref": ref,
            "name": resolution_entry["name"],
            "version": "bundled in NumPy 2.3.5 wheel",
            "licenses": [{
                "expression": resolution_entry["license_expression"],
            }],
            "hashes": [{
                "alg": "SHA-256",
                "content": asset["sha256"],
            }],
            "properties": [
                {"name": "wheel.path", "value": path},
                {"name": "wheel.sha256", "value": numpy_record["wheel_sha256"]},
                {"name": "wheel.archive.path", "value": archive_record["path"]},
                {"name": "wheel.archive.sha256", "value": archive_record["sha256"]},
                {
                    "name": "license.evidence.path",
                    "value": "; ".join(resolution_entry["evidence"]),
                },
                {
                    "name": "license.evidence.sha256",
                    "value": json.dumps(resolution_entry["evidence_sha256"]),
                },
                {
                    "name": "license.evidence.status",
                    "value": "identified; independent human review waived by owner",
                },
                {
                    "name": "distribution.scope",
                    "value": "Bundled in the locked Linux NumPy wheel",
                },
                {
                    "name": "license.qualification",
                    "value": resolution_entry["qualification"],
                },
            ],
        }
        if ref in components:
            raise ValueError(f"Duplicate SBOM component reference: {ref}")
        sbom["components"].append(component)
        components[ref] = component
        dependency_refs.add(ref)

    dependency["dependsOn"] = sorted(dependency_refs)


def create_candidate_sbom(root):
    source_path = root / SOURCE_SBOM
    resolution_path = root / LICENSE_RESOLUTION
    resolution = read_json(resolution_path)
    verify_source_evidence(root, resolution)

    source_sbom = read_json(source_path)
    runtime_linkage = read_json(root / RUNTIME_LINKAGE)
    wheel_inventory = read_json(root / WHEEL_INVENTORY)
    if (
        runtime_linkage["candidate_build_commit"]
        != resolution["candidate"]["build_commit"]
    ):
        raise ValueError("Candidate build commit mismatch in runtime evidence")
    if wheel_inventory.get("schema") != "prl06-python-wheel-notice-inventory-v2":
        raise ValueError("Expected a complete Python wheel inventory v2")
    inventory_platforms = wheel_inventory.get("platforms")
    if (
        not isinstance(inventory_platforms, dict)
        or any(
            not isinstance(packages, list)
            or any(not isinstance(package, dict) for package in packages)
            for packages in inventory_platforms.values()
        )
    ):
        raise ValueError("Invalid Python wheel inventory platforms")
    native_asset_detection = wheel_inventory.get("native_asset_detection")
    if (
        not isinstance(native_asset_detection, dict)
        or native_asset_detection.get("complete_archive_scan") is not True
        or wheel_inventory.get("native_asset_count")
        != sum(
            len(package.get("native_assets", []))
            for packages in inventory_platforms.values()
            for package in packages
        )
    ):
        raise ValueError("Python wheel native asset scan is incomplete")
    archive_record = wheel_inventory.get("wheel_archive")
    if (
        not isinstance(archive_record, dict)
        or archive_record.get("path") != WHEEL_ARCHIVE
        or archive_record.get("sha256")
        != resolution["evidence"]["private_wheel_archive"]["sha256"]
    ):
        raise ValueError("Wheel inventory archive linkage does not match resolution")
    if not wheel_inventory["all_wheel_hashes_match_lockfile_and_component_inventory"]:
        raise ValueError("Python wheel inventory is not lockfile-verified")
    verify_runtime_resolutions(
        runtime_linkage, resolution["sbom_noassertion_resolutions"]
    )

    for artifact in source_sbom.get("artifacts", []):
        path = (root / artifact["path"]).resolve()
        if not path.is_relative_to(root.resolve()) or not path.is_file():
            raise ValueError(f"Candidate artifact is missing or out of scope: {path}")
        if sha256_file(path) != artifact["sha256"]:
            raise ValueError(f"Candidate artifact hash mismatch: {artifact['path']}")

    verify_wheel_archive(
        wheel_inventory, resolution, root / WHEEL_ARCHIVE
    )
    sbom = apply_license_resolutions(
        copy.deepcopy(source_sbom),
        resolution["sbom_noassertion_resolutions"],
        LICENSE_RESOLUTION,
        sha256_file(resolution_path),
    )
    add_numpy_native_assets(sbom, wheel_inventory, resolution)
    remaining = [
        component["bom-ref"]
        for component in sbom["components"]
        if any(
            license_choice.get("license", {}).get("name") == "NOASSERTION"
            for license_choice in component.get("licenses", [])
        )
    ]
    if remaining:
        raise ValueError(f"Unresolved SBOM licenses remain: {remaining}")
    return sbom


def create_python_runtime_inventory(root, wheel_inventory=None, resolution=None):
    root = Path(root).resolve()
    wheel_inventory = wheel_inventory or read_json(root / WHEEL_INVENTORY)
    resolution = resolution or read_json(root / LICENSE_RESOLUTION)
    inventory_path = root / WHEEL_INVENTORY
    lockfile_path = root / wheel_inventory["source_lockfile"]
    if (
        wheel_inventory.get("schema") != "prl06-python-wheel-notice-inventory-v2"
        or wheel_inventory.get(
            "all_wheel_hashes_match_lockfile_and_component_inventory"
        ) is not True
        or sha256_file(inventory_path)
        != resolution["evidence"]["python_wheel_inventory"]["sha256"]
        or sha256_file(lockfile_path)
        != wheel_inventory.get("source_lockfile_sha256")
    ):
        raise ValueError("Python runtime inventory evidence is not hash-verified")

    locked_packages = {}
    locked_hashes = {}
    current_name = None
    current_version = None
    requirement_pattern = re.compile(r"^\s*([A-Za-z0-9_.-]+)==([^\s\\]+)")
    for line in lockfile_path.read_text(encoding="utf-8").splitlines():
        match = requirement_pattern.match(line)
        if match:
            current_name = normalized_package_name(match.group(1))
            current_version = match.group(2)
            locked_packages[current_name] = current_version
            locked_hashes.setdefault((current_name, current_version), set())
        if current_name and current_version:
            locked_hashes[(current_name, current_version)].update(
                re.findall(r"--hash=sha256:([0-9a-f]{64})", line)
            )
    platforms = wheel_inventory.get("platforms")
    if (
        set(platforms or {}) != {"linux", "windows"}
        or not locked_packages
        or wheel_inventory.get("native_asset_count")
        != sum(
            len(package.get("native_assets", []))
            for packages in platforms.values()
            for package in packages
        )
    ):
        raise ValueError("Python runtime wheel inventory has incomplete platforms")

    resolved_licenses = {
        (normalized_package_name(item["name"]), item["version"]):
        item["license_expression"]
        for item in resolution.get("python_wheel_license_resolutions", [])
    }
    resolved_licenses.update({
        (normalized_package_name(item["name"]), item["version"]):
        item["license_expression"]
        for item in resolution.get("sbom_noassertion_resolutions", [])
        if item.get("bom_ref") == "numpy"
    })
    packages_by_platform = {}
    for platform, records in platforms.items():
        observed = {}
        for record in records:
            name = normalized_package_name(record.get("name"))
            version = record.get("version")
            wheel_hash = record.get("wheel_sha256")
            if (
                not name
                or not isinstance(version, str)
                or not isinstance(wheel_hash, str)
                or not re.fullmatch(r"[0-9a-f]{64}", wheel_hash)
                or name in observed
                or wheel_hash not in locked_hashes.get((name, version), set())
            ):
                raise ValueError(f"Invalid {platform} Python wheel record")
            observed[name] = version
        if observed != locked_packages:
            raise ValueError(
                f"{platform} wheel inventory does not exactly cover the lockfile"
            )
        packages_by_platform[platform] = {
            normalized_package_name(record["name"]): record for record in records
        }

    packages = []
    for name in sorted(locked_packages):
        version = locked_packages[name]
        platform_records = {}
        reference = "numpy" if name == "numpy" else f"pypi-{name}"
        licenses = []
        for platform in ("linux", "windows"):
            record = packages_by_platform[platform][name]
            expression = resolved_licenses.get(
                (name, version),
                record.get("license_expression") or record.get("license"),
            )
            if (
                not isinstance(expression, str)
                or not expression.strip()
                or expression.upper() in {"NOASSERTION", "UNKNOWN", "UNSPECIFIED"}
            ):
                raise ValueError(f"Unresolved wheel license for {name} {version}")
            if licenses and expression != licenses[0]:
                raise ValueError(
                    f"Platform wheel license expressions differ for {name} {version}"
                )
            licenses.append(expression)
            platform_records[platform] = {
                "wheel": record["wheel"],
                "wheel_sha256": record["wheel_sha256"],
                "native_assets": [
                    {
                        "path": asset["path"],
                        "sha256": asset["sha256"],
                        "size_bytes": asset["size_bytes"],
                        "component_ref": reference,
                        "license_scope": (
                            "separately-identified-runtime"
                            if asset["path"].endswith("msvcp140-a4c2229bdc2a2a630acdc095b4d86008.dll")
                            else "covered-by-wheel-license-evidence"
                        ),
                        "license_review": (
                            "PENDING_SEPARATE_MSVC_RUNTIME_REVIEW"
                            if asset["path"].endswith("msvcp140-a4c2229bdc2a2a630acdc095b4d86008.dll")
                            else "IDENTIFIED_TECHNICAL_EVIDENCE_REVIEW_PENDING"
                        ),
                    }
                    for asset in record.get("native_assets", [])
                ],
                "license_files": [
                    {
                        "path": item["path"],
                        "sha256": item["sha256"],
                        "size_bytes": item["size_bytes"],
                    }
                    for item in record.get("license_files", [])
                ],
            }
        targets = ["REST_API"]
        if name == "numpy":
            targets.append("PRDU_PYTHON_WHEEL")
        packages.append({
            "bom_ref": reference,
            "name": name,
            "version": version,
            "purl": f"pkg:pypi/{name}@{version}",
            "license_expression": licenses[0],
            "distribution_targets": targets,
            "candidate_status": (
                "LOCKED_AND_ARCHIVE_VERIFIED; REST_API_DOCKER_ARTIFACT_PENDING"
            ),
            "platforms": platform_records,
        })

    expected_count = len(locked_packages)
    if expected_count != 19 or len(packages) != expected_count:
        raise ValueError(
            f"Expected 19 locked Python packages, found {expected_count}"
        )
    native_asset_count = sum(
        len(package["platforms"][platform]["native_assets"])
        for package in packages
        for platform in ("linux", "windows")
    )
    if native_asset_count != wheel_inventory["native_asset_count"]:
        raise ValueError("Python native assets are not completely represented")

    rust_inventory_path = root / RUST_ACTIVE_SET
    rust_linkage_path = root / RUST_WHEEL_LINKAGE
    rust_inventory = read_json(rust_inventory_path)
    rust_linkage = read_json(rust_linkage_path)
    if (
        rust_inventory.get("package") != "pydantic-core"
        or rust_inventory.get("version") != "2.33.2"
        or rust_linkage.get("source_inventory_sha256")
        != sha256_file(rust_inventory_path)
    ):
        raise ValueError("Pydantic Core Rust evidence is not linked to its inventory")

    return {
        "schema": "prl06-python-runtime-dependency-inventory-v1",
        "record_id": "PRL06-PYTHON-RUNTIME-DEPENDENCIES-2026-12-10-V1",
        "candidate": {
            "build_commit": resolution["candidate"]["build_commit"],
            "packaging_commit": resolution["candidate"]["packaging_commit"],
            "platforms": ["Linux x86_64", "Windows x86_64"],
        },
        "status": (
            "ARCHIVED_WHEELS_AND_LICENSE_EVIDENCE_VERIFIED; "
            "REST_DOCKER_AND_WINDOWS_CANDIDATE_BUILDS_PENDING"
        ),
        "source_evidence": {
            "wheel_inventory": {
                "path": WHEEL_INVENTORY,
                "sha256": sha256_file(inventory_path),
            },
            "requirements_lock": {
                "path": wheel_inventory["source_lockfile"],
                "sha256": sha256_file(lockfile_path),
            },
            "wheel_archive": {
                "path": WHEEL_ARCHIVE,
                "sha256": sha256_file(root / WHEEL_ARCHIVE),
            },
            "full_python_notices": {
                "path": WHEEL_NOTICES,
                "sha256": sha256_file(root / WHEEL_NOTICES),
            },
            "rust_active_set": {
                "path": RUST_ACTIVE_SET,
                "sha256": sha256_file(rust_inventory_path),
                "active_crate_count": len(rust_inventory.get("active_crates", [])),
                "cargo_lock_sha256": rust_inventory.get("source", {}).get(
                    "cargo_lock_sha256"
                ),
            },
            "rust_wheel_linkage": {
                "path": RUST_WHEEL_LINKAGE,
                "sha256": sha256_file(rust_linkage_path),
            },
        },
        "package_count": len(packages),
        "native_asset_count": native_asset_count,
        "packages": packages,
        "applicability_gaps": [
            "Windows candidate SBOM and native distribution artifact are not built.",
            "Docker/REST image is not built; this inventory does not assert shipment.",
            "The bundled Windows MSVC runtime DLL needs separate redistribution notice review.",
            "Independent human review was waived by the owner; license "
            "compatibility remains undetermined.",
        ],
    }


def add_python_runtime_components(sbom, runtime_inventory, inventory_path, inventory_sha):
    components = {component["bom-ref"]: component for component in sbom["components"]}
    dependency_sets = {
        item.get("ref"): item for item in sbom.get("dependencies", [])
    }
    runtime_root_ref = "prdu-rest-api-runtime-lock"
    if runtime_root_ref in components:
        raise ValueError("REST runtime dependency root already exists")

    lock = runtime_inventory["source_evidence"]["requirements_lock"]
    sbom["components"].append({
        "type": "application",
        "bom-ref": runtime_root_ref,
        "name": "PRDU NTT REST API runtime dependency set",
        "version": runtime_inventory["candidate"]["build_commit"][:7],
        "licenses": [{"expression": "LicenseRef-PRDU-Owner-Held"}],
        "hashes": [{"alg": "SHA-256", "content": lock["sha256"]}],
        "properties": [
            {"name": "requirements.lock.path", "value": lock["path"]},
            {"name": "requirements.lock.sha256", "value": lock["sha256"]},
            {
                "name": "distribution.status",
                "value": "LOCKED_DEPENDENCIES_ONLY; REST_API_AND_DOCKER_NOT_BUILT",
            },
        ],
    })
    runtime_dependencies = []
    linux_packages = {
        item["bom_ref"]: item for item in runtime_inventory["packages"]
    }
    for reference, package in linux_packages.items():
        platform = package["platforms"]["linux"]
        component = components.get(reference)
        if component is None:
            component = {
                "type": "library",
                "bom-ref": reference,
                "name": package["name"],
                "version": package["version"],
                "purl": package["purl"],
                "licenses": [{"expression": package["license_expression"]}],
                "hashes": [{
                    "alg": "SHA-256",
                    "content": platform["wheel_sha256"],
                }],
                "properties": [],
            }
            sbom["components"].append(component)
            components[reference] = component
        elif (
            component.get("purl") != package["purl"]
            or component_sha256(component) != platform["wheel_sha256"]
        ):
            raise ValueError(
                f"Existing SBOM component does not match {package['name']} wheel"
            )
        add_or_replace_property(
            component, "wheel.platform", "Linux x86_64"
        )
        add_or_replace_property(
            component, "wheel.filename", platform["wheel"]
        )
        add_or_replace_property(
            component, "wheel.archive.path", WHEEL_ARCHIVE
        )
        add_or_replace_property(
            component,
            "wheel.archive.sha256",
            runtime_inventory["source_evidence"]["wheel_archive"]["sha256"],
        )
        add_or_replace_property(
            component, "wheel.inventory.path", WHEEL_INVENTORY
        )
        add_or_replace_property(
            component, "wheel.inventory.sha256", inventory_sha,
        )
        add_or_replace_property(
            component,
            "wheel.native.assets.linux",
            json.dumps(platform["native_assets"], sort_keys=True),
        )
        add_or_replace_property(
            component,
            "wheel.native.assets.windows",
            json.dumps(
                package["platforms"]["windows"]["native_assets"],
                sort_keys=True,
            ),
        )
        add_or_replace_property(
            component,
            "distribution.targets",
            ",".join(package["distribution_targets"]),
        )
        add_or_replace_property(
            component,
            "distribution.status",
            package["candidate_status"],
        )
        add_or_replace_property(
            component,
            "license.evidence.path",
            WHEEL_NOTICES,
        )
        add_or_replace_property(
            component,
            "license.evidence.sha256",
            runtime_inventory["source_evidence"]["full_python_notices"]["sha256"],
        )
        runtime_dependencies.append(reference)

        if package["name"] == "pydantic-core":
            rust = runtime_inventory["source_evidence"]
            for key, value in (
                ("rust.active.set.path", rust["rust_active_set"]["path"]),
                ("rust.active.set.sha256", rust["rust_active_set"]["sha256"]),
                ("rust.active.crate.count", str(rust["rust_active_set"]["active_crate_count"])),
                ("rust.cargo.lock.sha256", rust["rust_active_set"]["cargo_lock_sha256"]),
                ("rust.wheel.linkage.path", rust["rust_wheel_linkage"]["path"]),
                ("rust.wheel.linkage.sha256", rust["rust_wheel_linkage"]["sha256"]),
            ):
                add_or_replace_property(component, key, value)

    dependency_sets.setdefault(
        runtime_root_ref,
        {"ref": runtime_root_ref, "dependsOn": []},
    )["dependsOn"] = sorted(runtime_dependencies)
    sbom["dependencies"] = sorted(
        dependency_sets.values(), key=lambda item: item.get("ref", "")
    )

    metadata_properties = sbom["metadata"]["component"].setdefault(
        "properties", []
    )
    add_or_replace_property(
        sbom["metadata"]["component"],
        "python.runtime.dependency.inventory.path",
        inventory_path,
    )
    add_or_replace_property(
        sbom["metadata"]["component"],
        "python.runtime.dependency.inventory.sha256",
        inventory_sha,
    )
    add_or_replace_property(
        sbom["metadata"]["component"],
        "candidate.distribution.scopes",
        "Python wheel; C/C++ SDK; REST API runtime lock (not built)",
    )
    if not metadata_properties:
        raise ValueError("SBOM metadata component properties are missing")


def create_candidate_sbom_v5(root):
    root = Path(root).resolve()
    sbom = create_candidate_sbom(root)
    source_sbom_path = root / OUTPUT_SBOM
    if (
        not source_sbom_path.is_file()
        or read_json(source_sbom_path) != sbom
    ):
        raise ValueError("The committed Linux SBOM V4 does not match its generator")

    wheel_inventory = read_json(root / WHEEL_INVENTORY)
    resolution = read_json(root / LICENSE_RESOLUTION)
    runtime_inventory = create_python_runtime_inventory(
        root, wheel_inventory, resolution
    )
    inventory_output = root / PYTHON_RUNTIME_INVENTORY
    inventory_output.parent.mkdir(parents=True, exist_ok=True)
    inventory_output.write_bytes(
        (
            json.dumps(runtime_inventory, indent=2, ensure_ascii=False) + "\n"
        ).encode("utf-8")
    )
    inventory_sha = sha256_file(inventory_output)
    add_python_runtime_components(
        sbom,
        runtime_inventory,
        PYTHON_RUNTIME_INVENTORY,
        inventory_sha,
    )
    sbom["version"] = 5
    sbom["serialNumber"] = (
        "urn:uuid:"
        + str(uuid.uuid5(
            uuid.NAMESPACE_URL,
            f"{sbom['serialNumber']}:v5:{inventory_sha}",
        ))
    )
    return sbom


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--evidence-root", type=Path, required=True)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--version", choices=("4", "5"), default="4")
    args = parser.parse_args()
    root = args.evidence_root.resolve()
    default_output = OUTPUT_SBOM if args.version == "4" else OUTPUT_SBOM_V5
    output = args.out or root / default_output
    sbom = (
        create_candidate_sbom(root)
        if args.version == "4"
        else create_candidate_sbom_v5(root)
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(
        (json.dumps(sbom, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    )
    print(f"Wrote {output} ({len(sbom['components'])} components)")


if __name__ == "__main__":
    main()
