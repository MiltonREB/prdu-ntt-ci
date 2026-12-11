import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess


SBOM = (
    "prl/evidence/third-party/"
    "PRL06_CANDIDATE_LINUX_SBOM_20261210_V5.json"
)
RUNTIME_INVENTORY = (
    "prl/evidence/third-party/"
    "PRL06_PYTHON_RUNTIME_DEPENDENCY_INVENTORY_20261210_V1.json"
)
LICENSE_RESOLUTION = (
    "prl/evidence/third-party/"
    "PRL06_CANDIDATE_LINUX_LICENSE_RESOLUTION_20261210_V2.json"
)
RUNTIME_LINKAGE = (
    "prl/evidence/third-party/"
    "PRL06_CANDIDATE_LINUX_RUNTIME_LINKAGE_20261210.json"
)
PYTHON_NOTICES = (
    "prl/evidence/third-party/"
    "PRL06_PYTHON_WHEEL_NOTICES_FULL_20261210_V2.md"
)
RUST_NOTICES = (
    "prl/evidence/third-party/"
    "PRL06_PYDANTIC_CORE_RUST_NOTICES_20261210.md"
)
LIBQUADMATH_NOTICE = (
    "prl/evidence/third-party/"
    "PRL06_LIBQUADMATH_NOTICE_EVIDENCE_20261210.md"
)
OUTPUT_NOTICES = (
    "prl/evidence/third-party/"
    "PRL06_CANDIDATE_THIRD_PARTY_NOTICES_20261210.md"
)
RUNTIME_COPYRIGHTS = {
    "gcc_runtime_copyright": "/usr/share/doc/gcc-16-base/copyright",
    "glibc_copyright": "/usr/share/doc/libc6/copyright",
}


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def read_evidence(path):
    evidence_path = Path(path)
    if evidence_path.is_file():
        return evidence_path.read_bytes()
    if os.name == "nt" and path.startswith("/"):
        return subprocess.run(
            ["wsl.exe", "--exec", "cat", path],
            check=True,
            stdout=subprocess.PIPE,
        ).stdout
    raise FileNotFoundError(f"License evidence file not found: {path}")


def license_expression(component):
    expressions = []
    for item in component.get("licenses", []):
        expression = item.get("expression") if isinstance(item, dict) else None
        if isinstance(expression, str):
            expressions.append(expression)
        else:
            license_data = item.get("license", {})
            if isinstance(license_data, dict):
                expressions.append(
                    license_data.get("id") or license_data.get("name") or ""
                )
    return " AND ".join(sorted(set(filter(None, expressions))))


def create_candidate_notices(root):
    root = Path(root).resolve()
    sbom_path = root / SBOM
    inventory_path = root / RUNTIME_INVENTORY
    resolution_path = root / LICENSE_RESOLUTION
    runtime_path = root / RUNTIME_LINKAGE
    sbom = json.loads(sbom_path.read_text(encoding="utf-8"))
    inventory = json.loads(inventory_path.read_text(encoding="utf-8"))
    resolution = json.loads(resolution_path.read_text(encoding="utf-8"))
    runtime_linkage = json.loads(runtime_path.read_text(encoding="utf-8"))
    if (
        sbom.get("version") != 5
        or inventory.get("schema")
        != "prl06-python-runtime-dependency-inventory-v1"
        or inventory.get("package_count") != 19
        or len(inventory.get("packages", [])) != 19
        or resolution.get("schema")
        != "prl06-candidate-linux-license-resolution-v2"
    ):
        raise ValueError("Candidate notices require verified SBOM V5 evidence")
    metadata_properties = {
        item.get("name"): item.get("value")
        for item in sbom.get("metadata", {})
        .get("component", {})
        .get("properties", [])
        if isinstance(item, dict)
    }
    if (
        metadata_properties.get("python.runtime.dependency.inventory.path")
        != RUNTIME_INVENTORY
        or metadata_properties.get("python.runtime.dependency.inventory.sha256")
        != sha256(inventory_path.read_bytes())
    ):
        raise ValueError("Runtime inventory is not hash-bound to SBOM V5")

    evidence_texts = []
    sources = (
        (PYTHON_NOTICES, "Python wheel license notices"),
        (RUST_NOTICES, "Pydantic Core active Rust notices"),
        (LIBQUADMATH_NOTICE, "NumPy bundled libquadmath notices"),
    )
    for relative, label in sources:
        content = (root / relative).read_bytes()
        evidence_texts.append((label, relative, sha256(content), content.decode("utf-8")))
    if (
        sha256((root / PYTHON_NOTICES).read_bytes())
        != resolution["evidence"]["python_wheel_full_notices"]["sha256"]
        or sha256((root / LIBQUADMATH_NOTICE).read_bytes())
        != resolution["evidence"]["numpy_libquadmath_notice"]["sha256"]
    ):
        raise ValueError("Python or libquadmath notice hash differs from its resolution")

    rust_inventory = json.loads(
        (root / inventory["source_evidence"]["rust_active_set"]["path"])
        .read_text(encoding="utf-8")
    )
    rust_text = (root / RUST_NOTICES).read_text(encoding="utf-8")
    if (
        inventory["source_evidence"]["rust_active_set"]["sha256"]
        != sha256(
            (root / inventory["source_evidence"]["rust_active_set"]["path"])
            .read_bytes()
        )
        or rust_inventory.get("source", {}).get("cargo_lock_sha256")
        not in rust_text
        or inventory["candidate"]["packaging_commit"] not in rust_text
    ):
        raise ValueError("Rust notice evidence is not linked to the active inventory")

    for evidence_key, observed_path in RUNTIME_COPYRIGHTS.items():
        record = resolution["evidence"][evidence_key]
        content = read_evidence(observed_path)
        if sha256(content) != record["sha256"]:
            raise ValueError(f"Runtime copyright evidence hash mismatch: {observed_path}")
        normalized = content.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")
        evidence_texts.append((
            evidence_key.replace("_", " "),
            observed_path,
            sha256(content),
            normalized,
        ))

    candidate_commit = next(
        item["value"]
        for item in sbom["metadata"]["component"]["properties"]
        if item.get("name") == "candidate.commit"
    )
    build_commit = next(
        item["value"]
        for item in sbom["metadata"]["component"]["properties"]
        if item.get("name") == "candidate.build.commit"
    )
    component_lines = [
        "| bom-ref | Component | Version | SHA-256 | License expression |",
        "|---|---|---:|---|---|",
    ]
    for component in sorted(
        sbom["components"], key=lambda item: item["bom-ref"]
    ):
        component_hash = next(
            item["content"]
            for item in component["hashes"]
            if item.get("alg") == "SHA-256"
        )
        component_lines.append(
            f"| `{component['bom-ref']}` | `{component['name']}` | "
            f"{component.get('version', 'not recorded')} | `{component_hash}` | "
            f"`{license_expression(component)}` |"
        )

    package_lines = [
        "| bom-ref | Package | Platform | Wheel SHA-256 | Native assets |",
        "|---|---|---|---|---:|",
    ]
    native_lines = []
    for package in inventory["packages"]:
        for platform in ("linux", "windows"):
            record = package["platforms"][platform]
            package_lines.append(
                f"| `{package['bom_ref']}` | `{package['name']} "
                f"{package['version']}` | {platform} | "
                f"`{record['wheel_sha256']}` | "
                f"{len(record['native_assets'])} |"
            )
            for asset in record["native_assets"]:
                native_lines.append(
                    f"| `{package['bom_ref']}` | {platform} | "
                    f"`{asset['path']}` | `{asset['sha256']}` | "
                    f"{asset['license_review']} |"
                )

    runtime_lines = []
    for item in runtime_linkage.get("runtime_files", []):
        runtime_lines.append(
            f"- `{item['name']}` — {item['package']} {item['version']}; "
            f"distribution: {item['distribution']}; license disposition: "
            f"{item['license_status']}."
        )

    sections = [
        "# PRL-06 Candidate Third-Party Notices",
        "",
        "**Status: INCOMPLETE — technical evidence only; not release clearance.**",
        "",
        f"- Candidate packaging commit: `{candidate_commit}`",
        f"- Native build commit: `{build_commit}`",
        f"- Linux SBOM V5 SHA-256: `{sha256(sbom_path.read_bytes())}`",
        f"- Runtime dependency inventory SHA-256: `{sha256(inventory_path.read_bytes())}`",
        f"- Python wheel notices SHA-256: `{sha256((root / PYTHON_NOTICES).read_bytes())}`",
        f"- Rust notices SHA-256: `{sha256((root / RUST_NOTICES).read_bytes())}`",
        f"- libquadmath notice SHA-256: `{sha256((root / LIBQUADMATH_NOTICE).read_bytes())}`",
        "",
        "This draft consolidates the exact license evidence currently available. "
        "It does not assert that every current or future distribution component "
        "has a complete customer notice or that license compatibility is approved.",
        "",
        "## Component notices",
        "",
        *component_lines,
        "",
        "The REST API dependency set is represented separately from the PRDU "
        "Python wheel and C/C++ SDK. Its Docker/API binary has not been built.",
        "",
        "### Archived Python runtime wheels",
        "",
        *package_lines,
        "",
        "### Native assets linked to their owning wheel components",
        "",
        "| Parent component | Platform | Native asset | SHA-256 | License review |",
        "|---|---|---|---|---|",
        *native_lines,
        "",
        "### Linux SDK runtime linkage",
        "",
        *runtime_lines,
        "",
        "Linux system runtimes marked as external are recorded for compatibility "
        "and applicability review; their presence here does not claim that they "
        "are bundled in the SDK.",
        "",
        "## License texts",
        "",
    ]
    for label, source_path, digest, text in evidence_texts:
        sections.extend([
            f"### {label}",
            "",
            f"- Source: `{source_path}`",
            f"- Source SHA-256: `{digest}`",
            "",
            "````text",
            "\n".join(line.rstrip(" \t") for line in text.splitlines()).rstrip(),
            "````",
            "",
        ])

    sections.extend([
        "## Unresolved coverage required before completion",
        "",
        "- Windows candidate build and CycloneDX SBOM are absent.",
        "- Docker/REST image and its CycloneDX SBOM are absent.",
        "- The bundled Windows `msvcp140` runtime DLL requires separate "
        "redistribution-license review.",
        "- Final notices must be regenerated against the actual Windows and "
        "Docker component sets.",
        "- The owner waived mandatory independent human review under the "
        "prospective PRL-06 amendment. This notice inventory does not determine "
        "license compatibility or resolve third-party rights.",
        "",
    ])
    return "\n".join(sections).encode("utf-8")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    output = args.out or args.root / OUTPUT_NOTICES
    content = create_candidate_notices(args.root)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(content)
    print(f"Wrote {output} ({len(content)} bytes; status INCOMPLETE)")


if __name__ == "__main__":
    main()
