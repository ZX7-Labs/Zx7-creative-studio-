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
                 TIMED_FRAMES, AUDIO_ENVELOPE)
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

    async def test_indexed_audio_preflight_refusal_exposes_real_recovery_reads(self):
        """A rejected silent export must not require another blind tool search.

        Both absent and unconfirmed sound are actionable READ observations,
        not host permission to insert a clip or pretend the film is audible.
        """
        from studio_next.test_native_creative_control import (
            FakeSession, ScriptedModel, decision,
        )
        for complete in (True, False):
            with self.subTest(complete=complete):
                session = FakeSession()
                session.tools[0].input_schema["properties"]["limit"] = {
                    "type": "integer"}
                session.tools.extend(SimpleNamespace(
                    name=name, description=name,
                    input_schema={"type": "object", "properties": {
                        "previewOnly": {"type": "boolean"},
                        "limit": {"type": "integer"}}})
                    for name in ("get_project", "get_assets", "save_project",
                                 "export_timeline", TIMED_FRAMES, AUDIO_ENVELOPE))
                async def native_call(name, inputs):
                    session.calls.append((name, inputs))
                    if name == "get_project":
                        value = {"mcp": {"hasProject": True},
                                 "project": {"currentTimelineId": "timeline-native",
                                             "assetCount": 2},
                                 "currentTimeline": {"id": "timeline-native",
                                                     "clipCount": 1},
                                 "assetCount": 2}
                    elif name == "get_timeline":
                        value = {**timeline(audio=False),
                                 "clipLimitApplied": not complete}
                    elif name == "export_timeline":
                        raise AssertionError("Unproven sound cannot dispatch export")
                    else:
                        value = {"success": True}
                    return SimpleNamespace(is_error=False, content=[
                        SimpleNamespace(type="text", text=json.dumps(value))])
                session.call_tool = native_call
                write_names = {"update_text_clip", "save_project", "export_timeline"}
                grants = {item.name: (
                    "write" if item.name in write_names else "read")
                    for item in session.tools}
                model = ScriptedModel([
                    decision("invoke", tool="export_timeline",
                             inputs={"previewOnly": False}),
                    decision("search", query="inspect audio source"),
                ])
                control = NativeCreativeControl(
                    session, model, max_turns=2, catalog_mode="indexed",
                    host_tool_access=grants, host_pre_dispatch_rejections=True,
                    required_evidence=(REVIEWED_RENDER_PAIR, REVIEWED_AV_PAIR),
                    host_content_revision_tools=("update_text_clip",),
                    host_capture_render_project=lambda *_: (
                        "a"*64, "b"*64, "c"*64))
                # Exact native export is already discovered in this fixture;
                # isolate the post-refusal indexed recovery and grants.
                control._selectable_tools = ["export_timeline"]
                with patch.object(NativeCreativeControl,
                                  "_source_bound_render_save_current",
                                  return_value=True):
                    result = await control.run("No silent native export")
                self.assertEqual(len(model.observed), 2)
                recovery = model.observed[1]
                expected = ("native_export_source_audio_missing" if complete
                            else "native_export_source_audio_unconfirmed")
                self.assertEqual(recovery["last_rejected_native_action_feedback"][
                    "validation_keyword"], expected)
                for name in ("get_project", "get_timeline", "get_assets"):
                    self.assertIn(name, recovery["selectable_native_tools"])
                self.assertFalse(any(name == "export_timeline"
                                     for name, _ in session.calls))
                self.assertFalse(any(event.get("host_application_write_acknowledged")
                                     for event in result["events"]))

    async def test_post_write_host_read_does_not_displace_model_source_epoch(self):
        """After an actual import ACK, an explicit model project read is offered.

        Native identity fencing remains in the gateway; host reconciliation
        cannot forge that Brain-selected observation or choose another edit.
        """
        from studio_next.test_native_creative_control import (
            FakeSession, ScriptedModel, decision,
        )
        session = FakeSession()
        session.tools.extend(SimpleNamespace(
            name=name, description=name,
            input_schema={"type": "object", "properties": {
                "path": {"type": "string"},
                "previewOnly": {"type": "boolean"},
                "limit": {"type": "integer"}}})
            for name in ("get_project", "get_assets", "import_asset_from_path",
                         "save_project", "export_timeline",
                         TIMED_FRAMES, AUDIO_ENVELOPE))
        session.tools[0].input_schema["properties"]["limit"] = {"type": "integer"}
        asset_count = 2
        async def native_call(name, inputs):
            nonlocal asset_count
            session.calls.append((name, inputs))
            if name == "get_project":
                value = {"mcp": {"hasProject": True},
                         "project": {"currentTimelineId": "timeline-native",
                                     "assetCount": asset_count},
                         "currentTimeline": {"id": "timeline-native",
                                             "clipCount": 0},
                         "assetCount": asset_count}
            elif name == "import_asset_from_path":
                asset_count += 1
                value = {"success": True, "result": {
                    "previewOnly": False, "asset": {"id": "imported-audio"}}}
            else:
                value = {"success": True}
            return SimpleNamespace(is_error=False, content=[
                SimpleNamespace(type="text", text=json.dumps(value))])
        session.call_tool = native_call
        writes = {"update_text_clip", "save_project",
                  "export_timeline", "import_asset_from_path"}
        grants = {item.name: "write" if item.name in writes else "read"
                  for item in session.tools}
        model = ScriptedModel([
            decision("invoke", tool="import_asset_from_path", inputs={
                "path": "/owned/original.wav", "previewOnly": False}),
            decision("invoke", tool="get_project", inputs={}),
            decision("search", query="real editable audio"),
        ])
        control = NativeCreativeControl(
            session, model, max_turns=3, catalog_mode="indexed",
            host_tool_access=grants, host_pre_dispatch_rejections=True,
            required_evidence=(REVIEWED_RENDER_PAIR, REVIEWED_AV_PAIR),
            host_content_revision_tools=("update_text_clip",),
            host_capture_render_project=lambda *_: (
                "a"*64, "b"*64, "c"*64))
        # The real import was discovered before this isolated sequence.
        control._selectable_tools = ["import_asset_from_path"]
        result = await control.run("Import a source without guessing its identity")
        self.assertEqual(asset_count, 3)
        self.assertEqual(sum(name == "import_asset_from_path"
                             for name, _ in session.calls), 1)
        self.assertIs(model.observed[1][
            "post_write_native_project_read_available"], True)
        self.assertIn("get_project", model.observed[1]["selectable_native_tools"])
        self.assertIs(model.observed[1][
            "host_reconciliation_is_not_a_model_observation"], True)
        self.assertNotIn("post_write_native_project_read_available",
                         model.observed[2])
        self.assertNotIn("get_project", model.observed[2][
            "selectable_native_tools"])
        self.assertTrue(any(event.get("tool") == "get_project" and
                            event.get("kind") == "native_tool_result"
                            for event in result["events"]))

