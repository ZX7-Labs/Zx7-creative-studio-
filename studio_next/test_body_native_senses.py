"""Natural first-turn BODY sensory ingress; source-backed, no scripted art.
Tests use real owner-attested PNG pixels and integer PCM WAV samples.
A text-only Brain's decide() sees actual sensory channels without a tool request.
This is early transduction, never a certificate of semantic recognition.
"""
import importlib.util
import math
import struct
import tempfile
import unittest
import wave
from pathlib import Path
from types import SimpleNamespace

from studio_next.body_creative_session import CreativeSessions
from studio_next.body_service import LocalBodyCoordinator
from studio_next.media_vault import MediaVault


class FirstTurnPhysicalSenses(unittest.TestCase):
    def _owner_sources(self, coordinator):
        from PIL import Image

        space = coordinator._workspace("film")
        space.mkdir(parents=True, exist_ok=True)
        vault = MediaVault(space / "vault")
        image = Image.new("RGB", (32, 32), (220, 14, 14))
        for y in range(14, 18):
            for x in range(14, 18):
                image.putpixel((x, y), (0, 0, 0))
        image_path = space / "owner-photo.png"
        image.save(image_path, "PNG")
        photo = vault.ingest(
            image_path, mime="image/png", rights="owner_supplied",
            source_type="owner_upload", source_id="authorized-original-photo",
            evidence="Synthetic owned perception regression",
            owner_or_generator="authenticated_local_owner")
        records = [("image", photo)]
        for frequency in (440, 880):
            wav_path = space / ("tone-%d.wav" % frequency)
            with wave.open(str(wav_path), "wb") as out:
                out.setnchannels(1)
                out.setsampwidth(2)
                out.setframerate(48000)
                samples = (
                    int(8000 * math.sin(2 * math.pi * frequency * i / 48000))
                    for i in range(48000)
                )
                out.writeframes(b"".join(struct.pack("<h", x) for x in samples))
            audio = vault.ingest(
                wav_path, mime="audio/wav", rights="owner_supplied",
                source_type="owner_upload", source_id="synthetic-tone-%d" % frequency,
                evidence="Synthetic original PCM frequency regression",
                owner_or_generator="authenticated_local_owner")
            records.append(("audio", audio))
        return records

    @unittest.skipUnless(importlib.util.find_spec("PIL") and
                         importlib.util.find_spec("numpy"),
                         "Genuine Pillow/numpy sensory decoding required")
    def test_unmodified_text_only_brain_receives_real_retina_and_cochlea_channels_first_turn(self):
        class FrozenTextBrain:
            calls = None
            def __init__(self): self.calls = []
            def decide(self, context):
                self.calls.append(context)
                return {"action": "finish", "arguments": {
                    "summary": "Source reality received; no artistic decision asserted"},
                    "reason": "Fixture Brain finishes without requesting a sensor"}
        with tempfile.TemporaryDirectory() as temp:
            c = LocalBodyCoordinator(temp)
            brain = FrozenTextBrain()
            manager = CreativeSessions(c, brain, max_turns=1)
            try:
                records = self._owner_sources(c)
                created = manager.create("film", "See and hear the owned scene", {})
                manager.close()
                finished = manager.inspect(created["session_id"])
                self.assertEqual(finished["status"], "model_finished", finished)
                self.assertEqual(len(brain.calls), 1)
                state = brain.calls[0]["sensory_world"]
                self.assertEqual(state["source_asset_total"], 3)
                self.assertFalse(state["brain_requested_sensory_read"])
                self.assertFalse(state["body_selected_artistic_importance"])
                self.assertFalse(state["semantic_visual_or_audio_understanding_certified"])
                self.assertTrue(state["full_original_bytes_preserved_in_vault"])
                picture = next(s for s in state["sources"] if s["mime"] == "image/png")
                self.assertEqual(picture["source_sha256"], records[0][1]["asset_id"])
                self.assertEqual(picture["visual"]["width"], 32)
                self.assertEqual(picture["visual"]["height"], 32)
                self.assertEqual(picture["visual"]["retinal_channels"]["minimum_luma_8bit"], 0)
                self.assertGreater(picture["visual"]["retinal_channels"]["on_center_max"], 0)
                self.assertGreater(picture["visual"]["retinal_channels"]["off_center_max"], 0)
                self.assertGreater(picture["visual"]["retinal_channels"]["red_green_opponent_max"], 0)
                self.assertEqual(picture["visual"]["retinal_channels"]["red_green_opponent_min"], 0)
                sounds = [s for s in state["sources"] if s["mime"] == "audio/wav"]
                self.assertEqual(len(sounds), 2)
                peaks = sorted(round(s["audio"]["cochlear_channels"]["dominant_hz"]) for s in sounds)
                self.assertEqual(peaks, [440, 880])
                self.assertTrue(all(s["audio"]["cochlear_channels"]["seconds_observed"] >= 1
                                    for s in sounds))
                self.assertTrue(all(len(s["audio"]["cochlear_channels"]["timed_pcm_envelope"]) >= 16
                                    for s in sounds))
                self.assertTrue(all(s["audio"]["cochlear_channels"]["timed_pcm_envelope"][0]["first_sample"] == 0
                                    for s in sounds))
                self.assertTrue(all(s["source_sha256"] in [x[1]["asset_id"] for x in records]
                                    for s in state["sources"]))
                self.assertEqual(finished["events"][0]["decision"]["action"], "finish")
            finally:
                manager.close()
                c.close()

    @unittest.skipUnless(importlib.util.find_spec("PIL") and
                         importlib.util.find_spec("numpy"),
                         "Genuine local sensing dependencies required")
    def test_owner_revocation_removes_source_on_next_authorized_brain_attachment(self):
        """Rights must NOT be revoked mid-session; host enforces owner lock.

        Complete first model decision, revoke source while sessions are idle,
        and prove a fresh independent model connection has new truthful senses.
        """
        with tempfile.TemporaryDirectory() as temp:
            c = LocalBodyCoordinator(temp)
            photo = self._owner_sources(c)[0][1]
            class FrozenBrain:
                def __init__(self): self.views = []
                def decide(self, context):
                    self.views.append(context["sensory_world"])
                    return {"action": "finish",
                            "arguments": {"summary": "No model sensor selection"},
                            "reason": "Perception fixture only"}
            brain = FrozenBrain()
            manager = CreativeSessions(c, brain, max_turns=1)
            try:
                first = manager.create("film", "First licensed attachment", {})
                manager.close()
                initial = manager.inspect(first["session_id"])
                self.assertEqual(initial["status"], "model_finished", initial.get("error"))
                self.assertIn(photo["asset_id"],
                              [s["source_sha256"] for s in brain.views[0]["sources"]])
                c.withdraw_attestation(
                    "film", photo["asset_id"], photo["attestation_id"],
                    reason="Owner revoked exact picture permission while idle")
                # A closed session manager's executor is intentionally final.
                # Reconnect the unchanged Brain with a fresh host session.
                reconnected = CreativeSessions(c, brain, max_turns=1)
                try:
                    second = reconnected.create("film", "Post-withdrawal connection", {})
                    reconnected.close()
                    updated = reconnected.inspect(second["session_id"])
                finally:
                    reconnected.close()
                self.assertEqual(updated["status"], "model_finished", updated.get("error"))
                self.assertEqual(len(brain.views), 2)
                self.assertNotIn(photo["asset_id"],
                                 [s["source_sha256"] for s in brain.views[1]["sources"]])
                self.assertGreater(brain.views[1]["rights_withdrawn_count"], 0)
                self.assertEqual(brain.views[1]["source_asset_total"], 3)
            finally:
                manager.close()
                c.close()

    @unittest.skipUnless(importlib.util.find_spec("PIL") and
                         importlib.util.find_spec("numpy"),
                         "Real PNG and physical sensor decoding required")
    def test_revoked_prefix_does_not_hide_remaining_authorized_sources(self):
        """A finite source budget counts ACTIVE rights, not withdrawn receipts.

        Revoke the first eight digest-ordered originals while ten more remain
        authorized. The Brain must see eight genuine pixels, report the two
        remaining coverage gaps, and never receive the revoked eight.
        """
        from PIL import Image
        from studio_next.body_sensory_ingress import sense_workspace_for_brain

        with tempfile.TemporaryDirectory() as temp:
            owner = LocalBodyCoordinator(temp)
            try:
                root = owner._workspace("film")
                root.mkdir(parents=True, exist_ok=True)
                vault = MediaVault(root / "vault")
                attestations = []
                for number in range(18):
                    original = root / f"source-{number}.png"
                    Image.new("RGB", (8, 8),
                              (number * 13, number * 11, number * 9)).save(original, "PNG")
                    attestations.append(vault.ingest(
                        original, mime="image/png", rights="owner_supplied",
                        source_type="owner_upload", source_id=f"test-original-{number}",
                        evidence="Synthetic right-withdrawal sensory admission regression",
                        owner_or_generator="authenticated_local_owner"))
                by_digest = sorted(attestations,
                    key=lambda item: (item["asset_id"], item["attestation_id"]))
                for item in by_digest[:8]:
                    owner.withdraw_attestation(
                        "film", item["asset_id"], item["attestation_id"],
                        reason="Owner revoked this exact source before attaching Brain")

                world = sense_workspace_for_brain(owner, "film", provider_id="local")
                visible = [source["source_sha256"] for source in world["sources"]]
                self.assertEqual(visible,
                    [item["asset_id"] for item in by_digest[8:16]])
                self.assertEqual(world["source_asset_total"], 18)
                self.assertEqual(world["rights_withdrawn_count"], 8)
                self.assertEqual(world["source_assets_not_observed"], 2)
                self.assertTrue(all(
                    source["visual"]["status"] == "physical_full_still_decoded"
                    for source in world["sources"]))
                self.assertFalse(world["all_registered_sources_peripheral_analysis_complete"])
            finally:
                owner.close()

    def test_workspace_sensor_refuses_cross_owner_media_vault_symlink(self):
        from studio_next.body_sensory_ingress import sense_workspace_for_brain
        with tempfile.TemporaryDirectory() as temp:
            c = LocalBodyCoordinator(temp)
            try:
                other = c._workspace("other")
                other.mkdir(parents=True, exist_ok=True)
                MediaVault(other / "vault")
                mine = c._workspace("film")
                mine.mkdir(parents=True, exist_ok=True)
                (mine / "vault").symlink_to(other / "vault", target_is_directory=True)
                with self.assertRaises(PermissionError):
                    sense_workspace_for_brain(c, "film", provider_id="local")
            finally:
                c.close()

    def test_remote_brain_receives_no_private_automatic_sensory_data_without_egress_grant(self):
        class RemoteFrozenBrain:
            settings=SimpleNamespace(provider_id="nvidia",
                                     base_url="https://example.invalid/v1",model_id="text-only")
            def __init__(self):self.contexts=[]
            def decide(self,context):
                self.contexts.append(context)
                return {"action":"finish","arguments":{"summary":"Done"},"reason":"Fixture only"}
        with tempfile.TemporaryDirectory() as temp:
            c=LocalBodyCoordinator(temp)
            brain=RemoteFrozenBrain()
            manager=CreativeSessions(c,brain,max_turns=1)
            try:
                created=manager.create("film","Do not export owner media",{})
                manager.close()
                self.assertEqual(manager.inspect(created["session_id"])["status"],"model_finished")
                sense=brain.contexts[0]["sensory_world"]
                self.assertEqual(sense["status"],"remote_sensory_egress_not_authorized")
                self.assertNotIn("sources",sense)
            finally:
                manager.close()
                c.close()
