"""Validate a pinned Blender archive checksum from its published release lists.

Reads *only* pre-downloaded small checksum files. No network, Blender process,
executables, downloaded owner assets or credentials are used here. The installer
must still independently SHA-256-verify the actual full archive.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

VERSION = "4.5.16"
EXPECTED_ARCHIVE = f"blender-{VERSION}-linux-x64.tar.xz"
# Obtained from BOTH Blender Foundation download.blender.org published release
# checksum and the independent IU13 published mirror on 7 Dec 2026.
# Immutable build-time trust root: mirror agreement alone is insufficient.
EXPECTED_SHA256 = "23432b064977908beb1ab4b7f32f024e7331105c875c187dce002aff84b10c11"
_NAMES = ("primary", "router", "ocf", "dotsrc", "iu13")
_FOUNDATION = ("primary", "router")
_INDEPENDENT = ("ocf", "dotsrc", "iu13")
_LINE = re.compile(r"([0-9a-fA-F]{64})[ ]([ *])(.+)")


class BlenderArchiveIntegrityError(ValueError):
    """Unsigned, incomplete or contradictory release identity must not install."""


def _published_digest(data: bytes) -> str:
    if type(data) is not bytes or not 0 < len(data) <= 8192:
        raise BlenderArchiveIntegrityError("Untrusted Blender checksum representation")
    try:
        lines = data.decode("ascii").splitlines()
    except UnicodeError as exc:
        raise BlenderArchiveIntegrityError("Untrusted Blender checksum encoding") from exc
    matching = []
    for line in lines:
        match = _LINE.fullmatch(line)
        if match and match[3] == EXPECTED_ARCHIVE:
            matching.append(match[1].lower())
    if len(matching) != 1:
        raise BlenderArchiveIntegrityError("Missing or ambiguous exact Blender archive digest")
    return matching[0]


def verified_archive_sha256(root: Path) -> str:
    """Verify every found source against the immutable Blender release digest.

    A Foundation source or one named independent mirror is enough when
    exactly the original 64-byte archive SHA is already pinned in source.
    Even two matching but untrusted mirrors cannot replace the fixed digest.
    Any conflicting source poisons the candidate rather than being ignored.
    """
    directory = Path(root)
    if not directory.is_dir() or directory.is_symlink():
        raise BlenderArchiveIntegrityError("Checksum directory is not trusted")
    sources = {}
    for item in directory.iterdir():
        if item.name == "." or item.suffix != ".sha256":
            raise BlenderArchiveIntegrityError("Unexpected checksum source")
        name = item.name.removesuffix(".sha256")
        if (name not in _NAMES or item.is_symlink() or
                not item.is_file() or item.stat().st_size > 8192):
            raise BlenderArchiveIntegrityError("Unapproved checksum source file")
        sources[name] = _published_digest(item.read_bytes())
    if not sources:
        raise BlenderArchiveIntegrityError("No approved Blender release checksums")
    if len(set(sources.values())) != 1:
        raise BlenderArchiveIntegrityError("Independent Blender release digests disagree")
    if next(iter(sources.values())) != EXPECTED_SHA256:
        raise BlenderArchiveIntegrityError("Blender release digest differs from audited source pin")
    return EXPECTED_SHA256


def main() -> int:
    if len(sys.argv) != 2:
        print("Usage: python -m scripts.blender_archive_integrity CHECKSUM_DIR",
              file=sys.stderr)
        return 2
    try:
        digest = verified_archive_sha256(Path(sys.argv[1]))
    except (BlenderArchiveIntegrityError, OSError, ValueError):
        print("Pinned Blender checksum source unavailable or inconsistent",
              file=sys.stderr)
        return 1
    print(digest)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
