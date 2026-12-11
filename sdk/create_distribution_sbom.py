import argparse
import hashlib
import io
import json
import re
import tarfile
import zipfile
import uuid
from pathlib import Path


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def read_json(data):
    return json.loads(data.decode("utf-8"))


def field_map(block):
    fields = {}
    current = None
    for line in block.splitlines():
        if line and not line[0].isspace() and ":" in line:
            current, value = line.split(":", 1)
            value = value.lstrip()
            fields[current] = value
        elif current and line.startswith(" "):
            fields[current] += "\n" + line[1:]
    return fields


def parse_debian_packages(status_text):
    packages = []
    for block in re.split(r"\n\s*\n", status_text):
        fields = field_map(block)
        if fields.get("Status") == "install ok installed":
            packages.append(fields)
    return packages


def docker_files(image_data):
    files = {}
    with tarfile.open(fileobj=io.BytesIO(image_data), mode="r:") as image:
        manifest = read_json(image.extractfile("manifest.json").read())[0]
        config_data = image.extractfile(manifest["Config"]).read()
        for layer_name in manifest["Layers"]:
            with tarfile.open(
                fileobj=image.extractfile(layer_name), mode="r:*"
            ) as layer:
                for member in layer:
                    name = member.name.lstrip("./")
                    parent, _, basename = name.rpartition("/")
                    if basename == ".wh..wh..opq":
                        prefix = parent + "/" if parent else ""
                        for existing in list(files):
                            if existing.startswith(prefix):
                                del files[existing]
                        continue
                    if basename.startswith(".wh."):
                        deleted = (parent + "/" if parent else "") + basename[4:]
                        files.pop(deleted, None)
                        continue
                    if not (
                        name == "var/lib/dpkg/status"
                        or name.startswith("usr/share/doc/")
                        and name.endswith("/copyright")
                        or name.startswith("usr/local/lib/python3.13/")
                        and (
                            name.endswith("/vendor.txt")
                            or (
                                name.startswith(
                                    "usr/local/lib/python3.13/site-packages/"
                                )
                                and name.endswith(".dist-info/METADATA")
                            )
                            or "/pip/_vendor/" in name
                            and Path(name).name.lower().startswith(
                                ("license", "copying", "notice")
                            )
                            or name.endswith("/LICENSE.txt")
                            or "/numpy.libs/" in name
                        )
                    ):
                        continue
                    if member.isfile():
                        files[name] = layer.extractfile(member).read()
                    elif member.issym():
                        files[name] = {"symlink": member.linkname}
        return files, manifest, sha256(config_data)


def normalize_name(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def license_field(expression):
    if expression and re.fullmatch(
        r"[A-Za-z0-9.+() -]+(?:(?:AND|OR|WITH)[A-Za-z0-9.+() -]+)*",
        expression,
    ) and "/" not in expression:
        return [{"expression": expression}]
    return [{"license": {"name": expression or "NOASSERTION"}}]


def add_component(components, name, version, kind, ref, **kwargs):
    component = {
        "type": kind,
        "name": name,
        "version": version,
        "bom-ref": ref,
    }
    component.update(kwargs)
    components.append(component)
    return ref


def component_hash(algorithm, value):
    return [{"alg": algorithm, "content": value}]


def license_doc_for(package, source, docs):
    aliases = {"gcc-14": "gcc-14-base", "ncurses": "ncurses-bin"}
    for candidate in (package, aliases.get(source, source)):
        path = f"usr/share/doc/{candidate}/copyright"
        if path in docs and isinstance(docs[path], bytes):
            return path, docs[path]
    return None, None


def license_expressions(data):
    lines = []
    for line in data.decode("utf-8", "replace").splitlines():
        if line.startswith("License: "):
            expression = line[len("License: "):].strip()
            if expression and expression not in lines:
                lines.append(expression)
    return lines[:12]


def parse_vendor_list(text):
    vendors = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or "==" not in stripped:
            continue
        name, version = stripped.split("==", 1)
        vendors.append((normalize_name(name), version.strip()))
    return vendors


def create_sbom(args):
    inventory = read_json(args.component_inventory.read_bytes())
    wheel_inventory = read_json(args.wheel_inventory.read_bytes())
    rust_inventory = read_json(args.rust_inventory.read_bytes())
    requirements = args.requirements.read_text(encoding="utf-8")
    requirement_hashes = {}
    requirement_name = None
    for line in requirements.splitlines():
        if "==" in line:
            requirement_name = normalize_name(line.split("==", 1)[0])
            requirement_hashes[requirement_name] = set()
        elif requirement_name and "--hash=sha256:" in line:
            requirement_hashes[requirement_name].add(
                line.split("sha256:", 1)[1].strip().rstrip("\\").strip()
            )

    platforms = {}
    for platform, path in (
        ("Linux", args.linux_artifact),
        ("Windows", args.windows_artifact),
    ):
        with zipfile.ZipFile(path) as archive:
            distribution = read_json(
                archive.read("prl06-results/distribution-manifest.json")
            )
            native = read_json(
                archive.read("prl06-results/native-build-manifest.json")
            )
            if distribution["repository_commit"] != native["repository_commit"]:
                raise ValueError(f"{platform} manifests refer to different commits")
            candidates = [
                name for name in archive.namelist()
                if name.endswith(".whl")
                and "sdk/python/dist/" in name.replace("\\", "/")
            ]
            if len(candidates) != 1:
                raise ValueError(f"expected one PRDU wheel in {platform} artifact")
            wheel_name = candidates[0]
            wheel_bytes = archive.read(wheel_name)
            with zipfile.ZipFile(io.BytesIO(wheel_bytes)) as wheel_archive:
                wheel_native = {
                    Path(name).name: sha256(wheel_archive.read(name))
                    for name in wheel_archive.namelist()
                    if "/_native/" in name
                    and not name.endswith("/")
                }
            for name, digest in native["native_assets"].items():
                if wheel_native.get(name) != digest:
                    raise ValueError(f"{platform} native asset hash mismatch: {name}")
            artifact_entries = {
                item["path"]: item for item in distribution["artifacts"]
            }
            wheel_path = "sdk/python/dist/" + Path(wheel_name).name
            expected_wheel = artifact_entries[wheel_path]["sha256"]
            if sha256(wheel_bytes) != expected_wheel:
                raise ValueError(f"{platform} PRDU wheel hash mismatch")

            sdk_candidates = [
                name for name in archive.namelist()
                if name.endswith(f"prdu-ntt-cpp-sdk-{platform}.zip")
            ]
            if len(sdk_candidates) != 1:
                raise ValueError(f"expected one C++ SDK archive for {platform}")
            sdk_name = sdk_candidates[0]
            sdk_bytes = archive.read(sdk_name)
            sdk_path = "sdk/python/dist/" + Path(sdk_name).name
            if sha256(sdk_bytes) != artifact_entries[sdk_path]["sha256"]:
                raise ValueError(f"{platform} C++ SDK hash mismatch")

            docker_bytes = None
            if platform == "Linux":
                docker_candidates = [
                    name for name in archive.namelist()
                    if name.endswith("prdu-ntt-unified-docker-linux.tar")
                ]
                if len(docker_candidates) != 1:
                    raise ValueError("expected one Linux Docker image archive")
                docker_name = docker_candidates[0]
                docker_bytes = archive.read(docker_name)
                docker_path = "sdk/python/dist/" + Path(docker_name).name
                if sha256(docker_bytes) != artifact_entries[docker_path]["sha256"]:
                    raise ValueError("Docker image archive hash mismatch")

            platforms[platform] = {
                "distribution": distribution,
                "native": native,
                "wheel": {
                    "path": wheel_path,
                    "sha256": expected_wheel,
                    "size_bytes": len(wheel_bytes),
                },
                "sdk": {
                    "path": sdk_path,
                    "sha256": sha256(sdk_bytes),
                    "size_bytes": len(sdk_bytes),
                },
                "docker": {
                    "path": docker_path,
                    "sha256": sha256(docker_bytes),
                    "size_bytes": len(docker_bytes),
                } if docker_bytes else None,
                "docker_bytes": docker_bytes,
            }

    commits = {
        value["native"]["repository_commit"] for value in platforms.values()
    }
    runs = {value["native"]["run_id"] for value in platforms.values()}
    if len(commits) != 1 or len(runs) != 1:
        raise ValueError("Linux and Windows artifacts do not share one campaign")
    run_id = str(next(iter(runs)))
    commit = next(iter(commits))
    components = []
    dependencies = []
    platform_refs = {}
    native_refs_by_platform_name = {}

    source_record = inventory["frozen_source"]
    root_ref = add_component(
        components,
        "PRL-06 Unified NTT Engine",
        "0.1.0",
        "application",
        "pkg:generic/prl06-unified@0.1.0",
        licenses=license_field(None),
        hashes=component_hash("SHA-256", source_record["bundle_sha256"]),
        properties=[
            {"name": "source.bundle", "value": source_record["bundle_path"]},
            {"name": "source.revision", "value": source_record["source_revision"]},
            {"name": "source.rightsStatus", "value": source_record["chain_of_title_status"]},
        ],
    )
    product_refs = []
    python_refs = []
    for platform, value in platforms.items():
        native = value["native"]
        refs = {}
        wheel_ref = add_component(
            components,
            "prdu-ntt-unified",
            "0.1.0",
            "library",
            f"pkg:pypi/prdu-ntt-unified@0.1.0?platform={platform.lower()}",
            purl="pkg:pypi/prdu-ntt-unified@0.1.0",
            licenses=license_field(None),
            hashes=component_hash("SHA-256", value["wheel"]["sha256"]),
            properties=[
                {"name": "artifact.path", "value": value["wheel"]["path"]},
                {"name": "artifact.sizeBytes", "value": str(value["wheel"]["size_bytes"])},
                {"name": "build.commit", "value": commit},
                {"name": "build.runId", "value": run_id},
                {"name": "platform", "value": platform},
            ],
        )
        refs["wheel"] = wheel_ref
        product_refs.append(wheel_ref)
        sdk_ref = add_component(
            components,
            "prdu-ntt-cpp-sdk",
            run_id,
            "application",
            f"prdu-cpp-sdk-{platform.lower()}-{run_id}",
            hashes=component_hash("SHA-256", value["sdk"]["sha256"]),
            properties=[
                {"name": "artifact.path", "value": value["sdk"]["path"]},
                {"name": "artifact.sizeBytes", "value": str(value["sdk"]["size_bytes"])},
                {"name": "platform", "value": platform},
            ],
        )
        refs["sdk"] = sdk_ref
        product_refs.append(sdk_ref)

        for name, digest in sorted(native["native_assets"].items()):
            if name == "build-manifest.json":
                continue
            native_ref = f"native-{platform.lower()}-{name}"
            if name.endswith(".csv"):
                native_type = "data"
            elif name.endswith(".exe"):
                native_type = "application"
            else:
                native_type = "library"
            add_component(
                components,
                name,
                native["compiler"],
                native_type,
                native_ref,
                hashes=component_hash("SHA-256", digest),
                licenses=license_field(None),
                properties=[
                    {"name": "platform", "value": platform},
                    {"name": "build.commit", "value": commit},
                    {"name": "provenance.sourceRevision", "value": native["source_revision"]},
                    {"name": "build.compiler", "value": native["compiler"]},
                ],
            )
            refs.setdefault("native", []).append(native_ref)
            native_refs_by_platform_name.setdefault(platform, {})[name] = native_ref
        platform_refs[platform] = refs

    package_records = {
        normalize_name(item["name"]): item
        for item in inventory["python_wheel_inventory"]["packages"]
    }
    wheel_rows = {
        platform.lower(): {
            normalize_name(item["name"]): item
            for item in wheel_inventory["platforms"][platform.lower()]
        }
        for platform in platforms
    }
    python_package_refs = {}
    python_native_refs = {}
    for name, package in sorted(package_records.items()):
        if name not in requirement_hashes:
            raise ValueError(f"{name} is absent from the pinned requirements")
        for platform in platforms:
            item = wheel_rows[platform.lower()].get(name)
            if not item:
                raise ValueError(f"{name} missing from {platform} wheel audit")
            if item["wheel_sha256"] not in requirement_hashes[name]:
                raise ValueError(f"{name} wheel hash is not in the requirements lock")
            expected = package[f"{platform.lower()}_wheel_sha256"]
            if item["wheel_sha256"] != expected:
                raise ValueError(f"{name} {platform} wheel hash changed")
            ref = f"pkg:pypi/{name}@{item['version']}?platform={platform.lower()}"
            files = item["license_files"]
            properties = [
                {"name": "platform", "value": platform},
                {"name": "artifact.filename", "value": item["wheel"]},
                {"name": "license.evidence", "value": json.dumps(files, sort_keys=True)},
            ]
            if item["native_assets"]:
                properties.append({
                    "name": "bundled.nativeAssets",
                    "value": json.dumps(item["native_assets"], sort_keys=True),
                })
            add_component(
                components,
                name,
                item["version"],
                "library",
                ref,
                purl=f"pkg:pypi/{name}@{item['version']}",
                licenses=license_field(item.get("license_expression")),
                hashes=component_hash("SHA-256", item["wheel_sha256"]),
                properties=properties,
            )
            python_refs.append(ref)
            python_package_refs[(platform, name)] = ref
            asset_refs = []
            for asset in item["native_assets"]:
                asset_name = Path(asset["path"]).name
                lower_name = asset_name.lower()
                if name == "numpy" and "openblas" in lower_name:
                    asset_license = "BSD-3-Clause"
                elif name == "numpy" and (
                    "gfortran" in lower_name or "quadmath" in lower_name
                ):
                    asset_license = (
                        "GPL-3.0-or-later WITH GCC-exception-3.1"
                    )
                elif name == "pydantic-core":
                    asset_license = package.get("license_expression")
                else:
                    asset_license = None
                asset_ref = (
                    f"python-native-{platform.lower()}-"
                    f"{name}-{sha256(asset['path'].encode())[:12]}"
                )
                add_component(
                    components,
                    asset_name,
                    f"bundled in {name} {item['version']}",
                    "library",
                    asset_ref,
                    licenses=license_field(asset_license),
                    hashes=component_hash("SHA-256", asset["sha256"]),
                    properties=[
                        {"name": "platform", "value": platform},
                        {"name": "artifact.path", "value": asset["path"]},
                        {"name": "artifact.sizeBytes", "value": str(asset["size_bytes"])},
                        {"name": "bundledBy", "value": f"{name} {item['version']}"},
                        {"name": "license.evidence", "value": json.dumps(files, sort_keys=True)},
                    ],
                )
                asset_refs.append(asset_ref)
            if asset_refs:
                python_native_refs[ref] = asset_refs

    rust_root = rust_inventory["root"]
    rust_ref = add_component(
        components,
        "pydantic-core Rust source dependency lock",
        rust_root["version"],
        "framework",
        "pydantic-core-rust-lock-2.33.2",
        hashes=component_hash("SHA-256", rust_root["cargo_lock_sha256"]),
        properties=[
            {"name": "source.sdistSha256", "value": rust_root["source_archive_sha256"]},
            {"name": "resolution.status", "value": rust_root["license_resolution"]},
            {"name": "resolution.registryPackageCount", "value": str(rust_root["locked_registry_package_count"])},
        ],
    )
    rust_refs = {}
    for crate in rust_inventory["packages"]:
        ref = f"pkg:cargo/{crate['name']}@{crate['version']}"
        rust_refs[(crate["name"], crate["version"])] = ref
        add_component(
            components,
            crate["name"],
            crate["version"],
            "library",
            ref,
            purl=f"pkg:cargo/{crate['name']}@{crate['version']}",
            licenses=license_field(crate.get("license_expression")),
            hashes=component_hash("SHA-256", crate["cargo_checksum_sha256"]),
            properties=[
                {"name": "dependency.evidence", "value": "Cargo.lock"},
                {"name": "dependency.activation", "value": "Potential; target/feature resolution not verified"},
                {"name": "license.files", "value": json.dumps(crate["license_files"], sort_keys=True)},
            ],
        )
    rust_direct_refs = []
    for dependency in rust_root["direct_lock_dependencies"]:
        parts = dependency.split()
        if len(parts) >= 2:
            target = rust_refs.get((parts[0], parts[1]))
            if target:
                rust_direct_refs.append(target)
    dependencies.append({
        "ref": rust_ref,
        "dependsOn": sorted(rust_direct_refs),
    })
    for crate in rust_inventory["packages"]:
        ref = rust_refs[(crate["name"], crate["version"])]
        targets = []
        for dep in crate.get("cargo_lock_dependencies", []):
            parts = dep.split()
            if len(parts) >= 2:
                dep_name, dep_version = parts[0], parts[1]
                target = rust_refs.get((dep_name, dep_version))
                if target:
                    targets.append(target)
        dependencies.append({"ref": ref, "dependsOn": sorted(set(targets))})
    for platform in platforms:
        pydantic_ref = python_package_refs.get((platform, "pydantic-core"))
        if pydantic_ref:
            dependencies.append({"ref": pydantic_ref, "dependsOn": [rust_ref]})

    for ref, asset_refs in python_native_refs.items():
        dependencies.append({"ref": ref, "dependsOn": sorted(asset_refs)})
    for platform in platforms:
        wheel_ref = platform_refs[platform]["wheel"]
        dependencies.append({
            "ref": wheel_ref,
            "dependsOn": sorted(
                python_package_refs[(platform, name)]
                for name in package_records
            ),
        })

    docker_info = None
    if platforms["Linux"]["docker_bytes"]:
        files, docker_manifest, image_id = docker_files(
            platforms["Linux"]["docker_bytes"]
        )
        status = files.get("var/lib/dpkg/status")
        if not isinstance(status, bytes):
            raise ValueError("Docker image does not contain dpkg package status")
        debian_packages = parse_debian_packages(status.decode("utf-8", "replace"))
        docs = {
            name: data for name, data in files.items()
            if name.startswith("usr/share/doc/") and name.endswith("/copyright")
        }
        if len(debian_packages) != 87 or len(docs) != 85:
            raise ValueError(
                f"unexpected Docker inventory: {len(debian_packages)} Debian packages, "
                f"{len(docs)} copyright files"
            )
        debian_refs = []
        debian_refs_by_name = {}
        for package in debian_packages:
            name = package["Package"]
            version = package["Version"]
            source = package.get("Source", name).split(" ", 1)[0].split(":", 1)[0]
            doc_path, doc_data = license_doc_for(name, source, docs)
            if not doc_data:
                raise ValueError(f"no copyright file mapped for Debian package {name}")
            ref = f"pkg:deb/debian/{name}@{version}"
            expressions = license_expressions(doc_data)
            add_component(
                components,
                name,
                version,
                "library",
                ref,
                purl=f"pkg:deb/debian/{name}@{version}",
                licenses=license_field(None),
                properties=[
                    {"name": "package.source", "value": source},
                    {"name": "license.evidencePath", "value": doc_path},
                    {"name": "license.evidenceSha256", "value": sha256(doc_data)},
                    {"name": "license.declaration", "value": json.dumps(expressions)},
                ],
            )
            debian_refs.append(ref)
            debian_refs_by_name[name] = ref

        for platform, refs_by_name in native_refs_by_platform_name.items():
            if platform != "Linux":
                continue
            runtime_names = ("libgomp.so.1", "libn089.so", "libn0921.so",
                             "libn093.so", "libn093_workspace.so",
                             "libprdu_ntt.so")
            runtime_dependencies = [
                debian_refs_by_name[name]
                for name in ("libgomp1", "libstdc++6", "libgcc-s1", "libc6")
                if name in debian_refs_by_name
            ]
            for asset_name in runtime_names:
                ref = refs_by_name.get(asset_name)
                if ref:
                    dependencies.append({
                        "ref": ref,
                        "dependsOn": sorted(runtime_dependencies),
                    })
        for package_name in ("numpy", "pydantic-core"):
            package_ref = python_package_refs[("Linux", package_name)]
            for asset_ref in python_native_refs.get(package_ref, []):
                dependencies.append({
                    "ref": asset_ref,
                    "dependsOn": sorted([
                        debian_refs_by_name[name]
                        for name in ("libstdc++6", "libgcc-s1", "libc6")
                        if name in debian_refs_by_name
                    ]),
                })

        vendor_name = "usr/local/lib/python3.13/site-packages/pip/_vendor/vendor.txt"
        vendor_text = files.get(vendor_name)
        if not isinstance(vendor_text, bytes):
            raise ValueError("pip vendor.txt is missing from Docker image")
        vendor_items = parse_vendor_list(vendor_text.decode("utf-8", "replace"))
        installed_python = {}
        for path, data in files.items():
            if not (
                path.startswith("usr/local/lib/python3.13/site-packages/")
                and path.endswith(".dist-info/METADATA")
                and isinstance(data, bytes)
            ):
                continue
            metadata = field_map(data.decode("utf-8", "replace"))
            if metadata.get("Name") and metadata.get("Version"):
                installed_python[normalize_name(metadata["Name"])] = metadata
        if installed_python.get("pip", {}).get("Version") != "26.2.2":
            raise ValueError("unexpected pip version in Docker image")
        for package in package_records.values():
            if installed_python.get(normalize_name(package["name"]), {}).get(
                "Version"
            ) != package["version"]:
                raise ValueError(
                    f"locked Python package missing or changed in image: {package['name']}"
                )
        if installed_python.get("prdu-ntt-unified", {}).get("Version") != "0.1.0":
            raise ValueError("PRDU wheel metadata is missing from Docker image")
        vendor_refs = []
        vendor_module_aliases = {
            "setuptools": "pkg_resources",
            "tomli-w": "tomli_w",
        }
        pip_license_paths = [
            path for path in files
            if "site-packages/pip-" in path
            and "/licenses/" in path
            and Path(path).name.lower().startswith(("license", "copying", "notice"))
            and isinstance(files[path], bytes)
        ]
        pip_license_refs = [
            {"path": path, "sha256": sha256(files[path])}
            for path in sorted(pip_license_paths)
        ]
        pip_ref = add_component(
            components,
            "pip",
            installed_python["pip"]["Version"],
            "library",
            "pkg:pypi/pip@26.2.2?scope=container-runtime",
            purl="pkg:pypi/pip@26.2.2",
            licenses=license_field(None),
            properties=[
                {"name": "dependency.scope", "value": "Present in Linux Docker image"},
                {"name": "installed.metadataPath", "value": "pip-26.2.2.dist-info/METADATA"},
                {"name": "license.evidence", "value": json.dumps(pip_license_refs, sort_keys=True)},
            ],
        )
        for name, version in vendor_items:
            vendor_module = vendor_module_aliases.get(name, name)
            candidates = [
                path for path in files
                if "/pip/_vendor/" in path
                and normalize_name(Path(path).parent.name)
                == normalize_name(vendor_module)
                and Path(path).name.lower().startswith(("license", "copying", "notice"))
                and isinstance(files[path], bytes)
            ]
            if not candidates:
                raise ValueError(f"no embedded pip vendor license found for {name}")
            hashes = [
                {"path": path, "sha256": sha256(files[path])}
                for path in sorted(candidates)
            ]
            ref = f"pkg:pypi/{name}@{version}?scope=pip-vendor"
            add_component(
                components,
                name,
                version,
                "library",
                ref,
                purl=f"pkg:pypi/{name}@{version}",
                licenses=license_field(None),
                properties=[
                    {"name": "dependency.scope", "value": "Vendored inside pip runtime"},
                    {"name": "license.evidence", "value": json.dumps(hashes, sort_keys=True)},
                ],
            )
            vendor_refs.append(ref)

        python_license_path = "usr/local/lib/python3.13/LICENSE.txt"
        python_license = files.get(python_license_path)
        python_ref = add_component(
            components,
            "Python",
            platforms["Linux"]["native"]["python"].split()[0],
            "application",
            "pkg:generic/python-runtime-linux",
            licenses=license_field("PSF-2.0"),
            properties=[
                {"name": "license.evidencePath", "value": python_license_path},
                {"name": "license.evidenceSha256", "value": sha256(python_license) if isinstance(python_license, bytes) else "MISSING"},
            ],
        )

        docker_entry = platforms["Linux"]["docker"]
        docker_ref = add_component(
            components,
            "prdu-ntt-unified-docker",
            run_id,
            "container",
            f"docker-archive-prdu-ntt-{run_id}",
            hashes=component_hash("SHA-256", docker_entry["sha256"]),
            properties=[
                {"name": "artifact.path", "value": docker_entry["path"]},
                {"name": "artifact.sizeBytes", "value": str(docker_entry["size_bytes"])},
                {"name": "docker.imageId", "value": image_id},
                {"name": "docker.repoTag", "value": docker_manifest.get("RepoTags", []) and str(docker_manifest["RepoTags"][0]) or "unknown"},
                {"name": "baseImage.reference", "value": inventory["container_image"]["reference"]},
                {"name": "baseImage.digest", "value": inventory["container_image"]["reference"].split("@")[-1]},
            ],
        )
        docker_info = {
            "ref": docker_ref,
            "debian_packages": debian_packages,
            "copyright_files": docs,
            "pip_vendors": vendor_items,
            "pip_vendor_license_paths": [p for p in files if "/pip/_vendor/" in p and Path(p).name.lower().startswith(("license", "copying", "notice"))],
            "pip_license_paths": pip_license_paths,
            "python_license_path": python_license_path,
            "image_files": files,
            "image_id": image_id,
        }
    windows_runtime_ref = add_component(
        components,
        "GCC/G++ and OpenMP static runtime libraries",
        "16.2.0 (reported compiler; package version unpinned)",
        "library",
        "mingw-static-gcc-runtime-windows",
        licenses=license_field(
            "GPL-3.0-or-later WITH GCC-exception-3.1"
        ),
        properties=[
            {"name": "platform", "value": "Windows"},
            {"name": "linkage", "value": "Static per sdk/build.py build flags"},
            {"name": "toolchain.compiler", "value": platforms["Windows"]["native"]["compiler"]},
            {"name": "package.version", "value": "Not captured in CI evidence"},
            {"name": "license.notice", "value": "Not present in CI artifact; reviewer action required"},
            {"name": "status", "value": "PENDING exact package provenance and notice verification"},
        ],
    )
    winpthread_ref = add_component(
        components,
        "MinGW winpthreads static runtime",
        "Unknown",
        "library",
        "mingw-static-winpthreads-windows",
        licenses=license_field(None),
        properties=[
            {"name": "platform", "value": "Windows"},
            {"name": "linkage", "value": "Potential static dependency from -pthread"},
            {"name": "activation", "value": "Not confirmed by the captured CI binary dependency report"},
            {"name": "candidateLicense", "value": "LGPL-2.1-or-later; verify against exact package"},
            {"name": "license.notice", "value": "Not present in CI artifact"},
        ],
    )
    windows_native_refs = [
        ref for name, ref in native_refs_by_platform_name["Windows"].items()
        if name.endswith((".dll", ".exe"))
    ]
    for ref in windows_native_refs:
        dependencies.append({
            "ref": ref,
            "dependsOn": [windows_runtime_ref, winpthread_ref],
        })
    for version, name in (("80.9.0", "setuptools"), ("0.45.1", "wheel")):
        add_component(
            components,
            name,
            version,
            "library",
            f"pkg:pypi/{name}@{version}?scope=build-only",
            purl=f"pkg:pypi/{name}@{version}",
            licenses=license_field(None),
            properties=[
                {"name": "dependency.scope", "value": "Build-only; installed in CI before packaging"},
                {"name": "distribution.included", "value": "false"},
            ],
        )

    dependencies.append({
        "ref": docker_ref,
        "dependsOn": sorted(
            debian_refs + vendor_refs + [pip_ref, python_ref]
            + [
                python_package_refs[("Linux", name)]
                for name in package_records
            ] + [platform_refs["Linux"]["wheel"]]
        ),
    })
    dependencies.append({
        "ref": root_ref,
        "dependsOn": sorted(product_refs + [docker_ref] + python_refs),
    })

    for platform, refs in platform_refs.items():
        for ref in [refs["wheel"], refs["sdk"]]:
            dependencies.append({"ref": ref, "dependsOn": sorted(refs.get("native", []))})

    bom = {
        "bomFormat": "CycloneDX",
        "specVersion": "1.6",
        "serialNumber": f"urn:uuid:{uuid.uuid5(uuid.NAMESPACE_URL, commit + ':' + run_id)}",
        "version": 1,
        "metadata": {
            "timestamp": "2026-12-10T00:00:00Z",
            "component": {
                "type": "application",
                "name": "PRL-06 Unified NTT Engine",
                "version": "0.1.0",
                "bom-ref": "pkg:generic/prl06-unified@0.1.0",
            },
            "properties": [
                {"name": "assessment.scope", "value": "Historical GitHub Actions artifacts; not current candidate artifacts"},
                {"name": "github.actions.runId", "value": run_id},
                {"name": "source.commit", "value": commit},
                {"name": "commercial.releaseApproved", "value": "false"},
                {"name": "license.reviewStatus", "value": "BLOCKED"},
                {"name": "historical.sourceBundleSha256", "value": source_record["bundle_sha256"]},
            ],
        },
        "components": components,
        "dependencies": dependencies,
    }
    args.output_dir.mkdir(parents=True, exist_ok=True)
    sbom_path = args.output_dir / f"PRL06_DISTRIBUTION_SBOM_RUN_{run_id}.json"
    sbom_path.write_text(
        json.dumps(bom, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    notice_path = args.output_dir / f"THIRD_PARTY_NOTICES_RUN_{run_id}.md"
    write_notices(
        notice_path, run_id, commit, inventory, wheel_inventory,
        rust_inventory, platforms, docker_info, source_record,
    )
    print(f"SBOM: {sbom_path} ({len(components)} components)")
    print(f"Third-party notice inventory: {notice_path}")
    print(
        "Debian packages:",
        len(docker_info["debian_packages"]) if docker_info else 0,
        "pip-vendored packages:",
        len(docker_info["pip_vendors"]) if docker_info else 0,
        "Rust locked registry crates:",
        len(rust_inventory["packages"]),
    )


def write_notices(path, run_id, commit, inventory, wheel_inventory,
                  rust_inventory, platforms, docker_info, source):
    lines = [
        "# PRL-06 Third-Party Notice Inventory",
        "",
        f"**Scope:** historical artifacts from GitHub Actions run `{run_id}`, "
        f"commit `{commit}`.",
        "**Disposition:** inventory evidence only; not a legal opinion, "
        "license-compatibility approval, or release-ready notice bundle.",
        "**Commercial release:** not approved. C10 remains BLOCKED.",
        "",
        "This record does not contain third-party license text. It identifies "
        "the exact component, version, package hash, and available original "
        "license/copyright file path and hash so the required notice texts can "
        "be reviewed and included in a future, rebuilt distribution.",
        "",
        "## Product artifact anchors",
        "",
        "| Platform | Artifact | SHA-256 |",
        "|---|---|---|",
    ]
    for platform, data in platforms.items():
        lines.append(
            f"| {platform} | Python wheel `{data['wheel']['path']}` | "
            f"`{data['wheel']['sha256']}` |"
        )
        lines.append(
            f"| {platform} | C/C++ SDK `{data['sdk']['path']}` | "
            f"`{data['sdk']['sha256']}` |"
        )
        if data["docker"]:
            lines.append(
                f"| {platform} | Docker image archive `{data['docker']['path']}` | "
                f"`{data['docker']['sha256']}` |"
            )
    lines += [
        "",
        "## Locked Python runtime dependencies",
        "",
        "| Package | Version | License metadata | Windows wheel SHA-256 | Linux wheel SHA-256 | License evidence files (path; SHA-256) |",
        "|---|---:|---|---|---|---|",
    ]
    for package in sorted(inventory["python_wheel_inventory"]["packages"], key=lambda x: x["name"]):
        items = {
            platform.lower(): {
                normalize_name(entry["name"]): entry
                for entry in wheel_inventory["platforms"][platform.lower()]
            }[normalize_name(package["name"])]
            for platform in platforms
        }
        license_parts = []
        for platform in ("windows", "linux"):
            for entry in items[platform]["license_files"]:
                license_parts.append(
                    f"{platform}: `{entry['path']}` `{entry['sha256']}`"
                )
        lines.append(
            f"| {package['name']} | {package['version']} | "
            f"`{package.get('license_expression') or 'NOASSERTION'}` | "
            f"`{items['windows']['wheel_sha256']}` | "
            f"`{items['linux']['wheel_sha256']}` | "
            f"{'; '.join(license_parts) or 'No embedded file found'} |"
        )
    lines += [
        "",
        "## Native files bundled in Python wheels",
        "",
        "| Package | Platform | File | SHA-256 | License evidence/status |",
        "|---|---|---|---|---|",
    ]
    for platform in ("windows", "linux"):
        for package in sorted(
            wheel_inventory["platforms"][platform],
            key=lambda item: item["name"],
        ):
            for asset in package["native_assets"]:
                asset_name = Path(asset["path"]).name.lower()
                if package["name"] == "numpy" and "openblas" in asset_name:
                    license_status = "BSD-3-Clause; wheel notice"
                elif package["name"] == "numpy" and (
                    "gfortran" in asset_name or "quadmath" in asset_name
                ):
                    license_status = (
                        "GPL-3.0-or-later WITH GCC-exception-3.1; wheel notice"
                    )
                elif package["name"] == "pydantic-core":
                    license_status = (
                        "MIT package; see Rust lockfile inventory; active set pending"
                    )
                else:
                    license_status = "See package notice; review pending"
                lines.append(
                    f"| {package['name']} {package['version']} | {platform} | "
                    f"`{asset['path']}` | `{asset['sha256']}` | {license_status} |"
                )
    lines += [
        "",
        "## Python and pip runtime notices",
        "",
        "| Runtime | License evidence file | SHA-256 |",
        "|---|---|---|",
    ]
    image_files = docker_info["image_files"]
    python_path = docker_info["python_license_path"]
    python_text = image_files.get(python_path)
    if isinstance(python_text, bytes):
        lines.append(
            f"| Python {platforms['Linux']['native']['python'].split()[0]} | "
            f"`{python_path}` | `{sha256(python_text)}` |"
        )
    for license_path in docker_info["pip_license_paths"]:
        license_text = image_files.get(license_path)
        if isinstance(license_text, bytes):
            lines.append(
                f"| pip 26.2.2 | `{license_path}` | `{sha256(license_text)}` |"
            )
    lines += [
        "",
        "## pydantic-core Rust lockfile components",
        "",
        f"The source archive SHA-256 is `{rust_inventory['root']['source_archive_sha256']}`; "
        f"`Cargo.lock` SHA-256 is `{rust_inventory['root']['cargo_lock_sha256']}`. "
        "All 92 registry archives were verified against their Cargo.lock checksums, "
        "and license metadata was read from the exact crates.io version records. "
        "The lockfile contains target/feature-conditional dependencies; the active "
        "set for each wheel was not independently resolved. Entries below are "
        "potential locked components, not a claim that every one is linked into "
        "both platform binaries.",
        "",
        "| Crate | Version | License expression | Cargo archive SHA-256 | License evidence files |",
        "|---|---:|---|---|---|",
    ]
    for crate in sorted(rust_inventory["packages"], key=lambda x: (x["name"], x["version"])):
        docs = "; ".join(
            f"`{item['path']}` `{item['sha256']}`"
            for item in crate["license_files"]
        ) or "No matching license file in crate archive"
        lines.append(
            f"| {crate['name']} | {crate['version']} | "
            f"`{crate['license_expression']}` | "
            f"`{crate['cargo_checksum_sha256']}` | {docs} |"
        )
    if docker_info:
        lines += [
            "",
            "## Linux Docker image",
            "",
            f"Base image: `{inventory['container_image']['reference']}`. "
            f"Saved image ID: `{docker_info['image_id']}`. The archived root "
            f"filesystem contains {len(docker_info['debian_packages'])} installed "
            f"Debian packages and {len(docker_info['copyright_files'])} copyright "
            "files. Each package entry links the exact mapped Debian copyright "
            "file and its SHA-256 in the SBOM.",
            "",
            "| Debian package | Version | Declared license fields | Copyright path | SHA-256 |",
            "|---|---:|---|---|---|",
        ]
        docs = docker_info["copyright_files"]
        for package in sorted(docker_info["debian_packages"], key=lambda x: x["Package"]):
            name, version = package["Package"], package["Version"]
            source_name = package.get("Source", name).split(" ", 1)[0].split(":", 1)[0]
            doc_path, doc_data = license_doc_for(name, source_name, docs)
            lines.append(
                f"| {name} | {version} | See copyright file | "
                f"`{doc_path}` | `{sha256(doc_data)}` |"
            )
        lines += [
            "",
            "### pip and vendored components",
            "",
            "The image also contains pip 26.2.2. Its vendor list identifies these "
            "embedded third-party packages; original notice-file hashes are "
            "recorded below and in the SBOM properties.",
            "",
            "| Vendored package | Version | Original license file | SHA-256 |",
            "|---|---:|---|---|",
        ]
        for name, version in docker_info["pip_vendors"]:
            refs = []
            prefix = f"usr/local/lib/python3.13/site-packages/pip/_vendor/"
            for p in docker_info["pip_vendor_license_paths"]:
                if p.startswith(prefix) and normalize_name(Path(p).parent.name) == name:
                    content = docker_info["image_files"].get(p)
                    if isinstance(content, bytes):
                        refs.append((p, sha256(content)))
            if not refs:
                refs = [(p, "see SBOM") for p in docker_info["pip_vendor_license_paths"] if f"/{name.replace('-', '_')}/" in p]
            for license_path, digest in refs:
                lines.append(f"| {name} | {version} | `{license_path}` | `{digest}` |")
        lines += [
            "",
            "## Runtime and licensing blockers",
            "",
            "- Linux native libraries dynamically depend on `libgomp.so.1`, "
            "`libstdc++.so.6`, `libgcc_s.so.1`, and `libc.so.6`; the Linux image's "
            "Debian package inventory provides copyright evidence for these runtime "
            "packages.",
            "- Windows native outputs use static GCC/G++/OpenMP flags. The run "
            "records MinGW G++ 16.2.0, but not exact MSYS2 package versions or the "
            "matching GCC runtime license-notice files. This is unresolved.",
            "- FFTW was an audit comparator only. It is not present in the product "
            "wheels, native assets, SDK archives, or Linux image from this run.",
            "- The frozen source bundle contains local/placeholder author identities "
            "that the repository alone cannot map to people or tools. The owner's "
            "commercial authorization does not resolve other contributors' rights.",
            "- The owner waived mandatory independent human review for PRL-06. "
            "This waiver does not resolve license compatibility, attribution, "
            "redistribution, or third-party rights obligations.",
            "- These artifacts are from the historical CI commit above. Rebuild and "
            "regenerate this notice inventory for the current candidate before any "
            "distribution. No code, wheel, SDK, or container is authorized for "
            "public release by this record.",
            "",
            "## Owner and source record",
            "",
            f"Frozen source bundle: `{source['bundle_path']}` "
            f"(SHA-256 `{source['bundle_sha256']}`). The bundle's chain of title "
            f"status is `{source['chain_of_title_status']}`. C10 remains BLOCKED; "
            "this inventory must not be interpreted as a compliance PASS.",
        ]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def main():
    parser = argparse.ArgumentParser(
        description="Build a hash-verified CycloneDX SBOM for PRL-06 CI artifacts."
    )
    parser.add_argument("--linux-artifact", required=True, type=Path)
    parser.add_argument("--windows-artifact", required=True, type=Path)
    parser.add_argument("--component-inventory", required=True, type=Path)
    parser.add_argument("--wheel-inventory", required=True, type=Path)
    parser.add_argument("--rust-inventory", required=True, type=Path)
    parser.add_argument("--requirements", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    create_sbom(parser.parse_args())


if __name__ == "__main__":
    main()
