import argparse
import hashlib
import json
import subprocess
from pathlib import Path

from evaluate_c10 import evaluate_c10


BASE_MATRIX = (
    "prl/evidence/PRL06_COMMERCIAL_MATRIX_CURRENT_20261211_V3.json"
)
EVALUATION_OUTPUT = "prl/evidence/PRL06_C10_EVALUATION_20261211_V10.json"
MATRIX_OUTPUT = (
    "prl/evidence/PRL06_COMMERCIAL_MATRIX_CURRENT_20261211_V4.json"
)
AMENDMENT = (
    "prl/evidence/PRL06_PROTOCOL_AMENDMENT_20261211_OWNER_REVIEW_WAIVER.md"
)
WAIVER = "prl/evidence/PRL06_C10_OWNER_REVIEW_WAIVER_20261211.json"


def write_new_json(root, relative, value):
    path = root / relative
    if path.exists():
        raise FileExistsError(f"Refusing to overwrite evidence: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(json_bytes(value))
    return path


def json_bytes(value):
    return (json.dumps(value, indent=2) + "\n").encode("utf-8")


def sha256_file(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--refresh-generated",
        action="store_true",
        help="Regenerate only this tool's known V10/V4 evidence files.",
    )
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    evaluation_path = root / EVALUATION_OUTPUT
    matrix_path = root / MATRIX_OUTPUT
    evaluation = evaluate_c10(root)
    if evaluation_path.exists() or matrix_path.exists():
        if args.refresh_generated:
            if evaluation_path.exists():
                existing_evaluation = json.loads(
                    evaluation_path.read_text(encoding="utf-8")
                )
                if existing_evaluation.get("schema") != "prl06-c10-evaluation-v4":
                    raise FileExistsError(
                        f"Refusing to overwrite unrelated evidence: {evaluation_path}"
                    )
            if matrix_path.exists():
                existing_matrix = json.loads(
                    matrix_path.read_text(encoding="utf-8")
                )
                if existing_matrix.get("record_id") != (
                    "PRL06-COMMERCIAL-MATRIX-CURRENT-2026-12-11-V4"
                ):
                    raise FileExistsError(
                        f"Refusing to overwrite unrelated evidence: {matrix_path}"
                    )
        else:
            if not evaluation_path.is_file() or not matrix_path.is_file():
                raise FileExistsError(
                    "Assessment evidence is incomplete; refusing overwrite"
                )
            existing_evaluation = json.loads(
                evaluation_path.read_text(encoding="utf-8")
            )
            existing_matrix = json.loads(matrix_path.read_text(encoding="utf-8"))
            if (
                existing_evaluation != evaluation
                or existing_matrix["c10_evaluation"]["sha256"]
                != sha256_file(evaluation_path)
                or existing_matrix["c10_evaluation"]["status"]
                != evaluation["status"]
                or not any(
                    gate.get("id") == "C10"
                    and gate.get("status") == evaluation["status"]
                    for gate in existing_matrix["gates"]
                )
            ):
                raise ValueError("Existing assessment evidence does not verify")
            print("Existing C10 waiver evaluation and matrix: VERIFIED")
            return

    matrix = json.loads((root / BASE_MATRIX).read_text(encoding="utf-8"))
    c10 = next(gate for gate in matrix["gates"] if gate["id"] == "C10")
    missing = evaluation["missing"]
    c10.update({
        "status": evaluation["status"],
        "current_candidate_status": evaluation["status"],
        "candidate_applicability": evaluation["status"],
        "evidence": (
            "The owner waived mandatory independent human review prospectively; "
            "the waiver does not waive technical, provenance, notice, license, "
            "or third-party-rights evidence. Current C10 evaluation reports "
            f"{sum(evaluation['checks'].values())}/{len(evaluation['checks'])} "
            "checks verified. Remaining checks: "
            + (", ".join(missing) if missing else "none")
            + ". Commercial release remains unapproved."
        ),
        "identity_basis": (
            "C10 status is based on the hash-verified current candidate evidence "
            "and the owner waiver record. No independent human review is "
            "required. Automated evidence checks and all technical/license "
            "requirements remain active."
        ),
    })
    c10_evaluation = {
        "path": EVALUATION_OUTPUT,
        "sha256": hashlib.sha256(json_bytes(evaluation)).hexdigest(),
        "status": evaluation["status"],
        "verified_checks": sum(evaluation["checks"].values()),
        "check_count": len(evaluation["checks"]),
        "pending_checks": missing,
        "review_requirement": evaluation[
            "independent_human_review_requirement"
        ],
    }

    matrix["schema"] = "prl06-commercial-matrix-current-v9"
    matrix["record_id"] = "PRL06-COMMERCIAL-MATRIX-CURRENT-2026-12-11-V4"
    matrix["assessment_date"] = "2026-12-11"
    matrix["assessment_basis_commit"] = subprocess.check_output(
        ["git", "-C", str(root), "rev-parse", "HEAD"], text=True
    ).strip()
    matrix["assessment_worktree_clean"] = False
    matrix["assessment_tracked_worktree_clean"] = False
    matrix["c10_evaluation"] = c10_evaluation
    matrix["evidence_paths"] = sorted(set(matrix["evidence_paths"]) | {
        AMENDMENT,
        WAIVER,
        EVALUATION_OUTPUT,
    })
    matrix["status_reuse_policy"] += (
        " Mandatory independent human review is waived prospectively by the "
        "2026-12-11 owner amendment; technical gate evidence and thresholds "
        "remain unchanged."
    )

    remote_campaign = matrix.get("remote_campaign", {})
    remote_campaign["independent_human_review_requirement"] = "WAIVED_BY_OWNER"
    preconditions = remote_campaign.get("preconditions", [])
    remote_campaign["preconditions"] = [
        item for item in preconditions
        if "independent review" not in item.lower()
    ]
    remote_campaign["preconditions"].append(
        "Generate candidate-bound CycloneDX SBOMs and complete notices; no "
        "independent human review is required under the owner amendment."
    )

    if args.refresh_generated:
        evaluation_path.parent.mkdir(parents=True, exist_ok=True)
        matrix_path.parent.mkdir(parents=True, exist_ok=True)
        evaluation_path.write_bytes(json_bytes(evaluation))
        matrix_path.write_bytes(json_bytes(matrix))
    else:
        write_new_json(root, EVALUATION_OUTPUT, evaluation)
        write_new_json(root, MATRIX_OUTPUT, matrix)


if __name__ == "__main__":
    main()
