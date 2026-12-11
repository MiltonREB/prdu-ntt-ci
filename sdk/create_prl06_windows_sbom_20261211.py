"""Genera el SBOM CycloneDX 1.6 del candidato Windows desde artefactos verificados.

Espeja la estructura del SBOM Linux V5: mismos metadatos de candidato, artefactos con
hash comprobado contra el fichero real y componentes con licencia identificada.
"""
import argparse
import hashlib
import json
import uuid
from pathlib import Path

FROZEN_REVISION = "02f54e6bb4aa5805b11120a7052f0130fc25af27"
FROZEN_BUNDLE = "18536f1845058ae29b356fbc6392f6ef08e9ab4c200ea885d121aaf78f40dbc4"
CANDIDATE_COMMIT = "726fd8f48140400908340f3dfc18c7909ef5a77f"
PLATFORM = "Windows x86_64"
COMPILER = "g++ (Rev7, Built by MSYS2 project) 16.2.0"

ARTIFACTS = [
    ("wheel", "python-win/prdu_ntt_unified-0.1.0-py3-none-win_amd64.whl"),
    ("cpp_sdk", "sanitized-sdk/prdu-ntt-cpp-sdk-Windows.zip"),
    ("build_manifest", "native-windows/build-manifest.json"),
    ("native:n089.dll", "native-windows/n089.dll"),
    ("native:n0921.dll", "native-windows/n0921.dll"),
    ("native:n093.dll", "native-windows/n093.dll"),
    ("native:n093_workspace.dll", "native-windows/n093_workspace.dll"),
    ("native:prdu_ntt.dll", "native-windows/prdu_ntt.dll"),
    ("native:thread_router.exe", "native-windows/thread_router.exe"),
    ("native:libprdu_ntt.dll.a", "native-windows/libprdu_ntt.dll.a"),
]

PRODUCT_COMPONENTS = [
    ("prdu-ntt-unified", "0.1.0", "pkg:pypi/prdu-ntt-unified@0.1.0", "wheel"),
    ("prdu-ntt-cpp-sdk", "0.1.0", None, "cpp_sdk"),
    ("n089", "candidate-726fd8f", None, "native:n089.dll"),
    ("n0921", "candidate-726fd8f", None, "native:n0921.dll"),
    ("n093", "candidate-726fd8f", None, "native:n093.dll"),
    ("n093_workspace", "candidate-726fd8f", None, "native:n093_workspace.dll"),
    ("prdu_ntt", "candidate-726fd8f", None, "native:prdu_ntt.dll"),
    ("thread_router", "candidate-726fd8f", None, "native:thread_router.exe"),
]

OWNER_HELD = "LicenseRef-PRDU-Owner-Held"
NATIVE_LICENSES = {
    "libscipy_openblas64_-9e3e5a4229c1ca39f10dc82bba9e2b2b.dll": "BSD-3-Clause",
}
NATIVE_REFS = {
    "libscipy_openblas64_-9e3e5a4229c1ca39f10dc82bba9e2b2b.dll": "numpy-openblas",
}


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--candidate", type=Path, required=True)
    parser.add_argument("--inventory", type=Path, required=True)
    parser.add_argument("--template", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    root = args.root.resolve()
    candidate = args.candidate.resolve()
    inventory = json.loads(args.inventory.read_text(encoding="utf-8"))
    template = json.loads(args.template.read_text(encoding="utf-8"))

    artifacts = []
    hashes = {}
    for role, relative in ARTIFACTS:
        path = candidate / relative
        if not path.is_file():
            raise SystemExit(f"artefacto ausente: {path}")
        digest = sha256(path)
        artifacts.append({
            "role": role,
            "path": path.relative_to(root).as_posix(),
            "sha256": digest,
        })
        hashes[role] = digest

    template_by_name = {c["name"]: c for c in template["components"]}
    windows_packages = {r["name"]: r for r in inventory["platforms"]["windows"]}
    numpy_record = windows_packages["numpy"]
    numpy_natives = {
        Path(asset["path"]).name: asset
        for asset in numpy_record.get("native_assets") or []
    }

    components = []
    refs = set()

    def add(name, version, purl, license_expr, digest, properties=None, reference=None):
        reference = reference or name
        if reference in refs:
            raise SystemExit(f"bom-ref duplicado: {reference}")
        refs.add(reference)
        entry = {
            "type": "library",
            "bom-ref": reference,
            "name": name,
            "version": version,
            "licenses": [{"expression": license_expr}],
            "hashes": [{"alg": "SHA-256", "content": digest}],
        }
        if purl:
            entry["purl"] = purl
        if properties:
            entry["properties"] = properties
        components.append(entry)

    product_refs = {
        "n089": "libn089",
        "n0921": "libn0921",
        "n093": "libn093",
        "n093_workspace": "libn093_workspace",
        "prdu_ntt": "libprdu_ntt",
    }
    for name, version, purl, role in PRODUCT_COMPONENTS:
        add(name, version, purl, OWNER_HELD, hashes[role],
            reference=product_refs.get(name))

    for name, record in sorted(windows_packages.items()):
        source = template_by_name.get(name)
        if source is None:
            raise SystemExit(f"paquete sin plantilla de licencia: {name}")
        license_entry = (source.get("licenses") or [{}])[0]
        license_expr = (
            license_entry.get("expression")
            or (license_entry.get("license") or {}).get("id")
            or (license_entry.get("license") or {}).get("name")
        )
        if not license_expr or license_expr.upper() in {"NOASSERTION", "UNKNOWN"}:
            raise SystemExit(f"licencia no identificada para {name}")
        add(name, record["version"], f"pkg:pypi/{name}@{record['version']}",
            license_expr, record["wheel_sha256"],
            [{"name": "wheel", "value": record["wheel"]}],
            reference="numpy" if name == "numpy" else f"pypi-{name}")

    for native_name, asset in sorted(numpy_natives.items()):
        license_expr = NATIVE_LICENSES.get(native_name)
        if license_expr is None:
            continue
        add(Path(native_name).stem, "bundled in NumPy 2.3.5 wheel", None,
            license_expr, asset["sha256"],
            [{"name": "wheel.path", "value": asset["path"]},
             {"name": "wheel.sha256", "value": numpy_record["wheel_sha256"]}],
            reference=NATIVE_REFS[native_name])

    sbom = {
        "bomFormat": "CycloneDX",
        "specVersion": "1.6",
        "serialNumber": f"urn:uuid:{uuid.uuid4()}",
        "version": 1,
        "metadata": {
            "component": {
                "type": "application",
                "name": "PRDU-NTT Unified NTT Engine",
                "version": "0.1.0",
                "properties": [
                    {"name": "candidate.commit", "value": CANDIDATE_COMMIT},
                    {"name": "candidate.build.commit", "value": CANDIDATE_COMMIT},
                    {"name": "candidate.platform", "value": PLATFORM},
                    {"name": "frozen.source.revision", "value": FROZEN_REVISION},
                    {"name": "frozen.bundle.sha256", "value": FROZEN_BUNDLE},
                    {"name": "builder.compiler", "value": COMPILER},
                    {"name": "runtime.scope", "value": (
                        "Windows UCRT and KERNEL32 are provided by the operating system and are "
                        "not redistributed; no OpenMP or C++ runtime DLL is bundled because the "
                        "native libraries link them statically. The NumPy wheel bundles the "
                        "Microsoft VC++ runtime DLL under Microsoft's redistributable terms.")},
                ],
            }
        },
        "components": components,
        "dependencies": [],
        "artifacts": artifacts,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(sbom, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"SBOM Windows: {len(components)} componentes, {len(artifacts)} artefactos -> {args.out}")


if __name__ == "__main__":
    main()
