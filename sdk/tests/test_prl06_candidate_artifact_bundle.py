import hashlib
import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path


REPOSITORY = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPOSITORY / "sdk"))

from bundle_prl06_candidate_artifacts import (
    DEFAULT_BUNDLE,
    PRIVATE_DIRECTORY,
    SBOM_PATH,
    create_candidate_bundle,
    recover_candidate_bundle,
)


class CandidateArtifactBundleTests(unittest.TestCase):
    def create_candidate(self, root):
        artifacts = []
        for index in range(10):
            path = (
                f"prl06-results/candidate-15bca79/native-linux/artifact-{index}.bin"
            )
            content = f"verified candidate artifact {index}".encode("ascii")
            destination = root / path
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(content)
            artifacts.append({
                "path": path,
                "sha256": hashlib.sha256(content).hexdigest(),
                "size_bytes": len(content),
            })
        sbom = {
            "artifacts": artifacts,
            "metadata": {
                "component": {
                    "properties": [
                        {"name": "candidate.commit", "value": "a" * 40},
                        {"name": "candidate.build.commit", "value": "b" * 40},
                        {"name": "candidate.platform", "value": "Linux x86_64"},
                        {"name": "frozen.source.revision", "value": "c" * 40},
                    ]
                }
            },
        }
        sbom_path = root / SBOM_PATH
        sbom_path.parent.mkdir(parents=True, exist_ok=True)
        sbom_path.write_text(
            json.dumps(sbom, indent=2) + "\n",
            encoding="utf-8",
        )
        return sbom

    def test_bundle_is_reproducible_and_recovers_into_clean_clone(self):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / "source"
            clone = Path(temporary) / "clone"
            source.mkdir()
            clone.mkdir()
            self.create_candidate(source)

            first = create_candidate_bundle(source)
            bundle_path = source / first["path"]
            first_bytes = bundle_path.read_bytes()
            second = create_candidate_bundle(source)

            self.assertTrue(second["reused_identical_bundle"])
            self.assertEqual(second["sha256"], first["sha256"])
            self.assertEqual(bundle_path.read_bytes(), first_bytes)
            self.assertEqual(first["artifact_count"], 10)

            (clone / SBOM_PATH).parent.mkdir(parents=True, exist_ok=True)
            (clone / SBOM_PATH).write_bytes((source / SBOM_PATH).read_bytes())
            recovered = recover_candidate_bundle(bundle_path, clone)
            self.assertEqual(recovered["artifact_count"], 10)
            self.assertEqual(len(recovered["recovered"]), 10)
            self.assertEqual(recovered["already_present"], [])
            self.assertEqual(
                recover_candidate_bundle(bundle_path, clone)["already_present"],
                recovered["recovered"],
            )

    def test_rejects_tampered_member_and_writes_nothing(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self.create_candidate(root)
            result = create_candidate_bundle(root)
            bundle_path = root / result["path"]
            tampered = root / "tampered.zip"
            with zipfile.ZipFile(bundle_path) as original:
                members = {
                    info.filename: original.read(info)
                    for info in original.infolist()
                }
            artifact_path = next(
                path for path in members
                if path.startswith("prl06-results/candidate-15bca79/")
            )
            members[artifact_path] += b"tampered"
            with zipfile.ZipFile(tampered, "w") as archive:
                for path, content in members.items():
                    archive.writestr(path, content)

            clone = root / "clean"
            clone.mkdir()
            (clone / SBOM_PATH).parent.mkdir(parents=True, exist_ok=True)
            (clone / SBOM_PATH).write_bytes((root / SBOM_PATH).read_bytes())
            with self.assertRaisesRegex(ValueError, "integrity failure"):
                recover_candidate_bundle(tampered, clone)
            self.assertFalse((clone / "prl06-results").exists())

    def test_refuses_to_overwrite_changed_candidate_artifact(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            sbom = self.create_candidate(root)
            result = create_candidate_bundle(root)
            bundle_path = root / result["path"]
            clone = root / "clean"
            clone.mkdir()
            (clone / SBOM_PATH).parent.mkdir(parents=True, exist_ok=True)
            (clone / SBOM_PATH).write_bytes((root / SBOM_PATH).read_bytes())
            artifact_path = clone / sbom["artifacts"][0]["path"]
            artifact_path.parent.mkdir(parents=True, exist_ok=True)
            artifact_path.write_bytes(b"existing different content")

            with self.assertRaisesRegex(FileExistsError, "refusing to overwrite"):
                recover_candidate_bundle(bundle_path, clone)
            self.assertEqual(artifact_path.read_bytes(), b"existing different content")

    def test_rejects_changed_source_artifact_before_bundle_creation(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            sbom = self.create_candidate(root)
            artifact = root / sbom["artifacts"][0]["path"]
            artifact.write_bytes(b"tampered candidate")

            with self.assertRaisesRegex(ValueError, "hash mismatch"):
                create_candidate_bundle(root)
            self.assertFalse((root / PRIVATE_DIRECTORY).exists())


if __name__ == "__main__":
    unittest.main()
