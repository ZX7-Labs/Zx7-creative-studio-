"""Original decoded WAV is genuinely passed to compatible local model inputs.

These are transport/rights custody tests, not evidence that a neural model
heard music or judged professional mix quality. Actual model trial remains
separately required.
"""
import asyncio
import base64
import hashlib
import io
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import wave

from studio_next.providers import LocalCreativeModel,LocalModelSettings
from studio_next.native_creative_control import NativeCreativeControl,NativeCreativeControlError


def wav_bytes():
    buff=io.BytesIO()
    with wave.open(buff,"wb") as sound:
        sound.setnchannels(1)
        sound.setsampwidth(2)
        sound.setframerate(16000)
        sound.writeframes((b"\x10\x03" * 16000))
    return buff.getvalue()


def receipt(audio):
    return {
        "kind":"verified_native_editor_bounded_audio_excerpt",
        "export_sha256":"a"*64,
        "wav_sha256":hashlib.sha256(audio).hexdigest(),
        "preview_downmixed_and_resampled":True,
        "requested_start_seconds":1,
        "requested_duration_seconds":1,
        "observed_audio_duration_seconds":1,
        "exact_original_audio_pts_proven":False,
        "original_multichannel_mix_proven":False,
    }


class FakeReply:
    def __enter__(self):return self
    def __exit__(self,*args):return False
    def read(self,length):
        return json.dumps({"choices":[{"finish_reason":"stop","message":{"content":"{}"}}]}).encode()[:length]


class AuditoryModelTransport(unittest.TestCase):
    def setUp(self):
        self.model=LocalCreativeModel(LocalModelSettings(model_id="compatible-local-audio-model"))

    def test_binary_sound_and_source_proof_reach_model_as_audio_not_text(self):
        audio=wav_bytes()
        captured=[]
        def intercept(req,timeout):
            captured.append(json.loads(req.data))
            return FakeReply()
        evidence={"export_sha256":"a"*64,"wav_sha256":hashlib.sha256(audio).hexdigest()}
        with patch("studio_next.providers.urlopen",side_effect=intercept):
            self.assertEqual(self.model.decide_with_audio({"brief":"Listen","audio_evidence":evidence},
                           [("audio/wav",audio)]),{})
        self.assertEqual(len(captured),1)
        parts=captured[0]["messages"][1]["content"]
        self.assertEqual([item["type"] for item in parts],["text","text","input_audio"])
        self.assertEqual(base64.b64decode(parts[2]["input_audio"]["data"]),audio)
        self.assertEqual(parts[2]["input_audio"]["format"],"wav")
        self.assertEqual(json.loads(parts[1]["text"])["wav_sha256"],evidence["wav_sha256"])
        self.assertFalse(json.loads(parts[1]["text"])["original_multichannel_mastering_proven"])

    def test_real_localhost_structured_original_wav_http_roundtrip(self):
        """Send actual SHA-bound mono WAV through the real local HTTP adapter
        and JSON-schema action grammar. This is media transport evidence ONLY,
        never semantic hearing, remote API permission or artistic acceptance.
        """
        import threading
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        from studio_next.local_native_structured_model import LocalNativeStructuredCreativeModel

        original = wav_bytes()
        received = []

        class LocalAudioHandler(BaseHTTPRequestHandler):
            def do_POST(self):
                raw_request = self.rfile.read(int(self.headers["Content-Length"]))
                received.append((self.path, json.loads(raw_request)))
                answer = {
                    "choices": [{"finish_reason": "stop", "message": {
                        "content": json.dumps({
                            "action": "search",
                            "arguments": {"query": "inspect real host tools"},
                            "reason": "Transport protocol fixture, not a neural interpretation",
                        })}}],
                    "usage": {"prompt_tokens": 20, "completion_tokens": 10,
                              "total_tokens": 30},
                }
                raw_response = json.dumps(answer).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw_response)))
                self.end_headers()
                self.wfile.write(raw_response)

            def log_message(self, *_args):
                pass

        with ThreadingHTTPServer(("127.0.0.1", 0), LocalAudioHandler) as server:
            server.timeout = 5
            listener = threading.Thread(target=server.handle_request, daemon=True)
            listener.start()
            model = LocalNativeStructuredCreativeModel(
                LocalModelSettings(
                    model_id="loopback-audio-transport-fixture",
                    base_url=f"http://127.0.0.1:{server.server_port}"),
                system_prompt="Choose only actual host-authorized native actions")
            action = model.decide_with_audio({
                "compact_tool_catalog": True,
                "available_actions": ["search"],
                "selectable_native_tools": [],
                "inspectable_native_tools": [],
                "host_native_tool_contracts": [],
                "audio_evidence": {
                    "export_sha256": "a" * 64,
                    "wav_sha256": hashlib.sha256(original).hexdigest(),
                },
            }, [("audio/wav", original)])
            listener.join(timeout=5)

        self.assertEqual(action["action"], "search")
        self.assertEqual(len(received), 1)
        path, payload = received[0]
        self.assertEqual(path, "/v1/chat/completions")
        self.assertEqual(payload["response_format"]["type"], "json_schema")
        pieces = payload["messages"][1]["content"]
        self.assertEqual([item["type"] for item in pieces],
                         ["text", "text", "input_audio"])
        self.assertEqual(base64.b64decode(pieces[-1]["input_audio"]["data"]), original)
        self.assertEqual(json.loads(pieces[1]["text"])["wav_sha256"],
                         hashlib.sha256(original).hexdigest())
        self.assertTrue(model.supports_source_bound_wav_input)
        self.assertEqual(model.last_call_usage["total_tokens"], 30)

    def test_local_server_usage_is_reported_not_invented_or_verified(self):
        class ReportedUsageReply(FakeReply):
            def read(self, length):
                return json.dumps({"usage": {"prompt_tokens": 71,
                                            "completion_tokens": 9,
                                            "total_tokens": 80,
                                            "untrusted_extra": "do not persist"},
                                   "choices": [{"finish_reason": "stop",
                                                "message": {"content": "{}"}}]}).encode()[:length]
        class UnreportedUsageReply(FakeReply):
            pass
        with patch("studio_next.providers.urlopen",
                   return_value=ReportedUsageReply()):
            self.model.decide({"test": "provider claims tokens"})
        self.assertEqual(self.model.last_call_usage,
                         {"prompt_tokens": 71, "completion_tokens": 9,
                          "total_tokens": 80})
        with patch("studio_next.providers.urlopen",
                   return_value=UnreportedUsageReply()):
            self.model.decide({"test": "no usage field"})
        self.assertIsNone(self.model.last_call_usage)

    def test_wrong_custody_format_size_and_mixed_images_fail_before_http(self):
        audio=wav_bytes()
        context={"audio_evidence":{"export_sha256":"a"*64,"wav_sha256":"b"*64}}
        with patch("studio_next.providers.urlopen") as net:
            cases=[
                (context,[("audio/wav",audio)]),
                ({},[("audio/wav",audio)]),
                ({"audio_evidence":{"export_sha256":"a"*64,
                   "wav_sha256":hashlib.sha256(audio).hexdigest()}},
                   [("audio/mp3",audio)]),
                ({"audio_evidence":{"export_sha256":"a"*64,
                   "wav_sha256":hashlib.sha256(audio).hexdigest()}},
                   [("audio/wav",b"not a wave file"*5)]),
            ]
            for ctx,sounds in cases:
                with self.subTest(ctx=ctx,sounds=sounds[0][0]), self.assertRaises(ValueError):
                    self.model.decide_with_audio(ctx,sounds)
            net.assert_not_called()


    def test_local_original_wav_transport_does_not_inherit_into_cloud_adapter(self):
        from studio_next.nvidia_model import NvidiaCreativeModel, NvidiaModelSettings
        from studio_next.local_native_structured_model import LocalNativeStructuredCreativeModel

        local = self.model
        structured = LocalNativeStructuredCreativeModel(
            LocalModelSettings(model_id="local-test"), system_prompt="Local only")
        cloud = NvidiaCreativeModel(NvidiaModelSettings())
        self.assertTrue(local.uses_local_original_audio_transport)
        self.assertTrue(structured.uses_local_original_audio_transport)
        self.assertFalse(cloud.uses_local_original_audio_transport)

        class RedirectingSubclass(LocalCreativeModel):
            def _open_request(self, payload):
                raise AssertionError("Unknown adapter may redirect model transport")

        redirected = RedirectingSubclass(LocalModelSettings(model_id="loopback-looking"))
        self.assertFalse(redirected.uses_local_original_audio_transport)
        self.assertFalse(NativeCreativeControl(Session(wav_bytes()), redirected)
                         ._standalone_audio_transport_admitted())
        self.assertTrue(NativeCreativeControl(Session(wav_bytes()), local)
                        ._standalone_audio_transport_admitted())
        self.assertFalse(NativeCreativeControl(Session(wav_bytes()), cloud)
                         ._standalone_audio_transport_admitted())


class ScriptedAudioModel:
    # Explicitly admitted in-process test fixture; never a remote model.
    supports_source_bound_wav_input = True
    allow_original_audio_upload = True
    settings=SimpleNamespace(model_id="fixture-NOT-neural")
    def __init__(self):self.decisions=0;self.audio_input=None
    def decide(self,context):
        self.decisions+=1
        if self.decisions == 1:
            return {"action":"invoke","arguments":{"tool":"zx7_verify_native_export",
                           "inputs":{"path":"/host/verified.mp4"}},
                    "reason":"test fixture must verify export first"}
        return {"action":"invoke","arguments":{"tool":"zx7_observe_verified_export_audio",
                       "inputs":{"path":"/host/verified.mp4","start_seconds":1,
                                 "duration_seconds":1}},"reason":"test fixture requests actual WAV"}
    def decide_with_audio(self,context,audio):
        self.audio_input=(context,audio)
        return {"action":"finish","arguments":{"summary":"Transport tested, listening NOT independently proven"},
                "reason":"test fixture only"}


class Session:
    def __init__(self,audio):
        self.audio=audio
        self.corrupt=False
        self.corrupt_timing=False
        self.calls=0
    async def list_tools(self):
        return SimpleNamespace(tools=[SimpleNamespace(
            name="zx7_verify_native_export",description="Independently verified export",
            input_schema={"type":"object"}), SimpleNamespace(
            name="zx7_observe_verified_export_audio",description="Source-bound native audio",
            input_schema={"type":"object"})])
    async def call_tool(self,name,inputs):
        self.calls+=1
        if name == "zx7_verify_native_export":
            return SimpleNamespace(is_error=False, content=[SimpleNamespace(
                type="text", text=json.dumps({
                    "physical_export_verified": True,
                    "native_export_sha256": "a"*64,
                    "human_or_artistic_quality_approved": False}))])
        r=receipt(self.audio)
        if self.corrupt:r["wav_sha256"]="f"*64
        if self.corrupt_timing:r["requested_duration_seconds"]=-1
        return SimpleNamespace(is_error=False,content=[
            SimpleNamespace(type="text",text=json.dumps(r)),
            SimpleNamespace(type="audio",mime_type="audio/wav",
                            data=base64.b64encode(self.audio).decode())])


class ActualNativeAudioRoutingTests(unittest.IsolatedAsyncioTestCase):
    async def test_visual_only_media_requires_admitted_transport_and_matching_identity(self):
        """Unknown visual adapters cannot receive rendered bytes by method presence alone."""
        picture = ("image/png", b"\x89PNG\r\n\x1a\n" + b"owned-original-picture")
        digest = hashlib.sha256(picture[1]).hexdigest()
        delivered = []

        class ExternalBrain:
            def decide(self, context):
                raise AssertionError("A picture-only inference cannot silently become text")
            def decide_with_images(self, context, images):
                delivered.append((context, images))
                return {"action": "finish", "arguments": {"summary": "Fixture only"},
                        "reason": "Visual transport tested"}

        async def observe(model, *, sha=digest,
                          origin="independently_verified_export_frame"):
            control = NativeCreativeControl(Session(wav_bytes()), model)
            control._last_images = [picture]
            control._last_hashes = [sha]
            control._last_image_provenance = origin
            try:
                return await control._infer({"brief": "Inspect owned picture"})
            finally:
                self.assertEqual(control._last_images, [])
                self.assertEqual(control._last_hashes, [])

        for declared in (None, False):
            with self.subTest(explicit_upload_consent=declared):
                model = ExternalBrain()
                if declared is not None:
                    model.allow_image_upload = declared
                with self.assertRaisesRegex(NativeCreativeControlError,
                                            "image|picture|visual"):
                    await observe(model)
                self.assertEqual(delivered, [])

        model = ExternalBrain()
        model.allow_image_upload = True
        await observe(model)
        self.assertEqual(len(delivered), 1)
        self.assertEqual(delivered[0][1], [picture])
        self.assertEqual(delivered[0][0]["observed_picture_sha256"], [digest])
        self.assertEqual(delivered[0][0]["native_picture_origin"],
                         "independently_verified_export_frame")

        for incorrect_hash in ("f" * 64, ""):
            with self.subTest(bad_image_digest=incorrect_hash):
                with self.assertRaisesRegex(NativeCreativeControlError,
                                            "image|picture|visual"):
                    await observe(model, sha=incorrect_hash)
        self.assertEqual(len(delivered), 1)

    def test_local_visual_admission_is_exact_loopback_not_inherited_cloud(self):
        """The local native vision path remains available without cloud consent."""
        from studio_next.providers import LocalCreativeModel, LocalModelSettings
        from studio_next.local_native_structured_model import LocalNativeStructuredCreativeModel

        local = LocalCreativeModel(LocalModelSettings(model_id="image-local-only"))
        structured = LocalNativeStructuredCreativeModel(
            LocalModelSettings(model_id="image-local-structured"),
            system_prompt="Inspect native visual evidence")
        self.assertTrue(NativeCreativeControl(Session(wav_bytes()), local)
                        ._visual_transport_admitted())
        self.assertTrue(NativeCreativeControl(Session(wav_bytes()), structured)
                        ._visual_transport_admitted())

        class Redirected(LocalCreativeModel):
            def _open_request(self, payload):
                raise AssertionError("Unknown subclass is not trusted local media transport")
        redirected = Redirected(LocalModelSettings(model_id="looks-local"))
        self.assertFalse(NativeCreativeControl(Session(wav_bytes()), redirected)
                         ._visual_transport_admitted())

    async def test_joint_verified_av_inference_preserves_both_media_and_source_identity(self):
        """Only an explicitly compatible Brain can receive both source-bound inputs."""
        picture = ("image/png", b"\x89PNG\r\n\x1a\n" + b"picture")
        audio = ("audio/wav", wav_bytes())
        image_sha = hashlib.sha256(picture[1]).hexdigest()
        audio_proof = receipt(audio[1])
        calls = []

        class JointBrain:
            supports_joint_verified_av_input = True
            allow_image_upload = True
            allow_original_audio_upload = True
            def decide(self, context):
                raise AssertionError("Joint input must not silently downgrade to text")
            def decide_with_av(self, context, pictures, sounds):
                calls.append((context, pictures, sounds))
                return {"action": "finish", "arguments": {"summary": "Fixture only"},
                        "reason": "Only transport tested"}

        controller = NativeCreativeControl(Session(audio[1]), JointBrain())
        controller._last_images = [picture]
        controller._last_hashes = [image_sha]
        controller._last_image_provenance = "independently_verified_export_frame"
        controller._last_audio = [audio]
        controller._last_audio_evidence = audio_proof
        await controller._infer({"brief": "Review this exact picture and sound"})
        self.assertEqual(len(calls), 1)
        context, pictures, sounds = calls[0]
        self.assertEqual(pictures, [picture])
        self.assertEqual(sounds, [audio])
        self.assertEqual(context["audio_evidence"]["export_sha256"], "a" * 64)
        self.assertEqual(context["observed_picture_sha256"], [image_sha])
        self.assertEqual(context["native_picture_origin"], "independently_verified_export_frame")
        self.assertEqual(controller._last_images, [])
        self.assertEqual(controller._last_audio, [])

        class MissingConsentJointBrain:
            supports_joint_verified_av_input = True
            def decide_with_av(self, context, pictures, sounds):
                raise AssertionError("A missing media consent must never deliver bytes")
            def decide(self, context):
                raise AssertionError("A rejected media delivery cannot turn into text")

        # Defense in depth: even if an untrusted native response contains
        # valid SHA-bound A/V bytes, do not deliver them to a Brain that has
        # no explicit consent at the final model transport boundary.
        for consent in ({}, {"allow_image_upload": True},
                        {"allow_original_audio_upload": True}):
            with self.subTest(consent=consent):
                model = MissingConsentJointBrain()
                for field, value in consent.items():
                    setattr(model, field, value)
                denied = NativeCreativeControl(Session(audio[1]), model)
                denied._last_images = [picture]
                denied._last_hashes = [image_sha]
                denied._last_image_provenance = "independently_verified_export_frame"
                denied._last_audio = [audio]
                denied._last_audio_evidence = audio_proof
                with self.assertRaisesRegex(NativeCreativeControlError, "Joint A/V"):
                    await denied._infer({"brief": "Never leak unconsented media"})
                self.assertEqual(denied._last_images, [])
                self.assertEqual(denied._last_audio, [])

        class NoJointBrain:
            supports_joint_verified_av_input = False
            def decide(self, context):
                raise AssertionError("Incompatible model must not receive media")
        other = NativeCreativeControl(Session(audio[1]), NoJointBrain())
        other._last_images = [picture]
        other._last_hashes = [image_sha]
        other._last_image_provenance = "independently_verified_export_frame"
        other._last_audio = [audio]
        other._last_audio_evidence = audio_proof
        with self.assertRaisesRegex(NativeCreativeControlError, "Joint|Cross-modal"):
            await other._infer({"brief": "Cannot combine these modalities"})

    async def test_final_model_wav_handoff_refuses_changed_bytes_or_source_receipt(self):
        """Even a consenting Brain must not receive WAV bytes that lost source binding.

        Model adapters are replaceable: an unknown consenting adapter may not
        enforce the producer SHA. The trusted BODY must recheck before egress,
        for standalone audio and joint picture+audio alike. No inference call
        or fallback text dispatch may occur on a custody failure.
        """
        original = wav_bytes()
        frame = ("image/png", b"\x89PNG\r\n\x1a\n" + b"source-bound-frame")
        frame_sha = hashlib.sha256(frame[1]).hexdigest()
        invalid = (
            ("stale_digest", ("audio/wav", original),
             {**receipt(original), "wav_sha256": "f" * 64}),
            ("same_length_changed_pcm", ("audio/wav", original[:-2] + b"\x01\x00"),
             receipt(original)),
            ("relabelled_wav", ("audio/mpeg", original), receipt(original)),
            ("missing_receipt", ("audio/wav", original), None),
        )
        for joint in (False, True):
            for label, sound, evidence in invalid:
                with self.subTest(joint=joint, failure=label):
                    forwarded = []

                    class ConsentingModel:
                        supports_source_bound_wav_input = True
                        supports_joint_verified_av_input = True
                        allow_original_audio_upload = True
                        allow_image_upload = True

                        def decide(self, context):
                            raise AssertionError("No fallback to unverified text inference")

                        def decide_with_audio(self, context, received):
                            forwarded.append(("audio", received))

                        def decide_with_av(self, context, pictures, received):
                            forwarded.append(("av", pictures, received))

                    controller = NativeCreativeControl(
                        Session(original), ConsentingModel())
                    controller._last_audio = [sound]
                    controller._last_audio_evidence = evidence
                    if joint:
                        controller._last_images = [frame]
                        controller._last_hashes = [frame_sha]
                        controller._last_image_provenance = (
                            "independently_verified_export_frame")
                    with self.assertRaisesRegex(
                            NativeCreativeControlError,
                            "WAV|audio|source|Joint A/V"):
                        await controller._infer({"brief": "Inspect authentic media"})
                    self.assertEqual(forwarded, [])
                    self.assertEqual(controller._last_audio, [])
                    self.assertEqual(controller._last_images, [])

    async def test_one_model_selected_joint_native_read_reaches_brain_without_automatic_edits(self):
        """Complete SDK-shaped controller cycle: verify -> select A/V -> joint decision."""
        from studio_next.native_render_evidence import ACTIVE_AV_WINDOW
        sound = wav_bytes()
        pictures = [
            ("image/png", b"\x89PNG\r\n\x1a\n" + b"scene-one"),
            ("image/png", b"\x89PNG\r\n\x1a\n" + b"scene-two"),
        ]
        export_sha = "a" * 64
        output = "/owned/confirmed-export.mp4"
        chosen = {"path": output, "start_seconds": 1,
                  "duration_seconds": 1, "frame_seconds": [1.2, 1.8],
                  "bins": 4, "include_wav": True}
        calls = []

        class Model:
            supports_joint_verified_av_input = True
            # A local test double intentionally receives both modalities.
            allow_image_upload = True
            allow_original_audio_upload = True
            def decide(self, context):
                step = len(calls)
                calls.append(("decide", context))
                return {"action": "invoke", "arguments": (
                    {"tool": "zx7_verify_native_export", "inputs": {"path": output}}
                    if step == 0 else
                    {"tool": ACTIVE_AV_WINDOW, "inputs": chosen}),
                    "reason": "Model selects real source read"}
            def decide_with_av(self, context, received_pictures, received_audio):
                calls.append(("joint", context))
                assert received_pictures == pictures
                assert received_audio == [("audio/wav", sound)]
                assert context["observed_picture_export_sha256"] == export_sha
                assert context["audio_evidence"]["export_sha256"] == export_sha
                return {"action": "finish", "arguments": {"summary": "Technical fixture only"},
                        "reason": "Model considered verified A/V"}

        class NativeSession:
            def __init__(self):
                self.calls = []
            async def list_tools(self):
                return SimpleNamespace(tools=[
                    SimpleNamespace(name="zx7_verify_native_export", description="Verified media",
                                    input_schema={"type": "object", "properties": {
                                        "path": {"type": "string"}}, "required": ["path"]}),
                    SimpleNamespace(name=ACTIVE_AV_WINDOW, description="Verified joint AV",
                                    input_schema={"type": "object", "properties": {
                                        "path": {"type": "string"},
                                        "start_seconds": {"type": "number"},
                                        "duration_seconds": {"type": "number"},
                                        "frame_seconds": {"type": "array"},
                                        "bins": {"type": "integer"},
                                        "include_wav": {"type": "boolean"}},
                                        "required": list(chosen)}),
                ])
            async def call_tool(self, name, args):
                self.calls.append((name, dict(args)))
                if name == "zx7_verify_native_export":
                    return SimpleNamespace(is_error=False, content=[SimpleNamespace(
                        type="text", text=json.dumps({
                            "physical_export_verified": True,
                            "native_export_sha256": export_sha,
                            "human_or_artistic_quality_approved": False}))])
                if name != ACTIVE_AV_WINDOW:
                    raise AssertionError("Host must never invent a write")
                receipt = {
                    "schema": 1, "kind": "verified_native_editor_targeted_av_window",
                    "export_sha256": export_sha,
                    "requested_start_seconds": 1, "requested_duration_seconds": 1,
                    "numeric_audio_not_semantic_listening": True,
                    "joint_picture_and_wav_not_semantic_quality_proof": True,
                    "human_or_artistic_quality_approved": False,
                    "samples": [
                        {"export_sha256": export_sha,
                         "png_sha256": hashlib.sha256(image[1]).hexdigest(),
                         "sampled_video_seconds_requested": at}
                        for image, at in zip(pictures, chosen["frame_seconds"])
                    ],
                    "audio_timeline": {
                        "kind": "verified_native_editor_audio_temporal_envelope",
                        "export_sha256": export_sha,
                        "requested_start_seconds": 1, "requested_duration_seconds": 1,
                        "preview_pcm_sha256": "b" * 64,
                        "intervals": [{}] * 4},
                    "source_bound_wav": receipt_for_wav,
                }
                return SimpleNamespace(is_error=False, content=[
                    SimpleNamespace(type="text", text=json.dumps(receipt)),
                    *[SimpleNamespace(type="image", mime_type="image/png",
                                      data=base64.b64encode(p[1]).decode())
                      for p in pictures],
                    SimpleNamespace(type="audio", mime_type="audio/wav",
                                    data=base64.b64encode(sound).decode()),
                ])

        receipt_for_wav = receipt(sound)
        session = NativeSession()
        with tempfile.TemporaryDirectory() as directory:
            private = Path(directory) / "events.jsonl"
            result = await NativeCreativeControl(
                session, Model(), receipt_path=private, max_turns=3,
                host_tool_access={"zx7_verify_native_export": "read",
                                  ACTIVE_AV_WINDOW: "read"}).run(
                "Review the first verified video cut and original sound together")
            self.assertEqual(result["status"], "model_finished_unverified")
            self.assertEqual([name for name, _ in session.calls],
                             ["zx7_verify_native_export", ACTIVE_AV_WINDOW])
            self.assertEqual([c[0] for c in calls], ["decide", "decide", "joint"])
            logs = private.read_text()
            self.assertNotIn(base64.b64encode(sound).decode()[:128], logs)
            self.assertFalse(result["artistic_quality_independently_approved"])

    async def test_joint_wav_option_requires_actual_brain_and_dual_consent(self):
        """Models cannot discover/submit unsupported raw A/V even with numeric A/V read."""
        from studio_next.native_render_evidence import ACTIVE_AV_WINDOW
        description = (
            "Optional include_wav:true for <=3s returns the actual, same-export "
            "original PCM alongside 2-4 verified picture samples, subject to "
            "the Brain's separate audio and picture upload consents. "
            "Model-selected 0-30s creative problem window: examine real frames "
            "and timed numeric audio statistics."
        )
        schema = {"type": "object", "properties": {
            "path": {"type": "string"},
            "include_wav": {"type": "boolean"},
            "bins": {"type": "integer"}},
            "required": ["path"], "additionalProperties": False}

        class NativeRead:
            def __init__(self, declared_description=description, declared_schema=None):
                self.dispatched = []
                self.description = declared_description
                self.schema = schema if declared_schema is None else declared_schema
            async def list_tools(self):
                return SimpleNamespace(tools=[SimpleNamespace(
                    name=ACTIVE_AV_WINDOW, description=self.description,
                    input_schema=self.schema)])
            async def call_tool(self, name, inputs):
                self.dispatched.append((name, inputs))
                raise AssertionError("No observation should be selected by this fixture")

        class Brain:
            requires_native_function_contracts = True
            supports_joint_verified_av_input = False
            allow_image_upload = True
            allow_original_audio_upload = True
            def __init__(self, request_wav=False):
                self.context = None
                self.request_wav = request_wav
            def decide(self, context):
                self.context = context
                if self.request_wav:
                    return {"action": "invoke", "arguments": {
                        "tool": ACTIVE_AV_WINDOW,
                        "inputs": {"path": "/owned/verified.mp4", "include_wav": True}},
                        "reason": "Adversarial unsupported option"}
                return {"action": "finish", "arguments": {"summary": "Fixture"},
                        "reason": "Just verify native capabilities"}

        for support, image, original_wav, method in (
            (False, True, True, True),
            (True, False, True, True),
            (True, True, False, True),
            (True, True, True, False),
            (True, True, True, True),
        ):
            with self.subTest(support=support, image=image,
                              original_wav=original_wav, method=method):
                model = Brain()
                model.supports_joint_verified_av_input = support
                model.allow_image_upload = image
                model.allow_original_audio_upload = original_wav
                if method:
                    model.decide_with_av = lambda context, pictures, sounds: None
                session = NativeRead()
                outcome = await NativeCreativeControl(
                    session, model, max_turns=1,
                    host_tool_access={ACTIVE_AV_WINDOW: "read"}).run("View a source window")
                self.assertEqual(outcome["status"], "model_finished_unverified")
                offered = next(t for t in model.context["host_native_tool_contracts"]
                               if t["name"] == ACTIVE_AV_WINDOW)
                permitted = support and image and original_wav and method
                self.assertEqual("include_wav" in offered["input_schema"]["properties"],
                                 permitted)
                self.assertEqual("include_wav" in offered["description"], permitted)
                hints = model.context.get("host_declared_tool_hints", [])
                self.assertEqual(any("include_wav" in str(t) for t in hints), permitted)
                self.assertEqual(session.dispatched, [])
        model = Brain(request_wav=True)
        session = NativeRead()
        outcome = await NativeCreativeControl(
            session, model, max_turns=1,
            host_tool_access={ACTIVE_AV_WINDOW: "read"}).run("Host cannot accept unsupported WAV")
        self.assertNotEqual(outcome["status"], "model_finished_unverified")
        self.assertEqual(session.dispatched, [])
        self.assertTrue(any(
            event["kind"] == "model_action_rejected"
            and event.get("validation_keyword") == "additionalProperties"
            for event in outcome["events"]))

        # Reproduce actual installed-native regression: a legitimate source
        # can describe the same optional field without an English marker
        # phrase. Model-only projection must not disable every native action.
        alternate = (
            "Read a model-selected verified export window with decoded picture "
            "samples and numerical audio timeline. Optional include_wav:true "
            "adds original sound only for a separately consented Brain."
        )
        model = Brain()
        session = NativeRead(alternate)
        result = await NativeCreativeControl(
            session, model, max_turns=1,
            host_tool_access={ACTIVE_AV_WINDOW: "read"}).run("Inspect native audio and video")
        self.assertEqual(result["status"], "model_finished_unverified")
        projected = model.context["host_native_tool_contracts"][0]
        self.assertNotIn("include_wav", projected["input_schema"]["properties"])
        self.assertNotIn("include_wav", projected["description"])
        self.assertIn("audio", projected["description"].lower())
        self.assertEqual(session.dispatched, [])

        # A future native endpoint may declare open additionalProperties.
        # Removing a model-facing field alone MUST NOT allow it at dispatch.
        permissive_schema = {**schema, "additionalProperties": True}
        attacker = Brain(request_wav=True)
        permissive = NativeRead(alternate, permissive_schema)
        rejected = await NativeCreativeControl(
            permissive, attacker, max_turns=1,
            host_tool_access={ACTIVE_AV_WINDOW: "read"}).run("Never dispatch raw WAV")
        self.assertNotEqual(rejected["status"], "model_finished_unverified")
        self.assertEqual(permissive.dispatched, [])
        self.assertTrue(permissive_schema["additionalProperties"])
        self.assertFalse(attacker.context["host_native_tool_contracts"][0]
                         ["input_schema"]["additionalProperties"])
        self.assertTrue(any(
            event["kind"] == "model_action_rejected"
            and event.get("validation_keyword") == "additionalProperties"
            for event in rejected["events"]))

    async def test_missing_joint_media_consent_never_advertises_raw_wav(self):
        """Explicit transport consent cannot default to true on unknown Brains."""
        from studio_next.native_render_evidence import ACTIVE_AV_WINDOW

        schema = {"type": "object", "properties": {
            "path": {"type": "string"},
            "include_wav": {"type": "boolean"}},
            "required": ["path"], "additionalProperties": False}
        description = (
            "Optional include_wav:true returns original PCM only with consent. "
            "Model-selected 0-30s creative problem window: inspect bounded "
            "decoded frames and numerical audio observations."
        )

        class LiveRead:
            def __init__(self):
                self.calls = []
            async def list_tools(self):
                return SimpleNamespace(tools=[SimpleNamespace(
                    name=ACTIVE_AV_WINDOW, description=description,
                    input_schema=schema)])
            async def call_tool(self, name, arguments):
                self.calls.append((name, arguments))
                raise AssertionError("Unconsented media must not be dispatched")

        class UnknownBrain:
            requires_native_function_contracts = True
            supports_joint_verified_av_input = True
            def __init__(self, request=False):
                self.request = request
                self.observed = None
            def decide_with_av(self, context, pictures, sounds):
                raise AssertionError("No raw media was requested")
            def decide(self, context):
                self.observed = context
                if self.request:
                    return {"action": "invoke", "arguments": {
                        "tool": ACTIVE_AV_WINDOW,
                        "inputs": {"path": "/owned/test.mp4", "include_wav": True}},
                        "reason": "Attempt unconsented raw media"}
                return {"action": "finish", "arguments": {"summary": "Fixture"},
                        "reason": "Inspect projection"}

        for consents in ({}, {"allow_image_upload": True},
                         {"allow_original_audio_upload": True}):
            with self.subTest(consents=consents):
                brain = UnknownBrain(request=True)
                for key, value in consents.items():
                    setattr(brain, key, value)
                session = LiveRead()
                outcome = await NativeCreativeControl(
                    session, brain, max_turns=1,
                    host_tool_access={ACTIVE_AV_WINDOW: "read"}).run(
                    "Review source with unconsented model")
                offered = brain.observed["host_native_tool_contracts"][0]
                self.assertNotIn("include_wav", offered["input_schema"]["properties"])
                self.assertNotIn("include_wav", offered["description"])
                self.assertEqual(session.calls, [])
                self.assertNotEqual(outcome["status"], "model_finished_unverified")
                self.assertTrue(any(
                    event["kind"] == "model_action_rejected"
                    and event.get("validation_keyword") == "additionalProperties"
                    for event in outcome["events"]))

    async def test_audio_rationale_is_bounded_historical_context_not_a_receipt(self):
        audio = wav_bytes()
        private = "MODEL-ONLY-SOUND-RATIONALE"
        class Model(ScriptedAudioModel):
            def decide(self, context):
                if self.decisions < 2:
                    return super().decide(context)
                note = context["historical_model_media_rationales"]["audio"]
                self.notes.append(dict(note))
                # A custom adapter must not mutate the controller's history.
                note["reason"] = "adapter mutation"
                if len(self.notes) == 1:
                    return {"action": "describe", "arguments": {
                        "tool": "zx7_observe_verified_export_audio"}, "reason": "inspect"}
                return {"action": "finish", "arguments": {"summary": "Fixture"},
                        "reason": "done"}
            def decide_with_audio(self, context, sounds):
                self.audio_input = (context, sounds)
                return {"action": "describe", "arguments": {
                    "tool": "zx7_observe_verified_export_audio"}, "reason": private}
        model = Model()
        model.notes = []
        session = Session(audio)
        with tempfile.TemporaryDirectory() as root:
            journal = Path(root) / "private.jsonl"
            result = await NativeCreativeControl(session, model, max_turns=5,
                receipt_path=journal).run("Review the scene's sound")
            self.assertEqual(len(model.notes), 2)
            self.assertEqual(model.notes[0], model.notes[1])
            note = model.notes[0]
            self.assertEqual(note["reason"], private)
            self.assertFalse(note["reason_truncated"])
            self.assertEqual(note["decision_turn"], 2)
            self.assertEqual(note["wav_sha256"], hashlib.sha256(audio).hexdigest())
            self.assertEqual(note["export_sha256"], "a" * 64)
            self.assertEqual(note["requested_start_seconds"], 1)
            self.assertFalse(note["host_verified_semantics"])
            self.assertFalse(note["current_native_state_or_tool_authority"])
            self.assertNotIn(private, journal.read_text())
            self.assertNotIn(private, json.dumps(result))
            self.assertEqual(session.calls, 2)
            self.assertFalse(result["artistic_quality_independently_approved"])

    async def test_two_distinct_source_bound_wav_model_reasons_survive_second_export(self):
        # A genuine Brain needs its own first-cut listening observation when it
        # reviews the changed cut. The existing latest-only modality slot erases
        # the first reason after the second WAV arrives. This is in-process
        # transport/context proof, not semantic hearing or creative acceptance.
        first, second = wav_bytes(), wav_bytes().replace(b"\\x10\\x03", b"\\x14\\x03")
        first_export, second_export = "a" * 64, "b" * 64
        first_reason, second_reason = "FIRST-CUT-ACOUSTIC-OBSERVATION", "REVISED-CUT-ACOUSTIC-OBSERVATION"
        paths = {"/host/first.mp4": (first_export, first),
                 "/host/revised.mp4": (second_export, second)}

        class TwoExportSession(Session):
            async def call_tool(self, name, inputs):
                self.calls += 1
                export_id, raw = paths[inputs["path"]]
                if name == "zx7_verify_native_export":
                    return SimpleNamespace(is_error=False, content=[SimpleNamespace(
                        type="text", text=json.dumps({
                            "physical_export_verified": True,
                            "native_export_sha256": export_id,
                            "human_or_artistic_quality_approved": False}))])
                evidence = receipt(raw)
                evidence["export_sha256"] = export_id
                return SimpleNamespace(is_error=False, content=[
                    SimpleNamespace(type="text", text=json.dumps(evidence)),
                    SimpleNamespace(type="audio", mime_type="audio/wav",
                                    data=base64.b64encode(raw).decode())])

        class TwoExportBrain:
            supports_source_bound_wav_input = True
            allow_original_audio_upload = True
            settings = SimpleNamespace(model_id="in-process-two-export-fixture-NOT-neural")
            def __init__(self):
                self.step = 0
                self.final_context = None
            def decide(self, context):
                step = self.step
                self.step += 1
                if step in (0, 1, 3):
                    path = "/host/first.mp4" if step != 3 else "/host/revised.mp4"
                    tool = ("zx7_verify_native_export" if step == 0
                            else "zx7_observe_verified_export_audio")
                    return {"action": "invoke", "arguments": {"tool": tool,
                        "inputs": {"path": path}}, "reason": "model selects a real host read"}
                if step == 5:
                    self.final_context = context
                    return {"action": "finish", "arguments": {"summary": "Fixture complete"},
                            "reason": "check both model-conditioned source reviews"}
                raise AssertionError("Unexpected additional model decision")
            def decide_with_audio(self, context, sounds):
                step = self.step
                self.step += 1
                if step == 2:
                    self.first_sound = sounds
                    return {"action": "invoke", "arguments": {
                        "tool": "zx7_verify_native_export",
                        "inputs": {"path": "/host/revised.mp4"}}, "reason": first_reason}
                if step == 4:
                    self.second_sound = sounds
                    return {"action": "describe", "arguments": {
                        "tool": "zx7_observe_verified_export_audio"}, "reason": second_reason}
                raise AssertionError("Audio was delivered on the wrong turn")

        brain = TwoExportBrain()
        with tempfile.TemporaryDirectory() as root:
            journal = Path(root) / "private.jsonl"
            result = await NativeCreativeControl(
                TwoExportSession(first), brain, max_turns=6,
                receipt_path=journal).run("Review both versions of a native soundtrack")
            self.assertEqual(result["status"], "model_finished_unverified")
            self.assertEqual(brain.first_sound, [("audio/wav", first)])
            self.assertEqual(brain.second_sound, [("audio/wav", second)])
            self.assertEqual(brain.final_context[
                "historical_model_media_rationales"]["audio"]["reason"], second_reason)
            history = brain.final_context["historical_model_media_rationale_history"]
            self.assertEqual([entry["reason"] for entry in history],
                             [first_reason, second_reason])
            self.assertEqual([entry["export_sha256"] for entry in history],
                             [first_export, second_export])
            self.assertTrue(all(entry["host_verified_semantics"] is False
                                and entry["current_native_state_or_tool_authority"] is False
                                for entry in history))
            for secret in (first_reason, second_reason):
                self.assertNotIn(secret, journal.read_text())
                self.assertNotIn(secret, json.dumps(result))
            self.assertFalse(result["artistic_quality_independently_approved"])

    async def test_unknown_original_wav_adapter_requires_positive_transport_authority(self):
        """Standalone WAV must not reach an unknown or explicitly denied adapter."""
        audio = ("audio/wav", wav_bytes())
        valid_receipt = receipt(audio[1])
        requests = []

        class UnknownSoundBrain:
            supports_source_bound_wav_input = True
            def decide(self, context):
                raise AssertionError("There is no fallback to text inference")
            def decide_with_audio(self, context, sounds):
                requests.append(sounds)
                return {"action": "finish", "arguments": {"summary": "No right to hear"},
                        "reason": "Unsafe fixture"}

        for policy in ({}, {"allow_original_audio_upload": False}):
            with self.subTest(policy=policy):
                brain = UnknownSoundBrain()
                for key, value in policy.items():
                    setattr(brain, key, value)
                controller = NativeCreativeControl(Session(audio[1]), brain)
                controller._last_audio = [audio]
                controller._last_audio_evidence = valid_receipt
                with self.assertRaisesRegex(
                        NativeCreativeControlError, "Real audio requires"):
                    await controller._infer({"brief": "No implicit permission for original WAV"})
                self.assertEqual(controller._last_audio, [])
                self.assertEqual(requests, [])

    async def test_audio_reaches_next_model_turn_with_sha_bound_custody(self):
        audio=wav_bytes()
        model=ScriptedAudioModel()
        session=Session(audio)
        with tempfile.TemporaryDirectory() as root:
            p=Path(root)/"private.journal"
            result=await NativeCreativeControl(session,model,receipt_path=p,max_turns=4).run(
                "Review the scene's sound")
            self.assertEqual(result["status"],"model_finished_unverified")
            self.assertEqual(session.calls,2)
            ctx,received=model.audio_input
            self.assertEqual(received,[("audio/wav",audio)])
            self.assertEqual(ctx["audio_evidence"]["wav_sha256"],hashlib.sha256(audio).hexdigest())
            self.assertEqual(ctx["audio_evidence"]["requested_start_seconds"],1)
            self.assertEqual(ctx["audio_evidence"]["requested_duration_seconds"],1)
            self.assertFalse(ctx["audio_evidence"]["exact_original_audio_pts_proven"])
            serialized=p.read_text()
            self.assertNotIn(base64.b64encode(audio).decode()[:100],serialized)
            self.assertIn('"audio_sent_to_model_for_next_decision":true',serialized)
            self.assertIn('"independently_verified_export_sha256":"'+("a"*64)+'"',serialized)
            self.assertIn('"observed_export_sha256":"'+("a"*64)+'"',serialized)
            self.assertFalse(result["artistic_quality_independently_approved"])


    async def test_host_verified_audio_reaches_real_omni_adapter_without_extra_native_grants(self):
        """Native controller, actual source receipt and NVIDIA adapter use one grant path.

        A mocked credentialed HTTP opener proves the bytes and tool envelope
        without consuming credits or making any genuine semantic perception claim.
        """
        import os
        from studio_next.nvidia_model import NvidiaModelSettings
        from studio_next.nvidia_native_tool_model import (
            NvidiaOmniNativeToolCreativeModel, NVIDIA_OMNI_AUDIO_MODEL_ID,
            _provider_function, _META_FINISH,
        )
        audio = wav_bytes()
        commands = [
            (_provider_function("zx7_verify_native_export"), {
                "inputs": {"path": "/host/verified.mp4"},
                "reason": "Read the actual verified source first"}),
            (_provider_function("zx7_observe_verified_export_audio"), {
                "inputs": {"path": "/host/verified.mp4",
                           "start_seconds": 1, "duration_seconds": 1},
                "reason": "Hear only the verified export excerpt"}),
            (_META_FINISH, {
                "summary": "Mock transport proven, no subjective judgment",
                "reason": "This was a technical fixture only"}),
        ]
        captured = []
        class Opener:
            def open(self, request, timeout):
                body = json.loads(request.data)
                captured.append(body)
                function, args = commands[len(captured)-1]
                return io.BytesIO(json.dumps({"choices": [{
                    "finish_reason": "tool_calls",
                    "message": {"tool_calls": [{
                        "id": "fixture-call", "type": "function",
                        "function": {"name": function,
                                     "arguments": json.dumps(args)}}]}}],
                    "usage": {"prompt_tokens": 23, "completion_tokens": 7,
                              "total_tokens": 30}}).encode())
        model = NvidiaOmniNativeToolCreativeModel(
            NvidiaModelSettings(model_id=NVIDIA_OMNI_AUDIO_MODEL_ID,
                sampling={"chat_template_kwargs": {"enable_thinking": False}}),
            system_prompt="Use only existing native tools and independent sound evidence",
            allow_original_audio_upload=True)
        session = Session(audio)
        with tempfile.TemporaryDirectory() as root, patch.dict(
                os.environ, {"NVIDIA_API_KEY": "nvapi-" + "A" * 32}), patch(
                "studio_next.nvidia_model.build_opener", return_value=Opener()):
            journal = Path(root) / "private-native-journal.jsonl"
            result = await NativeCreativeControl(
                session, model, receipt_path=journal, max_turns=4,
                host_tool_access={
                    "zx7_verify_native_export": "read",
                    "zx7_observe_verified_export_audio": "read",
                }).run("Inspect the already verified sound source")
            self.assertEqual(result["status"], "model_finished_unverified")
            self.assertEqual(session.calls, 2)
            self.assertEqual(len(captured), 3)
            self.assertIsInstance(captured[0]["messages"][1]["content"], str)
            audio_parts = captured[2]["messages"][1]["content"]
            self.assertEqual([p["type"] for p in audio_parts],
                             ["text", "text", "audio_url"])
            sent = audio_parts[-1]["audio_url"]["url"]
            self.assertTrue(sent.startswith("data:audio/wav;base64,"))
            self.assertEqual(base64.b64decode(sent.split(",",1)[1]), audio)
            self.assertEqual(json.loads(audio_parts[1]["text"])[
                "original_wav_sha256"], hashlib.sha256(audio).hexdigest())
            self.assertNotIn(base64.b64encode(audio).decode()[:100],
                             journal.read_text())
            self.assertNotIn("nvapi-", journal.read_text())
            self.assertFalse(result["artistic_quality_independently_approved"])

    async def test_source_mismatch_rejected_before_model_listening(self):
        audio=wav_bytes()
        session=Session(audio)
        session.corrupt=True
        model=ScriptedAudioModel()
        with self.assertRaisesRegex(NativeCreativeControlError,"verified source"):
            await NativeCreativeControl(session,model,max_turns=3).run("Listen")
        self.assertIsNone(model.audio_input)

    async def test_invalid_timed_receipt_fails_before_model_audio_turn(self):
        audio=wav_bytes()
        session=Session(audio)
        session.corrupt_timing=True
        model=ScriptedAudioModel()
        with self.assertRaisesRegex(NativeCreativeControlError,"timed excerpt provenance"):
            await NativeCreativeControl(session,model,max_turns=3).run("Listen")
        self.assertIsNone(model.audio_input)

    async def test_missing_audio_capability_fails_closed(self):
        audio=wav_bytes()
        session=Session(audio)
        model=ScriptedAudioModel()
        model.decide_with_audio=None
        with self.assertRaisesRegex(NativeCreativeControlError,"audio-capable"):
            await NativeCreativeControl(session,model,max_turns=3).run("Listen")
        self.assertIsNone(model.audio_input)


if __name__=="__main__":
    unittest.main()
