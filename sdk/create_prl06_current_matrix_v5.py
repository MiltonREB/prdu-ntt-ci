import argparse
import hashlib
import json
import subprocess
import zipfile
from pathlib import Path


BASE_MATRIX = "prl/evidence/PRL06_COMMERCIAL_MATRIX_CURRENT_20261210_V4.json"
HISTORICAL_MATRIX = (
    "prl/evidence/historical/prl06-run-46900570469/commercial-matrix.json"
)
CANDIDATE_SBOM = (
    "prl/evidence/third-party/PRL06_CANDIDATE_LINUX_SBOM_20261210_V4.json"
)
SBOM_V5 = (
    "prl/evidence/third-party/PRL06_CANDIDATE_LINUX_SBOM_20261210_V5.json"
)
RUNTIME_INVENTORY = (
    "prl/evidence/third-party/"
    "PRL06_PYTHON_RUNTIME_DEPENDENCY_INVENTORY_20261210_V1.json"
)
C10_EVALUATION = "prl/evidence/PRL06_C10_EVALUATION_20261210_V7.json"
BASELINE_BENCHMARK = (
    "prl/evidence/PRL06_C08_ADAPTER_BASELINE_20261210_V4.json"
)
OPTIMIZED_BENCHMARK = (
    "prl/evidence/PRL06_C08_ADAPTER_OPTIMIZED_20261210_V6.json"
)
PRIVATE_BUNDLE = (
    "prl/artifacts/private/PRL06_candidate_15bca79_artifacts.zip"
)
WORKSPACE_ENGINE = "sdk/python/prdu_ntt/engine.py"
OUTPUT_MATRIX = "prl/evidence/PRL06_COMMERCIAL_MATRIX_CURRENT_20261210_V5.json"
LOCAL_INFRASTRUCTURE = (
    "prl/evidence/PRL06_LOCAL_INFRASTRUCTURE_SNAPSHOT_20261210_V1.json"
)


GATE_REVIEWS = {
    "C01": {
        "candidate_applicability": "PARTIAL",
        "identity_basis": (
            "All ten Linux candidate artifacts match their V4 SBOM hashes and "
            "were recovered from a deterministic private bundle. A fresh native "
            "and wheel build on both platforms is still absent."
        ),
    },
    "C02": {
        "candidate_applicability": "APPLIES_TO_FROZEN_KERNELS",
        "identity_basis": (
            "The frozen source revision and bundle hash are unchanged; no "
            "mathematical kernel was modified. Adapter-only workspace changes "
            "do not alter the exactness result for the currently packaged "
            "candidate."
        ),
    },
    "C03": {
        "candidate_applicability": "APPLIES_TO_UNCHANGED_CANDIDATE_ARTIFACTS",
        "identity_basis": (
            "The packaged wheel and native artifact hashes are unchanged from "
            "the tested candidate. The workspace adapter has additional Linux "
            "tests, but those source changes are not in the existing wheel."
        ),
    },
    "C04": {
        "candidate_applicability": "APPLIES_TO_UNCHANGED_NATIVE_BUILD_INPUTS",
        "identity_basis": (
            "The frozen bundle and native build inputs are unchanged from the "
            "historical Linux/Windows build. Windows candidate output hashes "
            "are not present in the current Linux SBOM."
        ),
    },
    "C05": {
        "candidate_applicability": "APPLIES_TO_UNCHANGED_ABI_CONTRACT",
        "identity_basis": (
            "The public C ABI and native implementation are unchanged; the "
            "current Linux SDK/native artifact hashes match the candidate SBOM. "
            "No new Windows artifact hash is asserted."
        ),
    },
    "C06": {
        "candidate_applicability": "PARTIAL",
        "identity_basis": (
            "The Linux candidate wheel hash and clean-install evidence are "
            "available. A current Windows candidate wheel and clean install "
            "remain absent, so the multiplatform gate remains pending."
        ),
    },
    "C07": {
        "candidate_applicability": "NOT_REVALIDATED",
        "identity_basis": (
            "The latest local snapshot records a failed read-only docker system "
            "df due to missing overlayfs snapshot metadata. No Docker build, "
            "REST run, or cleanup was attempted."
        ),
    },
    "C08": {
        "candidate_applicability": "FAILURE_REMAINS_APPLICABLE",
        "identity_basis": (
            "Both distinct historical holdouts exceed the unchanged 1.10 "
            "threshold. Adapter microbenchmarks are not the preregistered "
            "holdout and cannot replace this FAIL."
        ),
    },
    "C09": {
        "candidate_applicability": "APPLIES_TO_UNCHANGED_VALIDATION_CONTRACT",
        "identity_basis": (
            "The input-validation function is unchanged from the audited "
            "revision; Linux tests pass, including the balanced-looking "
            "nonbinary input bytes([1,1,2,2])."
        ),
    },
    "C10": {
        "candidate_applicability": "BLOCKED",
        "identity_basis": (
            "The fail-closed evaluator has 10 checks: eight verified and two "
            "false. Windows and Docker SBOMs, complete notices, complete "
            "platform Rust linkage remain unavailable. The owner waived "
            "mandatory independent human review; technical and rights evidence "
            "requirements remain."
        ),
    },
    "C11": {
        "candidate_applicability": "APPLIES_TO_CURRENT_DOCUMENTATION",
        "identity_basis": (
            "The current documentation check passes all three required files; "
            "the historical campaign documentation approval is retained on "
            "that current check, not by status inheritance alone."
        ),
    },
    "C12": {
        "candidate_applicability": "PARTIAL",
        "identity_basis": (
            "The Linux wheel and sanitized SDK have local clean-environment "
            "evidence. Windows, Docker, and the final combined distribution "
            "remain unavailable."
        ),
    },
}


def sha256_bytes(value):
    return hashlib.sha256(value).hexdigest()


def read_json(root, relative):
    return json.loads((root / relative).read_text(encoding="utf-8"))


def git_value(root, *arguments):
    return subprocess.run(
        ["git", "-C", str(root), *arguments],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


def component_property(sbom, name):
    properties = sbom.get("metadata", {}).get("component", {}).get(
        "properties", []
    )
    return next(
        item["value"] for item in properties
        if item.get("name") == name
    )


def single_configuration(audit):
    configurations = audit.get("configurations")
    if not isinstance(configurations, list):
        raise ValueError("Historical performance record has no configurations")
    matches = [
        item for item in configurations
        if item.get("length") == 4096 and item.get("requested_threads") == 1
    ]
    if len(matches) != 1:
        raise ValueError(
            "Historical performance record must have one 4096/one-thread row"
        )
    return matches[0]


def make_matrix(root):
    root = Path(root).resolve()
    base = read_json(root, BASE_MATRIX)
    historical = read_json(root, HISTORICAL_MATRIX)
    infrastructure = read_json(root, LOCAL_INFRASTRUCTURE)
    candidate_sbom = read_json(root, CANDIDATE_SBOM)
    c10 = read_json(root, C10_EVALUATION)
    baseline_benchmark = read_json(root, BASELINE_BENCHMARK)
    optimized_benchmark = read_json(root, OPTIMIZED_BENCHMARK)

    historical_path = root / HISTORICAL_MATRIX
    if (
        base["latest_historical_campaign"]["matrix_sha256"]
        != sha256_bytes(historical_path.read_bytes())
    ):
        raise ValueError("historical campaign matrix hash does not match V4")
    docker_snapshot = infrastructure.get("docker", {})
    if (
        infrastructure.get("schema")
        != "prl06-local-infrastructure-snapshot-v1"
        or infrastructure.get("branch") != "release/prl06-unified"
        or docker_snapshot.get("version_command_status") != "PASS"
        or docker_snapshot.get("system_df_command_status") != "FAIL"
        or infrastructure.get("docker_build_attempted") is not False
        or infrastructure.get("docker_prune_attempted") is not False
    ):
        raise ValueError("Local infrastructure snapshot is invalid or incomplete")

    linux_history = historical["platform_reports"]["Linux"]
    primary_audit = linux_history["performance_audit"]
    primary_holdout = single_configuration(linux_history["holdout"])
    independent_audit = linux_history["new_independent_performance_audit"]
    independent_holdout = single_configuration(independent_audit)
    threshold = independent_audit["threshold"]
    holdout_campaigns = [
        {
            "campaign": "primary_holdout",
            "source_field": "platform_reports.Linux.holdout",
            "run_id": linux_history["holdout"]["run_id"],
            "commit": linux_history["holdout"]["repository_commit"],
            "median_paired_ratio": primary_holdout["median_paired_ratio"],
            "threshold": threshold,
            "status": primary_audit["status"],
        },
        {
            "campaign": "independent_holdout",
            "source_field": (
                "platform_reports.Linux.new_independent_performance_audit"
            ),
            "run_id": independent_audit["run_id"],
            "commit": independent_audit["repository_commit"],
            "median_paired_ratio": independent_holdout["median_paired_ratio"],
            "threshold": threshold,
            "status": independent_audit["status"],
        },
    ]
    if any(
        item["status"] != "FAIL"
        or item["median_paired_ratio"] <= item["threshold"]
        for item in holdout_campaigns
    ):
        raise ValueError("Historical C08 holdout attribution failed validation")
    if len(c10.get("checks", {})) != 11 or c10.get("status") != "BLOCKED":
        raise ValueError("C10 matrix input must preserve its 11-check BLOCKED result")
    if (
        baseline_benchmark["scope"]["input_seed"] != 990010
        or optimized_benchmark["scope"]["input_seed"] != 990010
        or baseline_benchmark["scope"]["not_a_preregistered_holdout"] is not True
        or optimized_benchmark["scope"]["not_a_preregistered_holdout"] is not True
    ):
        raise ValueError("adapter microbenchmark must use a non-holdout seed")

    expected_artifacts = []
    for artifact in candidate_sbom.get("artifacts", []):
        path = artifact["path"]
        source = root / path
        if not source.is_file():
            raise FileNotFoundError(f"candidate artifact is missing: {path}")
        digest = sha256_bytes(source.read_bytes())
        if digest != artifact.get("sha256"):
            raise ValueError(f"candidate artifact hash mismatch: {path}")
        expected_artifacts.append({
            "path": path,
            "sha256": digest,
            "size_bytes": source.stat().st_size,
        })
    if len(expected_artifacts) != 10:
        raise ValueError("current candidate identity requires exactly ten artifacts")

    sbom_v5_path = root / SBOM_V5
    sbom_v5 = read_json(root, SBOM_V5)
    runtime_inventory_path = root / RUNTIME_INVENTORY
    runtime_inventory = read_json(root, RUNTIME_INVENTORY)
    if (
        runtime_inventory.get("package_count") != 19
        or runtime_inventory.get("native_asset_count") != 45
        or component_property(
            sbom_v5,
            "python.runtime.dependency.inventory.sha256",
        ) != sha256_bytes(runtime_inventory_path.read_bytes())
    ):
        raise ValueError(
            "runtime inventory must cover 19 packages, 45 assets, and match SBOM V5"
        )

    bundle_path = root / PRIVATE_BUNDLE
    bundle_hash = sha256_bytes(bundle_path.read_bytes())
    with zipfile.ZipFile(bundle_path) as bundle:
        private_manifest = json.loads(
            bundle.read("PRL06_CANDIDATE_BUNDLE_MANIFEST.json")
        )
    private_artifacts = [
        {"path": item["path"], "sha256": item["sha256"]}
        for item in private_manifest.get("artifacts", [])
    ]
    if (
        private_manifest.get("artifact_count") != 10
        or private_artifacts
        != [
            {"path": item["path"], "sha256": item["sha256"]}
            for item in sorted(expected_artifacts, key=lambda row: row["path"])
        ]
    ):
        raise ValueError("private bundle manifest is not bound to the candidate SBOM")

    wheel_artifact = next(
        item for item in candidate_sbom["artifacts"]
        if item.get("role") == "wheel"
    )
    with zipfile.ZipFile(root / wheel_artifact["path"]) as wheel:
        engine_member = next(
            name for name in wheel.namelist()
            if name.endswith("prdu_ntt/engine.py")
        )
        wheel_engine_sha = sha256_bytes(wheel.read(engine_member))
    workspace_engine_path = root / WORKSPACE_ENGINE
    workspace_engine_sha = sha256_bytes(workspace_engine_path.read_bytes())
    if wheel_engine_sha == workspace_engine_sha:
        raise ValueError("workspace adapter changes unexpectedly match the old wheel")

    historical_gates = {
        item["id"]: item["status"] for item in historical["gates"]
    }
    current_gates = []
    for gate in base["gates"]:
        gate_id = gate["id"]
        review = GATE_REVIEWS[gate_id]
        gate_record = dict(gate)
        if gate_id == "C07":
            storage = infrastructure["storage"]
            docker = infrastructure["docker"]
            gate_record["evidence"] = (
                f"Latest local snapshot at {infrastructure['observed_at_utc']} "
                f"records {storage['free_gib']:.2f} GiB free on C:. Docker "
                f"{docker['desktop_version']} and engine {docker['server_version']} "
                "respond to `docker version`, but `docker system df` fails: "
                f"{docker['system_df_error']} No Docker build, REST campaign, "
                "or cleanup was attempted."
            )
        elif gate_id == "C08":
            primary_ratio = holdout_campaigns[0]["median_paired_ratio"]
            independent_ratio = holdout_campaigns[1]["median_paired_ratio"]
            gate_record["evidence"] = (
                "Run 46900570469 contains two distinct Linux length-4096/"
                "one-thread holdouts: primary ratio "
                f"{primary_ratio} and independent ratio {independent_ratio}. "
                "Both exceed the unchanged 1.10 threshold, so C08 remains FAIL. "
                "The preregistered 480010-480045 revalidation was not run; "
                "adapter microbenchmarks are diagnostic only. Historical "
                "campaign outputs were not modified."
            )
        current_gates.append({
            **gate_record,
            "historical_status": historical_gates[gate_id],
            "current_candidate_status": gate["status"],
            "candidate_applicability": review["candidate_applicability"],
            "identity_basis": review["identity_basis"],
            "evidence_scope": {
                "historical_run_id": 46900570469,
                "current_candidate_artifacts": (
                    "Verified against the Linux candidate SBOM."
                    if gate_id in {"C01", "C03", "C05", "C06", "C12"}
                    else "See the per-gate identity basis."
                ),
                "current_ci": "NOT_RUN",
            },
        })

    result = {
        **base,
        "schema": "prl06-commercial-matrix-current-v5",
        "record_id": "PRL06-COMMERCIAL-MATRIX-CURRENT-2026-12-10-V5",
        "assessment_basis_commit": git_value(root, "rev-parse", "HEAD"),
        "current_candidate_ci": "NOT_RUN",
        "status_reuse_policy": (
            "Historical states are retained separately. Current candidate "
            "states require per-gate source, contract, and artifact identity "
            "review; unchanged binary candidate results do not certify the "
            "unbuilt workspace adapter."
        ),
        "historical_matrix": {
            "path": HISTORICAL_MATRIX,
            "sha256": sha256_bytes(historical_path.read_bytes()),
            "run_id": 46900570469,
            "commit": historical.get("commit"),
            "states_preserved_without_modification": True,
        },
        "local_infrastructure_snapshot": {
            "path": LOCAL_INFRASTRUCTURE,
            "sha256": sha256_bytes(
                (root / LOCAL_INFRASTRUCTURE).read_bytes()
            ),
            "observed_at_utc": infrastructure["observed_at_utc"],
            "drive_c_free_bytes": infrastructure["storage"]["free_bytes"],
            "docker_system_df": infrastructure["docker"][
                "system_df_command_status"
            ],
            "docker_build_attempted": infrastructure["docker_build_attempted"],
            "cleanup_performed": infrastructure["cleanup_performed"],
        },
        "candidate_identity": {
            "build_commit": component_property(
                candidate_sbom, "candidate.build.commit"
            ),
            "packaging_commit": component_property(
                candidate_sbom, "candidate.commit"
            ),
            "frozen_source_revision": component_property(
                candidate_sbom, "frozen.source.revision"
            ),
            "frozen_bundle_sha256": component_property(
                candidate_sbom, "frozen.bundle.sha256"
            ),
            "linux_sbom_v5_sha256": sha256_bytes(sbom_v5_path.read_bytes()),
            "runtime_inventory_sha256": sha256_bytes(
                runtime_inventory_path.read_bytes()
            ),
            "artifact_count": len(expected_artifacts),
            "artifacts": expected_artifacts,
            "private_bundle": {
                "path": PRIVATE_BUNDLE,
                "sha256": bundle_hash,
                "storage_scope": "PRIVATE_LOCAL_EVIDENCE_ONLY",
                "artifact_count": 10,
            },
            "workspace_adapter": {
                "path": WORKSPACE_ENGINE,
                "sha256": workspace_engine_sha,
                "built_into_candidate_wheel": False,
                "candidate_wheel_engine_sha256": wheel_engine_sha,
            },
        },
        "c10_evaluation": {
            "path": C10_EVALUATION,
            "sha256": sha256_bytes((root / C10_EVALUATION).read_bytes()),
            "status": c10["status"],
            "verified_checks": sum(c10["checks"].values()),
            "check_count": len(c10["checks"]),
            "pending_checks": [
                name for name, value in c10["checks"].items() if not value
            ],
        },
        "gates": current_gates,
        "performance_snapshot": {
            **base["performance_snapshot"],
            "historical_holdout_campaigns": {
                "source_matrix": HISTORICAL_MATRIX,
                "source_matrix_sha256": sha256_bytes(
                    historical_path.read_bytes()
                ),
                "threshold": threshold,
                "campaigns": holdout_campaigns,
            },
            "adapter_microbenchmark": {
                "scope": "NON_HOLDOUT_MICROBENCHMARK_ONLY_NOT_C08",
                "seed": 990010,
                "baseline_path": BASELINE_BENCHMARK,
                "baseline_sha256": sha256_bytes(
                    (root / BASELINE_BENCHMARK).read_bytes()
                ),
                "optimized_path": OPTIMIZED_BENCHMARK,
                "optimized_sha256": sha256_bytes(
                    (root / OPTIMIZED_BENCHMARK).read_bytes()
                ),
                "baseline_noop_adapter_ns_per_call": (
                    baseline_benchmark["measurements"][
                        "candidate_adapter_with_native_noop"
                    ]["median_ns_per_call"]
                ),
                "optimized_noop_adapter_ns_per_call": (
                    optimized_benchmark["measurements"][
                        "candidate_adapter_with_native_noop"
                    ]["median_ns_per_call"]
                ),
                "isolated_o1_estimated_saving_ns_per_call": (
                    optimized_benchmark["isolated_operation_comparisons"][
                        "O1_pointer_cast"
                    ]["estimated_saving_ns_per_call"]
                ),
                "c08_result_unchanged": "FAIL",
                "interpretation": (
                    "The matched local no-op and native microbenchmarks showed "
                    "substantial host variance. O1 alone is retained on its "
                    "isolated no-op reduction; no end-to-end C08 gain is "
                    "claimed, and the 1.10 holdout remains unrun."
                ),
            },
        },
        "local_validation": {
            "candidate_adapter": {
                "status": "PASS",
                "platform": "WSL2 Linux x86_64; Python 3.13.18; NumPy 2.3.5",
                "command": (
                    "python -m unittest sdk.python.tests.test_engine"
                ),
                "tests_passed": 8,
                "scope": (
                    "Existing Linux candidate native binaries with workspace "
                    "adapter source; not a rebuilt wheel or full C03 campaign."
                ),
            },
            "c10_and_bundle_tests": {
                "status": "PASS",
                "command": (
                    "python -m pytest sdk/tests/test_prl06_reports.py "
                    "sdk/tests/test_prl06_candidate_artifact_bundle.py "
                    "sdk/tests/test_prl06_private_artifact_recovery.py -q"
                ),
                "tests_passed": 39,
                "subtests_passed": 9,
            },
            "documentation_check": {
                "status": "PASS",
                "files_checked": 3,
                "scope": "Local sdk/check_docs.py; not a complete C11 campaign.",
            },
            "linux_sbom_v5_reproducibility": {
                "status": "PASS",
                "sha256": "93e742c1cc8850ba8f332112facf6fbbe88fcd76b3fc13d34ae802e98a8b7abb",
                "component_count": 36,
            },
            "private_artifact_recovery": {
                "status": "PASS",
                "artifacts_verified": 10,
                "clean_clone_recovery": True,
                "bundle_sha256": bundle_hash,
            },
        },
        "evidence_paths": sorted(set(
            base.get("evidence_paths", [])
            + [
                SBOM_V5,
                RUNTIME_INVENTORY,
                "prl/evidence/third-party/PRL06_CANDIDATE_THIRD_PARTY_NOTICES_20261210.md",
                C10_EVALUATION,
                BASELINE_BENCHMARK,
                OPTIMIZED_BENCHMARK,
                PRIVATE_BUNDLE,
            ]
        )),
        "commercial_release_approved": False,
        "remote_campaign": {
            "workflow": ".github/workflows/prl-06.yml",
            "dispatch_available": True,
            "proposed_dispatch_command": (
                "gh workflow run prl-06.yml --ref release/prl06-unified"
            ),
            "not_started": True,
            "push_or_transfer_performed": False,
            "validate_matrix": ["ubuntu-latest", "windows-latest"],
            "configured_timeout_minutes_per_platform": 180,
            "configured_validate_runner_minutes": 360,
            "artifact_retention_days": 90,
            "additional_report_runner_minutes": "not bounded in workflow",
            "storage_estimate": (
                "Not reliable before a first successful artifact-size inventory; "
                "workflow uploads prl06-results, SDK distribution artifacts, "
                "native libraries, and Docker tar."
            ),
            "preconditions": [
                "Explicit authorization for sanitized code transfer and workflow dispatch.",
                "Audit branch history and remove private source from workflow artifact uploads.",
                "Run Docker validation on a hosted Linux runner; local Docker Desktop cannot currently report cache usage.",
                "Add candidate-bound CycloneDX generation for Linux, Windows, and Docker, plus final notice coverage.",
                "The owner-waived review requirement does not remove the need to bind final SBOMs and notices to the candidate artifacts.",
            ],
            "authorization_required_before_push_or_dispatch": True,
        },
    }
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    root = args.root.resolve()
    output = args.out or root / OUTPUT_MATRIX
    matrix = make_matrix(root)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(matrix, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(
        f"Wrote {output} ({matrix['summary']['commercial_progress_percent']}% "
        "current candidate progress; historical statuses preserved separately)"
    )


if __name__ == "__main__":
    main()
