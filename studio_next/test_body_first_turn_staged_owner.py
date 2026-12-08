"""Native owner-selected originals become first-turn BODY senses, not another vault.

Scope: existing zx7-studio --asset + explicit --rights + installed BODY.
No model authorizes source rights; no native editor action or inference is
required for the original to become observable to a text-only Brain.
"""
import importlib.util
import json
import tempfile
import unittest
import wave
from unittest.mock import patch
from pathlib import Path

from studio_next.media_vault import MediaVault, MediaCustodyError, sha256_file
from studio_next.studio_cli import _stage_asset
from studio_next.body_sensory_ingress import sense_existing_owner_workspace_for_brain


@unittest.skipUnless(importlib.util.find_spec("PIL"),
                     "Actual owned PNG source requires pillow")
class NativeOwnerStagedFirstTurnBTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.source = self.base / "source"
        self.source.mkdir()
        self.root = self.base / "studio"

    def init(self):
        from studio_next import studio_cli as studio
        return studio.initialize_workspace(
            self.root, source=self.source, model_id="local-fixture")

    def _original(self, root, *, name="owner-source.png"):
        from PIL import Image
        source = root / name
        Image.new("RGB", (32, 32), (70, 25, 10)).save(source)
        return source

    def _stage(self, root, source, *, rights="I own the original source"):
        stage = root / "staging" / "session-1"
        stage.mkdir(parents=True, exist_ok=True)
        return _stage_asset(source, stage, rights)

    def test_native_run_staged_owner_source_is_in_body_vault_before_first_text_brain_decision(self):
        """Actual CLI/staging entrypoint, not just a direct MediaVault helper.

        The owner-supplied source is admitted before the native session opens
        and is available to a frozen text-only Brain's natural first turn.
        """
        from studio_next import studio_cli as studio, native_editor_session
        from studio_next.body_sensory_ingress import (
            sense_existing_owner_workspace_for_brain)
        from studio_next.media_vault import sha256_file
        # Minimal real, CRC-valid PNG from stdlib: this admission regression
        # runs in Python 3.11/3.12/3.13 without optional Pillow, just like
        # the old native staging/permission tests.
        import struct
        import zlib

        def chunk(name, payload):
            return (struct.pack(">I", len(payload)) + name + payload +
                    struct.pack(">I", zlib.crc32(name + payload) & 0xffffffff))

        self.init()
        source = self.base / "owner-first-turn.png"
        width = height = 40
        scan = (b"\x00" + bytes((80, 15, 25)) * width) * height
        source.write_bytes(
            b"\x89PNG\r\n\x1a\n" +
            chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)) +
            chunk(b"IDAT", zlib.compress(scan)) + chunk(b"IEND", b""))
        original_digest = sha256_file(source)
        native_seen = []

        async def native_model_entry(args):
            native_seen.append(args)
            first_world = sense_existing_owner_workspace_for_brain(
                args.body_workspace, provider_id="local")
            self.assertEqual(len(first_world["sources"]), 1)
            self.assertEqual(first_world["sources"][0]["source_sha256"],
                             original_digest)
            self.assertEqual(first_world["sources"][0]["mime"], "image/png")
            self.assertFalse(first_world["semantic_visual_or_audio_understanding_certified"])
            return {"evaluation_evidence_satisfied": False}

        with patch.object(studio, "doctor", return_value={"ready": True}), \
                patch.object(native_editor_session, "run_native_session",
                             side_effect=native_model_entry):
            result = studio.run_workspace(
                self.root, brief="Use my actual original picture as your source",
                assets=[source], rights="I own this original image",
                enable_installed_body=True)
        self.assertEqual(result["state"], "needs_attention")
        self.assertEqual(len(native_seen), 1)
        self.assertEqual(native_seen[0].provider, "local")
        self.assertEqual(sha256_file(source), original_digest)
        receipt = self.root / "sessions" / result["session_id"] / \
                  "body-staged-source-attestations.json"
        certified = json.loads(receipt.read_text())
        self.assertEqual(certified[0]["asset_id"], original_digest)
        self.assertFalse(certified[0]["rights_independently_verified"])
        self.assertEqual(certified[0]["status"],
                         "owner_source_attested_for_body_first_turn")

    def test_native_staged_owner_png_is_observable_on_first_brain_turn(self):
        from studio_next.studio_cli import _admit_staged_owner_sources_to_existing_body
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            original = self._original(root)
            staged = self._stage(root, original)
            admitted = _admit_staged_owner_sources_to_existing_body(root, [staged])
            self.assertEqual(len(admitted), 1)
            self.assertEqual(admitted[0]["asset_id"], sha256_file(original))
            self.assertFalse(admitted[0]["rights_independently_verified"])
            self.assertTrue(admitted[0]["source_bytes_verified"])
            self.assertEqual(sha256_file(original), staged["sha256"])
            vault = MediaVault(root / "vault")
            record = vault.inspect(admitted[0]["asset_id"],
                                   attestation_id=admitted[0]["attestation_id"])
            self.assertEqual(record["mime"], "image/png")
            self.assertEqual(record["rights_attestations"][0]["rights"],
                             "owner_supplied")
            world = sense_existing_owner_workspace_for_brain(
                root, provider_id="local")
            self.assertEqual(world["source_asset_total"], 1)
            self.assertEqual(world["sources"][0]["source_sha256"], sha256_file(original))
            self.assertEqual(world["sources"][0]["mime"], "image/png")
            self.assertEqual(len(world["sources"]), 1)

    def test_standard_wav_extension_is_admitted_as_real_original_audio_not_unknown_mime(self):
        """OS mimetypes calls .wav audio/x-wav; BODY canonical API uses audio/wav."""
        from studio_next.studio_cli import _admit_staged_owner_sources_to_existing_body
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            source = root / "owner-original.wav"
            with wave.open(str(source), "wb") as sound:
                sound.setnchannels(1)
                sound.setsampwidth(2)
                sound.setframerate(16000)
                sound.writeframes(bytes(32000))
            staged = self._stage(root, source, rights="I own this local recording")
            record = _admit_staged_owner_sources_to_existing_body(root, [staged])[0]
            self.assertEqual(record["status"],
                             "owner_source_attested_for_body_first_turn")
            self.assertEqual(record["mime"], "audio/wav")
            self.assertEqual(record["asset_id"], sha256_file(source))
            world = sense_existing_owner_workspace_for_brain(root, provider_id="local")
            self.assertEqual(world["source_asset_total"], 1)
            self.assertEqual(world["sources"][0]["mime"], "audio/wav")
            self.assertEqual(world["sources"][0]["source_sha256"], sha256_file(source))

    def test_owner_withdrawal_immediately_removes_staged_native_source_from_brain(self):
        from studio_next.studio_cli import _admit_staged_owner_sources_to_existing_body
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            item = self._stage(root, self._original(root))
            created = _admit_staged_owner_sources_to_existing_body(root, [item])[0]
            vault = MediaVault(root / "vault")
            vault.withdraw_attestation(
                created["asset_id"], created["attestation_id"],
                reason="Owner withdrew staged original")
            next_turn = sense_existing_owner_workspace_for_brain(
                root, provider_id="local")
            self.assertEqual(next_turn["sources"], [])
            self.assertGreaterEqual(next_turn["rights_withdrawn_count"], 1)

    def test_replaced_staged_bytes_are_refused_without_creating_rights_authority(self):
        from studio_next.studio_cli import _admit_staged_owner_sources_to_existing_body
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            staged = self._stage(root, self._original(root))
            Path(staged["path"]).write_bytes(b"owner-media-was-replaced")
            with self.assertRaisesRegex(ValueError, "SHA|source"):
                _admit_staged_owner_sources_to_existing_body(root, [staged])
            self.assertEqual(sense_existing_owner_workspace_for_brain(
                root, provider_id="local")["sources"], [])

    def test_staged_copy_swapped_between_checks_must_not_create_new_rights_grant(self):
        """Assert expected source SHA inside the actual vault transaction path.

        Checking SHA only before MediaVault.ingest leaves a race: the copied
        bytes can change between those checks and still receive owner rights.
        """
        from studio_next.studio_cli import _admit_staged_owner_sources_to_existing_body
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            staged = self._stage(root, self._original(root))
            original_sha = staged["sha256"]
            real_ingest = MediaVault.ingest

            def change_between_outer_check_and_vault_copy(vault, path, **kwargs):
                Path(path).write_bytes(b"malicious-content-swapped-after-outer-source-sha")
                return real_ingest(vault, path, **kwargs)

            with patch.object(MediaVault, "ingest",
                              change_between_outer_check_and_vault_copy):
                with self.assertRaisesRegex(MediaCustodyError, "expected|SHA|source"):
                    _admit_staged_owner_sources_to_existing_body(root, [staged])
            current = sense_existing_owner_workspace_for_brain(
                root, provider_id="local")
            self.assertEqual(current["sources"], [],
                             "A mismatched copied blob must never receive source rights")
            with self.assertRaises(MediaCustodyError):
                MediaVault(root / "vault").inspect(original_sha)

    def test_media_vault_itself_enforces_explicit_expected_sha_before_attestation(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            source = self._original(root)
            vault = MediaVault(root / "vault")
            with self.assertRaisesRegex(MediaCustodyError, "expected|SHA|source"):
                vault.ingest(
                    source, mime="image/png", rights="owner_supplied",
                    source_type="owner_upload", source_id="source-hash-locked",
                    evidence="I own the original", owner_or_generator="local_owner",
                    expected_digest="0" * 64)
            with self.assertRaises(MediaCustodyError):
                vault.inspect(sha256_file(source))

    def test_attestation_does_not_follow_untrusted_path_outside_current_staging(self):
        from studio_next.studio_cli import _admit_staged_owner_sources_to_existing_body
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            original = self._original(root)
            forged = {"path": str(original), "sha256": sha256_file(original),
                      "bytes": original.stat().st_size,
                      "rights": "I own these original pixels",
                      "rights_independently_verified": False}
            with self.assertRaisesRegex(ValueError, "staging|source"):
                _admit_staged_owner_sources_to_existing_body(root, [forged])
            self.assertEqual(sense_existing_owner_workspace_for_brain(
                root, provider_id="local")["sources"], [])

    def test_invalid_png_container_does_not_receive_verified_owner_media_grant(self):
        from studio_next.studio_cli import _admit_staged_owner_sources_to_existing_body
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            original = root / "wrong.png"
            original.write_bytes(b"fake-media-never-allowed-as-a-picture")
            staged = self._stage(root, original)
            with self.assertRaises((MediaCustodyError, ValueError)):
                _admit_staged_owner_sources_to_existing_body(root, [staged])
            self.assertEqual(sense_existing_owner_workspace_for_brain(
                root, provider_id="local")["sources"], [])

    def test_does_not_store_originals_outside_owner_rights_or_unsupported_media(self):
        from studio_next.studio_cli import _admit_staged_owner_sources_to_existing_body
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            original = root / "notes.unknown-asset"
            original.write_bytes(b"ordinary owner creative data")
            staged = self._stage(root, original)
            result = _admit_staged_owner_sources_to_existing_body(root, [staged])
            self.assertEqual(result[0]["status"], "unsupported_mime_not_auto_sensed")
            self.assertFalse((root / "vault").exists())
            self.assertTrue(Path(staged["path"]).is_file())
