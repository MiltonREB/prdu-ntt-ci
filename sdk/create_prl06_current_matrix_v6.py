import hashlib
import json
from pathlib import Path


BASE_MATRIX = (
    "prl/evidence/PRL06_COMMERCIAL_MATRIX_CURRENT_20261210_V5.json"
)
LOCAL_RESULTS = Path("prl06-results/local-revalidation-67b3c11")
HOLDOUT = LOCAL_RESULTS / "independent-holdout-local-67b3c11-v1"
AUDIT = LOCAL_RESULTS / "independent-audit-local-67b3c11-v1/audit.json"
DOCKER_RESULT = LOCAL_RESULTS / "docker-api-result.json"
DOCKER_IMAGE_IDENTITY = LOCAL_RESULTS / "docker-image-identity.txt"
DOCKER_IMAGE_TAR = LOCAL_RESULTS / "prdu-ntt-unified-linux.tar"
DOCKER_SBOM = LOCAL_RESULTS / "docker-sbom.cdx.json"
OUTPUT = Path(
    "prl/evidence/PRL06_COMMERCIAL_MATRIX_CURRENT_20261210_V6.json"
)
def sha256_file(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def verify_hash_manifest(root, manifest_path):
    for line in manifest_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        expected, recorded_path = line.split(maxsplit=1)
        repository_marker = f"/{root.name}/"
        if repository_marker not in recorded_path:
            raise ValueError(f"Unexpected manifest path: {recorded_path}")
        relative = recorded_path.split(repository_marker, 1)[1]
        artifact = root.joinpath(*relative.split("/")).resolve()
        if not artifact.is_relative_to(root):
            raise ValueError(f"Manifest path escapes repository: {recorded_path}")
        if sha256_file(artifact) != expected:
            raise ValueError(f"Hash mismatch: {artifact}")


def gate(matrix, gate_id):
    return next(item for item in matrix["gates"] if item["id"] == gate_id)


def make_matrix(root):
    root = Path(root).resolve()
    matrix = read_json(root / BASE_MATRIX)
    assessment_path = HOLDOUT / "local-assessment.json"
    assessment = read_json(root / assessment_path)
    performance_path = HOLDOUT / "performance-result.json"
    performance = read_json(root / performance_path)
    audit = read_json(root / AUDIT)
    docker_result = read_json(root / DOCKER_RESULT)
    docker_sbom = read_json(root / DOCKER_SBOM)

    verify_hash_manifest(
        root, root / LOCAL_RESULTS / "independent-holdout-hashes-v1.sha256"
    )
    docker_hash_manifest = next(
        (root / LOCAL_RESULTS).glob("docker-artifact-hashes.sha256*")
    )
    docker_test_manifest = next(
        (root / LOCAL_RESULTS).glob("docker-test-evidence.sha256*")
    )
    verify_hash_manifest(root, docker_hash_manifest)
    verify_hash_manifest(root, docker_test_manifest)

    campaign = assessment["campaign"]
    expected_failures = {
        (100000, 4): 1.1192525938835982,
        (500000, 4): 1.535533351586997,
    }
    failures = {
        (item["length"], item["requested_threads"]): item[
            "median_paired_ratio"
        ]
        for item in performance["configurations"]
        if item["status"] == "FAIL"
    }
    if (
        performance["status"] != "FAIL"
        or audit["status"] != "FAIL"
        or len(performance["configurations"]) != 12
        or campaign["status"] != "FAIL"
        or campaign["threshold"] != 1.10
        or failures != expected_failures
        or audit.get("failed_records") != []
    ):
        raise ValueError("Independent holdout evidence does not match assessment")
    for item in assessment["evidence"].values():
        if "path" in item and item.get("sha256"):
            evidence_path = (HOLDOUT / item["path"]).resolve()
            if sha256_file(evidence_path) != item["sha256"]:
                raise ValueError(f"Holdout evidence hash mismatch: {evidence_path}")

    stability = next(
        item for item in docker_result["checks"]
        if item["case"] == "stability-32"
    )
    saturation = next(
        item for item in docker_result["checks"]
        if item["case"] == "native-saturation"
    )
    docker_limits = docker_result["resource_limits"]
    docker_tests = next(
        (root / LOCAL_RESULTS).glob("docker-api-unit-tests.log*")
    ).read_text(encoding="utf-8")
    image_identity = (root / DOCKER_IMAGE_IDENTITY).read_text(
        encoding="utf-8"
    ).split()
    image_digest = image_identity[0]
    if (
        docker_result["status"] != "PASS"
        or not all(item["status"] == "PASS" for item in docker_result["checks"])
        or stability.get("requests") != 32
        or stability["status"] != "PASS"
        or saturation.get("requests") != 10
        or saturation.get("accepted") < 1
        or saturation.get("rejected") < 1
        or saturation["status"] != "PASS"
        or docker_limits["memory_limit_bytes"] != 1 << 30
        or docker_limits["nano_cpus_limit"] != 2_000_000_000
        or "Ran 10 tests" not in docker_tests
        or "\nOK" not in docker_tests
        or "test_cancelled_active_and_queued_rest_requests_do_not_run_queued_work"
        not in docker_tests
    ):
        raise ValueError("Docker C07 acceptance evidence is incomplete")

    image_sha256 = image_digest.removeprefix("sha256:")
    if len(image_sha256) != 64:
        raise ValueError("Docker image identity is malformed")
    docker_sbom_components = docker_sbom.get("components", [])
    docker_licensed_components = sum(
        bool(item.get("licenses")) for item in docker_sbom_components
    )
    docker_result_sha256 = sha256_file(root / DOCKER_RESULT)
    image_tar_sha256 = sha256_file(root / DOCKER_IMAGE_TAR)

    matrix["schema"] = "prl06-commercial-matrix-current-v6"
    matrix["record_id"] = "PRL06-COMMERCIAL-MATRIX-CURRENT-2026-12-10-V6"
    matrix["assessment_basis_commit"] = "67b3c118adea850a517db77f176d24ae1f53a410"
    matrix["assessment_worktree_clean"] = False
    matrix["status_reuse_policy"] = (
        matrix["status_reuse_policy"]
        + " Local Linux/WSL evidence is explicitly scoped and does not stand "
        "in for hosted Windows/Linux campaign results."
    )

    c07 = gate(matrix, "C07")
    c07.update({
        "status": "PASS",
        "evidence": (
            f"Local Linux Docker candidate {image_digest} passed all "
            f"{len(docker_result['checks'])} REST checks; 10 API unit tests "
            "passed, including active/queued cancellation. The protocol's 32 "
            "repeated requests passed; 10 simultaneous length-2^20 requests "
            f"produced {saturation['accepted']} complete HTTP 200 responses "
            f"and {saturation['rejected']} HTTP 503 capacity rejection under "
            "the 1 GiB/2-CPU limit. This is local Docker evidence, not hosted CI."
        ),
        "current_candidate_status": "PASS",
        "candidate_applicability": "LOCAL_LINUX_DOCKER_CONTRACT_VERIFIED",
        "identity_basis": (
            "The local image was built from the candidate Dockerfile and "
            "runtime lock. Authentication, binary/JSON requests, invalid "
            "inputs, request limits, 32 repeated requests, cancellation, "
            "saturation, configured limits, and observed resource use passed."
        ),
        "evidence_scope": {
            "historical_run_id": 46900570469,
            "current_candidate_artifacts": (
                f"Image {image_digest}; saved image archive SHA-256 "
                f"{image_tar_sha256}; Docker API result SHA-256 "
                f"{docker_result_sha256}."
            ),
            "current_ci": "NOT_RUN",
        },
    })

    c08 = gate(matrix, "C08")
    c08["evidence"] = c08["evidence"].replace(
        "The preregistered 480010-480045 revalidation was not run; "
        "adapter microbenchmarks are diagnostic only.",
        "Adapter microbenchmarks remain diagnostic only.",
    )
    c08["evidence"] = (
        c08["evidence"]
        + " The local preregistered 480010-480045 holdout has now completed "
        "under WSL2 Linux: 10 of 12 configurations passed, while length "
        "100000/4 threads (1.1192525938835982) and length 500000/4 threads "
        "(1.535533351586997) failed the same 1.10 threshold. The auditor "
        "reported zero invalid records. These local results do not replace "
        "the historical campaign or constitute hosted cross-platform C08."
    )
    c08["current_candidate_status"] = "FAIL"
    c08["candidate_applicability"] = "FAILURE_CONFIRMED_BY_LOCAL_REVALIDATION"
    c08["identity_basis"] = (
        "The unchanged threshold is exceeded in two configurations of the "
        "local preregistered independent holdout; the historical 4096/one-"
        "thread failures remain unchanged. No passing status is inferred from "
        "the ten configurations that met the limit."
    )

    c10 = gate(matrix, "C10")
    c10["evidence"] = (
        c10["evidence"]
        + f" A local Docker CycloneDX {docker_sbom.get('specVersion')} SBOM "
        f"now exists for the tested image with {len(docker_sbom_components)} "
        f"components, of which {docker_licensed_components} have license "
        "metadata. It does not satisfy the required CycloneDX 1.6 and complete "
        "notice coverage; Windows SBOM remains absent. Independent human review "
        "was waived by the owner. "
        "C10 stays BLOCKED."
    )
    c10["identity_basis"] = (
        "Local image inventory exists but is not a compliant, complete "
        "candidate-bound CycloneDX 1.6 inventory. Windows SBOM, full applicable "
        "notices remain outstanding. Independent human review was waived by "
        "the owner."
    )

    c12 = gate(matrix, "C12")
    c12["evidence"] = (
        c12["evidence"].replace(
            "Windows SDK/wheel, Docker image, complete notices, and final "
            "combined distribution are not available.",
            "The Docker image was built and its REST runtime tested locally; "
            "Windows SDK/wheel, complete notices, and final combined "
            "distribution remain unavailable.",
        )
    )
    c12["identity_basis"] = (
        "The Linux wheel and SDK have clean-environment evidence, and a local "
        "Docker image passed its runtime checks. Windows and the final combined "
        "distribution remain unavailable."
    )

    matrix["local_revalidation"] = {
        "scope": "Local WSL2 Linux; no hosted workflow or remote transfer.",
        "docker": {
            "image_digest": image_digest,
            "image_archive_sha256": image_tar_sha256,
            "api_result_path": str(DOCKER_RESULT).replace("\\", "/"),
            "api_result_sha256": docker_result_sha256,
            "api_status": docker_result["status"],
            "rest_checks": len(docker_result["checks"]),
            "api_unit_tests": 10,
            "repeated_requests": stability["requests"],
            "saturation_requests": saturation["requests"],
            "saturation_accepted": saturation["accepted"],
            "saturation_rejected": saturation["rejected"],
            "memory_limit_bytes": docker_limits["memory_limit_bytes"],
            "nano_cpus_limit": docker_limits["nano_cpus_limit"],
            "observed_memory": docker_limits["stats"]["MemUsage"],
            "sbom_spec_version": docker_sbom.get("specVersion"),
            "sbom_components": len(docker_sbom_components),
            "sbom_components_with_license_metadata": docker_licensed_components,
            "c07_status": "PASS",
            "c10_status": "BLOCKED",
        },
        "c08": {
            "assessment_path": str(assessment_path).replace("\\", "/"),
            "assessment_sha256": sha256_file(root / assessment_path),
            "performance_result_sha256": sha256_file(root / performance_path),
            "audit_sha256": sha256_file(root / AUDIT),
            "threshold": campaign["threshold"],
            "passed_configurations": campaign["passed_configurations"],
            "failed_configurations": campaign["failed_configurations"],
            "failure_details": campaign["failure_details"],
            "status": "FAIL",
        },
    }
    matrix["performance_snapshot"]["local_independent_holdout"] = (
        matrix["local_revalidation"]["c08"]
    )
    matrix["summary"]["pass"] += 1
    matrix["summary"]["pending"] -= 1
    matrix["summary"]["commercial_progress_percent"] = round(
        matrix["summary"]["pass"] / matrix["summary"]["total"] * 100, 2
    )
    matrix["commercial_progress_percent"] = (
        matrix["summary"]["commercial_progress_percent"]
    )
    matrix["evidence_paths"] = sorted(set(
        matrix.get("evidence_paths", [])
        + [
            str(assessment_path).replace("\\", "/"),
            str(DOCKER_RESULT).replace("\\", "/"),
            str(DOCKER_IMAGE_IDENTITY).replace("\\", "/"),
        ]
    ))
    matrix["remote_campaign"]["preconditions"] = [
        item.replace(
            "Run Docker validation on a hosted Linux runner; local Docker "
            "Desktop cannot currently report cache usage.",
            "Run hosted Linux Docker validation to complement the passing "
            "local Linux container evidence.",
        )
        for item in matrix["remote_campaign"]["preconditions"]
    ]
    return matrix


def main():
    root = Path(__file__).resolve().parents[1]
    matrix = make_matrix(root)
    output = root / OUTPUT
    output.write_text(
        json.dumps(matrix, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(
        f"Wrote {output} ({matrix['summary']['pass']}/"
        f"{matrix['summary']['total']} PASS; C08 FAIL; C10 BLOCKED)"
    )


if __name__ == "__main__":
    main()
