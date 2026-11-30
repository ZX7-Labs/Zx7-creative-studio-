"""Regression for the physical G1 silent first cut in run #46347371820.

This tests mechanical admission only, not neural creativity or semantic hearing.
"""
import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from studio_next.native_creative_control import (
    NativeCreativeControl, _native_source_audio_preexport_state,
)
from studio_next.native_render_evidence import (
    AUDIO_ENVELOPE, REVIEWED_AV_PAIR, REVIEWED_RENDER_PAIR, TIMED_FRAMES,
)


def timeline(*, audio=True, mute=False, enabled=True):
    tracks = [{"id": "video-1", "type": "video", "muted": False},
              {"id": "audio-1", "type": "audio", "muted": mute}]
    clips = [{"id": "clip-video", "type": "video", "assetId": "asset-video",
              "trackId": "video-1", "enabled": True,
              "startTime": 0, "duration": 6}]
    if audio:
        clips.append({"id": "clip-audio", "type": "audio", "assetId": "asset-wav",
                      "trackId": "audio-1", "enabled": enabled,
                      "startTime": 0, "duration": 6})
    return {"id": "timeline-native", "clipLimitApplied": False,
            "tracks": tracks, "clips": clips}


class SourceAudioPreexportTests(unittest.TestCase):
    def state(self, receipt, timeline_id="timeline-native"):
        return _native_source_audio_preexport_state(
            [json.dumps(receipt)], active_timeline_id=timeline_id)

    def test_real_failure_imported_wav_without_audio_timeline_clip(self):
        self.assertEqual(self.state(timeline(audio=False)), "missing")

    def test_valid_native_audio_clip_is_only_mechanical_presence(self):
        self.assertEqual(self.state(timeline()), "present")

    def test_muted_or_disabled_track_cannot_pass_as_active_audio(self):
        self.assertEqual(self.state(timeline(mute=True)), "missing")
        self.assertEqual(self.state(timeline(enabled=False)), "missing")

    def test_partial_stale_or_forged_native_state_is_not_empty_evidence(self):
        for broken in (
            {**timeline(audio=False), "clipLimitApplied": True},
            {**timeline(audio=False), "id": "another-timeline"},
            {**timeline(audio=False), "tracks": []},
            {**timeline(audio=False), "clips": "incomplete"},
            {**timeline(), "clips": [
                {**timeline()["clips"][1], "assetId": None}]},
        ):
            self.assertEqual(self.state(broken), "unconfirmed")
        self.assertEqual(self.state(timeline(), "different-project-timeline"),
                         "unconfirmed")


class SourceAudioAdmissionIntegrationTests(unittest.IsolatedAsyncioTestCase):
    async def test_missing_audio_blocks_real_export_without_host_authored_edit(self):
        from studio_next.test_native_creative_control import (
            FakeSession, ScriptedModel, decision,
        )

        session = FakeSession()
        names = ("get_project", "save_project", "export_timeline",
                 "zx7_observe_verified_export_audio_timeline",
                 "update_text_clip")
        for name in names:
            session.tools.append(SimpleNamespace(
                name=name, description=name,
                input_schema={"type": "object", "properties": {
                    "previewOnly": {"type": "boolean"}}}))
        session.tools[0].input_schema["properties"]["limit"] = {"type": "integer"}

        async def native_call(name, args):
            session.calls.append((name, args))
            if name == "get_project":
                value = {"mcp": {"hasProject": True},
                         "project": {"currentTimelineId": "timeline-native",
                                     "assetCount": 2},
                         "currentTimeline": {"id": "timeline-native", "clipCount": 1},
                         "assetCount": 2}
            elif name == "get_timeline":
                value = timeline(audio=False)
            elif name == "export_timeline":
                raise AssertionError("Silent export must not dispatch")
            else:
                value = {"success": True, "editable": True}
            return SimpleNamespace(is_error=False, content=[
                SimpleNamespace(type="text", text=json.dumps(value))])
        session.call_tool = native_call
        writes = {"save_project", "export_timeline", "update_text_clip"}
        grants = {spec.name: "write" if spec.name in writes else "read"
                  for spec in session.tools}
        model = ScriptedModel([decision(
            "invoke", tool="export_timeline", inputs={"previewOnly": False})])
        control = NativeCreativeControl(
            session, model, max_turns=1, host_tool_access=grants,
            required_evidence=(REVIEWED_RENDER_PAIR, REVIEWED_AV_PAIR),
            host_content_revision_tools=("update_text_clip",),
            host_capture_render_project=lambda *_: ("a"*64, "b"*64, "c"*64))
        with patch.object(NativeCreativeControl,
                          "_source_bound_render_save_current", return_value=True):
            result = await control.run("Deliver source-backed audible native video")
        self.assertFalse(any(name == "export_timeline" for name, _ in session.calls))
        self.assertTrue(any(event.get("validation_keyword") ==
                            "native_export_source_audio_missing"
                            for event in result["events"]))
        self.assertTrue(result["events"][-1].get("no_native_dispatch"))
