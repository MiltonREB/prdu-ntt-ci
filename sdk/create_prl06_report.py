import argparse
import json
import statistics
from pathlib import Path

from evaluate_c10 import evaluate_c10


GATES = {
    "C01": "Reproducible native/wheel assembly and SHA-256 manifests",
    "C02": "Exactness against frozen N05 and direct integer oracle",
    "C03": "Lifecycle, ownership, bounds, concurrency, and error recovery",
    "C04": "Linux and Windows x86-64 native builds and tests",
    "C05": "Native libraries and documented C/C++ ABI",
    "C06": "Platform-specific Python wheels install independently",
    "C07": "Authenticated FastAPI and Linux Docker binary API",
    "C08": "Frozen paired holdout performance gate (median ratio <= 1.10)",
    "C09": "Input validation, authentication, and resource limits",
    "C10": "Authorship, provenance, and commercial license audit",
    "C11": "Complete technical documentation",
    "C12": "Independent clean-environment installation",
}


def load_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def aggregate(states):
    if not states:
        return "BLOCKED"
    if "FAIL" in states:
        return "FAIL"
    if "BLOCKED" in states:
        return "BLOCKED"
    if "PENDING" in states:
        return "PENDING"
    return "PASS" if all(state == "PASS" for state in states) else "BLOCKED"


def fmt(value):
    return str(value) if value is not None else "not recorded"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--evidence", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--run-id", default="unknown")
    parser.add_argument("--commit", default="unknown")
    parser.add_argument("--ref", default="unknown")
    parser.add_argument(
        "--repo-root",
        type=Path,
        default=Path(__file__).resolve().parents[1],
        help="root used to evaluate C10 against its candidate evidence",
    )
    args = parser.parse_args()
    platform_reports = {}
    invalid_platform_reports = []
    if args.evidence.exists():
        for path in sorted(args.evidence.glob("**/platform-result.json")):
            report = load_json(path)
            if report and report.get("platform") in ("Linux", "Windows"):
                if (
                    args.commit != "unknown"
                    and report.get("commit") != args.commit
                ) or (
                    args.run_id != "unknown"
                    and report.get("run_id") != args.run_id
                ):
                    invalid_platform_reports.append({
                        "path": str(path),
                        "platform": report.get("platform"),
                        "commit": report.get("commit"),
                        "run_id": report.get("run_id"),
                    })
                    continue
                platform_reports[report["platform"]] = {
                    "report": report,
                    "path": path,
                }

    gate_states = {}
    technology_traceability = {
        name: item["report"].get("technology_traceability", [])
        for name, item in platform_reports.items()
    }
    for gate in GATES:
        states = [
            item["report"].get("gates", {}).get(gate, "BLOCKED")
            for item in platform_reports.values()
        ]
        if gate == "C10":
            gate_states[gate] = evaluate_c10(args.repo_root)["status"]
            continue
        if gate == "C07":
            linux_docker = (
                platform_reports.get("Linux", {}).get("report", {})
                .get("checks", {}).get("docker_api", "BLOCKED")
            )
            linux_api = (
                platform_reports.get("Linux", {}).get("report", {})
                .get("checks", {}).get("unit_tests", "BLOCKED")
            )
            windows_api = (
                platform_reports.get("Windows", {})
                .get("report", {}).get("checks", {}).get("unit_tests", "BLOCKED")
            )
            states = [linux_api, windows_api, linux_docker]
            gate_states[gate] = (
                "FAIL" if "FAIL" in states
                else "BLOCKED" if set(platform_reports) != {"Linux", "Windows"}
                else aggregate(states)
            )
            continue
        gate_states[gate] = (
            "FAIL" if "FAIL" in states
            else "BLOCKED" if set(platform_reports) != {"Linux", "Windows"}
            else aggregate(states)
        )

    pass_count = sum(state == "PASS" for state in gate_states.values())
    progress = 100.0 * pass_count / len(GATES)
    historical = load_json(
        Path(__file__).resolve().parents[1]
        / "prl" / "evidence" / "reference-actions.json"
    ) or {"runs": []}
    local_validation = load_json(
        Path(__file__).resolve().parents[1]
        / "prl" / "evidence" / "local"
        / "prl06-expanded-local-validation.json"
    )

    output = args.out
    output.mkdir(parents=True, exist_ok=True)
    matrix = {
        "schema": "prl06-commercial-matrix-v1",
        "run_id": args.run_id,
        "commit": args.commit,
        "ref": args.ref,
        "platforms_present": sorted(platform_reports),
        "invalid_platform_reports": invalid_platform_reports,
        "gates": [
            {
                "id": gate,
                "requirement": GATES[gate],
                "status": gate_states[gate],
            }
            for gate in GATES
        ],
        "passed": pass_count,
        "total": len(GATES),
        "commercial_progress_percent": round(progress, 2),
        "commercial_release_approved": all(
            state == "PASS" for state in gate_states.values()
        ),
        "platform_reports": {
            name: item["report"] for name, item in platform_reports.items()
        },
        "technology_traceability": technology_traceability,
        "historical_evidence": historical.get("runs", []),
        "local_validation": local_validation,
    }
    (output / "commercial-matrix.json").write_bytes(
        (json.dumps(matrix, indent=2) + "\n").encode("utf-8")
    )
    (output / "technology-traceability.json").write_bytes(
        (json.dumps(technology_traceability, indent=2) + "\n").encode("utf-8")
    )

    lines = [
        "# PRL-06 Unified NTT Engine — technical report",
        "",
        f"- Workflow run: {args.run_id}",
        f"- GitHub Actions: "
        f"https://github.com/MiltonREB/https-github.com-MiltonREB-prdu-ntt-verifier/actions/runs/{args.run_id}",
        f"- Commit: {args.commit}",
        f"- Ref: {args.ref}",
        f"- Platforms with evidence: {', '.join(matrix['platforms_present']) or 'none'}",
        f"- Commercial progress: {pass_count}/{len(GATES)} gates "
        f"({progress:.2f}%)",
        f"- Commercial release approved: "
        f"{'YES' if matrix['commercial_release_approved'] else 'NO'}",
        "",
        "## Commercial approval matrix",
        "",
        "| Gate | Requirement | State |",
        "|---|---|---|",
    ]
    for gate, requirement in GATES.items():
        lines.append(f"| {gate} | {requirement} | **{gate_states[gate]}** |")
    lines.extend([
        "",
        "## Implementation and verification",
        "",
        "The candidate is an integration layer around frozen N08.9, N09.2.1, "
        "and N09.3 kernels, with an isolated PRL-05.3 workspace derivative. "
        "Native assembly verifies the historical bundle "
        "digest, source revision, and source checksums; native assets and wheels "
        "are built twice and compared byte-for-byte. The C ABI validates balanced "
        "binary inputs, output capacity, mode, thread eligibility, and retained "
        "table budget. Python tests cover exactness, ownership, cache behavior, "
        "concurrency, close semantics, API errors, bearer authentication, and "
        "body-size limits. The Docker endpoint is exercised with both binary and "
        "JSON/base64 requests; campaign JSONL preserves individual observations.",
        "",
        "Each platform report, raw JSONL run, build log, source verification, "
        "native/wheel reproducibility comparison, distribution SHA-256 manifest, "
        "and Docker log is retained in the corresponding `prl06-audit-*` "
        "workflow artifact, including negative results.",
        "",
        "## Platform evidence",
        "",
    ])
    if not platform_reports:
        lines.append(
            "No platform result artifact was available. All executable gates "
            "remain BLOCKED; this report is not evidence of a passing run."
        )
    if invalid_platform_reports:
        lines.extend([
            "",
            "Platform reports with a commit or run-id mismatch were excluded:",
            "",
        ])
        for item in invalid_platform_reports:
            lines.append(
                f"- `{item['path']}`: {item['platform']} commit "
                f"`{fmt(item['commit'])}`, run `{fmt(item['run_id'])}`"
            )
    for name in ("Linux", "Windows"):
        item = platform_reports.get(name)
        if not item:
            lines.extend([
                f"### {name}",
                "",
                "No platform report was recovered; corresponding gates are BLOCKED.",
                "",
            ])
            continue
        report = item["report"]
        source_revision = (
            (report.get("exactness") or {}).get("source_revision")
            or (report.get("calibration") or {}).get("source_revision")
            or (report.get("holdout") or {}).get("source_revision")
        )
        lines.extend([
            f"### {name}",
            "",
            f"- Evidence file: `{item['path']}`",
            f"- Frozen source: "
            f"`{fmt(source_revision)}`",
            f"- Exactness: "
            f"{fmt((report.get('exactness') or {}).get('status'))} "
            f"({fmt((report.get('exactness') or {}).get('cases_recorded'))} "
            f"cases, {fmt((report.get('exactness') or {}).get('failures'))} failures; "
            f"{fmt((report.get('exactness') or {}).get('exhaustive_balanced_inputs_recorded'))}/"
            f"{fmt((report.get('exactness') or {}).get('exhaustive_balanced_inputs_expected'))} "
            f"exhaustive inputs, {fmt((report.get('exactness') or {}).get('exhaustive_engine_comparisons_recorded'))}/"
            f"{fmt((report.get('exactness') or {}).get('exhaustive_engine_comparisons_expected'))} "
            "mode comparisons)",
            f"- Calibration: "
            f"{fmt((report.get('calibration') or {}).get('status'))}",
            f"- Performance validation: "
            f"{fmt((report.get('performance_audit') or report.get('holdout') or {}).get('status'))}",
            f"- New independent holdout: "
            f"{fmt(report.get('checks', {}).get('new_independent_holdout', 'BLOCKED'))}",
            "",
            "| Check | Result |",
            "|---|---|",
        ])
        for check, state in report.get("checks", {}).items():
            lines.append(f"| {check} | {state} |")
        performance = (
            report.get("performance_audit")
            or report.get("holdout")
            or {}
        )
        configs = performance.get("configurations", [])
        if configs:
            lines.extend([
                "",
                "Held-out median warm-wall ratios (candidate / selected training reference):",
                "",
                "| Length | Requested threads | Effective threads | Selected arm | Median ratio | Pairs | State |",
                "|---:|---:|---:|---|---:|---:|---|",
            ])
            for config in configs:
                lines.append(
                    f"| {config.get('length')} | {config.get('requested_threads')} "
                    f"| {config.get('effective_threads')} "
                    f"| {config.get('selected_reference')} "
                    f"| {fmt(config.get('median_paired_ratio'))} "
                    f"| {config.get('pairs')} | {config.get('status')} |"
                )
            lines.extend([
                "",
                "Six-measurement medians (candidate / selected training reference):",
                "",
                "| Length | Requested threads | Effective threads | Measurement | Median ratio |",
                "|---:|---:|---:|---|---:|",
            ])
            for config in configs:
                for measurement, ratio in sorted(
                    (config.get("median_six_measurement_ratios") or {}).items()
                ):
                    lines.append(
                        f"| {config.get('length')} | "
                        f"{config.get('requested_threads')} | "
                        f"{config.get('effective_threads')} | {measurement} "
                        f"| {fmt(ratio)} |"
                    )
            lines.extend([
                "",
                "Eight-comparator median warm-wall ratios (candidate / comparator):",
                "",
                "| Length | Requested threads | Effective threads | Comparator | Median ratio |",
                "|---:|---:|---:|---|---:|",
            ])
            for config in configs:
                for comparator, ratio in sorted(
                    (config.get("median_comparator_warm_wall_ratios") or {}).items()
                ):
                    lines.append(
                        f"| {config.get('length')} | "
                        f"{config.get('requested_threads')} | "
                        f"{config.get('effective_threads')} | {comparator} "
                        f"| {fmt(ratio)} |"
                    )
            lines.extend([
                "",
                "Candidate runtime reduction versus each comparator (positive means faster; negative means slower):",
                "",
                "| Length | Requested threads | Effective threads | Comparator | Runtime reduction (%) |",
                "|---:|---:|---:|---|---:|",
            ])
            for config in configs:
                for comparator, percent in sorted(
                    (config.get("median_comparator_speedup_percent") or {}).items()
                ):
                    lines.append(
                        f"| {config.get('length')} | "
                        f"{config.get('requested_threads')} | "
                        f"{config.get('effective_threads')} | {comparator} "
                        f"| {fmt(percent)} |"
                    )
            lines.extend([
                "",
                "Median absolute timing observations (nanoseconds):",
                "",
                "| Length | Requested threads | Effective threads | Arm | Setup wall | Setup CPU | First wall | First CPU | Warm wall | Warm CPU |",
                "|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|",
            ])
            for config in configs:
                for method, measurements in sorted(
                    (config.get("median_method_measurements_ns") or {}).items()
                ):
                    lines.append(
                        f"| {config.get('length')} | "
                        f"{config.get('requested_threads')} | "
                        f"{config.get('effective_threads')} | {method} "
                        + " | ".join(
                            fmt(measurements.get(key))
                            for key in (
                                "setup_wall_ns", "setup_cpu_ns",
                                "first_wall_ns", "first_cpu_ns",
                                "warm_wall_ns", "warm_cpu_ns",
                            )
                        )
                        + " |"
                    )
            lines.extend([
                "",
                "Median whole-process resident-memory observations (bytes; includes the common runtime and is not per-arm allocation/RSS peak):",
                "",
                "| Length | Requested threads | Effective threads | Arm | Median max sampled increment | Median post-close delta |",
                "|---:|---:|---:|---|---:|---:|",
            ])
            for config in configs:
                for method, memory in sorted(
                    (config.get("median_process_resident_memory") or {}).items()
                ):
                    lines.append(
                        f"| {config.get('length')} | "
                        f"{config.get('requested_threads')} | "
                        f"{config.get('effective_threads')} | {method} "
                        f"| {fmt(memory.get('median_max_sampled_resident_increment_bytes'))} "
                        f"| {fmt(memory.get('median_post_close_resident_delta_bytes'))} |"
                    )
        independent_performance = (
            report.get("new_independent_performance_audit") or {}
        )
        independent_configs = independent_performance.get("configurations", [])
        if independent_configs:
            lines.extend([
                "",
                "New independent performance audit (separate campaign; candidate / selected training reference):",
                "",
                "| Length | Requested threads | Effective threads | Selected arm | Median ratio | Pairs | Unique seeds | State |",
                "|---:|---:|---:|---|---:|---:|---:|---|",
            ])
            for config in independent_configs:
                lines.append(
                    f"| {config.get('length')} | {config.get('requested_threads')} "
                    f"| {config.get('effective_threads')} "
                    f"| {config.get('selected_reference')} "
                    f"| {fmt(config.get('median_paired_ratio'))} "
                    f"| {config.get('pairs')} | {config.get('unique_seeds')} "
                    f"| {config.get('status')} |"
                )
        docker = report.get("docker_api") or {}
        resource_limits = docker.get("resource_limits") or {}
        if resource_limits:
            stats = resource_limits.get("stats") or {}
            lines.extend([
                "",
                "Docker resource evidence:",
                "",
                f"- Configured limit: {resource_limits.get('memory_limit_bytes')} bytes, "
                f"{resource_limits.get('nano_cpus_limit')} nano-CPUs",
                f"- Observed snapshot: CPU {stats.get('CPUPerc')}, memory "
                f"{stats.get('MemUsage')} ({stats.get('MemPerc')})",
            ])
            for case in docker.get("checks", []):
                if case.get("case") in ("native-saturation", "stability-32"):
                    samples = case.get("latency_ns", [])
                    if (
                        isinstance(samples, list)
                        and samples
                        and all(type(value) is int for value in samples)
                    ):
                        lines.append(
                            f"- {case.get('case')}: {len(samples)} latency samples; "
                            f"min/median/max ns = {min(samples)}/"
                            f"{statistics.median(samples)}/{max(samples)}"
                        )
            lines.append("")
        manifest = report.get("distribution_manifest") or {}
        artifacts = manifest.get("artifacts", [])
        if artifacts:
            lines.extend([
                "",
                "Distribution SHA-256:",
                "",
                "| Artifact | Size (bytes) | SHA-256 |",
                "|---|---:|---|",
            ])
            for artifact in artifacts:
                lines.append(
                    f"| `{artifact.get('path')}` | {artifact.get('size_bytes')} "
                    f"| `{artifact.get('sha256')}` |"
                )
        lines.append("")

    lines.extend([
        "## Historical technology traceability",
        "",
        "The machine-readable per-platform evidence is in "
        "`technology-traceability.json`. `Used by selector` is based on actual "
        "selected arms in the run's verified calibration policy, not availability "
        "or source presence.",
        "",
        "| Technology | Product integration (Linux / Windows) | Verified this run (Linux / Windows) | Selector selections (Linux / Windows) | Role |",
        "|---|---|---|---:|---|",
    ])
    traceability_by_platform = matrix["technology_traceability"]
    linux_technologies = {
        item["technology"]: item
        for item in traceability_by_platform.get("Linux", [])
    }
    windows_technologies = {
        item["technology"]: item
        for item in traceability_by_platform.get("Windows", [])
    }
    for technology in sorted(set(linux_technologies) | set(windows_technologies)):
        linux = linux_technologies.get(technology, {})
        windows = windows_technologies.get(technology, {})
        lines.append(
            f"| {technology} | "
            f"{fmt(linux.get('product_integrated'))} / "
            f"{fmt(windows.get('product_integrated'))} | "
            f"{fmt(linux.get('verified_in_current_run'))} / "
            f"{fmt(windows.get('verified_in_current_run'))} | "
            f"{fmt(linux.get('selector_selected_configurations'))} / "
            f"{fmt(windows.get('selector_selected_configurations'))} | "
            f"{linux.get('role', windows.get('role', 'not recorded'))} |"
        )
    lines.append("")

    lines.extend([
        "## Historical negative evidence",
        "",
        "These runs predate PRL-06 and do not approve or fail PRL-06. Their "
        "outcomes are retained to prevent historical failures being hidden:",
        "",
        "| Historical campaign | Conclusion | Run |",
        "|---|---|---|",
    ])
    for run in historical.get("runs", []):
        name = run.get("name", "unnamed")
        if any(token in name for token in ("PRL-04.4", "PRL-05.2", "PRL-05.3")):
            lines.append(
                f"| {name} | {run.get('conclusion')} "
                f"| [Actions run {run.get('id')}]({run.get('url')}) |"
            )
    lines.extend([
        "",
        "",
        "## Local validation limits",
        "",
        "The Windows workstation passed the API, expanded-campaign audit, report, "
        "documentation, and Python syntax checks. The full Python suite had 19 "
        "passing tests and four native-engine cases blocked because native DLLs "
        "and the thread router are unavailable locally. Native compilation and "
        "Docker/resource tests are likewise BLOCKED by the missing compiler and "
        "Docker engine; they must be resolved by the Linux/Windows Actions run. "
        "The detailed command/result record is "
        "`prl/evidence/local/prl06-expanded-local-validation.json`.",
        "",
        "## Commercial and security disposition",
        "",
        "The written instruction from the user identifying as project owner, "
        "dated 2026-12-09, revokes the prior owner-imposed commercial prohibition "
        "and authorizes exploitation within the rights asserted. C10 remains "
        "BLOCKED—not because the revoked prohibition remains in force, but "
        "because chain-of-title and third-party license, notice, and "
        "redistribution obligations are not yet supported by complete candidate "
        "evidence. Mandatory independent human review was waived by the owner. "
        "instruction does not grant third-party rights or approve this candidate "
        "for release. No commercial release is approved while C10 or any other "
        "gate is not PASS. The REST correlation "
        "endpoint requires a configured bearer token of at least 32 printable "
        "ASCII characters; `/healthz` exposes only availability. Apply TLS, "
        "secret rotation, network restrictions, and an external process/container "
        "memory limit before any private deployment. The 128 MiB setting limits "
        "retained transform-table accounting, not RSS.",
        "",
        "Artifacts remain private audit artifacts under current repository "
        "handling. The owner instruction does not authorize public source "
        "publication or third-party rights; do not represent the candidate as "
        "cleared for distribution until C10 and all other commercial gates pass.",
        "",
    ])
    (output / "PRL06_TECHNICAL_REPORT.md").write_bytes(
        "\n".join(lines).encode("utf-8")
    )
    print(json.dumps({
        "report": str(output / "PRL06_TECHNICAL_REPORT.md"),
        "matrix": str(output / "commercial-matrix.json"),
        "technology_traceability": str(output / "technology-traceability.json"),
        "commercial_progress_percent": round(progress, 2),
        "commercial_release_approved": matrix["commercial_release_approved"],
    }, indent=2))


if __name__ == "__main__":
    main()
