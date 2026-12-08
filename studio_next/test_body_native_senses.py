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


    @unittest.skipUnless(importlib.util.find_spec("numpy"),
                         "Actual PCM spectral decoding requires NumPy")
    def test_silent_pcm_has_no_invented_dominant_frequency(self):
        from studio_next.body_sensory_ingress import _cochlear_transduction
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "owner-silence.wav"
            with wave.open(str(path), "wb") as original:
                original.setnchannels(1)
                original.setsampwidth(2)
                original.setframerate(48000)
                original.writeframes(b"\x00\x00" * 4800)
            channels = _cochlear_transduction(path)["cochlear_channels"]
            self.assertEqual(channels["status"], "physical_pcm_frequency_analysis")
            self.assertIsNone(channels["dominant_hz"],
                              "FFT bin 1 is not an observed tone in actual silence")
            self.assertTrue(channels["whole_original_audio_covered"])
            self.assertTrue(all(window["per_channel_rms"] == [0.0]
                                for window in channels["timed_pcm_envelope"]))

    @unittest.skipUnless(importlib.util.find_spec("numpy"),
                         "Actual PCM spectral decoding requires NumPy")
    def test_constant_pcm_dc_is_not_falsely_labeled_a_tone(self):
        from studio_next.body_sensory_ingress import _cochlear_transduction
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "owner-dc.wav"
            with wave.open(str(path), "wb") as original:
                original.setnchannels(1)
                original.setsampwidth(2)
                original.setframerate(48000)
                original.writeframes(struct.pack("<h", 2048) * 4800)
            channels = _cochlear_transduction(path)["cochlear_channels"]
            self.assertIsNone(channels["dominant_hz"])
            self.assertGreater(channels["timed_pcm_envelope"][0]["per_channel_rms"][0], 0)
            self.assertEqual(channels["per_channel_band_magnitudes"][0], [0.0] * 16)

    @unittest.skipUnless(importlib.util.find_spec("numpy"),
                         "Actual PCM spectral decoding requires NumPy")
    def test_silent_video_audio_decoder_has_no_invented_frequency(self):
        import shutil
        from studio_next.body_sensory_ingress import _video_audio_physical_observation
        if not shutil.which("ffmpeg"):
            self.skipTest("Native audio decoder unavailable")
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "source-audio.wav"
            with wave.open(str(path), "wb") as original:
                original.setnchannels(1)
                original.setsampwidth(2)
                original.setframerate(16000)
                original.writeframes(b"\x00\x00" * 16000)
            channels = _video_audio_physical_observation(
                path, [{"codec_type": "audio", "channels": 1}])
            self.assertEqual(channels["status"], "bounded_decoded_original_video_audio")
            self.assertIsNone(channels["dominant_frequency_hz"])
            self.assertEqual(channels["resampled_one_second_envelopes"][0]["rms"], 0.0)


class NativeFirstTurnSourceBridgeTests(unittest.IsolatedAsyncioTestCase):
    """Full source bytes -> BODY -> unchanged local native Brain, no read call."""

    @unittest.skipUnless(importlib.util.find_spec("PIL") and
                         importlib.util.find_spec("numpy"),
                         "Source-grounded image decoding required")
    async def test_real_native_editor_brain_gets_verified_picture_before_first_decision(self):
        from PIL import Image
        from unittest.mock import patch
        from studio_next.local_native_structured_model import LocalNativeStructuredCreativeModel
        from studio_next.providers import LocalModelSettings
        from studio_next.native_creative_control import NativeCreativeControl
        from studio_next.test_native_creative_control import FakeSession
        from studio_next.media_vault import sha256_file

        with tempfile.TemporaryDirectory() as temp:
            original = Path(temp) / "native-original.png"
            canvas = Image.new("RGB", (32, 32), (220, 12, 12))
            for y in range(14, 18):
                for x in range(14, 18):
                    canvas.putpixel((x, y), (0, 0, 0))
            canvas.save(original)
            asset = {"path": str(original), "sha256": sha256_file(original),
                     "rights": "original generated neutral trial input"}
            actual_local = LocalNativeStructuredCreativeModel(
                LocalModelSettings(base_url="http://127.0.0.1:8080"),
                system_prompt="Independently choose actual native creative actions.")
            observations = []

            def choose(model, context):
                observations.append(context)
                return {"action": "discover", "arguments": {},
                        "reason": "Host sensory first turn, no forced artistic action"}

            editor = FakeSession()
            with patch.object(LocalNativeStructuredCreativeModel, "decide", choose):
                await NativeCreativeControl(
                    editor, actual_local, max_turns=1,
                    host_sensory_originals=(asset,),
                    host_sensory_source_root=Path(temp)).run(
                        "Inspect and independently choose how to edit the native image")
            self.assertEqual(editor.calls, [], "Sensing cannot dispatch native writes")
            self.assertEqual(len(observations), 1)
            world = observations[0]["sensory_world"]
            self.assertEqual(world["status"], "verified_native_originals_peripheral_sensed")
            self.assertFalse(world["brain_requested_sensory_read"])
            self.assertEqual(world["sources"][0]["source_sha256"], asset["sha256"])
            self.assertEqual(world["sources"][0]["visual"]["retinal_channels"]["minimum_luma_8bit"], 0)
            self.assertFalse(world["semantic_visual_or_audio_understanding_certified"])

    @unittest.skipUnless(importlib.util.find_spec("PIL"), "Original PNG fixture required")
    async def test_unknown_native_model_cannot_receive_auto_attached_owner_source(self):
        from PIL import Image
        from studio_next.native_creative_control import NativeCreativeControl
        from studio_next.test_native_creative_control import FakeSession, ScriptedModel
        from studio_next.media_vault import sha256_file

        with tempfile.TemporaryDirectory() as temp:
            original = Path(temp) / "protected.png"
            Image.new("RGB", (16, 16), (30, 90, 130)).save(original)
            asset = {"path": str(original), "sha256": sha256_file(original),
                     "rights": "original generated neutral trial input"}
            stub = ScriptedModel([{"action": "discover", "arguments": {},
                                   "reason": "No approved local transport"}])
            editor = FakeSession()
            await NativeCreativeControl(
                editor, stub, max_turns=1, host_sensory_originals=(asset,),
                host_sensory_source_root=Path(temp)).run("No automatic private egress")
            self.assertEqual(len(stub.observed), 1)
            world = stub.observed[0]["sensory_world"]
            self.assertEqual(world["status"], "native_sensory_transport_not_authorized")
            self.assertNotIn("sources", world)
            self.assertEqual(editor.calls, [])

    @unittest.skipUnless(importlib.util.find_spec("PIL") and
                         importlib.util.find_spec("numpy"),
                         "Real decoded source required")
    def test_native_source_manifest_sha_and_root_cannot_be_forged(self):
        from PIL import Image
        from studio_next.body_sensory_ingress import sense_native_originals_for_brain
        with tempfile.TemporaryDirectory() as temp:
            original = Path(temp) / "original.png"
            Image.new("RGB", (12, 12), (17, 20, 40)).save(original)
            fake = {"path": str(original), "sha256": "0" * 64,
                    "rights": "original generated neutral trial input"}
            with self.assertRaises(ValueError):
                sense_native_originals_for_brain(
                    (fake,), source_root=Path(temp), local_transport_admitted=True)
            self.assertFalse((Path(temp) / "original.png").is_symlink())

    @unittest.skipUnless(importlib.util.find_spec("PIL") and
                         importlib.util.find_spec("numpy"),
                         "Physical RGB decoding required")
    def test_identical_video_metadata_opposite_motion_is_not_called_same_perception(self):
        import shutil
        import subprocess
        from PIL import Image, ImageDraw
        from studio_next.media_vault import sha256_file
        from studio_next.body_sensory_ingress import sense_native_originals_for_brain

        if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
            self.skipTest("Actual native FFmpeg decoder required")
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            clips = []
            for direction in ("right", "left"):
                frames = root / ("frames-" + direction)
                frames.mkdir()
                for index in range(12):
                    picture = Image.new("RGB", (64, 48), (7, 7, 7))
                    draw = ImageDraw.Draw(picture)
                    x = 5 + 4 * index if direction == "right" else 49 - 4 * index
                    draw.rectangle((x, 17, x + 8, 25), fill=(250, 250, 250))
                    picture.save(frames / ("frame-%03d.png" % index))
                clip = root / ("moving-" + direction + ".mp4")
                subprocess.run(["ffmpeg", "-hide_banner", "-nostdin", "-loglevel", "error",
                                "-threads", "1", "-framerate", "6", "-i",
                                str(frames / "frame-%03d.png"), "-c:v", "libx264",
                                "-pix_fmt", "yuv420p", "-y", str(clip)],
                               check=True, timeout=30, capture_output=True)
                clips.append({"path": str(clip), "sha256": sha256_file(clip),
                              "rights": "original generated neutral trial input"})
            world = sense_native_originals_for_brain(
                tuple(clips), source_root=root, local_transport_admitted=True)
            self.assertEqual(world["source_asset_total"], 2)
            observed = {Path(original["path"]).stem:
                        next(item["audiovisual"]["physical_video_sampling"]
                             ["luminance_centroid_x_normalized"]
                             for item in world["sources"]
                             if item["source_sha256"] == original["sha256"])
                        for original in clips}
            ascending = observed["moving-right"]
            descending = observed["moving-left"]
            self.assertGreater(len(ascending), 1)
            self.assertLess(ascending[0], ascending[-1])
            self.assertGreater(descending[0], descending[-1])
            self.assertFalse(world["semantic_visual_or_audio_understanding_certified"])


    @unittest.skipUnless(importlib.util.find_spec("PIL") and
                         importlib.util.find_spec("numpy"),
                         "Real owner source and sensory decoder required")
    async def test_native_brain_uses_existing_body_vault_and_revokes_live_next_turn(self):
        """No duplicate media store, manual read, or stale source after revocation."""
        from PIL import Image
        from unittest.mock import patch
        from studio_next.media_vault import MediaVault
        from studio_next.body_service import LocalBodyCoordinator
        from studio_next.native_creative_control import NativeCreativeControl
        from studio_next.local_native_structured_model import LocalNativeStructuredCreativeModel
        from studio_next.providers import LocalModelSettings
        from studio_next.test_native_creative_control import FakeSession

        with tempfile.TemporaryDirectory() as temp:
            body = LocalBodyCoordinator(temp)
            try:
                workspace = body._workspace("film")
                workspace.mkdir(parents=True, exist_ok=True)
                vault = MediaVault(workspace / "vault")
                path = workspace / "owner-source.png"
                Image.new("RGB", (20, 20), (70, 140, 30)).save(path)
                owned = vault.ingest(
                    path, mime="image/png", rights="owner_supplied",
                    source_type="owner_upload", source_id="owned-first-turn",
                    evidence="Source-attested owner vault native sensory integration",
                    owner_or_generator="authenticated_local_owner")
                local = LocalNativeStructuredCreativeModel(
                    LocalModelSettings(base_url="http://127.0.0.1:8080"),
                    system_prompt="Artist decides, BODY observes")
                observed = []

                def choose(model, context):
                    observed.append(context["sensory_world"])
                    if len(observed) == 1:
                        body.withdraw_attestation("film", owned["asset_id"],
                            owned["attestation_id"], reason="Owner revoked while native session is active")
                    return {"action": "discover", "arguments": {},
                            "reason": "No visual/sound probe required for source awareness"}

                with patch.object(LocalNativeStructuredCreativeModel, "decide", choose):
                    outcome = await NativeCreativeControl(
                        FakeSession(), local, max_turns=2,
                        host_sensory_workspace=(body, "film")).run(
                            "Use real owned material only with current consent")
                self.assertEqual(outcome["status"], "turn_budget_exhausted")
                self.assertEqual(len(observed), 2)
                self.assertEqual(observed[0]["sources"][0]["source_sha256"],
                                 owned["asset_id"])
                self.assertEqual(observed[1]["sources"], [])
                self.assertGreater(observed[1]["rights_withdrawn_count"], 0)
                self.assertFalse(observed[0]["brain_requested_sensory_read"])
            finally:
                body.close()

    @unittest.skipUnless(importlib.util.find_spec("PIL"),
                         "Owned picture fixture required")
    async def test_unknown_native_model_is_never_given_owner_vault_pixels(self):
        from PIL import Image
        from studio_next.body_service import LocalBodyCoordinator
        from studio_next.media_vault import MediaVault
        from studio_next.native_creative_control import NativeCreativeControl
        from studio_next.test_native_creative_control import FakeSession, ScriptedModel

        with tempfile.TemporaryDirectory() as temp:
            body = LocalBodyCoordinator(temp)
            try:
                workspace = body._workspace("film")
                workspace.mkdir(parents=True, exist_ok=True)
                original = workspace / "owner.png"
                Image.new("RGB", (20, 20), (120, 12, 8)).save(original)
                MediaVault(workspace / "vault").ingest(
                    original, mime="image/png", rights="owner_supplied",
                    source_type="owner_upload", source_id="protected-picture",
                    evidence="Owned private source must not automatically egress",
                    owner_or_generator="authenticated_local_owner")
                stub = ScriptedModel([{
                    "action": "discover", "arguments": {},
                    "reason": "No approved owner media transport"}])
                await NativeCreativeControl(
                    FakeSession(), stub, max_turns=1,
                    host_sensory_workspace=(body, "film")).run(
                        "Private original available in BODY only")
                self.assertEqual(len(stub.observed), 1)
                self.assertEqual(stub.observed[0]["sensory_world"]["status"],
                                 "remote_sensory_egress_not_authorized")
                self.assertNotIn("sources", stub.observed[0]["sensory_world"])
            finally:
                body.close()


    @unittest.skipUnless(importlib.util.find_spec("numpy"),
                         "Actual decoded video channels need NumPy")
    async def test_owned_real_video_pixels_reach_native_brain_on_cold_attachment(self):
        import shutil
        import subprocess
        from unittest.mock import patch
        from studio_next.body_service import LocalBodyCoordinator
        from studio_next.media_vault import MediaVault
        from studio_next.native_creative_control import NativeCreativeControl
        from studio_next.test_native_creative_control import FakeSession
        from studio_next.local_native_structured_model import LocalNativeStructuredCreativeModel
        from studio_next.providers import LocalModelSettings

        if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
            self.skipTest("Actual installed native video decoder required")
        with tempfile.TemporaryDirectory() as temp:
            body = LocalBodyCoordinator(temp)
            try:
                root = body._workspace("film")
                root.mkdir(parents=True, exist_ok=True)
                clip = root / "original-film.mp4"
                subprocess.run([
                    "ffmpeg", "-hide_banner", "-nostdin", "-loglevel", "error",
                    "-f", "lavfi", "-i",
                    "testsrc2=size=128x96:rate=12:duration=2",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-y", str(clip)],
                    timeout=30, check=True, capture_output=True)
                owned = MediaVault(root / "vault").ingest(
                    clip, mime="video/mp4", rights="owner_supplied",
                    source_type="owner_upload", source_id="owned-motion",
                    evidence="Actual physically decoded rights-bound original movie",
                    owner_or_generator="authenticated_local_owner")
                brain = LocalNativeStructuredCreativeModel(
                    LocalModelSettings(base_url="http://127.0.0.1:8080"),
                    system_prompt="Own creative decisions, native actions")
                observations = []

                def decide(model, context):
                    observations.append(context["sensory_world"])
                    return {"action": "discover", "arguments": {},
                            "reason": "Native Brain sees owner video before choosing read"}

                with patch.object(LocalNativeStructuredCreativeModel, "decide", decide):
                    await NativeCreativeControl(
                        FakeSession(), brain, max_turns=1,
                        host_sensory_workspace=(body, "film")).run(
                            "Independently understand the authorized original video")
                self.assertEqual(len(observations), 1)
                observed = observations[0]["sources"][0]
                self.assertEqual(observed["source_sha256"], owned["asset_id"])
                video = observed["audiovisual"]["physical_video_sampling"]
                self.assertEqual(video["status"], "bounded_decoded_original_video_pixels")
                self.assertGreater(video["sampled_frame_count"], 1)
                self.assertFalse(video["source_full_frame_and_audio_coverage_complete"])
            finally:
                body.close()


    @unittest.skipUnless(importlib.util.find_spec("numpy"),
                         "Real decoded acoustic source evidence required")
    def test_identical_original_video_pictures_different_aac_pitch_remain_distinct(self):
        import shutil
        import subprocess
        from studio_next.body_sensory_ingress import sense_native_originals_for_brain
        from studio_next.media_vault import sha256_file

        if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
            self.skipTest("Actual native FFmpeg decoder required")
        with tempfile.TemporaryDirectory() as temp:
            assets = []
            for frequency in (440, 880):
                clip = Path(temp) / ("original-%d.mp4" % frequency)
                subprocess.run([
                    "ffmpeg", "-hide_banner", "-nostdin", "-loglevel", "error",
                    "-f", "lavfi", "-i",
                    "testsrc2=size=64x48:rate=12:duration=2",
                    "-f", "lavfi", "-i",
                    f"sine=frequency={frequency}:sample_rate=48000:duration=2",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-y", str(clip)],
                    timeout=30, check=True, capture_output=True)
                assets.append({"path": str(clip), "sha256": sha256_file(clip),
                               "rights": "original generated neutral trial input"})
            world = sense_native_originals_for_brain(
                tuple(assets), source_root=Path(temp),
                local_transport_admitted=True)
            self.assertEqual(world["source_asset_total"], 2)
            videos = [entry["audiovisual"] for entry in world["sources"]]
            for video in videos:
                self.assertEqual(video["physical_audio_sampling"]["status"],
                                 "bounded_decoded_original_video_audio")
                self.assertGreater(video["physical_audio_sampling"]["sampled_pcm_frames"], 10_000)
                self.assertFalse(video["physical_audio_sampling"]["full_original_audio_covered"])
            self.assertEqual(
                videos[0]["physical_video_sampling"]["luminance_centroid_x_normalized"],
                videos[1]["physical_video_sampling"]["luminance_centroid_x_normalized"])
            peaks = [round(v["physical_audio_sampling"]["dominant_frequency_hz"])
                     for v in videos]
            self.assertEqual(peaks, [440, 880])
            self.assertFalse(world["semantic_visual_or_audio_understanding_certified"])


    @unittest.skipUnless(importlib.util.find_spec("PIL") and
                         importlib.util.find_spec("numpy"),
                         "Source-attested owner pixels require real decoders")
    async def test_installed_owner_native_brain_gets_live_vault_without_new_database(self):
        from PIL import Image
        from unittest.mock import patch
        from studio_next.body_service import LocalBodyCoordinator
        from studio_next.media_vault import MediaVault
        from studio_next.native_creative_control import NativeCreativeControl
        from studio_next.providers import LocalCreativeModel, LocalModelSettings
        from studio_next.test_native_creative_control import FakeSession

        with tempfile.TemporaryDirectory() as temp:
            coordinator = LocalBodyCoordinator(temp)
            try:
                root = coordinator._workspace("film")
                root.mkdir(parents=True, exist_ok=True)
                original = root / "installed-owner.png"
                Image.new("RGB", (28, 28), (240, 30, 5)).save(original)
                verified = MediaVault(root / "vault").ingest(
                    original, mime="image/png", rights="owner_supplied",
                    source_type="owner_upload", source_id="installed-owned-source",
                    evidence="Same existing BODY vault attached to installed native editor",
                    owner_or_generator="authenticated_local_owner")
                model = LocalCreativeModel(
                    LocalModelSettings(base_url="http://127.0.0.1:8080"),
                    system_prompt="Only the Brain chooses editing actions")
                observed = []

                def choose(model, context):
                    observed.append(context["sensory_world"])
                    if len(observed) == 1:
                        coordinator.withdraw_attestation(
                            "film", verified["asset_id"],
                            verified["attestation_id"],
                            reason="Source removed between independent local Brain decisions")
                    return {"action": "discover", "arguments": {},
                            "reason": "No requested sensor read; source reality is already present"}

                with patch.object(LocalCreativeModel, "decide", choose):
                    result = await NativeCreativeControl(
                        FakeSession(), model, max_turns=2,
                        host_sensory_owner_workspace_root=root).run(
                            "Choose native creative actions with current owner sources")
                self.assertEqual(result["status"], "turn_budget_exhausted")
                self.assertEqual(observed[0]["sources"][0]["source_sha256"],
                                 verified["asset_id"])
                self.assertEqual(observed[1]["sources"], [])
                self.assertGreater(observed[1]["rights_withdrawn_count"], 0)
                self.assertFalse(observed[0]["brain_requested_sensory_read"])
            finally:
                coordinator.close()

    def test_installed_native_owner_cli_attaches_same_verified_body_root(self):
        """Protect the actual admitted production entrypoint, not just trials."""
        import inspect
        from studio_next.native_editor_session import run_native_session
        entrypoint = inspect.getsource(run_native_session)
        self.assertIn("host_sensory_owner_workspace_root=", entrypoint)
        self.assertIn("installed_body", entrypoint)
        self.assertIn("attest_owner_body_source(", entrypoint)
