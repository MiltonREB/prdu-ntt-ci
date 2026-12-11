import copy
import json
import hashlib
import io
import os
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path


REPOSITORY = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPOSITORY / "sdk"))

from create_distribution_sbom import parse_debian_packages, parse_vendor_list
from create_prl06_libquadmath_notice import create_notice
from create_prl06_linux_sbom_v4 import (
    add_numpy_native_assets,
    add_python_runtime_components,
    apply_license_resolutions,
    verify_wheel_archive,
)
from create_prl06_wheel_inventory_v2 import create_inventory
from create_wheel_notices import create_notices
from evaluate_c10 import (
    DOCKER_SBOM,
    LINUX_LICENSE_RESOLUTION,
    LINUX_SBOM,
    NOTICES,
    OWNER_AUTHORIZATION,
    OWNER_DECLARATION,
    OWNER_REVIEW_WAIVER,
    PYTHON_RUNTIME_INVENTORY,
    RUST_ACTIVE_SET,
    RUST_LOCK_INVENTORY,
    RUST_WHEEL_LINKAGE,
    SOURCE_WHEEL_INVENTORY,
    WHEEL_INVENTORY,
    WHEEL_NOTICES,
    WINDOWS_SBOM,
    component_license_is_identified,
    component_license_values,
    evaluate_c10,
)


class PRL06ReportTests(unittest.TestCase):
    def write_json(self, path, value):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")

    def make_c10_evidence(self, root):
        commit = "a" * 40
        root.joinpath(OWNER_DECLARATION).parent.mkdir(parents=True, exist_ok=True)
        root.joinpath(OWNER_DECLARATION).write_text(
            "Owner identity declaration\n", encoding="utf-8"
        )
        self.write_json(root / OWNER_AUTHORIZATION, {
            "effect": {
                "prior_owner_imposed_commercial_prohibition": "REVOKED",
                "commercial_exploitation": "AUTHORIZED_WITHIN_RIGHTS_HELD",
            },
            "commercial_release_approved": False,
        })

        wheel_names = {
            "linux": (
                "pydantic_core-2.33.2-cp313-cp313-manylinux_2_17_x86_64."
                "manylinux2014_x86_64.whl"
            ),
            "windows": "pydantic_core-2.33.2-cp313-cp313-win_amd64.whl",
        }
        wheel_members = {
            "linux": f"wheels/linux/{wheel_names['linux']}",
            "windows": f"wheels/windows/{wheel_names['windows']}",
        }
        wheel_tags = {
            "linux": (
                "cp313-cp313-manylinux_2_17_x86_64.manylinux2014_x86_64"
            ),
            "windows": "cp313-cp313-win_amd64",
        }
        wheel_bytes = {}
        wheel_hashes = {}
        license_hashes = {}
        native_asset_records = {}
        for platform_key in ("linux", "windows"):
            wheel_buffer = io.BytesIO()
            license_bytes = b"MIT License\n"
            native_asset_path = "pydantic_core/libnative.so.5.0.0"
            native_asset_bytes = b"native test asset"
            with zipfile.ZipFile(wheel_buffer, "w") as wheel:
                wheel.writestr(
                    "pydantic_core-2.33.2.dist-info/METADATA",
                    "Metadata-Version: 2.1\nName: pydantic_core\nVersion: 2.33.2\n",
                )
                wheel.writestr(
                    "pydantic_core-2.33.2.dist-info/WHEEL",
                    "Wheel-Version: 1.0\n"
                    "Root-Is-Purelib: false\n"
                    f"Tag: {wheel_tags[platform_key]}\n",
                )
                wheel.writestr(
                    "pydantic_core-2.33.2.dist-info/licenses/LICENSE",
                    license_bytes,
                )
                if platform_key == "linux":
                    wheel.writestr(native_asset_path, native_asset_bytes)
            wheel_bytes[platform_key] = wheel_buffer.getvalue()
            wheel_hashes[platform_key] = hashlib.sha256(
                wheel_bytes[platform_key]
            ).hexdigest()
            license_hashes[platform_key] = hashlib.sha256(
                license_bytes
            ).hexdigest()
            native_asset_records[platform_key] = (
                [{
                    "path": native_asset_path,
                    "sha256": hashlib.sha256(native_asset_bytes).hexdigest(),
                    "size_bytes": len(native_asset_bytes),
                }]
                if platform_key == "linux"
                else []
            )

        archive_path = root / "prl" / "artifacts" / "private" / "C10_Python_Wheels.zip"
        archive_path.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(archive_path, "w") as archive:
            for platform_key in ("linux", "windows"):
                archive.writestr(
                    wheel_members[platform_key], wheel_bytes[platform_key]
                )
        archive_hash = hashlib.sha256(archive_path.read_bytes()).hexdigest()

        requirements_path = root / "sdk" / "python" / "requirements-api.txt"
        requirements_path.parent.mkdir(parents=True, exist_ok=True)
        requirements_path.write_text(
            "pydantic-core==2.33.2 \\\n"
            f"    --hash=sha256:{wheel_hashes['linux']} \\\n"
            f"    --hash=sha256:{wheel_hashes['windows']}\n",
            encoding="utf-8",
        )
        requirements_hash = hashlib.sha256(requirements_path.read_bytes()).hexdigest()
        source_inventory = {
            "schema": "prl06-python-wheel-notice-inventory-v1",
            "record_id": "test-inventory-source",
            "all_wheel_hashes_match_lockfile_and_component_inventory": True,
            "source_lockfile": "sdk/python/requirements-api.txt",
            "source_lockfile_sha256": requirements_hash,
            "platforms": {
                platform_key: [{
                    "name": "pydantic-core",
                    "version": "2.33.2",
                    "wheel": wheel_names[platform_key],
                    "wheel_sha256": wheel_hashes[platform_key],
                    "license_expression": "MIT",
                    "license_files": [{
                        "path": "pydantic_core-2.33.2.dist-info/licenses/LICENSE",
                        "sha256": license_hashes[platform_key],
                        "size_bytes": len(b"MIT License\n"),
                    }],
                    "native_assets": native_asset_records[platform_key],
                }]
                for platform_key in ("linux", "windows")
            },
        }
        source_inventory_path = root / SOURCE_WHEEL_INVENTORY
        self.write_json(source_inventory_path, source_inventory)
        inventory = copy.deepcopy(source_inventory)
        inventory["schema"] = "prl06-python-wheel-notice-inventory-v2"
        inventory["record_id"] = "test-inventory-v2"
        inventory["source_inventory"] = {
            "path": SOURCE_WHEEL_INVENTORY,
            "sha256": hashlib.sha256(source_inventory_path.read_bytes()).hexdigest(),
        }
        inventory["wheel_archive"] = {
            "path": archive_path.relative_to(root).as_posix(),
            "sha256": archive_hash,
        }
        inventory["native_asset_detection"] = {
            "matched_names": [".dll", ".dylib", ".pyd", ".so", ".so.*"],
            "complete_archive_scan": True,
        }
        inventory["native_asset_count"] = sum(
            len(items[0]["native_assets"])
            for items in inventory["platforms"].values()
        )
        self.write_json(root / WHEEL_INVENTORY, inventory)
        self.write_json(root / LINUX_LICENSE_RESOLUTION, {
            "schema": "prl06-candidate-linux-license-resolution-v2",
            "evidence": {
                "python_wheel_inventory": {
                    "path": WHEEL_INVENTORY,
                    "sha256": hashlib.sha256(
                        (root / WHEEL_INVENTORY).read_bytes()
                    ).hexdigest(),
                },
                "private_wheel_archive": {
                    "path": archive_path.relative_to(root).as_posix(),
                    "sha256": archive_hash,
                },
            },
            "python_wheel_license_resolutions": [{
                "name": "pydantic-core",
                "version": "2.33.2",
                "license_expression": "MIT",
                "linux_wheel_sha256": wheel_hashes["linux"],
                "windows_wheel_sha256": wheel_hashes["windows"],
                "license_file_sha256_by_platform": license_hashes,
            }],
            "sbom_noassertion_resolutions": [],
        })

        cargo_lock_hash = "b" * 64
        source_archive_hash = "e" * 64
        self.write_json(root / RUST_LOCK_INVENTORY, {
            "schema": "prl06-pydantic-core-rust-lock-inventory-v1",
            "root": {
                "name": "pydantic-core",
                "version": "2.33.2",
                "cargo_lock_sha256": cargo_lock_hash,
                "source_archive_sha256": source_archive_hash,
            },
        })

        all_hashes = set()
        all_refs = set()
        for relative, platform, roles in (
            (LINUX_SBOM, "Linux x86_64", ("wheel", "cpp_sdk")),
            (WINDOWS_SBOM, "Windows x86_64", ("wheel", "cpp_sdk")),
            (DOCKER_SBOM, "Docker linux/amd64", ("docker_image",)),
        ):
            artifacts = []
            for role in roles:
                artifact_path = root / "prl" / "artifacts" / f"{role}-{platform}.bin"
                artifact_path.parent.mkdir(parents=True, exist_ok=True)
                artifact_path.write_bytes(f"{role}-{platform}".encode())
                digest = hashlib.sha256(artifact_path.read_bytes()).hexdigest()
                artifacts.append({
                    "role": role,
                    "path": artifact_path.relative_to(root).as_posix(),
                    "sha256": digest,
                })
                all_hashes.add(digest)
            platform_key = (
                "linux" if platform.startswith("Linux")
                else "windows" if platform.startswith("Windows")
                else "docker"
            )
            reference = f"component-{platform_key}"
            all_refs.add(reference)
            components = [{
                "type": "library",
                "bom-ref": reference,
                "name": reference,
                "version": "1.0",
                "hashes": [{
                    "alg": "SHA-256",
                    "content": artifacts[0]["sha256"],
                }],
                "licenses": [{"license": {"id": "MIT"}}],
            }]
            if platform_key in ("linux", "windows"):
                dependency_ref = "pypi-pydantic-core"
                all_refs.add(dependency_ref)
                components.append({
                    "type": "library",
                    "bom-ref": dependency_ref,
                    "name": "pydantic-core",
                    "version": "2.33.2",
                    "purl": "pkg:pypi/pydantic-core@2.33.2",
                    "hashes": [{
                        "alg": "SHA-256",
                        "content": wheel_hashes[platform_key],
                    }],
                    "licenses": [{"license": {"id": "MIT"}}],
                })
            sbom = {
                "bomFormat": "CycloneDX",
                "specVersion": "1.6",
                "serialNumber": (
                    "urn:uuid:123e4567-e89b-42d3-a456-426614174000"
                ),
                "version": 1,
                "metadata": {
                    "component": {
                        "type": "application",
                        "name": "PRDU-NTT candidate",
                        "version": "0.1.0",
                        "properties": [
                            {"name": "candidate.commit", "value": commit},
                            {"name": "candidate.platform", "value": platform},
                            {
                                "name": "frozen.source.revision",
                                "value": "02f54e6bb4aa5805b11120a7052f0130fc25af27",
                            },
                        ],
                    }
                },
                "components": components,
                "artifacts": artifacts,
            }
            self.write_json(root / relative, sbom)

        (root / NOTICES).parent.mkdir(parents=True, exist_ok=True)
        (root / NOTICES).write_text(
            "Third-party notices\nStatus: COMPLETE\n"
            f"Candidate commit: {commit}\n"
            "## Component notices\n"
            + "\n".join(sorted(all_refs))
            + "\n## License texts\nMIT License\n",
            encoding="utf-8",
        )
        self.write_json(root / RUST_ACTIVE_SET, {
            "schema": "prl06-pydantic-core-active-rust-set-v1",
            "package": "pydantic-core",
            "version": "2.33.2",
            "candidate_commit": commit,
            "source": {
                "cargo_lock_sha256": cargo_lock_hash,
                "cargo_lock_inventory": RUST_LOCK_INVENTORY,
                "archive_sha256": source_archive_hash,
            },
            "active_crates": [{
                "name": "serde",
                "version": "1.0.0",
                "license_expression": "MIT OR Apache-2.0",
                "cargo_checksum_sha256": "c" * 64,
                "license_file_hashes": ["d" * 64],
            }],
            "platforms": {
                "linux": {
                    "status": "PASS",
                    "package": "pydantic-core",
                    "version": "2.33.2",
                    "license": "MIT",
                    "wheel": wheel_names["linux"],
                    "wheel_sha256": wheel_hashes["linux"],
                    "wheel_archive_member": wheel_members["linux"],
                    "wheel_archive_sha256": archive_hash,
                },
                "windows": {
                    "status": "PASS",
                    "package": "pydantic-core",
                    "version": "2.33.2",
                    "license": "MIT",
                    "wheel": wheel_names["windows"],
                    "wheel_sha256": wheel_hashes["windows"],
                    "wheel_archive_member": wheel_members["windows"],
                    "wheel_archive_sha256": archive_hash,
                },
            },
            "wheel_archive": {
                "filename": archive_path.name,
                "sha256": archive_hash,
            },
        })
        self.write_json(root / RUST_WHEEL_LINKAGE, {
            "schema": "prl06-pydantic-core-wheel-linkage-v1",
            "candidate_commit": commit,
            "source_inventory": RUST_ACTIVE_SET,
            "source_inventory_sha256": hashlib.sha256(
                (root / RUST_ACTIVE_SET).read_bytes()
            ).hexdigest(),
            "wheel_archive": {
                "filename": archive_path.name,
                "path": archive_path.relative_to(root).as_posix(),
                "sha256": archive_hash,
            },
            "platforms": {
                platform_key: {
                    "wheel": wheel_names[platform_key],
                    "wheel_sha256": wheel_hashes[platform_key],
                    "source": {
                        "candidate_commit": commit,
                        "wheel_inventory": WHEEL_INVENTORY,
                        "wheel_archive_member": wheel_members[platform_key],
                        "wheel_archive_sha256": archive_hash,
                    },
                }
                for platform_key in ("linux", "windows")
            },
        })

        wheel_inventory = json.loads(
            (root / WHEEL_INVENTORY).read_text(encoding="utf-8")
        )
        wheel_notice_path = root / WHEEL_NOTICES
        wheel_notice_path.parent.mkdir(parents=True, exist_ok=True)
        wheel_notice_path.write_text(
            "Python wheel license notices\nMIT License\n", encoding="utf-8"
        )
        runtime_package = {
            "bom_ref": "pypi-pydantic-core",
            "name": "pydantic-core",
            "version": "2.33.2",
            "purl": "pkg:pypi/pydantic-core@2.33.2",
            "license_expression": "MIT",
            "distribution_targets": ["REST_API"],
            "candidate_status": "LOCKED_DEPENDENCY_ARCHIVE_VERIFIED",
            "platforms": {},
        }
        for platform_key in ("linux", "windows"):
            source_package = wheel_inventory["platforms"][platform_key][0]
            runtime_package["platforms"][platform_key] = {
                "wheel": source_package["wheel"],
                "wheel_sha256": source_package["wheel_sha256"],
                "native_assets": [
                    {
                        **asset,
                        "component_ref": "pypi-pydantic-core",
                        "license_scope": "covered-by-wheel-license-evidence",
                        "license_review": "IDENTIFIED_TECHNICAL_EVIDENCE_REVIEW_PENDING",
                    }
                    for asset in source_package["native_assets"]
                ],
                "license_files": source_package["license_files"],
            }
        rust_active_path = root / RUST_ACTIVE_SET
        rust_linkage_path = root / RUST_WHEEL_LINKAGE
        runtime_inventory = {
            "schema": "prl06-python-runtime-dependency-inventory-v1",
            "record_id": "test-runtime-inventory",
            "candidate": {
                "build_commit": commit,
                "packaging_commit": commit,
                "platforms": ["Linux x86_64", "Windows x86_64"],
            },
            "status": (
                "ARCHIVED_WHEELS_AND_LICENSE_EVIDENCE_VERIFIED; "
                "REST_DOCKER_AND_WINDOWS_CANDIDATE_BUILDS_PENDING"
            ),
            "source_evidence": {
                "wheel_inventory": {
                    "path": WHEEL_INVENTORY,
                    "sha256": hashlib.sha256(
                        (root / WHEEL_INVENTORY).read_bytes()
                    ).hexdigest(),
                },
                "requirements_lock": {
                    "path": "sdk/python/requirements-api.txt",
                    "sha256": requirements_hash,
                },
                "wheel_archive": {
                    "path": archive_path.relative_to(root).as_posix(),
                    "sha256": archive_hash,
                },
                "full_python_notices": {
                    "path": WHEEL_NOTICES,
                    "sha256": hashlib.sha256(
                        wheel_notice_path.read_bytes()
                    ).hexdigest(),
                },
                "rust_active_set": {
                    "path": RUST_ACTIVE_SET,
                    "sha256": hashlib.sha256(
                        rust_active_path.read_bytes()
                    ).hexdigest(),
                    "active_crate_count": 1,
                    "cargo_lock_sha256": cargo_lock_hash,
                },
                "rust_wheel_linkage": {
                    "path": RUST_WHEEL_LINKAGE,
                    "sha256": hashlib.sha256(
                        rust_linkage_path.read_bytes()
                    ).hexdigest(),
                },
            },
            "package_count": 1,
            "native_asset_count": 1,
            "packages": [runtime_package],
        }
        runtime_inventory_path = root / PYTHON_RUNTIME_INVENTORY
        self.write_json(runtime_inventory_path, runtime_inventory)
        linux_sbom_path = root / LINUX_SBOM
        linux_sbom = json.loads(linux_sbom_path.read_text(encoding="utf-8"))
        linux_sbom["metadata"]["component"]["properties"].extend([
            {
                "name": "python.runtime.dependency.inventory.path",
                "value": PYTHON_RUNTIME_INVENTORY,
            },
            {
                "name": "python.runtime.dependency.inventory.sha256",
                "value": hashlib.sha256(
                    runtime_inventory_path.read_bytes()
                ).hexdigest(),
            },
        ])
        self.write_json(linux_sbom_path, linux_sbom)

        self.write_json(root / OWNER_REVIEW_WAIVER, {
            "schema": "prl06-owner-review-waiver-v1",
            "record_id": "PRL06-C10-OWNER-REVIEW-WAIVER-2026-12-11",
            "effective_date": "2026-12-11",
            "source": "Written owner instruction in the project session",
            "scope": (
                "Mandatory independent human review of PRL-06 gates C01-C12, "
                "including C10"
            ),
            "decision": "WAIVED",
            "historical_evidence": "PRESERVED",
            "technical_evidence_requirements": "UNCHANGED",
            "third_party_rights_and_license_obligations": "NOT_WAIVED",
            "commercial_release_approved": False,
        })

    def test_sbom_parses_installed_debian_packages_only(self):
        packages = parse_debian_packages(
            "Package: libc6\n"
            "Status: install ok installed\n"
            "Version: 2.41-12\n"
            "Conffiles:\n"
            " /etc/test.conf abc123\n"
            "Description: test package\n\n"
            "Package: not-installed\n"
            "Status: deinstall ok config-files\n"
            "Version: 1.0\n"
        )
        self.assertEqual(len(packages), 1)
        self.assertEqual(packages[0]["Package"], "libc6")
        self.assertEqual(packages[0]["Version"], "2.41-12")

    def test_sbom_parses_nested_pip_vendor_versions(self):
        vendors = parse_vendor_list(
            "requests==2.34.2\n"
            "    certifi==2026.10.19\n"
            "    urllib3==2.7.0\n"
        )
        self.assertEqual(
            vendors,
            [
                ("requests", "2.34.2"),
                ("certifi", "2026.10.19"),
                ("urllib3", "2.7.0"),
            ],
        )

    def test_c10_component_inventory_hashes_match_runtime_lock(self):
        inventory = json.loads(
            (
                REPOSITORY / "prl" / "evidence"
                / "PRL06_C10_COMPONENT_INVENTORY_20261209.json"
            ).read_text(encoding="utf-8")
        )
        requirements = (
            REPOSITORY / "sdk" / "python" / "requirements-api.txt"
        ).read_text(encoding="utf-8")
        lock_hashes = {}
        package = None
        for line in requirements.splitlines():
            if "==" in line:
                package = line.split("==", 1)[0].lower().replace("_", "-")
                lock_hashes[package] = set()
            elif package and "--hash=sha256:" in line:
                lock_hashes[package].add(
                    line.split("sha256:", 1)[1].strip().rstrip("\\").strip()
                )

        wheel_packages = {
            entry["name"]: entry
            for entry in inventory["python_wheel_inventory"]["packages"]
        }
        self.assertEqual(set(wheel_packages), set(lock_hashes))
        for name, entry in wheel_packages.items():
            self.assertTrue(entry["windows_wheel_sha256"] in lock_hashes[name])
            self.assertTrue(entry["linux_wheel_sha256"] in lock_hashes[name])
        self.assertEqual(inventory["overall_status"], "BLOCKED")
        self.assertEqual(
            inventory["owner_restriction"]["prior_voluntary_commercial_prohibition"],
            "REVOKED",
        )
        self.assertFalse(inventory["commercial_release_approved"])

    def test_c10_evaluator_is_fail_closed_without_requiring_human_review(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            missing = evaluate_c10(root)
            self.assertEqual(missing["status"], "BLOCKED")
            self.assertFalse(missing["commercial_release_approved"])
            self.assertGreater(len(missing["missing"]), 0)
            self.assertEqual(len(missing["checks"]), 10)
            self.assertEqual(set(missing["checks"]), set(missing["diagnostics"]))
            self.assertEqual(
                missing["diagnostics"]["candidate_linux_sbom"]["category"],
                "EVIDENCE_ABSENT",
            )

            self.make_c10_evidence(root)
            positive = evaluate_c10(root)
            self.assertEqual(positive["status"], "PASS")
            self.assertFalse(positive["commercial_release_approved"])
            self.assertEqual(
                positive["independent_human_review_requirement"],
                "WAIVED_BY_OWNER",
            )
            self.assertFalse(
                (root / "prl" / "evidence"
                 / "PRL06_C10_INDEPENDENT_REVIEW_RESULT_20261210.json").exists()
            )
            self.assertTrue(positive["checks"]["python_wheel_archive_inventory"])

            linux_sbom = json.loads((root / LINUX_SBOM).read_text(encoding="utf-8"))
            linux_dependency = next(
                item for item in linux_sbom["components"]
                if item.get("name") == "pydantic-core"
            )
            self.assertNotEqual(
                linux_sbom["artifacts"][0]["sha256"],
                linux_dependency["hashes"][0]["content"],
            )

    def test_c10_requires_a_valid_record_of_the_review_waiver(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self.make_c10_evidence(root)
            waiver_path = root / OWNER_REVIEW_WAIVER
            waiver = json.loads(waiver_path.read_text(encoding="utf-8"))
            waiver["scope"] = []
            waiver_path.write_text(json.dumps(waiver), encoding="utf-8")

            report = evaluate_c10(root)

            self.assertEqual(report["status"], "BLOCKED")
            self.assertEqual(
                report["diagnostics"]["owner_review_waiver"]["category"],
                "INVALID_EVIDENCE",
            )
            self.assertFalse(report["commercial_release_approved"])

    def test_c10_rejects_native_assets_omitted_from_the_inventory(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self.make_c10_evidence(root)
            inventory_path = root / WHEEL_INVENTORY
            inventory = json.loads(inventory_path.read_text(encoding="utf-8"))
            inventory["platforms"]["linux"][0]["native_assets"] = []
            inventory["native_asset_count"] = 0
            self.write_json(inventory_path, inventory)

            report = evaluate_c10(root)

            self.assertFalse(
                report["checks"]["python_wheel_archive_inventory"]
            )
            self.assertFalse(report["commercial_release_approved"])

    def test_c10_diagnostics_distinguish_hash_and_component_gaps(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self.make_c10_evidence(root)
            linux_sbom_path = root / LINUX_SBOM
            linux_sbom = json.loads(
                linux_sbom_path.read_text(encoding="utf-8")
            )
            artifact_path = root / linux_sbom["artifacts"][0]["path"]
            artifact_path.write_bytes(artifact_path.read_bytes() + b"changed")
            hash_report = evaluate_c10(root)
            self.assertEqual(
                hash_report["diagnostics"]["candidate_linux_sbom"]["category"],
                "HASH_MISMATCH",
            )

            self.make_c10_evidence(root)
            linux_sbom = json.loads(
                linux_sbom_path.read_text(encoding="utf-8")
            )
            linux_sbom["components"] = [
                component
                for component in linux_sbom["components"]
                if component.get("purl") != "pkg:pypi/pydantic-core@2.33.2"
            ]
            self.write_json(linux_sbom_path, linux_sbom)
            report = evaluate_c10(root)
            self.assertTrue(report["checks"]["candidate_linux_sbom"])
            self.assertEqual(
                report["diagnostics"]["pydantic_core_active_rust_set"][
                    "category"
                ],
                "COMPONENT_UNREPRESENTED",
            )

    def test_candidate_notices_do_not_pass_without_all_platform_sboms(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self.make_c10_evidence(root)
            (root / WINDOWS_SBOM).unlink()

            report = evaluate_c10(root)

            self.assertFalse(report["checks"]["candidate_third_party_notices"])
            self.assertEqual(
                report["diagnostics"]["candidate_third_party_notices"][
                    "category"
                ],
                "INCOMPLETE_COVERAGE",
            )

    def test_c10_rejects_unlinked_external_wheel_hashes_and_provenance(self):
        for case in (
            "product-hash",
            "component-hash",
            "platform-provenance",
            "cargo-lock",
            "archive",
        ):
            with self.subTest(case=case), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                self.make_c10_evidence(root)
                active_path = root / RUST_ACTIVE_SET
                active = json.loads(active_path.read_text(encoding="utf-8"))
                linkage_path = root / RUST_WHEEL_LINKAGE
                linkage = json.loads(linkage_path.read_text(encoding="utf-8"))
                if case == "product-hash":
                    sbom_path = root / LINUX_SBOM
                    sbom = json.loads(sbom_path.read_text(encoding="utf-8"))
                    product_hash = sbom["artifacts"][0]["sha256"]
                    dependency = next(
                        item for item in sbom["components"]
                        if item.get("name") == "pydantic-core"
                    )
                    dependency["hashes"][0]["content"] = product_hash
                    linkage["platforms"]["linux"]["wheel_sha256"] = product_hash
                    self.write_json(sbom_path, sbom)
                    self.write_json(linkage_path, linkage)
                elif case == "component-hash":
                    sbom_path = root / LINUX_SBOM
                    sbom = json.loads(sbom_path.read_text(encoding="utf-8"))
                    dependency = next(
                        item for item in sbom["components"]
                        if item.get("name") == "pydantic-core"
                    )
                    dependency["hashes"][0]["content"] = "0" * 64
                    self.write_json(sbom_path, sbom)
                elif case == "platform-provenance":
                    linkage["platforms"]["windows"]["source"][
                        "candidate_commit"
                    ] = "f" * 40
                    self.write_json(linkage_path, linkage)
                elif case == "cargo-lock":
                    active["source"]["cargo_lock_sha256"] = "0" * 64
                    self.write_json(active_path, active)
                else:
                    archive_path = (
                        root / "prl" / "artifacts" / "private"
                        / "C10_Python_Wheels.zip"
                    )
                    archive_path.write_bytes(archive_path.read_bytes() + b"tampered")

                report = evaluate_c10(root)
                self.assertFalse(report["checks"]["pydantic_core_active_rust_set"])
                if case == "archive":
                    self.assertFalse(
                        report["checks"]["python_wheel_archive_inventory"]
                    )
                self.assertFalse(report["commercial_release_approved"])

    def test_c10_rejects_malformed_authorization_and_unbound_artifact_hashes(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self.make_c10_evidence(root)
            authorization = root / OWNER_AUTHORIZATION
            authorization.write_text(json.dumps({"effect": []}), encoding="utf-8")
            self.assertEqual(evaluate_c10(root)["status"], "BLOCKED")

            self.make_c10_evidence(root)
            sbom_path = root / LINUX_SBOM
            sbom = json.loads(sbom_path.read_text(encoding="utf-8"))
            sbom["artifacts"][0]["sha256"] = "0" * 64
            sbom_path.write_text(json.dumps(sbom), encoding="utf-8")
            self.assertEqual(evaluate_c10(root)["status"], "BLOCKED")

    def test_c10_rejects_invalid_uuid_and_non_object_waiver_fields(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self.make_c10_evidence(root)
            sbom_path = root / LINUX_SBOM
            sbom = json.loads(sbom_path.read_text(encoding="utf-8"))
            sbom["serialNumber"] = "urn:uuid:not-a-uuid"
            sbom_path.write_text(json.dumps(sbom), encoding="utf-8")
            self.assertEqual(evaluate_c10(root)["status"], "BLOCKED")

            self.make_c10_evidence(root)
            waiver_path = root / OWNER_REVIEW_WAIVER
            waiver = json.loads(waiver_path.read_text(encoding="utf-8"))
            waiver["scope"] = []
            waiver_path.write_text(json.dumps(waiver), encoding="utf-8")
            self.assertEqual(evaluate_c10(root)["status"], "BLOCKED")

    def test_cpp_sdk_package_excludes_private_source_and_audit_evidence(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "sdk" / "native" / "include").mkdir(parents=True)
            (root / "sdk" / "CLIENT_SDK_README.md").write_text(
                "Client README\n", encoding="utf-8"
            )
            (root / "sdk" / "native" / "include" / "prdu_ntt.h").write_text(
                "public header\n", encoding="utf-8"
            )
            (root / "sdk" / "native" / "prdu_ntt.cpp").write_text(
                "private implementation\n", encoding="utf-8"
            )
            (root / "sdk" / "native" / "tests").mkdir()
            (root / "sdk" / "native" / "tests" / "test_native.cpp").write_text(
                "private tests\n", encoding="utf-8"
            )
            (root / "sdk" / "README.md").write_text(
                "internal status and audit notes\n", encoding="utf-8"
            )
            native = root / "native"
            native.mkdir()
            (native / "libprdu_ntt.so").write_bytes(b"native library")
            (native / "build-manifest.json").write_text("private manifest")
            output = root / "out"
            subprocess.run(
                [
                    sys.executable,
                    str(REPOSITORY / "sdk" / "package_cpp_sdk.py"),
                    "--repo", str(root),
                    "--native", str(native),
                    "--out", str(output),
                    "--platform", "Linux",
                ],
                check=True,
                capture_output=True,
                text=True,
            )

            archive_path = output / "prdu-ntt-cpp-sdk-Linux.zip"
            with zipfile.ZipFile(archive_path) as archive:
                names = set(archive.namelist())
                self.assertEqual(
                    names,
                    {"README.md", "native/include/prdu_ntt.h", "lib/libprdu_ntt.so"},
                )

    def test_wheel_notices_require_exact_license_file_hashes(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            wheel = root / "linux" / "sample-1.0-py3-none-any.whl"
            wheel.mkdir(parents=True)
            (wheel / "METADATA").write_text(
                "Name: sample\nVersion: 1.0\nLicense-Expression: MIT\n",
                encoding="utf-8",
            )
            license_path = wheel / "sample-1.0.dist-info" / "licenses" / "LICENSE"
            license_path.parent.mkdir(parents=True)
            license_path.write_text("Exact license text  \n", encoding="utf-8")
            license_hash = hashlib.sha256(license_path.read_bytes()).hexdigest()
            manifest = {
                "linux": [{
                    "wheel": wheel.name,
                    "sha256": "a" * 64,
                    "license_files": [{
                        "path": "sample-1.0.dist-info/licenses/LICENSE",
                        "sha256": license_hash,
                        "size_bytes": license_path.stat().st_size,
                    }],
                }]
            }
            manifest_path = root / "wheel-license-hashes.json"
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
            report = create_notices(root, manifest_path)
            self.assertIn("Status: PARTIAL", report)
            self.assertIn(license_hash, report)
            self.assertIn("Exact license text", report)
            self.assertNotIn("Exact license text  \n", report)

            manifest["linux"][0]["license_files"][0]["sha256"] = "0" * 64
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
            with self.assertRaises(ValueError):
                create_notices(root, manifest_path)

    def test_wheel_archive_is_rehashed_for_notice_generation(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            wheel_name = "sample-1.0-py3-none-any.whl"
            license_relative = "sample-1.0.dist-info/licenses/LICENSE"
            license_bytes = b"Exact archived license text\n"
            wheel_bytes_buffer = io.BytesIO()
            with zipfile.ZipFile(wheel_bytes_buffer, "w") as wheel_archive:
                wheel_archive.writestr(
                    "METADATA",
                    "Name: sample\nVersion: 1.0\nLicense-Expression: MIT\n",
                )
                wheel_archive.writestr(license_relative, license_bytes)
            wheel_bytes = wheel_bytes_buffer.getvalue()
            archive_path = root / "private-wheels.zip"
            with zipfile.ZipFile(archive_path, "w") as archive:
                archive.writestr(
                    f"wheels/linux/{wheel_name}", wheel_bytes
                )

            wheel_root = root / "evidence" / "linux" / wheel_name
            wheel_root.mkdir(parents=True)
            (wheel_root / "METADATA").write_text(
                "Name: sample\nVersion: 1.0\nLicense-Expression: MIT\n",
                encoding="utf-8",
            )
            license_path = wheel_root / license_relative
            license_path.parent.mkdir(parents=True)
            license_path.write_bytes(license_bytes)
            manifest_path = root / "manifest.json"
            manifest_path.write_text(json.dumps({
                "linux": [{
                    "wheel": wheel_name,
                    "sha256": hashlib.sha256(wheel_bytes).hexdigest(),
                    "license_files": [{
                        "path": license_relative,
                        "sha256": hashlib.sha256(license_bytes).hexdigest(),
                        "size_bytes": len(license_bytes),
                    }],
                }],
            }), encoding="utf-8")

            report = create_notices(root / "evidence", manifest_path, archive_path)
            self.assertIn("independently verified against archive", report)
            self.assertIn(
                hashlib.sha256(archive_path.read_bytes()).hexdigest(), report
            )
            self.assertIn("Exact archived license text", report)

            tampered_manifest = json.loads(
                manifest_path.read_text(encoding="utf-8")
            )
            tampered_manifest["linux"][0]["sha256"] = "0" * 64
            manifest_path.write_text(
                json.dumps(tampered_manifest), encoding="utf-8"
            )
            with self.assertRaisesRegex(ValueError, "Wheel archive hash mismatch"):
                create_notices(root / "evidence", manifest_path, archive_path)

    def test_sbom_license_resolution_is_bound_to_each_component_hash(self):
        names = (
            ("libgomp", "libgomp.so.1", "16-20260322-1ubuntu1"),
            ("numpy", "numpy", "2.3.5"),
            ("libstdcxx", "libstdc++.so.6", "16-20260322-1ubuntu1"),
            ("libgcc-s", "libgcc_s.so.1", "16-20260322-1ubuntu1"),
            ("libc", "libc.so.6", "2.43-2ubuntu2.7"),
            ("libm", "libm.so.6", "2.43-2ubuntu2.7"),
        )
        components = []
        resolutions = []
        for index, (ref, name, version) in enumerate(names, start=1):
            digest = f"{index:064x}"
            components.append({
                "bom-ref": ref,
                "name": name,
                "version": version,
                "hashes": [{"alg": "SHA-256", "content": digest}],
                "licenses": [{"license": {"name": "NOASSERTION"}}],
                "properties": [],
            })
            resolutions.append({
                "bom_ref": ref,
                "name": name,
                "version": version,
                "sha256": digest,
                "license_expression": "MIT",
                "evidence": ["license-record.json"],
                "evidence_sha256": ["a" * 64],
                "distribution_scope": "external runtime",
                "status": "LICENSE_IDENTIFIED_COMPATIBILITY_UNDETERMINED",
            })
        sbom = {
            "serialNumber": "urn:uuid:source",
            "version": 2,
            "components": components,
            "metadata": {"component": {"properties": []}},
        }

        updated = apply_license_resolutions(
            copy.deepcopy(sbom), resolutions, "resolution.json", "b" * 64
        )
        self.assertEqual(updated["version"], 4)
        self.assertTrue(all(
            component["licenses"] == [{"expression": "MIT"}]
            for component in updated["components"]
        ))
        self.assertTrue(all(
            not any(
                item.get("license", {}).get("name") == "NOASSERTION"
                for item in component["licenses"]
            )
            for component in updated["components"]
        ))
        self.assertEqual(
            updated["components"][0]["hashes"][0]["content"], f"{1:064x}"
        )

        resolutions[1]["sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "artifact hash mismatch"):
            apply_license_resolutions(
                copy.deepcopy(sbom), resolutions, "resolution.json", "b" * 64
            )

    def test_cyclonedx_license_expressions_are_recognized(self):
        component = {
            "licenses": [{
                "expression": "BSD-3-Clause AND (MIT OR Zlib)"
            }]
        }
        self.assertTrue(component_license_is_identified(component))
        self.assertEqual(
            component_license_values(component),
            {"BSD-3-Clause", "MIT", "Zlib"},
        )
        self.assertFalse(component_license_is_identified({
            "licenses": [{"expression": "MIT AND NOASSERTION"}]
        }))
        self.assertFalse(component_license_is_identified({
            "licenses": [{"expression": "MIT/Apache-2.0"}]
        }))

    def test_candidate_sbom_verifies_wheel_native_asset_hashes(self):
        with tempfile.TemporaryDirectory() as temporary:
            archive_path = Path(temporary) / "wheels.zip"
            package_records = {}
            with zipfile.ZipFile(archive_path, "w") as archive:
                for platform in ("linux", "windows"):
                    wheel_buffer = io.BytesIO()
                    license_bytes = b"wheel license text\n"
                    asset_bytes = b"native test asset"
                    versioned_asset_bytes = b"versioned native test asset"
                    with zipfile.ZipFile(wheel_buffer, "w") as wheel:
                        wheel.writestr(
                            "numpy-2.3.5.dist-info/LICENSE.txt", license_bytes
                        )
                        wheel.writestr("numpy.libs/native.so", asset_bytes)
                        wheel.writestr(
                            "numpy.libs/libgfortran.so.5.0.0",
                            versioned_asset_bytes,
                        )
                    wheel_bytes = wheel_buffer.getvalue()
                    wheel_name = f"numpy-2.3.5-{platform}.whl"
                    archive.writestr(
                        f"wheels/{platform}/{wheel_name}", wheel_bytes
                    )
                    package_records[platform] = {
                        "name": "numpy",
                        "version": "2.3.5",
                        "wheel": wheel_name,
                        "wheel_sha256": hashlib.sha256(wheel_bytes).hexdigest(),
                        "license_files": [{
                            "path": "numpy-2.3.5.dist-info/LICENSE.txt",
                            "sha256": hashlib.sha256(license_bytes).hexdigest(),
                            "size_bytes": len(license_bytes),
                        }],
                        "native_assets": [
                            {
                                "path": "numpy.libs/native.so",
                                "sha256": hashlib.sha256(asset_bytes).hexdigest(),
                                "size_bytes": len(asset_bytes),
                            },
                            {
                                "path": "numpy.libs/libgfortran.so.5.0.0",
                                "sha256": hashlib.sha256(
                                    versioned_asset_bytes
                                ).hexdigest(),
                                "size_bytes": len(versioned_asset_bytes),
                            },
                        ],
                    }
            expression = "BSD-3-Clause"
            resolution = {
                "python_wheel_license_resolutions": [{
                    "name": "numpy",
                    "version": "2.3.5",
                    "license_expression": expression,
                    "linux_wheel_sha256": package_records["linux"]["wheel_sha256"],
                    "windows_wheel_sha256": package_records["windows"]["wheel_sha256"],
                    "license_file_sha256_by_platform": {
                        platform: package_records[platform]["license_files"][0]["sha256"]
                        for platform in ("linux", "windows")
                    },
                }],
                "sbom_noassertion_resolutions": [{
                    "bom_ref": "numpy",
                    "sha256": package_records["linux"]["wheel_sha256"],
                    "license_expression": expression,
                }],
            }
            wheel_inventory = {
                "platforms": {
                    platform: [record]
                    for platform, record in package_records.items()
                },
            }

            verify_wheel_archive(wheel_inventory, resolution, archive_path)

            tampered_inventory = copy.deepcopy(wheel_inventory)
            tampered_inventory["platforms"]["linux"][0]["native_assets"][0][
                "sha256"
            ] = "0" * 64
            with self.assertRaisesRegex(ValueError, "native asset hash mismatch"):
                verify_wheel_archive(
                    tampered_inventory, resolution, archive_path
                )

            incomplete_inventory = copy.deepcopy(wheel_inventory)
            incomplete_inventory["platforms"]["linux"][0]["native_assets"].pop()
            with self.assertRaisesRegex(
                ValueError, "native asset inventory coverage mismatch"
            ):
                verify_wheel_archive(
                    incomplete_inventory, resolution, archive_path
                )

    def test_wheel_inventory_v2_scans_versioned_shared_libraries(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            lockfile = root / "requirements.txt"
            lockfile.write_text("numpy==2.3.5\n", encoding="utf-8")
            package_records = {}
            archive_path = root / "wheels.zip"
            with zipfile.ZipFile(archive_path, "w") as archive:
                for platform in ("linux", "windows"):
                    wheel_buffer = io.BytesIO()
                    license_bytes = b"license\n"
                    native_name = (
                        "numpy.libs/libgfortran.so.5.0.0"
                        if platform == "linux"
                        else "numpy.libs/runtime.dll"
                    )
                    native_bytes = f"{platform} native".encode("ascii")
                    with zipfile.ZipFile(wheel_buffer, "w") as wheel:
                        wheel.writestr("LICENSE", license_bytes)
                        wheel.writestr(native_name, native_bytes)
                    wheel_bytes = wheel_buffer.getvalue()
                    wheel_name = f"numpy-2.3.5-{platform}.whl"
                    archive.writestr(
                        f"wheels/{platform}/{wheel_name}", wheel_bytes
                    )
                    package_records[platform] = [{
                        "name": "numpy",
                        "version": "2.3.5",
                        "wheel": wheel_name,
                        "wheel_sha256": hashlib.sha256(wheel_bytes).hexdigest(),
                        "license_files": [{
                            "path": "LICENSE",
                            "sha256": hashlib.sha256(license_bytes).hexdigest(),
                            "size_bytes": len(license_bytes),
                        }],
                        "native_assets": [],
                    }]
            source_inventory = {
                "schema": "prl06-python-wheel-notice-inventory-v1",
                "record_id": "test-inventory",
                "all_wheel_hashes_match_lockfile_and_component_inventory": True,
                "source_lockfile": "requirements.txt",
                "source_lockfile_sha256": hashlib.sha256(
                    lockfile.read_bytes()
                ).hexdigest(),
                "platforms": package_records,
            }
            manifest_path = root / "inventory.json"
            manifest_path.write_text(
                json.dumps(source_inventory), encoding="utf-8"
            )

            result = create_inventory(
                root, "inventory.json", "wheels.zip"
            )

            self.assertEqual(result["native_asset_count"], 2)
            linux_assets = result["platforms"]["linux"][0]["native_assets"]
            self.assertEqual(
                [asset["path"] for asset in linux_assets],
                ["numpy.libs/libgfortran.so.5.0.0"],
            )
            self.assertEqual(
                linux_assets[0]["sha256"],
                hashlib.sha256(b"linux native").hexdigest(),
            )

    def test_sbom_adds_hash_bound_numpy_native_library_components(self):
        assets = [
            {
                "path": "numpy.libs/libscipy_openblas64.so",
                "sha256": "1" * 64,
                "size_bytes": 100,
            },
            {
                "path": "numpy.libs/libgfortran.so.5.0.0",
                "sha256": "2" * 64,
                "size_bytes": 200,
            },
            {
                "path": "numpy.libs/libquadmath.so.0.0.0",
                "sha256": "3" * 64,
                "size_bytes": 300,
            },
        ]
        sbom = {
            "components": [
                {
                    "type": "library",
                    "bom-ref": "numpy",
                    "name": "numpy",
                    "hashes": [{"alg": "SHA-256", "content": "4" * 64}],
                },
                {
                    "type": "library",
                    "bom-ref": "numpy-openblas",
                    "name": "OpenBLAS bundled by NumPy",
                    "hashes": [{"alg": "SHA-256", "content": "1" * 64}],
                },
            ],
            "dependencies": [{
                "ref": "numpy",
                "dependsOn": ["numpy-openblas"],
            }],
        }
        inventory = {
            "wheel_archive": {
                "path": "wheels.zip",
                "sha256": "5" * 64,
            },
            "platforms": {
                "linux": [{
                    "name": "numpy",
                    "version": "2.3.5",
                    "wheel_sha256": "6" * 64,
                    "native_assets": assets,
                }],
            },
        }
        resolution = {
            "numpy_bundled_native_asset_licenses": [
                {
                    "bom_ref": "numpy-libgfortran",
                    "name": "libgfortran",
                    "asset_path": assets[1]["path"],
                    "asset_sha256": assets[1]["sha256"],
                    "license_expression": (
                        "GPL-3.0-or-later WITH GCC-exception-3.1"
                    ),
                    "evidence": ["NumPy wheel license"],
                    "evidence_sha256": ["7" * 64],
                    "qualification": "License compatibility undetermined.",
                },
                {
                    "bom_ref": "numpy-libquadmath",
                    "name": "libquadmath",
                    "asset_path": assets[2]["path"],
                    "asset_sha256": assets[2]["sha256"],
                    "license_expression": (
                        "LGPL-2.0-or-later AND LGPL-2.1-or-later "
                        "AND LicenseRef-SunPro-Quadmath"
                    ),
                    "evidence": ["GCC copyright notice"],
                    "evidence_sha256": ["8" * 64],
                    "qualification": "License compatibility undetermined.",
                },
            ],
        }

        add_numpy_native_assets(sbom, inventory, resolution)

        components = {item["bom-ref"]: item for item in sbom["components"]}
        self.assertEqual(
            components["numpy-libgfortran"]["hashes"][0]["content"],
            assets[1]["sha256"],
        )
        self.assertEqual(
            components["numpy-libquadmath"]["licenses"][0]["expression"],
            resolution["numpy_bundled_native_asset_licenses"][1][
                "license_expression"
            ],
        )
        self.assertEqual(
            set(sbom["dependencies"][0]["dependsOn"]),
            {"numpy-openblas", "numpy-libgfortran", "numpy-libquadmath"},
        )

        bad_resolution = copy.deepcopy(resolution)
        bad_resolution["numpy_bundled_native_asset_licenses"][1][
            "asset_sha256"
        ] = "9" * 64
        with self.assertRaisesRegex(ValueError, "Missing license resolution"):
            add_numpy_native_assets(
                {
                    "components": copy.deepcopy(sbom["components"][:2]),
                    "dependencies": [{
                        "ref": "numpy",
                        "dependsOn": ["numpy-openblas"],
                    }],
                },
                inventory,
                bad_resolution,
            )

    def test_sbom_v5_links_python_packages_native_assets_and_rust_inventory(self):
        linux_asset = {
            "path": "pydantic_core/_pydantic_core.cpython-313-x86_64-linux-gnu.so",
            "sha256": "1" * 64,
            "size_bytes": 100,
            "component_ref": "pypi-pydantic-core",
            "license_scope": "covered-by-wheel-license-evidence",
            "license_review": "IDENTIFIED_TECHNICAL_EVIDENCE_REVIEW_PENDING",
        }
        windows_asset = {
            "path": "pydantic_core/_pydantic_core.cp313-win_amd64.pyd",
            "sha256": "2" * 64,
            "size_bytes": 200,
            "component_ref": "pypi-pydantic-core",
            "license_scope": "covered-by-wheel-license-evidence",
            "license_review": "IDENTIFIED_TECHNICAL_EVIDENCE_REVIEW_PENDING",
        }
        runtime_inventory = {
            "candidate": {"build_commit": "a" * 40},
            "source_evidence": {
                "requirements_lock": {
                    "path": "sdk/python/requirements-api.txt",
                    "sha256": "3" * 64,
                },
                "wheel_archive": {"sha256": "4" * 64},
                "full_python_notices": {"sha256": "5" * 64},
                "rust_active_set": {
                    "path": RUST_ACTIVE_SET,
                    "sha256": "6" * 64,
                    "active_crate_count": 89,
                    "cargo_lock_sha256": "7" * 64,
                },
                "rust_wheel_linkage": {
                    "path": RUST_WHEEL_LINKAGE,
                    "sha256": "8" * 64,
                },
            },
            "packages": [{
                "bom_ref": "pypi-pydantic-core",
                "name": "pydantic-core",
                "version": "2.33.2",
                "purl": "pkg:pypi/pydantic-core@2.33.2",
                "license_expression": "MIT",
                "distribution_targets": ["REST_API"],
                "candidate_status": "LOCKED_DEPENDENCY_ARCHIVE_VERIFIED",
                "platforms": {
                    "linux": {
                        "wheel": "pydantic-core-linux.whl",
                        "wheel_sha256": "9" * 64,
                        "native_assets": [linux_asset],
                    },
                    "windows": {
                        "wheel": "pydantic-core-windows.whl",
                        "wheel_sha256": "a" * 64,
                        "native_assets": [windows_asset],
                    },
                },
            }],
        }
        sbom = {
            "components": [],
            "dependencies": [],
            "metadata": {"component": {"properties": []}},
        }

        add_python_runtime_components(
            sbom,
            runtime_inventory,
            PYTHON_RUNTIME_INVENTORY,
            "b" * 64,
        )

        component = next(
            item for item in sbom["components"]
            if item.get("purl") == "pkg:pypi/pydantic-core@2.33.2"
        )
        self.assertEqual(
            component["hashes"][0]["content"],
            runtime_inventory["packages"][0]["platforms"]["linux"][
                "wheel_sha256"
            ],
        )
        properties = {
            item["name"]: item["value"] for item in component["properties"]
        }
        self.assertEqual(properties["rust.active.crate.count"], "89")
        self.assertEqual(
            json.loads(properties["wheel.native.assets.linux"])[0]["path"],
            linux_asset["path"],
        )
        self.assertEqual(
            json.loads(properties["wheel.native.assets.windows"])[0]["path"],
            windows_asset["path"],
        )
        rest_dependency = next(
            item for item in sbom["dependencies"]
            if item["ref"] == "prdu-rest-api-runtime-lock"
        )
        self.assertEqual(rest_dependency["dependsOn"], ["pypi-pydantic-core"])

    def test_libquadmath_notice_keeps_source_and_full_license_texts(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            gcc_copyright = root / "gcc-copyright"
            lgpl2 = root / "LGPL-2"
            lgpl21 = root / "LGPL-2.1"
            gcc_copyright.write_text(
                "libquadmath/\n"
                "Copyright notice with trailing space \n"
                "LGPL-2.0-or-later\n"
                "\n"
                "libquadmath/math:\n"
                "Sun Microsystems permission notice\n"
                "\ngcc/go/gofrontend, libgo:\n",
                encoding="utf-8",
            )
            lgpl2.write_text("Complete LGPL-2 text\n", encoding="utf-8")
            lgpl21.write_text("Complete LGPL-2.1 text\n", encoding="utf-8")

            notice = create_notice(
                str(gcc_copyright), str(lgpl2), str(lgpl21)
            )

            self.assertIn("LGPL-2.0-or-later", notice)
            self.assertIn("Sun Microsystems permission notice", notice)
            self.assertIn("Complete LGPL-2 text", notice)
            self.assertIn("Complete LGPL-2.1 text", notice)
            self.assertNotIn("trailing space \n", notice)
            self.assertTrue(notice.endswith("````"))

    def test_owner_authorization_is_recorded_without_clearing_c10(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            output = root / "report"
            subprocess.run([
                sys.executable,
                str(REPOSITORY / "sdk" / "create_prl06_report.py"),
                "--evidence", str(root / "empty-evidence"),
                "--out", str(output),
                "--run-id", "test-run",
                "--commit", "test-commit",
                "--repo-root", str(root),
            ], check=True, capture_output=True, text=True)
            report = (output / "PRL06_TECHNICAL_REPORT.md").read_text(
                encoding="utf-8"
            )
            matrix = json.loads(
                (output / "commercial-matrix.json").read_text(encoding="utf-8")
            )
            gates = {gate["id"]: gate["status"] for gate in matrix["gates"]}

            self.assertIn(
                "revokes the prior owner-imposed commercial prohibition", report
            )
            self.assertIn(
                "third-party license, notice, and redistribution obligations",
                report,
            )
            self.assertIn("does not grant third-party rights", report)
            self.assertEqual(gates["C10"], "BLOCKED")
            self.assertFalse(matrix["commercial_release_approved"])
            self.assertNotIn("Do not publish or commercially redistribute", report)

    def test_new_independent_holdout_status_is_reported_separately(self):
        for holdout_step, audit_status, expected in (
            ("success", "PASS", "PASS"),
            ("failure", "PASS", "FAIL"),
            ("success", "FAIL", "FAIL"),
            ("skipped", "PASS", "BLOCKED"),
        ):
            with self.subTest(holdout=holdout_step, audit=audit_status), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                results = root / "linux"
                audit_dir = results / "independent-performance"
                audit_dir.mkdir(parents=True)
                (audit_dir / "audit.json").write_text(json.dumps({
                    "schema": "prl06-independent-performance-audit-v3",
                    "status": audit_status,
                    "repository_commit": "test-commit",
                    "run_id": "test-run",
                    "platform_name": "Linux",
                    "source_revision": "02f54e6bb4aa5805b11120a7052f0130fc25af27",
                    "memory_measurement": "process_resident_bytes",
                    "threshold": 1.10,
                    "raw_rows": 432,
                    "failed_records": [],
                    "configurations": [
                        {
                            "length": length, "requested_threads": threads,
                            "status": "PASS", "pairs": 36, "unique_seeds": 36,
                            "row_errors": [], "order_schedule_passed": True,
                            "median_paired_ratio": 1.05,
                        }
                        for length in (4096, 100000, 500000, 4194304)
                        for threads in (1, 2, 4)
                    ],
                }), encoding="utf-8")
                environment = os.environ.copy()
                environment.update({
                    "GITHUB_SHA": "test-commit",
                    "GITHUB_RUN_ID": "test-run",
                    "INDEPENDENT_HOLDOUT_RESULT": holdout_step,
                    "INDEPENDENT_AUDIT_RESULT": "success",
                })
                subprocess.run([
                    sys.executable, str(REPOSITORY / "sdk" / "create_platform_report.py"),
                    "--platform", "Linux", "--results", str(results),
                    "--out", str(results / "platform-result.json"),
                ], check=True, env=environment, capture_output=True, text=True)
                report = json.loads((results / "platform-result.json").read_text(encoding="utf-8"))
                self.assertEqual(report["checks"]["new_independent_holdout"], expected)
                self.assertEqual(report["gates"]["C08"], "BLOCKED")
                output = root / "final"
                subprocess.run([
                    sys.executable, str(REPOSITORY / "sdk" / "create_prl06_report.py"),
                    "--evidence", str(root), "--out", str(output),
                    "--run-id", "test-run", "--commit", "test-commit",
                ], check=True, capture_output=True, text=True)
                text = (output / "PRL06_TECHNICAL_REPORT.md").read_text(encoding="utf-8")
                self.assertIn(f"New independent holdout: {expected}", text)

    def test_docker_latency_report_handles_individual_and_summary_cases(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            results = root / "linux"
            results.mkdir()
            (results / "platform-result.json").write_text(json.dumps({
                "platform": "Linux",
                "commit": "test-commit",
                "run_id": "test-run",
                "checks": {},
                "gates": {},
                "docker_api": {
                    "resource_limits": {"memory_limit_bytes": 1073741824},
                    "checks": [
                        {"case": "stability-32", "latency_ns": 10},
                        {"case": "stability-32", "latency_ns": [10, 20, 30]},
                    ],
                },
            }), encoding="utf-8")
            output = root / "final"
            subprocess.run([
                sys.executable,
                str(REPOSITORY / "sdk" / "create_prl06_report.py"),
                "--evidence", str(root),
                "--out", str(output),
                "--run-id", "test-run",
                "--commit", "test-commit",
            ], check=True, capture_output=True, text=True)
            report = (output / "PRL06_TECHNICAL_REPORT.md").read_text(
                encoding="utf-8"
            )
            self.assertIn("stability-32: 3 latency samples", report)
            self.assertIn("min/median/max ns = 10/20/30", report)

    def test_independent_performance_campaign_is_reported_separately(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            results = root / "linux"
            results.mkdir()
            (results / "platform-result.json").write_text(json.dumps({
                "platform": "Linux",
                "commit": "test-commit",
                "run_id": "test-run",
                "checks": {},
                "gates": {"C08": "FAIL"},
                "performance_audit": {
                    "status": "FAIL",
                    "configurations": [{
                        "length": 4096,
                        "requested_threads": 1,
                        "effective_threads": 1,
                        "selected_reference": "n093_ws",
                        "median_paired_ratio": 1.102884242163151,
                        "pairs": 36,
                        "status": "FAIL",
                    }],
                },
                "new_independent_performance_audit": {
                    "status": "FAIL",
                    "configurations": [{
                        "length": 4096,
                        "requested_threads": 1,
                        "effective_threads": 1,
                        "selected_reference": "n093_ws",
                        "median_paired_ratio": 1.1300551505296281,
                        "pairs": 36,
                        "unique_seeds": 36,
                        "status": "FAIL",
                    }],
                },
            }), encoding="utf-8")
            output = root / "final"
            subprocess.run([
                sys.executable,
                str(REPOSITORY / "sdk" / "create_prl06_report.py"),
                "--evidence", str(root),
                "--out", str(output),
                "--run-id", "test-run",
                "--commit", "test-commit",
            ], check=True, capture_output=True, text=True)
            report = (output / "PRL06_TECHNICAL_REPORT.md").read_text(
                encoding="utf-8"
            )
            self.assertIn(
                "Held-out median warm-wall ratios", report
            )
            self.assertIn("1.102884242163151", report)
            self.assertIn(
                "New independent performance audit (separate campaign", report
            )
            self.assertIn("1.1300551505296281", report)

    def test_passing_audit_cannot_override_failed_holdout_step(self):
        with tempfile.TemporaryDirectory() as temporary:
            results = Path(temporary) / "results"
            audit_dir = results / "performance"
            audit_dir.mkdir(parents=True)
            (audit_dir / "audit.json").write_text(json.dumps({
                "schema": "prl06-independent-performance-audit-v3",
                "status": "PASS",
                "repository_commit": "test-commit",
                "run_id": "test-run",
                "platform_name": "Linux",
                "source_revision": "02f54e6bb4aa5805b11120a7052f0130fc25af27",
                "memory_measurement": "process_resident_bytes",
            }), encoding="utf-8")
            environment = os.environ.copy()
            environment.update({
                "GITHUB_SHA": "test-commit",
                "GITHUB_RUN_ID": "test-run",
                "AUDIT_RESULT": "success",
                "HOLDOUT_RESULT": "failure",
            })
            output = results / "platform-result.json"
            subprocess.run([
                sys.executable,
                str(REPOSITORY / "sdk" / "create_platform_report.py"),
                "--platform", "Linux",
                "--results", str(results),
                "--out", str(output),
            ], check=True, env=environment, capture_output=True, text=True)
            report = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(report["gates"]["C08"], "FAIL")

    def test_technology_traceability_lists_each_historical_variant(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            results = root / "results"
            results.mkdir()
            output = results / "platform-result.json"
            subprocess.run([
                sys.executable,
                str(REPOSITORY / "sdk" / "create_platform_report.py"),
                "--platform", "Linux",
                "--results", str(results),
                "--out", str(output),
            ], check=True, capture_output=True, text=True)

            report = json.loads(output.read_text(encoding="utf-8"))
            entries = {
                item["technology"]: item
                for item in report["technology_traceability"]
            }
            for name in (
                "PRL-04.1", "PRL-04.2", "PRL-04.3",
                "PRL-05", "PRL-05.1", "PRL-05.2", "PRL-05.3",
            ):
                self.assertIn(name, entries)
            self.assertFalse(entries["PRL-04.1"]["product_integrated"])
            self.assertFalse(entries["PRL-04.1"]["verified_in_current_run"])
            self.assertFalse(entries["PRL-04.1"]["used_by_selector"])

    def test_failed_holdout_remains_failed_in_commercial_report(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            results = root / "Linux" / "results"
            results.mkdir(parents=True)
            holdout = results / "holdout" / "performance-result.json"
            holdout.parent.mkdir(parents=True)
            holdout.write_text(json.dumps({
                "status": "FAIL",
                "source_revision": "frozen-test-revision",
                "configurations": [{
                    "length": 4096,
                    "requested_threads": 1,
                    "effective_threads": 1,
                    "selected_reference": "n089",
                    "median_paired_ratio": 1.5,
                    "pairs": 24,
                    "status": "FAIL",
                }],
            }), encoding="utf-8")
            audit = results / "performance" / "audit.json"
            audit.parent.mkdir(parents=True)
            audit.write_text(json.dumps({
                "schema": "prl06-independent-performance-audit-v3",
                "status": "FAIL",
                "repository_commit": "test-commit",
                "run_id": "test-run",
                "configurations": [{
                    "length": 4096,
                    "requested_threads": 1,
                    "effective_threads": 1,
                    "selected_reference": "n089",
                    "median_paired_ratio": 1.5,
                    "pairs": 24,
                    "status": "FAIL",
                }],
            }), encoding="utf-8")
            calibration = results / "calibration" / "calibration.json"
            calibration.parent.mkdir(parents=True)
            calibration.write_text(json.dumps({
                "schema": "prl06-calibration-v2",
                "status": "PASS",
                "repository_commit": "test-commit",
                "run_id": "test-run",
                "source_revision": "frozen-test-revision",
            }), encoding="utf-8")

            environment = os.environ.copy()
            environment.update({
                "GITHUB_SHA": "test-commit",
                "GITHUB_RUN_ID": "test-run",
                "HOLDOUT_RESULT": "success",
                "AUDIT_RESULT": "failure",
                "CALIBRATION_RESULT": "success",
            })
            platform_report = results / "platform-result.json"
            subprocess.run([
                sys.executable,
                str(REPOSITORY / "sdk" / "create_platform_report.py"),
                "--platform", "Linux",
                "--results", str(results),
                "--out", str(platform_report),
            ], check=True, env=environment, capture_output=True, text=True)

            platform_evidence = json.loads(
                platform_report.read_text(encoding="utf-8")
            )
            self.assertEqual(
                platform_evidence["checks"]["performance_audit"], "FAIL"
            )
            self.assertEqual(platform_evidence["gates"]["C08"], "FAIL")

            output = root / "final"
            subprocess.run([
                sys.executable,
                str(REPOSITORY / "sdk" / "create_prl06_report.py"),
                "--evidence", str(root),
                "--out", str(output),
                "--run-id", "test-run",
                "--commit", "test-commit",
                "--ref", "test-ref",
            ], check=True, capture_output=True, text=True)

            matrix = json.loads(
                (output / "commercial-matrix.json").read_text(encoding="utf-8")
            )
            report = (output / "PRL06_TECHNICAL_REPORT.md").read_text(
                encoding="utf-8"
            )
            c08 = next(gate for gate in matrix["gates"] if gate["id"] == "C08")
            self.assertEqual(c08["status"], "FAIL")
            self.assertIn("Frozen source: `frozen-test-revision`", report)
            self.assertIn("Performance validation: FAIL", report)
            self.assertIn("| 1.5 | 24 | FAIL |", report)

    def test_missing_evidence_never_passes_when_steps_say_success(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            results = root / "results"
            results.mkdir()
            environment = os.environ.copy()
            environment.update({
                "GITHUB_SHA": "test-commit",
                "GITHUB_RUN_ID": "test-run",
                "NATIVE_RESULT": "success",
                "UNIT_RESULT": "success",
                "EXACTNESS_RESULT": "success",
                "CALIBRATION_RESULT": "success",
                "HOLDOUT_RESULT": "success",
                "AUDIT_RESULT": "success",
                "WHEEL_RESULT": "success",
                "DOCKER_RESULT": "success",
                "MANIFEST_RESULT": "success",
                "DOCS_RESULT": "success",
            })
            output = results / "platform-result.json"
            subprocess.run([
                sys.executable,
                str(REPOSITORY / "sdk" / "create_platform_report.py"),
                "--platform", "Linux",
                "--results", str(results),
                "--out", str(output),
            ], check=True, env=environment, capture_output=True, text=True)
            report = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(report["checks"]["exactness"], "BLOCKED")
            self.assertEqual(report["checks"]["performance_audit"], "BLOCKED")
            self.assertEqual(report["checks"]["docker_api"], "BLOCKED")
            self.assertNotIn("PASS", report["gates"].values())

    def test_failed_holdout_without_audit_is_not_reported_as_blocked(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            results = root / "results"
            results.mkdir()
            environment = os.environ.copy()
            environment.update({
                "GITHUB_SHA": "test-commit",
                "GITHUB_RUN_ID": "test-run",
                "CALIBRATION_RESULT": "success",
                "FFTW_RESULT": "success",
                "HOLDOUT_RESULT": "failure",
                "AUDIT_RESULT": "skipped",
            })
            output = results / "platform-result.json"
            subprocess.run([
                sys.executable,
                str(REPOSITORY / "sdk" / "create_platform_report.py"),
                "--platform", "Linux",
                "--results", str(results),
                "--out", str(output),
            ], check=True, env=environment, capture_output=True, text=True)
            report = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(report["checks"]["performance_audit"], "FAIL")
            self.assertEqual(report["gates"]["C08"], "FAIL")

    def test_evidence_from_another_commit_fails_closed(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            results = root / "results"
            exactness = results / "exactness"
            exactness.mkdir(parents=True)
            (exactness / "exactness-result.json").write_text(json.dumps({
                "schema": "prl06-exactness-v1",
                "status": "PASS",
                "repository_commit": "old-commit",
                "run_id": "test-run",
            }), encoding="utf-8")
            environment = os.environ.copy()
            environment.update({
                "GITHUB_SHA": "test-commit",
                "GITHUB_RUN_ID": "test-run",
                "EXACTNESS_RESULT": "success",
            })
            output = results / "platform-result.json"
            subprocess.run([
                sys.executable,
                str(REPOSITORY / "sdk" / "create_platform_report.py"),
                "--platform", "Linux",
                "--results", str(results),
                "--out", str(output),
            ], check=True, env=environment, capture_output=True, text=True)
            report = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(report["checks"]["exactness"], "FAIL")
            self.assertEqual(report["gates"]["C02"], "FAIL")

    def test_exactness_cannot_pass_with_incomplete_exhaustive_enumeration(self):
        with tempfile.TemporaryDirectory() as temporary:
            results = Path(temporary) / "results"
            exactness = results / "exactness"
            exactness.mkdir(parents=True)
            (exactness / "exactness-result.json").write_text(json.dumps({
                "schema": "prl06-exactness-v1",
                "status": "PASS",
                "repository_commit": "test-commit",
                "run_id": "test-run",
                "platform_name": "Linux",
                "source_revision": (
                    "02f54e6bb4aa5805b11120a7052f0130fc25af27"
                ),
                "exhaustive_balanced_inputs_expected": 17576,
                "exhaustive_balanced_inputs_recorded": 17575,
                "exhaustive_balanced_lengths": [2, 4, 6, 8, 10, 12, 14, 16],
                "exhaustive_engine_comparisons_expected": 70304,
                "exhaustive_engine_comparisons_recorded": 70304,
                "failures": 0,
            }), encoding="utf-8")
            environment = os.environ.copy()
            environment.update({
                "GITHUB_SHA": "test-commit",
                "GITHUB_RUN_ID": "test-run",
                "EXACTNESS_RESULT": "success",
            })
            output = results / "platform-result.json"
            subprocess.run([
                sys.executable,
                str(REPOSITORY / "sdk" / "create_platform_report.py"),
                "--platform", "Linux",
                "--results", str(results),
                "--out", str(output),
            ], check=True, env=environment, capture_output=True, text=True)
            report = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(report["checks"]["exactness"], "FAIL")
            self.assertEqual(report["gates"]["C02"], "FAIL")

    def test_workspace_ownership_failure_blocks_c03_even_with_pass_status(self):
        with tempfile.TemporaryDirectory() as temporary:
            results = Path(temporary) / "results"
            contracts = results / "workspace-contracts"
            contracts.mkdir(parents=True)
            (contracts / "contracts.json").write_text(json.dumps({
                "schema": "prl06-workspace-contracts-v1",
                "status": "PASS",
                "repository_commit": "test-commit",
                "run_id": "test-run",
                "platform_name": "Linux",
                "source_revision": (
                    "02f54e6bb4aa5805b11120a7052f0130fc25af27"
                ),
                "exclusive_workspace_ownership": False,
                "reuse": True,
                "close_and_release": True,
                "exact_pairs": 24,
            }), encoding="utf-8")
            environment = os.environ.copy()
            environment.update({
                "GITHUB_SHA": "test-commit",
                "GITHUB_RUN_ID": "test-run",
                "WORKSPACE_RESULT": "success",
            })
            output = results / "platform-result.json"
            subprocess.run([
                sys.executable,
                str(REPOSITORY / "sdk" / "create_platform_report.py"),
                "--platform", "Linux",
                "--results", str(results),
                "--out", str(output),
            ], check=True, env=environment, capture_output=True, text=True)
            report = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(report["checks"]["workspace_contracts"], "FAIL")
            self.assertEqual(report["gates"]["C03"], "FAIL")


if __name__ == "__main__":
    unittest.main()
