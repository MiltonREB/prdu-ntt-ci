import argparse
import hashlib
import json
import math
import os
from pathlib import Path

from evaluate_c10 import evaluate_c10

FROZEN_SOURCE_REVISION = "02f54e6bb4aa5805b11120a7052f0130fc25af27"
EXPECTED_BUNDLE_SHA256 = (
    "18536f1845058ae29b356fbc6392f6ef08e9ab4c200ea885d121aaf78f40dbc4"
)


def read_json(path):
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return None


def step_result(name):
    value = os.environ.get(name, "skipped")
    if value == "success":
        return "PASS"
    if value == "failure":
        return "FAIL"
    return "BLOCKED"


def verified_result(
    document, step_name, expected_commit, expected_run, expected_platform,
    expected_schema
):
    step = step_result(step_name)
    declared = document.get("status") if isinstance(document, dict) else None
    if declared == "FAIL" or step == "FAIL":
        return "FAIL"
    if document is None:
        return "BLOCKED"
    if not isinstance(document, dict):
        return "FAIL"
    if document.get("schema") != expected_schema:
        return "FAIL"
    if declared == "PENDING":
        return "PENDING"
    if declared != "PASS" or step != "PASS":
        return "BLOCKED"
    if (
        document.get("repository_commit") != expected_commit
        or document.get("run_id") != expected_run
    ):
        return "FAIL"
    if document.get("platform_name", document.get("platform")) != expected_platform:
        return "FAIL"
    return "PASS"


def valid_artifacts(document):
    root = Path(__file__).resolve().parents[1]
    artifacts = document.get("artifacts")
    if not isinstance(artifacts, list) or not artifacts:
        return False
    for item in artifacts:
        if not isinstance(item, dict):
            return False
        path_text = item.get("path")
        digest = item.get("sha256")
        size = item.get("size_bytes")
        if (
            not isinstance(path_text, str)
            or not isinstance(digest, str)
            or len(digest) != 64
            or any(char not in "0123456789abcdef" for char in digest)
            or type(size) is not int
            or size < 0
        ):
            return False
        path = (root / path_text).resolve()
        if not path.is_relative_to(root) or not path.is_file():
            return False
        if path.stat().st_size != size:
            return False
        actual = hashlib.sha256(path.read_bytes()).hexdigest()
        if actual != digest:
            return False
    return True


def valid_native_build(document, native_directory):
    if not isinstance(document, dict):
        return False
    if (
        document.get("status") != "PASS"
        or document.get("source_revision") != FROZEN_SOURCE_REVISION
        or document.get("bundle_sha256") != EXPECTED_BUNDLE_SHA256
    ):
        return False
    assets = document.get("native_assets")
    sources = document.get("integration_source_hashes")
    if not isinstance(assets, dict) or not assets:
        return False
    if not isinstance(sources, dict) or not sources:
        return False
    for name, digest in assets.items():
        if (
            not isinstance(name, str)
            or not isinstance(digest, str)
            or len(digest) != 64
            or any(char not in "0123456789abcdef" for char in digest)
        ):
            return False
        path = native_directory / name
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            return False
    if any(
        not isinstance(path, str)
        or not isinstance(digest, str)
        or len(digest) != 64
        or any(char not in "0123456789abcdef" for char in digest)
        for path, digest in sources.items()
    ):
        return False
    return True


def valid_new_independent_audit(document):
    configurations = document.get("configurations")
    if (
        document.get("source_revision") != FROZEN_SOURCE_REVISION
        or document.get("memory_measurement") != "process_resident_bytes"
        or document.get("threshold") != 1.10
        or document.get("raw_rows") != 432
        or document.get("failed_records") != []
        or not isinstance(configurations, list)
        or len(configurations) != 12
    ):
        return False
    expected = {
        (length, threads)
        for length in (4096, 100000, 500000, 4194304)
        for threads in (1, 2, 4)
    }
    actual = set()
    for config in configurations:
        if not isinstance(config, dict):
            return False
        key = (config.get("length"), config.get("requested_threads"))
        ratio = config.get("median_paired_ratio")
        if (
            any(type(value) is not int for value in key)
            or key not in expected or key in actual
            or config.get("status") != "PASS"
            or config.get("pairs") != 36
            or config.get("unique_seeds") != 36
            or config.get("row_errors") != []
            or config.get("order_schedule_passed") is not True
            or type(ratio) not in (int, float)
            or not math.isfinite(ratio) or not 0 < ratio <= 1.10
        ):
            return False
        actual.add(key)
    return actual == expected


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--platform", required=True)
    parser.add_argument("--results", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    results = args.results
    expected_commit = os.environ.get("GITHUB_SHA", "local")
    expected_run = os.environ.get("GITHUB_RUN_ID", "local")
    expected_platform = args.platform
    native_directory = (
        Path(__file__).resolve().parent
        / "python" / "prdu_ntt" / "_native"
    )
    native_build = read_json(results / "native-build-manifest.json")
    native_repro = read_json(results / "native-reproducibility.json")
    wheel_repro = read_json(results / "wheel-reproducibility.json")
    unit_tests = read_json(results / "unit-tests-result.json")
    workspace_contracts = read_json(
        results / "workspace-contracts" / "contracts.json"
    )
    wheel_install = read_json(results / "wheel-install-result.json")
    exactness = read_json(results / "exactness" / "exactness-result.json")
    calibration = read_json(results / "calibration" / "calibration.json")
    fftw_build = read_json(results / "fftw-build.json")
    holdout = read_json(results / "holdout" / "performance-result.json")
    audit = read_json(results / "performance" / "audit.json")
    independent_audit = read_json(results / "independent-performance" / "audit.json")
    docker = read_json(results / "docker" / "api-result.json")
    distribution = read_json(results / "distribution-manifest.json")
    documentation = read_json(results / "documentation-check.json")

    checks = {
        "native_build": verified_result(
            native_build, "NATIVE_RESULT", expected_commit, expected_run,
            expected_platform, "prl06-native-build-v1",
        ),
        "native_reproducibility": verified_result(
            native_repro, "NATIVE_RESULT", expected_commit, expected_run,
            expected_platform, "prl06-reproducibility-check-v1",
        ),
        "unit_tests": verified_result(
            unit_tests, "UNIT_RESULT", expected_commit, expected_run,
            expected_platform, "prl06-unit-tests-v1",
        ),
        "workspace_contracts": verified_result(
            workspace_contracts, "WORKSPACE_RESULT", expected_commit,
            expected_run, expected_platform, "prl06-workspace-contracts-v1",
        ),
        "exactness": verified_result(
            exactness, "EXACTNESS_RESULT", expected_commit, expected_run,
            expected_platform, "prl06-exactness-v1",
        ),
        "calibration": verified_result(
            calibration, "CALIBRATION_RESULT", expected_commit, expected_run,
            expected_platform, "prl06-calibration-v2",
        ),
        "performance_audit": verified_result(
            audit, "AUDIT_RESULT", expected_commit, expected_run,
            expected_platform, "prl06-independent-performance-audit-v3",
        ),
        "new_independent_holdout": verified_result(
            independent_audit, "INDEPENDENT_AUDIT_RESULT", expected_commit,
            expected_run, expected_platform, "prl06-independent-performance-audit-v3",
        ),
        "wheel_reproducibility": verified_result(
            wheel_repro, "WHEEL_RESULT", expected_commit, expected_run,
            expected_platform, "prl06-reproducibility-check-v1",
        ),
        "wheel_and_clean_install": verified_result(
            wheel_install, "WHEEL_RESULT", expected_commit, expected_run,
            expected_platform, "prl06-wheel-install-v1",
        ),
        "docker_api": (
            verified_result(
                docker, "DOCKER_RESULT", expected_commit, expected_run,
                expected_platform, "prl06-docker-api-v1",
            ) if args.platform == "Linux" else (
                "NOT_APPLICABLE" if args.platform == "Windows"
                else "BLOCKED"
            )
        ),
        "distribution_manifest": verified_result(
            distribution, "MANIFEST_RESULT", expected_commit, expected_run,
            expected_platform, "prl06-distribution-sha256-v1",
        ),
        "documentation": (
            verified_result(
                documentation, "DOCS_RESULT", expected_commit, expected_run,
                expected_platform, "prl06-documentation-check-v1",
            )
        ),
    }
    if any(
        step_result(name) == "FAIL"
        for name in ("CALIBRATION_RESULT", "FFTW_RESULT", "HOLDOUT_RESULT")
    ):
        checks["performance_audit"] = "FAIL"
    if step_result("INDEPENDENT_HOLDOUT_RESULT") == "FAIL":
        checks["new_independent_holdout"] = "FAIL"
    elif (
        step_result("INDEPENDENT_HOLDOUT_RESULT") != "PASS"
        and checks["new_independent_holdout"] == "PASS"
    ):
        checks["new_independent_holdout"] = "BLOCKED"
    if checks["native_build"] == "PASS" and (
        native_build.get("repository_clean") is not True
        or not valid_native_build(native_build, native_directory)
    ):
        checks["native_build"] = "FAIL"
    if checks["distribution_manifest"] == "PASS" and not valid_artifacts(distribution):
        checks["distribution_manifest"] = "FAIL"
    if checks["exactness"] == "PASS" and (
        exactness.get("source_revision") != FROZEN_SOURCE_REVISION
        or exactness.get("exhaustive_balanced_inputs_expected") != 17576
        or exactness.get("exhaustive_balanced_inputs_recorded") != 17576
        or exactness.get("exhaustive_balanced_lengths")
        != [2, 4, 6, 8, 10, 12, 14, 16]
        or exactness.get("exhaustive_engine_comparisons_expected") != 70304
        or exactness.get("exhaustive_engine_comparisons_recorded") != 70304
        or exactness.get("failures") != 0
    ):
        checks["exactness"] = "FAIL"
    if checks["workspace_contracts"] == "PASS" and (
        workspace_contracts.get("source_revision") != FROZEN_SOURCE_REVISION
        or workspace_contracts.get("exclusive_workspace_ownership") is not True
        or workspace_contracts.get("reuse") is not True
        or workspace_contracts.get("close_and_release") is not True
        or type(workspace_contracts.get("exact_pairs")) is not int
        or workspace_contracts.get("exact_pairs", 0) <= 0
        or not isinstance(workspace_contracts.get("rows"), list)
        or len(workspace_contracts["rows"]) != workspace_contracts["exact_pairs"]
    ):
        checks["workspace_contracts"] = "FAIL"
    if checks["calibration"] == "PASS" and (
        calibration.get("source_revision") != FROZEN_SOURCE_REVISION
    ):
        checks["calibration"] = "FAIL"
    if checks["performance_audit"] == "PASS" and (
        audit.get("source_revision") != FROZEN_SOURCE_REVISION
        or audit.get("memory_measurement") != "process_resident_bytes"
    ):
        checks["performance_audit"] = "FAIL"
    if checks["new_independent_holdout"] == "PASS" and not valid_new_independent_audit(independent_audit):
        checks["new_independent_holdout"] = "FAIL"
    if checks["docker_api"] == "PASS":
        docker_checks = {
            item.get("case"): item
            for item in docker.get("checks", [])
            if isinstance(item, dict)
        }
        resources = docker.get("resource_limits")
        if (
            not isinstance(resources, dict)
            or resources.get("memory_limit_bytes") != 1024 * 1024 * 1024
            or resources.get("nano_cpus_limit") != 2_000_000_000
            or not isinstance(resources.get("stats"), dict)
            or docker_checks.get("native-saturation", {}).get("status") != "PASS"
            or docker_checks.get("stability-32", {}).get("status") != "PASS"
        ):
            checks["docker_api"] = "FAIL"

    def product(*names):
        if any(checks[name] == "FAIL" for name in names):
            return "FAIL"
        if all(checks[name] == "PASS" for name in names):
            return "PASS"
        return "BLOCKED"

    gates = {
        "C01": product(
            "native_build", "native_reproducibility", "wheel_reproducibility",
            "distribution_manifest",
        ),
        "C02": checks["exactness"],
        "C03": product("native_build", "unit_tests", "workspace_contracts"),
        "C04": checks["native_build"],
        "C05": product("native_build", "unit_tests", "workspace_contracts"),
        "C06": product("wheel_reproducibility", "wheel_and_clean_install"),
        "C07": (
            "PASS" if checks["unit_tests"] == "PASS"
            and checks["docker_api"] in ("PASS", "NOT_APPLICABLE")
            else "FAIL" if "FAIL" in (checks["unit_tests"], checks["docker_api"])
            else "BLOCKED"
        ),
        "C08": checks["performance_audit"],
        "C09": (
            "PASS" if checks["unit_tests"] == "PASS"
            and checks["docker_api"] in ("PASS", "NOT_APPLICABLE")
            else "FAIL" if "FAIL" in (checks["unit_tests"], checks["docker_api"])
            else "BLOCKED"
        ),
        # C10 is a product-wide licensing gate, decided by the product report and
        # sdk/evaluate_c10.py against the candidate evidence; a single platform
        # report cannot clear it.
        "C10": "BLOCKED",
        "C11": checks["documentation"],
        "C12": checks["wheel_and_clean_install"],
    }

    selected_counts = {}
    if checks["calibration"] == "PASS" and isinstance(calibration, dict) and isinstance(
        calibration.get("selections"), list
    ):
        for selection in calibration["selections"]:
            backend = selection.get("selected") if isinstance(selection, dict) else None
            if isinstance(backend, str):
                selected_counts[backend] = selected_counts.get(backend, 0) + 1
    assets = (
        set(native_build.get("native_assets", {}))
        if isinstance(native_build, dict)
        else set()
    )
    asset_names = [name.lower() for name in assets]
    exactness_passed = checks["exactness"] == "PASS"
    native_passed = checks["native_build"] == "PASS"
    workspace_passed = checks["workspace_contracts"] == "PASS"
    audit_configurations = (
        audit.get("configurations", []) if isinstance(audit, dict) else []
    )
    comparator_evidence_complete = (
        isinstance(audit, dict)
        and audit.get("schema") == "prl06-independent-performance-audit-v3"
        and audit.get("raw_rows") == 432
        and audit.get("failed_records") == []
        and isinstance(audit_configurations, list)
        and len(audit_configurations) == 12
        and all(
            isinstance(item, dict)
            and item.get("pairs") == 36
            and item.get("unique_seeds") == 36
            and item.get("order_schedule_passed") is True
            and item.get("row_errors") == []
            and set(item.get("median_comparator_warm_wall_ratios", {}))
            == {"n05", "n089", "n0921", "n093", "prl03", "prl044", "n093_ws", "fftw"}
            for item in audit_configurations
        )
    )
    technology_definitions = (
        ("N05", False, False, False, "Frozen exactness oracle and comparison arm", None),
        ("N08.9", True, True, False, "Integrated small-transform backend", "n089"),
        ("N09.2.1", True, True, False, "Integrated single-call backend", "n0921"),
        ("N09.3", True, True, False, "Integrated resident backend", "n093"),
        ("PRL-03", False, False, True, "Comparison-only adaptive facade", None),
        ("PRL-04.1", False, False, False, "Historical experimental facade variant; not a PRL-06 arm", None),
        ("PRL-04.2", False, False, False, "Historical experimental facade variant; not a PRL-06 arm", None),
        ("PRL-04.3", False, False, False, "Historical experimental FFI variant; not a PRL-06 arm", None),
        ("PRL-04.4", False, False, True, "Comparison-only hot-path facade", None),
        ("PRL-05", False, False, False, "Historical experimental portfolio; not integrated", None),
        ("PRL-05.1", False, False, False, "Historical experimental scheduler; not integrated", None),
        ("PRL-05.2", False, False, False, "Historical experimental workspace pool; not integrated", None),
        ("PRL-05.3", True, True, False, "Isolated reusable-workspace derivative", "n093_ws"),
        ("N09.4", False, False, False, "Historical comparator; not a PRL-06 arm", None),
        ("FFTW", False, False, True, "Audit-only comparator; excluded from product runtime", None),
    )
    technology_traceability = []
    for name, integrated, _, comparator, role, selector_name in technology_definitions:
        asset_token = {
            "N08.9": "n089",
            "N09.2.1": "n0921",
            "N09.3": "n093",
            "PRL-05.3": "n093_workspace",
        }.get(name)
        present = (
            any(asset_token in asset for asset in asset_names)
            if asset_token else False
        )
        current_integration = integrated and native_passed and present
        if name == "N05":
            current_verification = exactness_passed and comparator_evidence_complete
        elif name == "PRL-05.3":
            current_verification = (
                current_integration
                and exactness_passed
                and workspace_passed
                and comparator_evidence_complete
            )
        elif integrated:
            current_verification = current_integration and exactness_passed
        elif name == "FFTW":
            current_verification = (
                comparator_evidence_complete
                and isinstance(fftw_build, dict)
                and fftw_build.get("schema") == "prl06-fftw-audit-build-v1"
                and fftw_build.get("platform_name") == args.platform
                and fftw_build.get("audit_only") is True
            )
        elif comparator:
            current_verification = comparator_evidence_complete
        else:
            current_verification = False
        count = selected_counts.get(selector_name, 0) if selector_name else 0
        technology_traceability.append({
            "technology": name,
            "product_integrated": current_integration,
            "verified_in_current_run": current_verification,
            "used_by_selector": bool(count),
            "selector_selected_configurations": count,
            "role": role,
            "verification_scope": (
                "current-run" if current_verification
                else "historical-only-or-not-run"
            ),
        })

    report = {
        "schema": "prl06-platform-evidence-v1",
        "platform": args.platform,
        "commit": os.environ.get("GITHUB_SHA", "local"),
        "run_id": os.environ.get("GITHUB_RUN_ID", "local"),
        "native_build_manifest": native_build,
        "checks": checks,
        "workspace_contracts": workspace_contracts,
        "technology_traceability": technology_traceability,
        "docker_resource_limits": (
            docker.get("resource_limits") if isinstance(docker, dict) else None
        ),
        "gates": gates,
        "exactness": exactness,
        "calibration": calibration,
        "holdout": holdout,
        "performance_audit": audit,
        "new_independent_performance_audit": independent_audit,
        "distribution_manifest": distribution,
        "docker_api": docker,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
