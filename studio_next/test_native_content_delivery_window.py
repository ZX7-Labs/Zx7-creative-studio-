"""Source-bound owner-delivery coverage for an actual model-selected content write.

No hosted provider, synthetic creative preference, renderer mock acceptance,
or automatic edit. The native editor must still independently guard writes.
"""
import json
from pathlib import Path
import tempfile
import unittest
from types import SimpleNamespace

from studio_next.body_editor_policy import EditorConfig, OwnerExportOffer
from studio_next.native_render_evidence import AUDIO_ENVELOPE, REVIEWED_AV_PAIR, TIMED_FRAMES
from studio_next.native_creative_control import (
    NativeCreativeControl, _content_outside_owner_delivery_window,
)
from studio_next.test_native_creative_control import ScriptedModel, decision


class OwnerNativeContentWindowTests(unittest.IsolatedAsyncioTestCase):
    @staticmethod
    def offer(root, *, profile=True):
        for folder in ("projects", "staging", "outputs"):
            (root / folder).mkdir(exist_ok=True)
        grants = {
            "get_project": "read", "get_timeline": "read",
            "add_text_clip": "write", "save_project": "write",
            "export_timeline": "write", "check_export_readiness": "read",
            TIMED_FRAMES: "read", AUDIO_ENVELOPE: "read",
        }
        config = EditorConfig(
            "http://127.0.0.1:19790/mcp",
            root / "projects", root / "staging", root / "outputs",
            grants, frozenset({"read", "write"}),
            required_export_delivery=(
                {"width": 640, "height": 360, "fps": 24,
                 "max_duration": 6, "video_codec": "h264"}
                if profile else None))
        return OwnerExportOffer(config), grants

    def test_owner_limit_is_typed_and_absence_is_not_invented(self):
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            offer, _ = self.offer(root)
            self.assertEqual(offer.visible_delivery_window, (0, 6))
            other, _ = self.offer(root, profile=False)
            self.assertIsNone(other.visible_delivery_window)

    def test_outside_deliverable_is_finite_typed_and_never_auto_adjusted(self):
        end = (0, 6)
        self.assertTrue(_content_outside_owner_delivery_window(
            {"startSeconds": 6, "durationSeconds": 6}, end))
        self.assertTrue(_content_outside_owner_delivery_window(
            {"startSeconds": 8, "durationSeconds": 1}, end))
        for choice in (
            {"startSeconds": 5.5, "durationSeconds": 2},
            {"startSeconds": 4, "durationSeconds": 2},
            {"startSeconds": 0, "durationSeconds": 6},
            {"durationSeconds": 6},
            {"startSeconds": "6", "durationSeconds": 2},
            {"startSeconds": True, "durationSeconds": 2},
            {"startSeconds": float("nan"), "durationSeconds": 2},
            {"startSeconds": 6, "durationSeconds": 6, "previewOnly": True},
        ):
            with self.subTest(choice=choice):
                self.assertFalse(_content_outside_owner_delivery_window(
                    choice, end))
        self.assertFalse(_content_outside_owner_delivery_window(
            {"startSeconds": 6, "durationSeconds": 6}, None))

    async def test_model_receives_real_window_refusal_and_must_choose_visible_edit(self):
        with tempfile.TemporaryDirectory() as raw:
            offer, grants = self.offer(Path(raw))

            class Editor:
                def __init__(self):
                    self.calls = []
                    self.tools = [
                        SimpleNamespace(name=name, description=name, input_schema=schema)
                        for name, schema in (
                            ("get_project", {"type": "object", "properties": {}}),
                            ("get_timeline", {"type": "object", "properties": {
                                "includeClips": {"type": "boolean"}}}),
                            ("add_text_clip", {"type": "object", "properties": {
                                "startSeconds": {"type": "number"},
                                "durationSeconds": {"type": "number"},
                                "text": {"type": "string"},
                                "previewOnly": {"type": "boolean"}}}),
                            ("save_project", {"type": "object", "properties": {
                                "previewOnly": {"type": "boolean"}}}),
                            ("check_export_readiness", {"type": "object", "properties": {
                                "target": {"type": "string"},
                                "resolution": {"type": "string"}}}),
                            ("export_timeline", {"type": "object", "properties": {
                                "outputPath": {"type": "string"},
                                "previewOnly": {"type": "boolean"}}}),
                            (TIMED_FRAMES, {"type": "object", "properties": {}}),
                            (AUDIO_ENVELOPE, {"type": "object", "properties": {}}),
                        )
                    ]

                async def list_tools(self):
                    return SimpleNamespace(tools=self.tools)

                async def call_tool(self, name, arguments):
                    self.calls.append((name, arguments))
                    result = ({
                        "mcp": {"hasProject": True},
                        "project": {"currentTimelineId": "real-timeline"},
                        "currentTimeline": {"id": "real-timeline", "clipCount": 2},
                    } if name == "get_project" else {
                        "success": True, "native_tool": name, "editable": True,
                    })
                    return SimpleNamespace(
                        is_error=False, content=[
                            SimpleNamespace(type="text", text=json.dumps(result))])

            native = Editor()
            first = {"startSeconds": 6, "durationSeconds": 6,
                     "text": "Synthetic source visual", "previewOnly": False}
            corrected = {**first, "startSeconds": 4}
            model = ScriptedModel([
                decision("invoke", tool="add_text_clip", inputs=first),
                decision("invoke", tool="add_text_clip", inputs=corrected),
            ])
            model.requires_native_function_contracts = True
            result = await NativeCreativeControl(
                native, model, max_turns=2, catalog_mode="indexed",
                host_tool_access=grants,
                required_evidence=(REVIEWED_AV_PAIR,),
                host_content_revision_tools=("add_text_clip",),
                host_capture_render_project=lambda *_: ("a"*64, "b"*64, "c"*64),
                host_owner_delivery_offer=offer,
            ).run("Source-backed synthetic A/V review")
            dispatched = [arguments for name, arguments in native.calls
                          if name == "add_text_clip"]
            self.assertEqual(dispatched, [corrected])
            self.assertIn("last_rejected_native_action_feedback", model.observed[1])
            self.assertEqual(model.observed[0][
                "host_owner_visible_export_window"]["end_seconds"], 6)
            rejection = model.observed[1]["last_rejected_native_action_feedback"]
            self.assertEqual(rejection["validation_keyword"],
                             "native_content_outside_owner_delivery_window")
            self.assertTrue(rejection["no_native_dispatch"])
            self.assertTrue(rejection["model_must_choose_visible_placement"])
            self.assertEqual(rejection["owner_delivery_window"], {
                "start_seconds": 0, "end_seconds": 6,
            })
            events = [e for e in result["events"]
                      if e.get("validation_keyword") ==
                      "native_content_outside_owner_delivery_window"]
            self.assertEqual(len(events), 1)
            self.assertTrue(events[0]["no_native_dispatch"])


if __name__ == "__main__":
    unittest.main()
