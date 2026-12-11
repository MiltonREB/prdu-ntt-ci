import hashlib
import json
import zipfile
from pathlib import Path


BASE_MATRIX = (
    "prl/evidence/PRL06_COMMERCIAL_MATRIX_CURRENT_20261210_V6.json"
)
BUILD_EVIDENCE = Path(
    "prl06-results/local-revalidation-32dbf2b/c01-native-linux-v1"
)
OUTPUT = Path(
    "prl/evidence/PRL06_COMMERCIAL_MATRIX_CURRENT_20261211_V1.json"
)
WHEEL_EVIDENCE = (
    BUILD_EVIDENCE / "wheel-reproducibility-with-epoch-v1"
)
EXPECTED_COMMIT = "32dbf2b815fc2a7b8d01f405451237e42858df54"
EXPECTED_SOURCE = "02f54e6bb4aa5805b11120a7052f0130fc25af27"
EXPECTED_BUNDLE = (
    "18536f1845058ae29b356fbc6392f6ef08e9ab4c200ea885d121aaf78f40dbc4"
)


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def sha256_file(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify_manifest(directory):
    manifest = directory / "SHA256SUMS"
    for line in manifest.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        expected, relative = line.split(maxsplit=1)
        artifact = (directory / relative).resolve()
        if not artifact.is_relative_to(directory.resolve()):
            raise ValueError(f"Evidence path escapes its directory: {relative}")
        if sha256_file(artifact) != expected:
            raise ValueError(f"Evidence hash mismatch: {artifact}")


def main():
    root = Path(__file__).resolve().parents[1]
    matrix = read_json(root / BASE_MATRIX)
    evidence_dir = root / BUILD_EVIDENCE
    verify_manifest(evidence_dir)

    reproducibility_path = evidence_dir / "native-reproducibility.json"
    reproducibility = read_json(reproducibility_path)
    builds = [
        read_json(evidence_dir / "native-a" / "build-manifest.json"),
        read_json(evidence_dir / "native-b" / "build-manifest.json"),
    ]
    if (
        reproducibility["status"] != "PASS"
        or reproducibility["missing_from_left"]
        or reproducibility["missing_from_right"]
        or reproducibility["mismatched"]
        or len(builds[0]["native_assets"]) != 7
        or builds[0]["native_assets"] != builds[1]["native_assets"]
        or any(item["status"] != "PASS" for item in builds)
        or any(item["repository_commit"] != EXPECTED_COMMIT for item in builds)
        or any(item["repository_clean"] is not True for item in builds)
        or any(item["source_revision"] != EXPECTED_SOURCE for item in builds)
        or any(item["bundle_sha256"] != EXPECTED_BUNDLE for item in builds)
        or any(item["platform_name"] != "Linux" for item in builds)
        or any(item["architecture"] != "x86_64" for item in builds)
    ):
        raise ValueError("Current Linux native build evidence is incomplete")

    verify_manifest(root / WHEEL_EVIDENCE)
    wheel_report = read_json(root / WHEEL_EVIDENCE / "verification.json")
    wheel_a = root / WHEEL_EVIDENCE / "wheel-c.whl"
    wheel_b = root / WHEEL_EVIDENCE / "wheel-d.whl"
    wheel_sha256 = sha256_file(wheel_a)
    tests = (root / WHEEL_EVIDENCE / "consumer-tests.log").read_text(
        encoding="utf-8"
    )
    build_versions = (
        root / WHEEL_EVIDENCE / "build-freeze.txt"
    ).read_text(encoding="utf-8")
    consumer_versions = (
        root / WHEEL_EVIDENCE / "consumer-freeze.txt"
    ).read_text(encoding="utf-8")
    with zipfile.ZipFile(wheel_a) as archive:
        wheel_members = set(archive.namelist())
    required_assets = {
        "prdu_ntt/_native/libgomp.so.1",
        "prdu_ntt/_native/libn089.so",
        "prdu_ntt/_native/libn0921.so",
        "prdu_ntt/_native/libn093.so",
        "prdu_ntt/_native/libn093_workspace.so",
        "prdu_ntt/_native/libprdu_ntt.so",
        "prdu_ntt/_native/thread_router.exe",
    }
    if (
        wheel_report["status"] != "PASS"
        or wheel_report["mismatched"]
        or wheel_report["missing_from_left"]
        or wheel_report["missing_from_right"]
        or sha256_file(wheel_b) != wheel_sha256
        or len(wheel_report["left_hashes"]) != 1
        or next(iter(wheel_report["left_hashes"].values())) != wheel_sha256
        or not required_assets.issubset(wheel_members)
        or "Ran 29 tests" not in tests
        or "\nOK\n" not in tests
        or "setuptools==80.9.0" not in build_versions
        or "wheel==0.45.1" not in build_versions
        or "numpy==2.3.5" not in consumer_versions
        or "pydantic_core==2.33.2" not in consumer_versions
    ):
        raise ValueError("Clean Linux wheel evidence is incomplete")

    matrix["schema"] = "prl06-commercial-matrix-current-v7"
    matrix["record_id"] = "PRL06-COMMERCIAL-MATRIX-CURRENT-2026-12-11-V1"
    matrix["assessment_date"] = "2026-12-11"
    matrix["assessment_basis_commit"] = EXPECTED_COMMIT
    matrix["assessment_worktree_clean"] = False
    matrix["assessment_tracked_worktree_clean"] = True
    matrix["private_local_evidence_untracked"] = True

    c01 = next(item for item in matrix["gates"] if item["id"] == "C01")
    reproducibility_sha = sha256_file(reproducibility_path)
    c01.update({
        "status": "PENDING",
        "evidence": (
            "Two isolated Linux WSL2 native builds and two Linux wheels from "
            "commit 32dbf2b matched byte-for-byte, using the verified frozen "
            "bundle/source and CI SOURCE_DATE_EPOCH. The first diagnostic wheel "
            "attempt without that epoch had generated metadata timestamps differ "
            "and omitted libgomp; it is retained as a negative, non-candidate "
            "result. Linux native/wheel reproducibility is now verified; Windows "
            "builds and current hosted CI remain outstanding, so C01 stays PENDING."
        ),
        "current_candidate_status": "PENDING",
        "candidate_applicability": "PARTIAL",
        "identity_basis": (
            "Current Linux native outputs and wheels reproduce in separate "
            "build directories and bind to the frozen bundle/source revision. "
            "No Windows build or complete two-platform candidate rebuild is "
            "asserted."
        ),
        "evidence_scope": {
            "historical_run_id": 46900570469,
            "current_candidate_artifacts": (
                f"Seven native asset hashes and Linux wheel SHA-256 "
                f"{wheel_sha256}; see private local evidence manifests."
            ),
            "current_ci": "NOT_RUN",
        },
    })
    c06 = next(item for item in matrix["gates"] if item["id"] == "C06")
    c06["evidence"] = (
        f"Current Linux wheel {wheel_sha256} was built reproducibly twice "
        "with the required native runtime assets, installed in a fresh "
        "Python 3.13.18 environment using the hash-locked API dependencies, "
        "and passed all 29 package tests with PYTHONPATH unset. A current "
        "Windows candidate wheel and clean install are unavailable; C06 "
        "remains PENDING."
    )
    c06["identity_basis"] = (
        "The current Linux wheel is bound to the reproducible native build and "
        "was installed and tested independently. The matching current Windows "
        "wheel and clean installation are still absent."
    )
    c12 = next(item for item in matrix["gates"] if item["id"] == "C12")
    c12["evidence"] = (
        f"Current Linux wheel {wheel_sha256} installed in a clean Python "
        "3.13.18 environment with hash-locked dependencies and passed 29 "
        "package tests; the Linux SDK clean-install contract and local Docker "
        "runtime checks remain recorded. Windows wheel/SDK installation and "
        "the final combined distribution are unavailable, so C12 remains "
        "PENDING."
    )
    c12["identity_basis"] = (
        "Linux wheel and SDK clean-environment evidence is current and the "
        "local Docker runtime passes. Windows installation and the final "
        "combined distribution are not yet verified."
    )

    matrix["local_revalidation"]["c01_linux_native"] = {
        "scope": "Two isolated WSL2 Linux x86_64 native builds; no core edits.",
        "evidence_directory": str(BUILD_EVIDENCE).replace("\\", "/"),
        "hash_manifest": str(
            BUILD_EVIDENCE / "SHA256SUMS"
        ).replace("\\", "/"),
        "reproducibility_report": str(
            BUILD_EVIDENCE / "native-reproducibility.json"
        ).replace("\\", "/"),
        "reproducibility_report_sha256": reproducibility_sha,
        "native_asset_count": len(builds[0]["native_assets"]),
        "compiler": builds[0]["compiler"],
        "python": builds[0]["python"].split()[0],
        "source_revision": EXPECTED_SOURCE,
        "bundle_sha256": EXPECTED_BUNDLE,
        "status": "PASS",
        "commercial_gate_status": "PARTIAL_PENDING_WINDOWS_AND_WHEELS",
    }
    matrix["local_revalidation"]["linux_wheel"] = {
        "scope": "Two Linux WSL2 wheel builds; Python 3.13.18 clean consumer venv.",
        "source_date_epoch": 1796948747,
        "wheel_sha256": wheel_sha256,
        "native_assets_present": sorted(required_assets),
        "build_dependencies": ["setuptools==80.9.0", "wheel==0.45.1"],
        "consumer_dependencies_hash_locked": True,
        "consumer_test_count": 29,
        "consumer_test_status": "PASS",
        "initial_diagnostic_attempt": {
            "status": "FAIL",
            "reason": (
                "The non-candidate probe omitted SOURCE_DATE_EPOCH and "
                "libgomp.so.1; generated dist-info timestamps differed."
            ),
            "evidence_path": (
                "prl06-results/local-revalidation-32dbf2b/"
                "c01-native-linux-v1/wheel-reproducibility"
            ),
            "preserved": True,
        },
        "c01_status": "PARTIAL_PENDING_WINDOWS",
        "c06_status": "PENDING_WINDOWS",
        "c12_status": "PARTIAL_PENDING_WINDOWS_AND_COMBINED_DISTRIBUTION",
    }
    matrix["evidence_paths"] = sorted(set(
        matrix.get("evidence_paths", [])
        + [
            str(BUILD_EVIDENCE / "SHA256SUMS").replace("\\", "/"),
            str(reproducibility_path.relative_to(root)).replace("\\", "/"),
            str(
                WHEEL_EVIDENCE / "SHA256SUMS"
            ).replace("\\", "/"),
        ]
    ))
    matrix["commercial_release_approved"] = False

    output = root / OUTPUT
    output.write_text(
        json.dumps(matrix, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(
        f"Wrote {output}; C01 remains PENDING after Linux reproducibility PASS, "
        "C06/C08/C10/C12 unchanged."
    )


if __name__ == "__main__":
    main()
