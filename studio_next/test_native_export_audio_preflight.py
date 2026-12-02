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
    def state(self, receipt, timeline_id="timeline-native", export_inputs=None):
        return _native_source_audio_preexport_state(
            [json.dumps(receipt)], active_timeline_id=timeline_id,
            export_inputs=export_inputs)

    def test_real_failure_imported_wav_without_audio_timeline_clip(self):
        self.assertEqual(self.state(timeline(audio=False)), "missing")

    def test_valid_native_audio_clip_is_only_mechanical_presence(self):
        self.assertEqual(self.state(timeline()), "present")

    def test_muted_or_disabled_track_cannot_pass_as_active_audio(self):
        self.assertEqual(self.state(timeline(mute=True)), "missing")
        self.assertEqual(self.state(timeline(enabled=False)), "missing")

    def test_custom_export_window_requires_audio_that_can_physically_overlap(self):
        # Source WAV can be imported and on the timeline yet the selected
        # deliverable is still silent. No host-selected range or insert.
        far_audio = timeline()
        far_audio["clips"][1]["startTime"] = 9
        bounded = {"range": "custom", "startSeconds": 0, "endSeconds": 6}
        self.assertEqual(self.state(far_audio, export_inputs=bounded), "outside_export_window")
        self.assertEqual(self.state(far_audio), "present")
        far_audio["clips"][1]["startTime"] = 5.5
        self.assertEqual(self.state(far_audio, export_inputs=bounded), "present")
        far_audio["clips"][1]["startTime"] = 6
        self.assertEqual(self.state(far_audio, export_inputs=bounded), "outside_export_window")

    def test_custom_export_window_malformed_or_unsupported_is_unconfirmed(self):
        for options in (
            {"range": "custom"},
            {"range": "custom", "startSeconds": 0, "endSeconds": 0},
            {"range": "custom", "startSeconds": 6, "endSeconds": 2},
            {"range": "custom", "startSeconds": "0", "endSeconds": 6},
            {"range": "custom", "startSeconds": 0, "endSeconds": float("nan")},
            {"range": "workarea"},
        ):
            self.assertEqual(self.state(timeline(), export_inputs=options),
                             "unconfirmed")

    def test_explicitly_disabled_audio_export_cannot_pass_valid_native_wav(self):
        self.assertEqual(self.state(
            timeline(), export_inputs={"includeAudio": False, "range": "full"}),
            "delivery_audio_disabled")
        self.assertEqual(self.state(
            timeline(), export_inputs={"includeAudio": True, "range": "full"}),
            "present")
        # Malformed producer flags cannot establish source delivery proof.
        self.assertEqual(self.state(
            timeline(), export_inputs={"includeAudio": "false"}),
            "unconfirmed")

    def test_pinned_native_mixer_can_silence_present_original_wav(self):
        """Physical G1 source presence must respect Velorn audio track solo
        and mixer volume, never instruct a model to export a silent original.
        The Brain, not the host, decides whether to unmute, re-edit or revise.
        """
        a = timeline()
        a["tracks"][1]["volume"] = 0
        self.assertEqual(self.state(a), "mixer_silenced")

        a = timeline()
        a["tracks"][1]["visible"] = False
        self.assertEqual(self.state(a), "mixer_silenced")

        a = timeline()
        a["masterAudio"] = {"volume": 0}
        self.assertEqual(self.state(a), "mixer_silenced")

        a = timeline()
        a["tracks"].append({"id": "audio-solo-empty", "type": "audio",
                             "solo": True, "muted": False, "volume": 1})
        self.assertEqual(self.state(a), "mixer_silenced")

        # Solo on the actual WAV track leaves it eligible; video-only solo
        # affects picture, not the pinned audio mixer.
        a["tracks"][1]["solo"] = True
        self.assertEqual(self.state(a), "present")
        a["tracks"][1]["solo"] = False
        a["tracks"][2]["solo"] = False
        a["tracks"][0]["solo"] = True
        self.assertEqual(self.state(a), "present")

    def test_invalid_native_mixer_values_cannot_authorize_source_audio(self):
        for bad in (float("nan"), float("inf"), -1, "0", False):
            a = timeline()
            a["tracks"][1]["volume"] = bad
            self.assertEqual(self.state(a), "unconfirmed")
        for bad in ("true", 1, None):
            a = timeline()
            a["tracks"][1]["solo"] = bad
            self.assertEqual(self.state(a), "unconfirmed")
        for bad in (float("nan"), "0", False):
            a = timeline()
            a["masterAudio"] = {"volume": bad}
            self.assertEqual(self.state(a), "unconfirmed")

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

    async def test_saved_silent_timeline_offers_audio_recovery_before_export(self):
        from studio_next.test_native_creative_control import FakeSession, ScriptedModel, decision

        for has_audio in (False, True):
            with self.subTest(has_audio=has_audio):
                session = FakeSession()
                session.tools[0].input_schema["properties"]["limit"] = {"type": "integer"}
                session.tools.extend(SimpleNamespace(
                    name=name, description=name, input_schema={"type": "object", "properties": {}})
                    for name in ("get_project", "get_assets", "save_project", "export_timeline",
                                 "add_asset_to_timeline", TIMED_FRAMES, AUDIO_ENVELOPE))

                async def native_call(name, inputs):
                    session.calls.append((name, inputs))
                    if name == "get_project":
                        value = {"mcp": {"hasProject": True},
                                 "project": {"currentTimelineId": "timeline-native", "assetCount": 2},
                                 "currentTimeline": {"id": "timeline-native", "clipCount": 1}}
                    elif name == "get_timeline":
                        value = timeline(audio=has_audio)
                    else:
                        raise AssertionError("A model search cannot dispatch a native mutation")
                    return SimpleNamespace(is_error=False, content=[
                        SimpleNamespace(type="text", text=json.dumps(value))])

                session.call_tool = native_call
                model = ScriptedModel([decision("search", query="audio")])
                writes = {"save_project", "export_timeline", "add_asset_to_timeline"}
                grants = {s.name: ("write" if s.name in writes else "read") for s in session.tools}
                control = NativeCreativeControl(
                    session, model, max_turns=1, catalog_mode="indexed", host_tool_access=grants,
                    host_pre_dispatch_rejections=True,
                    required_evidence=(REVIEWED_RENDER_PAIR, REVIEWED_AV_PAIR),
                    host_content_revision_tools=("add_asset_to_timeline",),
                    host_capture_render_project=lambda *_: ("a"*64, "b"*64, "c"*64))
                control._explicit_render_save_identity = ("project", "timeline-native")
                control.events.append({"kind": "native_tool_result", "tool": "save_project",
                                       "host_application_write_acknowledged": True})
                control._selectable_tools = ["export_timeline"]
                await control.run("Deliver audible native A/V")
                seen = model.observed[0]
                self.assertEqual(seen["host_saved_timeline_audio_state"],
                                 "present" if has_audio else "missing")
                self.assertEqual("export_timeline" in seen["selectable_native_tools"], has_audio)
                if not has_audio:
                    self.assertIn("add_asset_to_timeline", seen["selectable_native_tools"])
                    self.assertIn("get_timeline", seen["selectable_native_tools"])

    async def test_silent_mixer_blocks_actual_export_and_keeps_brain_control(self):
        """Host only refuses the export; no model-selected mix setting is changed."""
        from studio_next.test_native_creative_control import (
            FakeSession, ScriptedModel, decision,
        )
        session = FakeSession()
        session.tools[0].input_schema["properties"]["limit"] = {"type": "integer"}
        for name in ("get_project", "get_assets", "save_project",
                     "export_timeline", "update_track", TIMED_FRAMES, AUDIO_ENVELOPE):
            session.tools.append(SimpleNamespace(
                name=name, description=name,
                input_schema={"type": "object", "properties": {
                    "previewOnly": {"type": "boolean"},
                    "limit": {"type": "integer"}}}))
        async def native_call(name, inputs):
            session.calls.append((name, inputs))
            if name == "get_project":
                value = {"mcp": {"hasProject": True},
                         "project": {"currentTimelineId": "timeline-native",
                                     "assetCount": 2},
                         "currentTimeline": {"id": "timeline-native", "clipCount": 2},
                         "assetCount": 2}
            elif name == "get_timeline":
                value = timeline(audio=True)
                value["tracks"][1]["volume"] = 0
                value["masterAudio"] = {"volume": 100}
            elif name in ("export_timeline", "update_track"):
                raise AssertionError("Host must not export silence or change model-owned mixer")
            else:
                value = {"success": True}
            return SimpleNamespace(is_error=False, content=[
                SimpleNamespace(type="text", text=json.dumps(value))])
        session.call_tool = native_call
        grants = {spec.name: (
            "write" if spec.name in {"export_timeline", "save_project", "update_track"}
            else "read") for spec in session.tools}
        model = ScriptedModel([
            decision("invoke", tool="export_timeline", inputs={"previewOnly": False}),
            decision("search", query="native audio track mixer control"),
        ])
        control = NativeCreativeControl(
            session, model, max_turns=2, catalog_mode="indexed",
            host_tool_access=grants, host_pre_dispatch_rejections=True,
            required_evidence=(REVIEWED_RENDER_PAIR, REVIEWED_AV_PAIR),
            host_content_revision_tools=("update_track",),
            host_capture_render_project=lambda *_: ("a"*64, "b"*64, "c"*64))
        control._selectable_tools = ["export_timeline"]
        with patch.object(NativeCreativeControl,
                          "_source_bound_render_save_current", return_value=True):
            result = await control.run("Preserve original WAV and deliver sound")
        denial = next(event for event in result["events"]
                      if event.get("validation_keyword") ==
                      "native_export_source_audio_mixer_silenced")
        self.assertTrue(denial["no_native_dispatch"])
        self.assertFalse(any(name in ("export_timeline", "update_track")
                             for name, _ in session.calls))
        recovery = model.observed[1]
        feedback = recovery["last_rejected_native_action_feedback"]
        self.assertEqual(feedback["native_source_audio_timeline_state"],
                         "mixer_silenced")
        self.assertTrue(feedback["model_can_choose_granted_mixer_edit"])
        self.assertFalse(feedback["model_must_choose_audio_placement_and_save"])
        self.assertIn("get_timeline", recovery["selectable_native_tools"])
        self.assertFalse(any(e.get("host_application_write_acknowledged")
                             for e in result["events"]))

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


    async def test_provider_native_asset_placement_receives_live_audio_track_contract(self):
        """Provider-native indexed Brain selects source audio on installed track.

        Track IDs and asset type are only source-attested READs, never
        invented placement or semantic verification. Invalid IDs do not
        dispatch a native writer.
        """
        from studio_next.test_native_creative_control import (
            FakeSession, ScriptedModel, decision,
        )
        session = FakeSession()
        placement = "add_asset_to_timeline"
        session.tools = [
            SimpleNamespace(name="get_project", description="Source project",
                input_schema={"type": "object", "properties": {}}),
            SimpleNamespace(name="get_timeline", description="Native tracks",
                input_schema={"type": "object", "properties": {
                    "includeClips": {"type": "boolean"}}}),
            SimpleNamespace(name="get_assets", description="Imported sources",
                input_schema={"type": "object", "properties": {
                    "limit": {"type": "integer"}}}),
            SimpleNamespace(name=placement, description="Native asset placement",
                input_schema={"type": "object", "properties": {
                    "assetId": {"type": "string"},
                    "trackId": {"type": "string"},
                    "previewOnly": {"type": "boolean"}}}),
        ]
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
                value = timeline(audio=False)
            elif name == "get_assets":
                value = {"count": 2, "limitApplied": False,
                         "assets": [
                             {"id": "asset-video", "type": "video",
                              "name": "original-neutral-gradient.mp4"},
                             {"id": "asset-wav", "type": "audio",
                              "name": "original-synthetic-sound.wav"}]}
            elif name == placement:
                self.assertEqual(inputs["assetId"], "asset-wav")
                self.assertEqual(inputs["trackId"], "audio-1")
                value = {"success": True, "result": {
                    "previewOnly": False, "clip": {"id": "placed-audio"}}}
            else:
                raise AssertionError("Unrecognized native tool")
            return SimpleNamespace(is_error=False, content=[
                SimpleNamespace(type="text", text=json.dumps(value))])
        session.call_tool = native_call
        model = ScriptedModel([
            decision("invoke", tool="get_project", inputs={}),
            decision("invoke", tool=placement, inputs={
                "assetId": "asset-wav", "trackId": "invented-audio-track",
                "previewOnly": False}),
            decision("invoke", tool=placement, inputs={
                "assetId": "asset-wav", "trackId": "audio-1",
                "previewOnly": False}),
            decision("finish", summary="Technical fixture, not creative approval"),
        ])
        model.requires_native_function_contracts = True
        grants = {"get_project": "read", "get_timeline": "read",
                  "get_assets": "read", placement: "write"}
        control = NativeCreativeControl(
            session, model, max_turns=4, catalog_mode="indexed",
            host_tool_access=grants,
            host_verified_top_level_preview_tools=(placement,))
        # Exact real granted tools are already discovered for this focused
        # integration test; no synthetic catalog authorizes a native write.
        control._selectable_tools = ["get_project", placement]
        outcome = await control.run("Place original WAV on a real audio track")
        observed = model.observed[1]
        self.assertEqual([item["id"] for item in
                          observed["native_placement_tracks"]["tracks"]],
                         ["video-1", "audio-1"])
        self.assertEqual([item["type"] for item in
                          observed["native_placement_assets"]["assets"]],
                         ["video", "audio"])
        native_spec = next(item for item in observed["host_native_tool_contracts"]
                           if item["name"] == placement)
        self.assertEqual(native_spec["input_schema"]["properties"]["trackId"]["enum"],
                         ["", "video-1", "audio-1"])
        self.assertEqual([name for name, _ in session.calls].count(placement), 1)
        self.assertEqual(next(e for e in outcome["events"]
                              if e.get("kind") == "model_action_rejected")[
                              "validation_keyword"], "enum")
        self.assertEqual(outcome["status"], "model_finished_unverified")

    async def test_custom_export_cannot_pass_audio_outside_selected_delivery_window(self):
        """Native source has an audio clip, but the model-selected MP4 range has none."""
        from studio_next.test_native_creative_control import (
            FakeSession, ScriptedModel, decision,
        )
        session = FakeSession()
        for name in ("get_project", "save_project", "export_timeline",
                     TIMED_FRAMES, AUDIO_ENVELOPE):
            session.tools.append(SimpleNamespace(
                name=name, description=name,
                input_schema={"type": "object", "properties": {
                    "previewOnly": {"type": "boolean"},
                    "range": {"type": "string"},
                    "startSeconds": {"type": "number"},
                    "endSeconds": {"type": "number"}}}))
        session.tools[0].input_schema["properties"]["limit"] = {"type": "integer"}
        async def native_call(name, inputs):
            session.calls.append((name, inputs))
            if name == "get_project":
                value = {"mcp": {"hasProject": True},
                         "project": {"currentTimelineId": "timeline-native",
                                     "assetCount": 2},
                         "currentTimeline": {"id": "timeline-native",
                                             "clipCount": 2}, "assetCount": 2}
            elif name == "get_timeline":
                value = timeline(audio=True)
                value["clips"][1]["startTime"] = 10
            elif name == "export_timeline":
                raise AssertionError("Out-of-window audio cannot authorize silent export")
            else:
                value = {"success": True}
            return SimpleNamespace(is_error=False, content=[
                SimpleNamespace(type="text", text=json.dumps(value))])
        session.call_tool = native_call
        writes = {"save_project", "export_timeline", "update_text_clip"}
        grants = {entry.name: ("write" if entry.name in writes else "read")
                  for entry in session.tools}
        model = ScriptedModel([decision("invoke", tool="export_timeline",
            inputs={"previewOnly": False, "range": "custom",
                    "startSeconds": 0, "endSeconds": 6})])
        control = NativeCreativeControl(
            session, model, max_turns=1, host_tool_access=grants,
            required_evidence=(REVIEWED_RENDER_PAIR, REVIEWED_AV_PAIR),
            host_content_revision_tools=("update_text_clip",),
            host_capture_render_project=lambda *_: ("a"*64, "b"*64, "c"*64))
        with patch.object(NativeCreativeControl,
                          "_source_bound_render_save_current", return_value=True):
            result = await control.run("Export selected six-second picture with sound")
        self.assertFalse(any(name == "export_timeline" for name, _ in session.calls))
        self.assertTrue(any(e.get("validation_keyword") ==
                            "native_export_source_audio_outside_export_window"
                            for e in result["events"]))
        feedback = control._last_preflight_feedback
        self.assertIs(feedback["model_can_choose_range_or_audio_edit"], True)
        self.assertIs(feedback["model_must_choose_audio_placement_and_save"], False)

    async def test_strict_export_fails_closed_without_source_timeline_read_grant_or_schema(self):
        """Unknown current sound can never become permission for an MP4 write."""
        from studio_next.test_native_creative_control import (
            FakeSession, ScriptedModel, decision,
        )
        for missing_grant in (True, False):
            with self.subTest(missing_grant=missing_grant):
                session = FakeSession()
                session.tools.extend(SimpleNamespace(
                    name=name, description=name,
                    input_schema={"type": "object", "properties": {
                        "previewOnly": {"type": "boolean"}}})
                    for name in ("get_project", "save_project", "export_timeline",
                                 TIMED_FRAMES, AUDIO_ENVELOPE))
                session.tools[0].input_schema["properties"]["limit"] = {
                    "type": "integer"}
                if not missing_grant:
                    session.tools[0].input_schema["properties"]["includeClips"] = {
                        "type": "string"}
                async def native_call(name, inputs):
                    session.calls.append((name, inputs))
                    if name == "get_project":
                        value = {"mcp": {"hasProject": True},
                                 "project": {"currentTimelineId": "timeline-native",
                                             "assetCount": 2},
                                 "currentTimeline": {"id": "timeline-native",
                                                     "clipCount": 2},
                                 "assetCount": 2}
                    elif name == "get_timeline":
                        raise AssertionError("Unavailable source read must never dispatch")
                    elif name == "export_timeline":
                        raise AssertionError("No unconfirmed-audio export can dispatch")
                    else:
                        value = {"success": True}
                    return SimpleNamespace(is_error=False, content=[
                        SimpleNamespace(type="text", text=json.dumps(value))])
                session.call_tool = native_call
                if missing_grant:
                    # Trusted admission demands exact grant/catalog parity:
                    # an absent read tool must be absent from discovery too.
                    session.tools = [tool for tool in session.tools
                                     if tool.name != "get_timeline"]
                writes = {"save_project", "export_timeline", "update_text_clip"}
                grants = {tool.name: ("write" if tool.name in writes else "read")
                          for tool in session.tools}
                model = ScriptedModel([decision("invoke", tool="export_timeline",
                                                inputs={"previewOnly": False})])
                control = NativeCreativeControl(
                    session, model, max_turns=1, host_tool_access=grants,
                    host_pre_dispatch_rejections=True,
                    required_evidence=(REVIEWED_RENDER_PAIR, REVIEWED_AV_PAIR),
                    host_content_revision_tools=("update_text_clip",),
                    host_capture_render_project=lambda *_: (
                        "a"*64, "b"*64, "c"*64))
                with patch.object(NativeCreativeControl,
                                  "_source_bound_render_save_current", return_value=True):
                    result = await control.run("Do not export when native sound cannot be read")
                self.assertFalse(any(name == "export_timeline" for name, _ in session.calls))
                self.assertTrue(any(
                    e.get("validation_keyword") == "native_export_source_audio_unconfirmed"
                    for e in result["events"]))

    async def test_explicit_video_only_native_export_is_refused_before_dispatch(self):
        """The model can request includeAudio:false but cannot certify source A/V."""
        from studio_next.test_native_creative_control import (
            FakeSession, ScriptedModel, decision,
        )
        session = FakeSession()
        session.tools[0].input_schema["properties"]["limit"] = {"type": "integer"}
        for name in ("get_project", "save_project", "export_timeline",
                     TIMED_FRAMES, AUDIO_ENVELOPE):
            session.tools.append(SimpleNamespace(
                name=name, description=name, input_schema={
                    "type": "object", "properties": {
                        "previewOnly": {"type": "boolean"},
                        "includeAudio": {"type": "boolean"}}}))
        async def native_call(name, inputs):
            session.calls.append((name, inputs))
            if name == "get_project":
                value = {"mcp": {"hasProject": True},
                         "project": {"currentTimelineId": "timeline-native",
                                     "assetCount": 2},
                         "currentTimeline": {"id": "timeline-native",
                                             "clipCount": 2},
                         "assetCount": 2}
            elif name == "get_timeline":
                value = timeline()
            elif name == "export_timeline":
                raise AssertionError("An explicit video-only render cannot pass A/V admission")
            else:
                value = {"success": True}
            return SimpleNamespace(is_error=False, content=[
                SimpleNamespace(type="text", text=json.dumps(value))])
        session.call_tool = native_call
        writes = {"save_project", "export_timeline", "update_text_clip"}
        grants = {tool.name: "write" if tool.name in writes else "read"
                  for tool in session.tools}
        model = ScriptedModel([decision("invoke", tool="export_timeline",
                                        inputs={"previewOnly": False,
                                                "includeAudio": False})])
        control = NativeCreativeControl(
            session, model, max_turns=1, host_tool_access=grants,
            host_pre_dispatch_rejections=True,
            required_evidence=(REVIEWED_RENDER_PAIR, REVIEWED_AV_PAIR),
            host_content_revision_tools=("update_text_clip",),
            host_capture_render_project=lambda *_: ("a"*64, "b"*64, "c"*64))
        with patch.object(NativeCreativeControl,
                          "_source_bound_render_save_current", return_value=True):
            outcome = await control.run("Export an editable audible A/V deliverable")
        self.assertFalse(any(name == "export_timeline" for name, _ in session.calls))
        self.assertTrue(any(e.get("validation_keyword") ==
                            "native_export_delivery_audio_disabled"
                            for e in outcome["events"]))
        self.assertIs(control._last_preflight_feedback[
            "model_can_choose_audio_enabled_export"], True)
        self.assertIs(control._last_preflight_feedback[
            "model_must_choose_audio_placement_and_save"], False)
