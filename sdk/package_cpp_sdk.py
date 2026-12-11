import argparse
import zipfile
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", required=True, type=Path)
    parser.add_argument("--native", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--platform", required=True)
    args = parser.parse_args()
    repo = args.repo.resolve()
    native = args.native.resolve()
    args.out.mkdir(parents=True, exist_ok=True)
    destination = args.out / f"prdu-ntt-cpp-sdk-{args.platform}.zip"
    files = [
        repo / "sdk" / "CLIENT_SDK_README.md",
        repo / "sdk" / "native" / "include" / "prdu_ntt.h",
        *sorted(
            path
            for path in native.iterdir()
            if path.is_file() and path.name != "build-manifest.json"
        ),
    ]
    with zipfile.ZipFile(destination, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in files:
            if not path.is_file():
                continue
            if path.parent == native:
                name = f"lib/{path.name}"
            elif path.name == "CLIENT_SDK_README.md":
                name = "README.md"
            else:
                name = path.relative_to(repo / "sdk").as_posix()
            archive.write(path, name)
    print(f"Created {destination} ({destination.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
