"""Offline RED/GREEN for authentic pinned Blender 4.5.16 release retrieval.

No Blender download, network, credentials, version change or native scene render
is performed by these tests.
"""
import tempfile
import unittest
from pathlib import Path

from scripts.blender_archive_integrity import (
    BlenderArchiveIntegrityError, EXPECTED_ARCHIVE, EXPECTED_SHA256, verified_archive_sha256,
)


# Verified 8 December 2026 from Blender Foundation original manifest and
# the independent OCF Berkeley, Dotsrc DK and IU13 public mirrors.
GOOD = "b7d09d1aa7c346fed1e56390e815dbf1589d47324734fbad9e2007fe75ca0b8d"
OLD_4516 = "23432b064977908beb1ab4b7f32f024e7331105c875c187dce002aff84b10c11"
OTHER = "b" * 64


def checksum(digest=GOOD, name=EXPECTED_ARCHIVE):
    return f"{digest}  {name}\n".encode("ascii")


class BlenderArchiveIntegrityTests(unittest.TestCase):
    def verify(self, **sources):
        with tempfile.TemporaryDirectory() as home:
            root = Path(home)
            for name, data in sources.items():
                (root / (name + ".sha256")).write_bytes(data)
            return verified_archive_sha256(root)

    def test_latest_blender_4517_lts_release_is_exact_source_pinned(self):
        # The Foundation's 24 Nov 2026 current 4.5 LTS update, not the
        # obsolete 4.5.16 build. Four official public manifests agree.
        from scripts.blender_archive_integrity import VERSION
        self.assertEqual(VERSION, "4.5.17")
        self.assertEqual(EXPECTED_ARCHIVE, "blender-4.5.17-linux-x64.tar.xz")
        self.assertEqual(EXPECTED_SHA256, GOOD)
        with self.assertRaises(BlenderArchiveIntegrityError):
            self.verify(primary=checksum(OLD_4516))
        with self.assertRaises(BlenderArchiveIntegrityError):
            self.verify(ocf=checksum(OLD_4516), dotsrc=checksum(OLD_4516))

    def test_original_official_checksum_remains_authoritative(self):
        self.assertEqual(self.verify(primary=checksum()), GOOD)
        self.assertEqual(self.verify(router=checksum()), GOOD)

    def test_two_distinct_blender_listed_mirrors_enable_safe_fallback(self):
        for sources in (
            {"ocf": checksum(), "dotsrc": checksum()},
            {"dotsrc": checksum(), "iu13": checksum()},
            {"ocf": checksum(), "iu13": checksum()},
        ):
            with self.subTest(sources=list(sources)):
                self.assertEqual(self.verify(**sources), GOOD)

    def test_one_approved_mirror_with_official_immutable_sha_pin_is_sufficient(self):
        # A cryptographically pinned release digest is a stronger authority
        # than assuming two separate mirrors cannot collude or both be stale.
        self.assertEqual(EXPECTED_SHA256, GOOD)
        for mirror in ("ocf", "dotsrc", "iu13"):
            with self.subTest(mirror=mirror):
                self.assertEqual(self.verify(**{mirror: checksum()}), GOOD)

    def test_every_wrong_digest_rejected_even_if_sources_agree(self):
        for sources in (
            {"primary": checksum(OTHER)},
            {"router": checksum(OTHER)},
            {"ocf": checksum(OTHER)},
            {"ocf": checksum(OTHER), "dotsrc": checksum(OTHER)},
            {"primary": checksum(OTHER), "router": checksum(OTHER)},
        ):
            with self.subTest(sources=list(sources)), self.assertRaises(BlenderArchiveIntegrityError):
                self.verify(**sources)

    def test_disagreeing_official_or_independent_mirror_hashes_fail_closed(self):
        for sources in (
            {"primary": checksum(), "router": checksum(OTHER)},
            {"ocf": checksum(), "dotsrc": checksum(OTHER)},
            {"ocf": checksum(), "dotsrc": checksum(), "iu13": checksum(OTHER)},
            {"primary": checksum(), "ocf": checksum(OTHER)},
        ):
            with self.subTest(sources=list(sources)), self.assertRaises(BlenderArchiveIntegrityError):
                self.verify(**sources)

    def test_malformed_duplicate_missing_and_oversize_checksums_are_rejected(self):
        for invalid in (
            b"", b"<html>403 denied</html>", checksum() + checksum(),
            b"z" * 64 + b"  " + EXPECTED_ARCHIVE.encode() + b"\n",
            checksum(name="../other"), b" " * 16385,
            f"{GOOD}  blender-4.5.16-linux-x64.tar.xz\n".encode(),
            checksum() + f"{OTHER} *{EXPECTED_ARCHIVE}\n".encode(),
        ):
            with self.subTest(shape=invalid[:60]), self.assertRaises(BlenderArchiveIntegrityError):
                self.verify(primary=invalid)

    def test_named_source_restrictions_and_symlink_files(self):
        with self.assertRaises(BlenderArchiveIntegrityError):
            self.verify(unknown=checksum())
        with tempfile.TemporaryDirectory() as home:
            root = Path(home)
            actual = root / "primary.sha256"
            actual.write_bytes(checksum())
            (root / "router.sha256").symlink_to(actual)
            with self.assertRaises(BlenderArchiveIntegrityError):
                verified_archive_sha256(root)

    def test_workflow_remains_pinned_offline_gated_and_hash_checks_real_archive(self):
        workflow = (Path(__file__).resolve().parents[1] /
                    ".github/workflows/zx7-owner-unified-creative-tools.yml").read_text()
        self.assertIn("version=4.5.17", workflow)
        self.assertNotIn("version=4.5.16", workflow)
        # Superseded branch/PR runs must never occupy multiple 50-minute
        # Blender jobs. Distinct PRs and push-vs-PR runs stay isolated.
        self.assertIn("group: zx7-owner-unified-", workflow)
        self.assertIn("cancel-in-progress: true", workflow)
        # A checksum helper change alone must trigger the same real physical
        # gate, not merely run whenever another workflow file also changes.
        for source in ("scripts/blender_archive_integrity.py",
                       "scripts/test_blender_archive_integrity.py"):
            self.assertIn("- '" + source + "'", workflow)
        self.assertIn("python -m scripts.blender_archive_integrity", workflow)
        self.assertIn("python -m unittest scripts.test_blender_archive_integrity", workflow)
        self.assertIn("sha256sum --check --status", workflow)
        self.assertIn("Blender 4.5.17 LTS", workflow)
        # The actual host worker finds Blender via shutil.which("blender").
        # Pin the executable seen by the renderer, not only an unused archive
        # that passed sha256sum before the PATH is updated.
        acceptance = workflow.split(
            "- name: Verify same original Blender/graph/sound native timeline", 1)[1]
        acceptance = acceptance.split(
            "- name: Independently rehash", 1)[0]
        self.assertIn("ZX7_PINNED_BLENDER_EXECUTABLE=$binary", workflow)
        self.assertIn('test "$(command -v blender)" = "$ZX7_PINNED_BLENDER_EXECUTABLE"', acceptance)
        self.assertIn('test "$(blender --version | head -n 1)" = "Blender 4.5.17 LTS"', acceptance)
        self.assertLess(
            acceptance.index('test "$(command -v blender)"'),
            acceptance.index("python -u engines/velorn/unified-owner-e2e.py"))

        for listed in (
            "https://mirrors.ocf.berkeley.edu/blender/release/Blender4.5",
            "https://mirror.dotsrc.org/blender/release/Blender4.5",
            "https://mirrors.iu13.net/blender/release/Blender4.5",
        ):
            with self.subTest(mirror=listed):
                self.assertIn(listed, workflow)


if __name__ == "__main__":
    unittest.main()
