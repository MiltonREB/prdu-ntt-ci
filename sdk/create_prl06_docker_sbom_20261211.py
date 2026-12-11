"""Genera el SBOM CycloneDX 1.6 del candidato Docker desde la imagen y sus componentes."""
import argparse
import hashlib
import json
import uuid
from pathlib import Path

FROZEN_REVISION = "02f54e6bb4aa5805b11120a7052f0130fc25af27"
FROZEN_BUNDLE = "18536f1845058ae29b356fbc6392f6ef08e9ab4c200ea885d121aaf78f40dbc4"
CANDIDATE_COMMIT = "726fd8f48140400908340f3dfc18c7909ef5a77f"
PLATFORM = "Docker linux/amd64"
BASE_IMAGE_DIGEST = (
    "e123d49d13f666b842ae2b925bf30703910481c67c89edc0a6b42e09d2b2168d"
)
BASE_IMAGE_REF = "python:3.13-slim-trixie@sha256:" + BASE_IMAGE_DIGEST

PRODUCT_NATIVE = (
    "libn089.so", "libn0921.so", "libn093.so", "libn093_workspace.so",
    "libprdu_ntt.so", "thread_router.exe", "libgomp.so.1",
)
NATIVE_REFS = {
    "libn089.so": "libn089",
    "libn0921.so": "libn0921",
    "libn093.so": "libn093",
    "libn093_workspace.so": "libn093_workspace",
    "libprdu_ntt.so": "libprdu_ntt",
    "thread_router.exe": "thread_router",
    "libgomp.so.1": "libgomp",
}


def sha(p):
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--image-tar", type=Path, required=True)
    parser.add_argument("--candidate", type=Path, required=True)
    parser.add_argument("--inventory", type=Path, required=True)
    parser.add_argument("--template", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    root = args.root.resolve()
    image_tar = args.image_tar.resolve()
    candidate = args.candidate.resolve()
    inventory = json.loads(args.inventory.read_text(encoding="utf-8"))
    template = json.loads(args.template.read_text(encoding="utf-8"))
    template_by_name = {c["name"]: c for c in template["components"]}

    components = []
    refs = set()

    def add(ref, name, version, license_expr, digest, purl=None, properties=None):
        if ref in refs:
            raise SystemExit(f"bom-ref duplicado: {ref}")
        refs.add(ref)
        entry = {
            "type": "library",
            "bom-ref": ref,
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

    add("docker-base-python-3.13-slim-trixie", "python:3.13-slim-trixie",
        BASE_IMAGE_DIGEST[:12], "LicenseRef-Debian-13-slim-Base-Image",
        BASE_IMAGE_DIGEST,
        properties=[{"name": "image.reference", "value": BASE_IMAGE_REF},
                    {"name": "notices", "value": (
                        "The base image carries every Debian copyright file under "
                        "/usr/share/doc/*/copyright; it is redistributed unmodified.")}])

    linux_packages = {r["name"]: r for r in inventory["platforms"]["linux"]}
    for name, record in sorted(linux_packages.items()):
        source = template_by_name.get(name)
        entry = (source.get("licenses") or [{}])[0]
        expression = (entry.get("expression") or (entry.get("license") or {}).get("id")
                      or (entry.get("license") or {}).get("name"))
        ref = "numpy" if name == "numpy" else f"pypi-{name}"
        add(ref, name, record["version"], expression, record["wheel_sha256"],
            purl=f"pkg:pypi/{name}@{record['version']}",
            properties=[{"name": "wheel", "value": record["wheel"]}])

    for native in PRODUCT_NATIVE:
        path = candidate / "native-linux" / native
        if not path.is_file():
            raise SystemExit(f"falta el artefacto nativo: {path}")
        ref = NATIVE_REFS[native]
        add(ref, native, "candidate-726fd8f", "LicenseRef-PRDU-Owner-Held", sha(path))

    numpy_native = next(
        asset for asset in linux_packages["numpy"]["native_assets"]
        if "openblas" in asset["path"].lower()
    )
    add("numpy-openblas", "OpenBLAS bundled by NumPy", "2.3.5 wheel", "BSD-3-Clause",
        numpy_native["sha256"],
        properties=[{"name": "wheel.path", "value": numpy_native["path"]}])

    sbom = {
        "bomFormat": "CycloneDX",
        "specVersion": "1.6",
        "serialNumber": f"urn:uuid:{uuid.uuid4()}",
        "version": 1,
        "metadata": {
            "component": {
                "type": "container",
                "name": "prdu-ntt-unified",
                "version": "0.1.0",
                "properties": [
                    {"name": "candidate.commit", "value": CANDIDATE_COMMIT},
                    {"name": "candidate.build.commit", "value": CANDIDATE_COMMIT},
                    {"name": "candidate.platform", "value": PLATFORM},
                    {"name": "frozen.source.revision", "value": FROZEN_REVISION},
                    {"name": "frozen.bundle.sha256", "value": FROZEN_BUNDLE},
                    {"name": "image.base", "value": BASE_IMAGE_REF},
                    {"name": "image.tar.sha256", "value": sha(image_tar)},
                ],
            }
        },
        "components": components,
        "dependencies": [],
        "artifacts": [{
            "role": "docker_image",
            "path": image_tar.relative_to(root).as_posix(),
            "sha256": sha(image_tar),
        }],
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(sbom, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"SBOM Docker: {len(components)} componentes -> {args.out}")


if __name__ == "__main__":
    main()
