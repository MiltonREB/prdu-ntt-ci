import hashlib
import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path


REPOSITORY = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPOSITORY / "sdk"))

from recover_prl06_private_artifacts import (
    CHECKSUMS_MEMBER,
    RUST_ACTIVE_SET,
    WHEEL_MEMBER,
    recover_private_wheel_archive,
)


class PrivateArtifactRecoveryTests(unittest.TestCase):
    def create_bundle(self, bundle_path, wheel_bytes, checksummed_sha=None):
        actual_sha = hashlib.sha256(wheel_bytes).hexdigest()
        recorded_sha = checksummed_sha or actual_sha
        checksum_text = (
            f"{recorded_sha}  01_Originales/C10_Python_Wheels.zip\n"
        )
        with zipfile.ZipFile(bundle_path, "w") as bundle:
            bundle.writestr(CHECKSUMS_MEMBER, checksum_text)
            bundle.writestr(WHEEL_MEMBER, wheel_bytes)
        return actual_sha

    def create_inventory(self, root, archive_sha):
        inventory_path = root / RUST_ACTIVE_SET
        inventory_path.parent.mkdir(parents=True, exist_ok=True)
        inventory_path.write_text(
            json.dumps({
                "wheel_archive": {
                    "filename": "C10_Python_Wheels.zip",
                    "sha256": archive_sha,
                }
            }),
            encoding="utf-8",
        )

    def test_recovers_only_hash_verified_wheel_archive(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "repo"
            root.mkdir()
            bundle_path = Path(temporary) / "source-bundle.zip"
            wheel_bytes = b"wheel archive fixture"
            expected_sha = self.create_bundle(bundle_path, wheel_bytes)
            self.create_inventory(root, expected_sha)

            manifest = recover_private_wheel_archive(bundle_path, root)
            private_dir = root / "prl" / "artifacts" / "private"
            self.assertEqual(
                (private_dir / "C10_Python_Wheels.zip").read_bytes(),
                wheel_bytes,
            )
            self.assertEqual(manifest["archive_sha256"], expected_sha)
            self.assertEqual(
                {path.name for path in private_dir.iterdir()},
                {
                    "C10_Python_Wheels.zip",
                    "C10_Python_Wheels.recovery.json",
                },
            )
            self.assertEqual(
                json.loads(
                    (private_dir / "C10_Python_Wheels.recovery.json").read_text(
                        encoding="utf-8"
                    )
                ),
                manifest,
            )

    def test_rejects_checksum_mismatch_without_writing_artifacts(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "repo"
            root.mkdir()
            bundle_path = Path(temporary) / "source-bundle.zip"
            wheel_bytes = b"wheel archive fixture"
            expected_sha = self.create_bundle(
                bundle_path, wheel_bytes, checksummed_sha="0" * 64
            )
            self.create_inventory(root, expected_sha)

            with self.assertRaisesRegex(ValueError, "both recorded SHA-256"):
                recover_private_wheel_archive(bundle_path, root)
            self.assertFalse((root / "prl" / "artifacts" / "private").exists())

    def test_refuses_to_replace_different_private_archive(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "repo"
            root.mkdir()
            bundle_path = Path(temporary) / "source-bundle.zip"
            wheel_bytes = b"wheel archive fixture"
            expected_sha = self.create_bundle(bundle_path, wheel_bytes)
            self.create_inventory(root, expected_sha)
            private_dir = root / "prl" / "artifacts" / "private"
            private_dir.mkdir(parents=True)
            destination = private_dir / "C10_Python_Wheels.zip"
            destination.write_bytes(b"existing different archive")

            with self.assertRaisesRegex(FileExistsError, "refusing to overwrite"):
                recover_private_wheel_archive(bundle_path, root)
            self.assertEqual(destination.read_bytes(), b"existing different archive")


if __name__ == "__main__":
    unittest.main()
