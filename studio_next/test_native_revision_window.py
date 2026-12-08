"""RED/GREEN: a genuine model's new title at 6s was absent from its 0..6s export.
Mechanical source-window evidence only, not semantic art or model approval.
"""
from __future__ import annotations

import json
import math
import unittest

from studio_next.native_revision_window import source_bound_visual_revision_export_state


def native_timeline():
    return {
        "id": "source-native",
        "clipLimitApplied": False,
        "tracks": [
            {"id": "picture", "type": "video", "visible": True},
            {"id": "sound", "type": "audio", "visible": True},
        ],
        "clips": [
            {"id": "original-pic", "trackId": "picture", "type": "video",
             "assetId": "source-pic", "startTime": 0.0, "duration": 6.0},
            {"id": "original-audio", "trackId": "sound", "type": "audio",
             "assetId": "source-wav", "startTime": 0.0, "duration": 6.0},
        ],
    }


class StrictNativeRevisionWindowTests(unittest.TestCase):
    def evaluate(self, before, after, selection=None):
        selection = selection if selection is not None else {
            "range": "custom", "startSeconds": 0, "endSeconds": 6,
            "includeAudio": True}
        return source_bound_visual_revision_export_state(
            [json.dumps(before)], [json.dumps(after)],
            active_timeline_id="source-native", export_inputs=selection)

    def test_real_failure_text_at_exact_export_end_cannot_be_credited(self):
        before = native_timeline()
        after = native_timeline()
        after["clips"].append({
            "id": "model-selected-title", "trackId": "picture", "type": "text",
            "startTime": 6.0, "duration": 6.0, "enabled": True,
            "textProperties": {"text": "PRIVATE_SENTENCE_NEVER_LOGGED"},
        })
        evidence = self.evaluate(before, after)
        self.assertEqual(evidence["status"], "outside_export_window")
        self.assertEqual(evidence["added_visual_clip_count"], 1)
        self.assertEqual(evidence["earliest_added_visual_start"], 6.0)
        self.assertEqual(evidence["export_end_seconds"], 6.0)
        self.assertNotIn("PRIVATE_SENTENCE", str(evidence))
        self.assertTrue(evidence["no_host_selected_creative_edit"])

    def test_originally_same_edit_inside_export_remains_model_choice(self):
        a = native_timeline()
        b = native_timeline()
        b["clips"].append({"id": "new", "trackId": "picture", "type": "text",
                          "startTime": 5.5, "duration": 0.5})
        self.assertEqual(self.evaluate(a, b)["status"], "visible_candidate")
        b["clips"][2]["startTime"] = 6
        self.assertEqual(self.evaluate(a, b)["status"], "outside_export_window")
        b["clips"][2]["startTime"] = 0
        self.assertEqual(self.evaluate(a, b)["status"], "visible_candidate")

    def test_changed_existing_clip_or_track_is_not_falsely_assumed_invisible(self):
        original = native_timeline()
        changed = native_timeline()
        changed["clips"][0]["startTime"] = 1
        changed["clips"].append({"id": "extra", "trackId": "picture", "type": "text",
                                 "startTime": 6, "duration": 6})
        self.assertEqual(self.evaluate(original, changed)["status"], "unconfirmed")
        changed = native_timeline()
        changed["tracks"][0]["visible"] = False
        changed["clips"].append({"id": "extra", "trackId": "picture", "type": "text",
                                 "startTime": 6, "duration": 6})
        self.assertEqual(self.evaluate(original, changed)["status"], "unconfirmed")

    def test_partially_observed_or_unsupported_selection_cannot_claim_absence(self):
        before = native_timeline()
        after = native_timeline()
        after["clips"].append({"id": "extra", "trackId": "picture", "type": "text",
                               "startTime": 6, "duration": 6})
        variants = [
            ({**before, "clipLimitApplied": True}, after, None),
            (before, {**after, "id": "different"}, None),
            (before, {**after, "clips": after["clips"] + [after["clips"][-1]]}, None),
            (before, {**after, "tracks": []}, None),
            (before, after, {"range": "full"}),
            (before, after, {"range": "custom", "startSeconds": 0,
                             "endSeconds": float("nan")}),
            (before, after, {"range": "custom", "startSeconds": 6,
                             "endSeconds": 0}),
            (before, after, {"range": "custom", "startSeconds": "0",
                             "endSeconds": 6}),
        ]
        for earlier, later, selection in variants:
            with self.subTest(variant=(earlier, later, selection)):
                self.assertEqual(self.evaluate(earlier, later, selection)["status"],
                                 "unconfirmed")

    def test_no_added_visual_clip_is_not_a_revision_certification(self):
        a = native_timeline()
        self.assertEqual(self.evaluate(a, a)["status"], "unconfirmed")
        b = native_timeline()
        b["clips"].append({"id": "new-sound", "trackId": "sound", "type": "audio",
                          "startTime": 6, "duration": 6})
        self.assertEqual(self.evaluate(a, b)["status"], "unconfirmed")


class NativeVisualPreexportIntegrationTests(unittest.IsolatedAsyncioTestCase):
    async def test_source_bound_strict_second_render_rejects_outside_window_text(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        from studio_next.native_creative_control import NativeCreativeControl
        from studio_next.native_render_evidence import (
            REVIEWED_AV_PAIR, REVIEWED_RENDER_PAIR, TIMED_FRAMES, AUDIO_ENVELOPE,
        )
        from studio_next.test_native_creative_control import FakeSession, ScriptedModel, decision
        earlier = native_timeline()
        later = native_timeline()
        later["clips"].append({"id": "new-model-title", "trackId": "picture",
                               "type": "text", "startTime": 6, "duration": 6,
                               "textProperties": {"text": "DO_NOT_EXPOSE_PRIVATE_TEXT"}})
        session = FakeSession()
        session.tools[0].input_schema["properties"]["limit"] = {
            "type": "integer"}
        for name in ("get_project", "save_project", "add_text_clip",
                     "export_timeline", TIMED_FRAMES, AUDIO_ENVELOPE):
            session.tools.append(SimpleNamespace(
                name=name, description=name,
                input_schema={"type": "object", "properties": {
                    "previewOnly": {"type": "boolean"},
                    "includeClips": {"type": "boolean"}, "limit": {"type": "integer"},
                    "range": {"type": "string"}, "startSeconds": {"type": "number"},
                    "endSeconds": {"type": "number"}}}))
        async def call(name, arguments):
            session.calls.append((name, arguments))
            if name == "get_project":
                value = {"mcp": {"hasProject": True},
                         "project": {"currentTimelineId": "source-native", "assetCount": 2},
                         "currentTimeline": {"id": "source-native", "clipCount": 3},
                         "assetCount": 2}
            elif name == "get_timeline":
                value = later
            else:
                raise AssertionError("Native second export must not be dispatched")
            return SimpleNamespace(is_error=False, content=[
                SimpleNamespace(type="text", text=json.dumps(value))])
        session.call_tool = call
        model = ScriptedModel([decision(
            "invoke", tool="export_timeline",
            inputs={"previewOnly": False, "range": "custom",
                    "startSeconds": 0, "endSeconds": 6})])
        control = NativeCreativeControl(
            session, model, max_turns=1,
            host_tool_access={
                tool.name: ("write" if tool.name in (
                    "save_project", "add_text_clip", "export_timeline",
                    "update_text_clip") else "read")
                for tool in session.tools},
            required_evidence=(REVIEWED_RENDER_PAIR, REVIEWED_AV_PAIR),
            host_content_revision_tools=("add_text_clip",),
            host_capture_render_project=lambda *_: ("a" * 64, "b" * 64, "c" * 64))
        control._post_review_visual_baseline = [json.dumps(earlier)]
        with patch.object(NativeCreativeControl,
                          "_source_bound_render_save_current", return_value=True):
            outcome = await control.run("A/V reviewed second cut")
        self.assertFalse(any(name == "export_timeline" for name, _ in session.calls))
        events = [event for event in outcome["events"]
                  if event.get("validation_keyword") ==
                  "native_visual_revision_outside_export_window"]
        self.assertEqual(len(events), 1)
        self.assertTrue(events[0]["no_native_dispatch"])
        self.assertEqual(control._last_preflight_feedback[
            "earliest_added_visual_start"], 6)
        self.assertTrue(control._last_preflight_feedback[
            "model_can_choose_granted_edit_or_export_window"])
        self.assertNotIn("DO_NOT_EXPOSE_PRIVATE_TEXT", str(control._last_preflight_feedback))


class InactiveVisualRevisionRegressionTests(unittest.TestCase):
    """Live native flags, not timing alone, determine the export candidate."""

    def evaluate(self, *, clip_enabled=True, track_visible=True, start=1, extra=None):
        before = native_timeline()
        before["tracks"][0]["visible"] = track_visible
        after = json.loads(json.dumps(before))
        after["clips"].append({
            "id": "new-title", "trackId": "picture", "type": "text",
            "startTime": start, "duration": 1, "enabled": clip_enabled,
            "textProperties": {"text": "PRIVATE_UNLOGGED_GRAPHIC"}})
        if extra is not None:
            after["clips"].append(extra)
        return source_bound_visual_revision_export_state(
            [json.dumps(before)], [json.dumps(after)],
            active_timeline_id="source-native",
            export_inputs={"range": "custom", "startSeconds": 0, "endSeconds": 6})

    def test_disabled_title_inside_export_is_not_visible(self):
        result = self.evaluate(clip_enabled=False)
        self.assertEqual(result["status"], "inactive_visual_revision")
        self.assertEqual(result["inactive_visual_clip_count"], 1)
        self.assertNotIn("PRIVATE_UNLOGGED_GRAPHIC", str(result))

    def test_hidden_video_track_inside_export_is_not_visible(self):
        result = self.evaluate(track_visible=False)
        self.assertEqual(result["status"], "inactive_visual_revision")

    def test_active_visual_inside_export_still_qualifies_as_candidate_only(self):
        self.assertEqual(self.evaluate()["status"], "visible_candidate")

    def test_active_graphic_exactly_at_export_end_is_outside(self):
        self.assertEqual(self.evaluate(start=6)["status"], "outside_export_window")

    def test_inactive_graphic_inside_with_active_graphic_outside_remains_inactive(self):
        result = self.evaluate(clip_enabled=False, extra={
            "id": "later", "trackId": "picture", "type": "shape",
            "startTime": 6, "duration": 2, "enabled": True})
        self.assertEqual(result["status"], "inactive_visual_revision")
        self.assertEqual(result["inactive_visual_clip_count"], 1)

    def test_active_inside_takes_precedence_over_disabled_inside(self):
        result = self.evaluate(clip_enabled=False, extra={
            "id": "real-inside", "trackId": "picture", "type": "shape",
            "startTime": 2, "duration": 2, "enabled": True})
        self.assertEqual(result["status"], "visible_candidate")

    def test_full_range_inactive_graphics_are_still_nonvisible(self):
        # Model-selected full export need not have a custom clock interval:
        # disabled/hidden additions cannot affect ANY decoded frame.
        before = native_timeline()
        after = json.loads(json.dumps(before))
        after["clips"].append({
            "id": "model-shape", "trackId": "picture", "type": "shape",
            "startTime": 1, "duration": 2, "enabled": False})
        selection = {"range": "full", "includeAudio": True}
        result = source_bound_visual_revision_export_state(
            [json.dumps(before)], [json.dumps(after)],
            active_timeline_id="source-native", export_inputs=selection)
        self.assertEqual(result["status"], "inactive_visual_revision")
        self.assertEqual(result["inactive_visual_clip_count"], 1)

        # An explicit hidden picture track is equally unrenderable.
        before["tracks"][0]["visible"] = False
        after["tracks"][0]["visible"] = False
        after["clips"][-1]["enabled"] = True
        result = source_bound_visual_revision_export_state(
            [json.dumps(before)], [json.dumps(after)],
            active_timeline_id="source-native", export_inputs=selection)
        self.assertEqual(result["status"], "inactive_visual_revision")

    def test_full_range_enabled_or_mixed_graphics_remain_unconfirmed(self):
        before = native_timeline()
        after = json.loads(json.dumps(before))
        after["clips"].append({"id": "visible", "trackId": "picture",
                               "type": "text", "startTime": 8, "duration": 2,
                               "enabled": True})
        selection = {"range": "full"}
        def status():
            return source_bound_visual_revision_export_state(
                [json.dumps(before)], [json.dumps(after)],
                active_timeline_id="source-native",
                export_inputs=selection)["status"]
        self.assertEqual(status(), "unconfirmed")
        after["clips"].append({"id": "disabled", "trackId": "picture",
                               "type": "shape", "startTime": 1, "duration": 2,
                               "enabled": False})
        self.assertEqual(status(), "unconfirmed")
        after["clips"][2]["enabled"] = False
        self.assertEqual(status(), "inactive_visual_revision")

    def test_malformed_native_visibility_flags_are_unconfirmed(self):
        self.assertEqual(self.evaluate(clip_enabled="false")["status"], "unconfirmed")
        self.assertEqual(self.evaluate(track_visible="false")["status"], "unconfirmed")


class InactiveVisualPreexportIntegrationTests(unittest.IsolatedAsyncioTestCase):
    async def test_disabled_or_hidden_model_revision_is_refused_before_second_export(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        from studio_next.native_creative_control import NativeCreativeControl
        from studio_next.native_render_evidence import (
            REVIEWED_AV_PAIR, REVIEWED_RENDER_PAIR, TIMED_FRAMES, AUDIO_ENVELOPE)
        from studio_next.test_native_creative_control import (
            FakeSession, ScriptedModel, decision)

        for inactive_reason in ("disabled_clip", "hidden_track"):
            for selected_range in ("custom", "full"):
                with self.subTest(inactive_reason=inactive_reason, export_range=selected_range):
                    before = native_timeline()
                    after = json.loads(json.dumps(before))
                    if inactive_reason == "hidden_track":
                        before["tracks"][0]["visible"] = False
                        after["tracks"][0]["visible"] = False
                    after["clips"].append({
                        "id": "new-model-title", "trackId": "picture",
                        "type": "text", "startTime": 1, "duration": 2,
                        "enabled": inactive_reason != "disabled_clip",
                        "textProperties": {"text": "PRIVATE_UNLOGGED_GRAPHIC"}})
                    session = FakeSession()
                    session.tools[0].input_schema["properties"]["limit"] = {"type": "integer"}
                    for name in ("get_project", "save_project", "add_text_clip",
                                 "export_timeline", TIMED_FRAMES, AUDIO_ENVELOPE):
                        session.tools.append(SimpleNamespace(
                            name=name, description=name,
                            input_schema={"type": "object", "properties": {
                                "previewOnly": {"type": "boolean"},
                                "includeClips": {"type": "boolean"}, "limit": {"type": "integer"},
                                "range": {"type": "string"},
                                "startSeconds": {"type": "number"},
                                "endSeconds": {"type": "number"}}}))

                    async def call(name, arguments):
                        session.calls.append((name, arguments))
                        if name == "get_project":
                            value = {"mcp": {"hasProject": True},
                                     "project": {"currentTimelineId": "source-native",
                                                 "assetCount": 2},
                                     "currentTimeline": {"id": "source-native",
                                                         "clipCount": 3},
                                     "assetCount": 2}
                        elif name == "get_timeline":
                            value = after
                        else:
                            raise AssertionError("Inactive revision must not produce second export")
                        return SimpleNamespace(is_error=False, content=[
                            SimpleNamespace(type="text", text=json.dumps(value))])
                    session.call_tool = call
                    model = ScriptedModel([decision(
                        "invoke", tool="export_timeline",
                        inputs=({"previewOnly": False, "range": "full"}
                                if selected_range == "full" else
                                {"previewOnly": False, "range": "custom",
                                 "startSeconds": 0, "endSeconds": 6}))])
                    control = NativeCreativeControl(
                        session, model, max_turns=1,
                        host_tool_access={
                            tool.name: ("write" if tool.name in (
                                "save_project", "add_text_clip", "export_timeline",
                                "update_text_clip") else "read")
                            for tool in session.tools},
                        required_evidence=(REVIEWED_RENDER_PAIR, REVIEWED_AV_PAIR),
                        host_content_revision_tools=("add_text_clip",),
                        host_capture_render_project=lambda *_: (
                            "a" * 64, "b" * 64, "c" * 64))
                    control._post_review_visual_baseline = [json.dumps(before)]
                    with patch.object(NativeCreativeControl,
                                      "_source_bound_render_save_current", return_value=True):
                        outcome = await control.run("A/V reviewed second cut")
                    self.assertFalse(any(name == "export_timeline" for name, _ in session.calls))
                    failures = [event for event in outcome["events"]
                                if event.get("validation_keyword") ==
                                "native_visual_revision_inactive_in_export"]
                    self.assertEqual(len(failures), 1)
                    self.assertTrue(failures[0]["no_native_dispatch"])
                    self.assertEqual(control._last_preflight_feedback[
                        "inactive_visual_clip_count"], 1)
                    self.assertNotIn("PRIVATE_UNLOGGED_GRAPHIC",
                                     str(control._last_preflight_feedback))


class NativeRenderProfileDriftTests(unittest.TestCase):
    """Changing native render identity makes clip-window inference inconclusive."""

    def evaluate(self, before, after):
        return source_bound_visual_revision_export_state(
            [json.dumps(before)], [json.dumps(after)],
            active_timeline_id="source-native",
            export_inputs={"range": "custom", "startSeconds": 0, "endSeconds": 6})

    def timelines(self, *, at=6):
        before = native_timeline()
        before.update({"fps": 24, "width": 640, "height": 360})
        after = json.loads(json.dumps(before))
        after["clips"].append({
            "id": "model-title", "trackId": "picture", "type": "text",
            "startTime": at, "duration": 1, "enabled": True,
        })
        return before, after

    def test_fps_change_invalidates_outside_window_inference(self):
        before, after = self.timelines()
        after["fps"] = 30
        self.assertEqual(self.evaluate(before, after)["status"], "unconfirmed")

    def test_size_change_invalidates_visible_candidate_inference(self):
        before, after = self.timelines(at=1)
        after["width"] = 1280
        self.assertEqual(self.evaluate(before, after)["status"], "unconfirmed")

    def test_one_sided_profile_presence_is_unconfirmed(self):
        before, after = self.timelines()
        del after["height"]
        self.assertEqual(self.evaluate(before, after)["status"], "unconfirmed")

    def test_unchanged_render_profile_preserves_window_classification(self):
        before, after = self.timelines()
        self.assertEqual(self.evaluate(before, after)["status"],
                         "outside_export_window")


class ShapeRevisionBaselineCaptureTests(unittest.IsolatedAsyncioTestCase):
    """An actual model-selected shape insert must retain verified pre-edit state."""

    async def test_shape_write_keeps_model_observed_pre_edit_timeline(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        from studio_next.native_creative_control import NativeCreativeControl
        from studio_next.native_render_evidence import (
            REVIEWED_AV_PAIR, REVIEWED_RENDER_PAIR, TIMED_FRAMES, AUDIO_ENVELOPE)
        from studio_next.test_native_creative_control import (
            FakeSession, ScriptedModel, decision)

        before = native_timeline()
        before.update({"fps": 24, "playheadPosition": 0})
        before["tracks"].insert(1, {
            "id": "overlay", "type": "video", "visible": True, "locked": False})
        # Native get_timeline reports the exact array lengths.
        before["trackCount"] = len(before["tracks"])
        before["clipCount"] = len(before["clips"])
        session = FakeSession()
        session.tools[0].input_schema["properties"]["limit"] = {"type": "integer"}
        session.tools.extend([
            SimpleNamespace(name="get_project", description="Read native identity",
                            input_schema={"type": "object", "properties": {}}),
            *[SimpleNamespace(name=name, description="Granted A/V evidence tool",
                              input_schema={"type": "object", "properties": {}})
              for name in ("export_timeline", TIMED_FRAMES, AUDIO_ENVELOPE)],
            SimpleNamespace(name="save_project", description="Trusted native save grant",
                            input_schema={"type": "object", "properties": {}}),
            SimpleNamespace(name="add_shape_clip", description="Model-selected native shape",
                            input_schema={"type": "object", "properties": {
                                "trackId": {"type": "string"},
                                "startSeconds": {"type": "number"},
                                "durationSeconds": {"type": "number"},
                                "previewOnly": {"type": "boolean"}}}),
        ])

        async def native_call(name, inputs):
            session.calls.append((name, inputs))
            if name == "get_project":
                value = {"mcp": {"hasProject": True},
                         "project": {"currentTimelineId": "source-native"},
                         "currentTimeline": {"id": "source-native", "clipCount": 2}}
            elif name == "get_timeline":
                value = before
            elif name == "add_shape_clip":
                value = {"success": True, "editable": True}
            else:
                raise AssertionError("Unexpected real native operation: " + name)
            return SimpleNamespace(is_error=False, content=[
                SimpleNamespace(type="text", text=json.dumps(value))])
        session.call_tool = native_call

        model = ScriptedModel([
            decision("invoke", tool="get_project", inputs={}),
            decision("invoke", tool="get_timeline", inputs={"includeClips": True}),
            decision("invoke", tool="add_shape_clip",
                     inputs={"trackId": "overlay", "startSeconds": 6,
                             "durationSeconds": 2}),
        ])
        grants = {tool.name: ("write" if tool.name in
                  ("add_shape_clip", "update_text_clip", "save_project", "export_timeline") else "read")
                  for tool in session.tools}
        control = NativeCreativeControl(
            session, model, max_turns=3, host_tool_access=grants,
            required_evidence=(REVIEWED_RENDER_PAIR, REVIEWED_AV_PAIR),
            host_content_revision_tools=("add_shape_clip",),
            host_verified_top_level_preview_tools=("add_shape_clip",),
            host_capture_render_project=lambda *_: ("a" * 64, "b" * 64, "c" * 64))
        original_evidence = control._current_export_evidence

        def scoped_verified_fixture():
            # Only models prior verified-export state; no media or artistic claim.
            evidence = original_evidence()
            evidence["current_verified"] = {"f" * 64}
            return evidence

        with patch.object(control, "_current_export_evidence",
                          side_effect=scoped_verified_fixture):
            await control.run("Revise the already reviewed native export")
        self.assertEqual(len([name for name, _ in session.calls
                              if name == "add_shape_clip"]), 1)
        self.assertEqual(control._post_review_visual_baseline,
                         [json.dumps(before)])
        revised = json.loads(json.dumps(before))
        revised["clips"].append({
            "id": "shape-after-window", "trackId": "overlay",
            "type": "shape", "startTime": 6, "duration": 2,
            "enabled": True})
        revised["clipCount"] = len(revised["clips"])
        proof = source_bound_visual_revision_export_state(
            control._post_review_visual_baseline, [json.dumps(revised)],
            active_timeline_id="source-native",
            export_inputs={"range": "custom",
                           "startSeconds": 0, "endSeconds": 6})
        self.assertEqual(proof["status"], "outside_export_window")


class SourceMediaRevisionWindowTests(unittest.TestCase):
    """A model-placed real native image/video can also miss the exported picture."""

    @staticmethod
    def classify(added, *, range_mode="custom", mutated_original=False):
        before = native_timeline()
        before["tracks"].append(
            {"id": "overlay", "type": "video", "visible": True})
        after = json.loads(json.dumps(before))
        if mutated_original:
            after["clips"][0]["startTime"] = 0.5
        after["clips"].extend(added)
        settings = ({"range": "custom", "startSeconds": 0, "endSeconds": 6}
                    if range_mode == "custom" else {"range": "full"})
        return source_bound_visual_revision_export_state(
            [json.dumps(before)], [json.dumps(after)],
            active_timeline_id="source-native", export_inputs=settings)

    def test_source_backed_video_or_photo_outside_custom_export_is_nonvisual(self):
        for kind in ("video", "image"):
            with self.subTest(kind=kind):
                clip = {"id": "new-picture", "assetId": "host-asset-3",
                        "trackId": "overlay", "type": kind,
                        "startTime": 6, "duration": 3, "enabled": True}
                result = self.classify([clip])
                self.assertEqual(result["status"], "outside_export_window")
                self.assertEqual(result["earliest_added_visual_start"], 6)
                clip["startTime"] = 1
                self.assertEqual(self.classify([clip])["status"], "visible_candidate")

    def test_full_export_image_inactivity_but_video_sound_remains_uncertain(self):
        clip = {"id": "new-picture", "assetId": "host-asset-4",
                "trackId": "overlay", "type": "image",
                "startTime": 1, "duration": 2, "enabled": False}
        result = self.classify([clip], range_mode="full")
        self.assertEqual(result["status"], "inactive_visual_revision")
        self.assertEqual(result["inactive_visual_clip_count"], 1)
        clip["enabled"] = True
        self.assertEqual(self.classify([clip], range_mode="full")["status"],
                         "unconfirmed")
        # A native video can have soundtrack effects not established by
        # its picture track's visible/enabled flag. Never certify total
        # A/V inactivity from picture visibility alone.
        clip["type"] = "video"
        clip["enabled"] = False
        self.assertEqual(self.classify([clip], range_mode="full")["status"],
                         "unconfirmed")
        self.assertEqual(self.classify([clip])["status"], "unconfirmed")
        clip["startTime"] = 6
        self.assertEqual(self.classify([clip])["status"],
                         "outside_export_window")

    def test_missing_source_or_mixed_audio_or_modified_footage_is_not_certified(self):
        video = {"id": "new-video", "assetId": "host-asset-4",
                 "trackId": "overlay", "type": "video",
                 "startTime": 6, "duration": 2, "enabled": True}
        bad = {**video, "assetId": None}
        self.assertEqual(self.classify([bad])["status"], "unconfirmed")
        bad = {**video, "assetId": ""}
        self.assertEqual(self.classify([bad])["status"], "unconfirmed")
        audio = {"id": "new-audio", "assetId": "host-wav",
                 "trackId": "sound", "type": "audio",
                 "startTime": 0, "duration": 6}
        self.assertEqual(self.classify([audio])["status"], "unconfirmed")
        self.assertEqual(self.classify([video, audio])["status"], "unconfirmed")
        self.assertEqual(self.classify([video], mutated_original=True)["status"],
                         "unconfirmed")


class SourceMediaPlacementBaselineCaptureTests(unittest.IsolatedAsyncioTestCase):
    """An actual model-selected media placement must retain verified pre-edit state."""

    async def test_source_asset_write_keeps_model_observed_pre_edit_timeline(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        from studio_next.native_creative_control import NativeCreativeControl
        from studio_next.native_render_evidence import (
            REVIEWED_AV_PAIR, REVIEWED_RENDER_PAIR, TIMED_FRAMES, AUDIO_ENVELOPE)
        from studio_next.test_native_creative_control import (
            FakeSession, ScriptedModel, decision)

        before = native_timeline()
        before.update({"fps": 24, "playheadPosition": 0})
        before["tracks"].insert(1, {
            "id": "overlay", "type": "video", "visible": True, "locked": False})
        session = FakeSession()
        session.tools[0].input_schema["properties"]["limit"] = {"type": "integer"}
        session.tools.extend([
            SimpleNamespace(name="get_project", description="Read native identity",
                            input_schema={"type": "object", "properties": {}}),
            *[SimpleNamespace(name=name, description="Granted A/V evidence tool",
                              input_schema={"type": "object", "properties": {}})
              for name in ("export_timeline", TIMED_FRAMES, AUDIO_ENVELOPE)],
            SimpleNamespace(name="save_project", description="Trusted native save grant",
                            input_schema={"type": "object", "properties": {}}),
            SimpleNamespace(name="add_asset_to_timeline", description="Model-selected source media placement",
                            input_schema={"type": "object", "properties": {
                                "trackId": {"type": "string"},
                                "assetId": {"type": "string"},
                                "includeAudio": {"type": "boolean"},
                                "startSeconds": {"type": "number"},
                                "durationSeconds": {"type": "number"},
                                "previewOnly": {"type": "boolean"}}}),
        ])

        async def native_call(name, inputs):
            session.calls.append((name, inputs))
            if name == "get_project":
                value = {"mcp": {"hasProject": True},
                         "project": {"currentTimelineId": "source-native"},
                         "currentTimeline": {"id": "source-native", "clipCount": 2}}
            elif name == "get_timeline":
                value = before
            elif name == "add_asset_to_timeline":
                value = {"success": True, "editable": True}
            else:
                raise AssertionError("Unexpected real native operation: " + name)
            return SimpleNamespace(is_error=False, content=[
                SimpleNamespace(type="text", text=json.dumps(value))])
        session.call_tool = native_call

        model = ScriptedModel([
            decision("invoke", tool="get_project", inputs={}),
            decision("invoke", tool="get_timeline", inputs={"includeClips": True}),
            decision("invoke", tool="add_asset_to_timeline",
                     inputs={"trackId": "overlay", "assetId": "host-video",
                             "startSeconds": 6, "includeAudio": False,
                             "previewOnly": False}),
        ])
        grants = {tool.name: ("write" if tool.name in
                  ("add_asset_to_timeline", "update_text_clip", "save_project", "export_timeline") else "read")
                  for tool in session.tools}
        control = NativeCreativeControl(
            session, model, max_turns=3, host_tool_access=grants,
            required_evidence=(REVIEWED_RENDER_PAIR, REVIEWED_AV_PAIR),
            host_content_revision_tools=("add_asset_to_timeline",),
            host_verified_top_level_preview_tools=("add_asset_to_timeline",),
            host_capture_render_project=lambda *_: ("a" * 64, "b" * 64, "c" * 64))
        original_evidence = control._current_export_evidence

        def scoped_verified_fixture():
            # Only models prior verified-export state; no media or artistic claim.
            evidence = original_evidence()
            evidence["current_verified"] = {"f" * 64}
            return evidence

        with patch.object(control, "_current_export_evidence",
                          side_effect=scoped_verified_fixture):
            await control.run("Revise the already reviewed native export")
        self.assertEqual(len([name for name, _ in session.calls
                              if name == "add_asset_to_timeline"]), 1)
        self.assertEqual(control._post_review_visual_baseline,
                         [json.dumps(before)])
        revised = json.loads(json.dumps(before))
        revised["clips"].append({
            "id": "video-after-window", "trackId": "overlay",
            "type": "video", "assetId": "host-video",
            "startTime": 6, "duration": 2,
            "enabled": True})
        proof = source_bound_visual_revision_export_state(
            control._post_review_visual_baseline, [json.dumps(revised)],
            active_timeline_id="source-native",
            export_inputs={"range": "custom",
                           "startSeconds": 0, "endSeconds": 6})
        self.assertEqual(proof["status"], "outside_export_window")



class NativeSourceMediaPreexportIntegrationTests(unittest.IsolatedAsyncioTestCase):
    async def test_source_bound_video_insert_outside_export_never_dispatches_second_render(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        from studio_next.native_creative_control import NativeCreativeControl
        from studio_next.native_render_evidence import (
            REVIEWED_AV_PAIR, REVIEWED_RENDER_PAIR, TIMED_FRAMES, AUDIO_ENVELOPE,
        )
        from studio_next.test_native_creative_control import FakeSession, ScriptedModel, decision
        earlier = native_timeline()
        later = native_timeline()
        later["clips"].append({"id": "new-model-video", "trackId": "picture",
                               "assetId": "host-imported-video", "type": "video",
                               "startTime": 6, "duration": 6, "enabled": True})
        session = FakeSession()
        session.tools[0].input_schema["properties"]["limit"] = {
            "type": "integer"}
        for name in ("get_project", "save_project", "add_asset_to_timeline",
                     "export_timeline", TIMED_FRAMES, AUDIO_ENVELOPE):
            session.tools.append(SimpleNamespace(
                name=name, description=name,
                input_schema={"type": "object", "properties": {
                    "previewOnly": {"type": "boolean"},
                    "includeClips": {"type": "boolean"}, "limit": {"type": "integer"},
                    "range": {"type": "string"}, "startSeconds": {"type": "number"},
                    "endSeconds": {"type": "number"}}}))
        async def call(name, arguments):
            session.calls.append((name, arguments))
            if name == "get_project":
                value = {"mcp": {"hasProject": True},
                         "project": {"currentTimelineId": "source-native", "assetCount": 2},
                         "currentTimeline": {"id": "source-native", "clipCount": 3},
                         "assetCount": 2}
            elif name == "get_timeline":
                value = later
            else:
                raise AssertionError("Native second export must not be dispatched")
            return SimpleNamespace(is_error=False, content=[
                SimpleNamespace(type="text", text=json.dumps(value))])
        session.call_tool = call
        model = ScriptedModel([decision(
            "invoke", tool="export_timeline",
            inputs={"previewOnly": False, "range": "custom",
                    "startSeconds": 0, "endSeconds": 6})])
        control = NativeCreativeControl(
            session, model, max_turns=1,
            host_tool_access={
                tool.name: ("write" if tool.name in (
                    "save_project", "add_asset_to_timeline", "export_timeline",
                    "update_text_clip") else "read")
                for tool in session.tools},
            required_evidence=(REVIEWED_RENDER_PAIR, REVIEWED_AV_PAIR),
            host_content_revision_tools=("add_asset_to_timeline",),
            host_capture_render_project=lambda *_: ("a" * 64, "b" * 64, "c" * 64))
        control._post_review_visual_baseline = [json.dumps(earlier)]
        with patch.object(NativeCreativeControl,
                          "_source_bound_render_save_current", return_value=True):
            outcome = await control.run("A/V reviewed second cut")
        self.assertFalse(any(name == "export_timeline" for name, _ in session.calls))
        events = [event for event in outcome["events"]
                  if event.get("validation_keyword") ==
                  "native_visual_revision_outside_export_window"]
        self.assertEqual(len(events), 1)
        self.assertTrue(events[0]["no_native_dispatch"])
        self.assertEqual(control._last_preflight_feedback[
            "earliest_added_visual_start"], 6)
        self.assertTrue(control._last_preflight_feedback[
            "model_can_choose_granted_edit_or_export_window"])
        self.assertNotIn("host-imported-video", str(control._last_preflight_feedback))



class LinkedNativeAvPlacementWindowTests(unittest.TestCase):
    """The pinned real editor inserts linked source audio by default with video."""

    @staticmethod
    def evaluate(*, picture_start=6, sound_start=6, sound_asset="source-movie",
                 linked=True, sound_enabled=True, with_audio=True,
                 mutate_old=False, selection="custom"):
        before = native_timeline()
        after = json.loads(json.dumps(before))
        if mutate_old:
            after["clips"][0]["startTime"] = 0.5
        after["clips"].append({
            "id": "new-model-video", "trackId": "picture",
            "type": "video", "assetId": "source-movie",
            "startTime": picture_start, "duration": 2,
            "enabled": True, "linkGroupId": "native-link",
        })
        if with_audio:
            after["clips"].append({
                "id": "new-model-embedded-audio", "trackId": "sound",
                "type": "audio", "assetId": sound_asset,
                "startTime": sound_start, "duration": 2,
                "enabled": sound_enabled, "linkGroupId": "native-link",
                "metadata": {
                    "sourceTool": "add_asset_to_timeline",
                    "linkedVideoClipId": "new-model-video" if linked else "another-video",
                    "embeddedAudioFromVideoAsset": True,
                },
            })
        inputs = ({"range": "custom", "startSeconds": 0, "endSeconds": 6,
                   "includeAudio": True} if selection == "custom"
                  else {"range": "full", "includeAudio": True})
        return source_bound_visual_revision_export_state(
            [json.dumps(before)], [json.dumps(after)],
            active_timeline_id="source-native", export_inputs=inputs)

    def test_default_linked_picture_and_source_sound_beyond_export_are_both_inactive(self):
        result = self.evaluate()
        self.assertEqual(result["status"], "outside_export_window")
        self.assertEqual(result["added_visual_clip_count"], 1)
        self.assertEqual(result["added_linked_audio_clip_count"], 1)
        self.assertEqual(result["earliest_added_visual_start"], 6)
        self.assertTrue(result["no_host_selected_creative_edit"])

    def test_linked_source_audio_can_be_inside_even_if_picture_is_outside(self):
        self.assertEqual(self.evaluate(sound_start=5.5)["status"], "unconfirmed")
        self.assertEqual(self.evaluate(sound_start=1, picture_start=7)["status"],
                         "unconfirmed")
        # An active visual in the export may be a real revised pixel candidate.
        self.assertEqual(self.evaluate(picture_start=2, sound_start=2)["status"],
                         "visible_candidate")

    def test_malformed_or_unlinked_audio_and_full_export_never_gain_false_proof(self):
        for args in ({"linked": False}, {"sound_asset": "another-source"},
                     {"sound_enabled": False}, {"mutate_old": True},
                     {"selection": "full"}):
            with self.subTest(args=args):
                self.assertEqual(self.evaluate(**args)["status"], "unconfirmed")
        # Existing standalone video without embedded sound remains admissible.
        self.assertEqual(self.evaluate(with_audio=False)["status"],
                         "outside_export_window")


class LinkedSourceAVPreexportIntegrationTests(unittest.IsolatedAsyncioTestCase):
    async def test_source_bound_embedded_sound_and_video_outside_export_refuses_second_render(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        from studio_next.native_creative_control import NativeCreativeControl
        from studio_next.native_render_evidence import (
            REVIEWED_AV_PAIR, REVIEWED_RENDER_PAIR, TIMED_FRAMES, AUDIO_ENVELOPE,
        )
        from studio_next.test_native_creative_control import FakeSession, ScriptedModel, decision
        earlier = native_timeline()
        later = native_timeline()
        later["clips"].extend([
            {"id": "new-model-video", "trackId": "picture",
             "assetId": "host-imported-video", "type": "video",
             "startTime": 6, "duration": 6, "enabled": True,
             "linkGroupId": "native-mcp-link"},
            {"id": "new-model-embedded-sound", "trackId": "sound",
             "assetId": "host-imported-video", "type": "audio",
             "startTime": 6, "duration": 6, "enabled": True,
             "linkGroupId": "native-mcp-link",
             "metadata": {"sourceTool": "add_asset_to_timeline",
                          "linkedVideoClipId": "new-model-video",
                          "embeddedAudioFromVideoAsset": True}},
        ])
        session = FakeSession()
        session.tools[0].input_schema["properties"]["limit"] = {
            "type": "integer"}
        for name in ("get_project", "save_project", "add_asset_to_timeline",
                     "export_timeline", TIMED_FRAMES, AUDIO_ENVELOPE):
            session.tools.append(SimpleNamespace(
                name=name, description=name,
                input_schema={"type": "object", "properties": {
                    "previewOnly": {"type": "boolean"},
                    "includeClips": {"type": "boolean"}, "limit": {"type": "integer"},
                    "range": {"type": "string"}, "startSeconds": {"type": "number"},
                    "endSeconds": {"type": "number"}}}))
        async def call(name, arguments):
            session.calls.append((name, arguments))
            if name == "get_project":
                value = {"mcp": {"hasProject": True},
                         "project": {"currentTimelineId": "source-native", "assetCount": 2},
                         "currentTimeline": {"id": "source-native", "clipCount": 4},
                         "assetCount": 2}
            elif name == "get_timeline":
                value = later
            else:
                raise AssertionError("Native second export must not be dispatched")
            return SimpleNamespace(is_error=False, content=[
                SimpleNamespace(type="text", text=json.dumps(value))])
        session.call_tool = call
        model = ScriptedModel([decision(
            "invoke", tool="export_timeline",
            inputs={"previewOnly": False, "range": "custom",
                    "startSeconds": 0, "endSeconds": 6})])
        control = NativeCreativeControl(
            session, model, max_turns=1,
            host_tool_access={
                tool.name: ("write" if tool.name in (
                    "save_project", "add_asset_to_timeline", "export_timeline",
                    "update_text_clip") else "read")
                for tool in session.tools},
            required_evidence=(REVIEWED_RENDER_PAIR, REVIEWED_AV_PAIR),
            host_content_revision_tools=("add_asset_to_timeline",),
            host_capture_render_project=lambda *_: ("a" * 64, "b" * 64, "c" * 64))
        control._post_review_visual_baseline = [json.dumps(earlier)]
        with patch.object(NativeCreativeControl,
                          "_source_bound_render_save_current", return_value=True):
            outcome = await control.run("A/V reviewed second cut")
        self.assertFalse(any(name == "export_timeline" for name, _ in session.calls))
        events = [event for event in outcome["events"]
                  if event.get("validation_keyword") ==
                  "native_visual_revision_outside_export_window"]
        self.assertEqual(len(events), 1)
        self.assertTrue(events[0]["no_native_dispatch"])
        self.assertEqual(control._last_preflight_feedback[
            "earliest_added_visual_start"], 6)
        self.assertTrue(control._last_preflight_feedback[
            "model_can_choose_granted_edit_or_export_window"])
        self.assertNotIn("host-imported-video", str(control._last_preflight_feedback))
        self.assertNotIn("new-model-embedded-sound", str(control._last_preflight_feedback))


class SourceOrderPreservationTests(unittest.TestCase):
    """Same old clip IDs/fields but changed compositing order is not no-op proof."""

    @staticmethod
    def classify(*, swap_tracks=False, swap_old_clips=False,
                 add_at_head=False, range_mode="custom"):
        before = native_timeline()
        # Two genuinely overlapping native picture layers: pinned Velorn
        # CanvasPreviewRenderer sorts by tracks.findIndex, making order
        # a real compositing input rather than arbitrary JSON formatting.
        before["tracks"].append({"id": "overlay", "type": "video", "visible": True})
        before["clips"].append({
            "id": "original-overlay", "trackId": "overlay", "type": "shape",
            "startTime": 0, "duration": 6, "enabled": True,
        })
        after = json.loads(json.dumps(before))
        if swap_tracks:
            after["tracks"][0], after["tracks"][2] = (
                after["tracks"][2], after["tracks"][0])
        if swap_old_clips:
            after["clips"][0], after["clips"][2] = (
                after["clips"][2], after["clips"][0])
        new = {"id": "new-title", "trackId": "picture", "type": "text",
               "startTime": 6, "duration": 2,
               "enabled": range_mode != "full"}
        if add_at_head:
            after["clips"].insert(0, new)
        else:
            after["clips"].append(new)
        export = ({"range": "custom", "startSeconds": 0, "endSeconds": 6}
                  if range_mode == "custom" else {"range": "full"})
        return source_bound_visual_revision_export_state(
            [json.dumps(before)], [json.dumps(after)],
            active_timeline_id="source-native", export_inputs=export)

    def test_reordering_existing_overlapping_video_tracks_is_not_unchanged_original(self):
        for mode in ("custom", "full"):
            with self.subTest(export_range=mode):
                self.assertEqual(self.classify(swap_tracks=True,
                                               range_mode=mode)["status"],
                                 "unconfirmed")

    def test_reordering_existing_clips_is_not_unchanged_original(self):
        for mode in ("custom", "full"):
            with self.subTest(export_range=mode):
                self.assertEqual(self.classify(swap_old_clips=True,
                                               range_mode=mode)["status"],
                                 "unconfirmed")

    def test_new_clip_insertion_does_not_falsely_count_as_original_reordering(self):
        # Existing native clips kept in their original relative order even
        # though the model's newly created clip appears at the beginning.
        result = self.classify(add_at_head=True)
        self.assertEqual(result["status"], "outside_export_window")
        self.assertEqual(result["added_visual_clip_count"], 1)
        self.assertEqual(self.classify(add_at_head=True, range_mode="full")["status"],
                         "inactive_visual_revision")


class NativeMixAndTransitionSourceDriftTests(unittest.TestCase):
    """Source-pinned master bus and transition changes can alter exported A/V."""

    @staticmethod
    def evaluate(*, edit=None, selected_range="custom"):
        before = native_timeline()
        before.update({
            "width": 640, "height": 360, "fps": 24,
            "masterAudio": {"volume": 100, "inserts": []},
            "transitionCount": 0, "transitions": [],
        })
        after = json.loads(json.dumps(before))
        after["clips"].append({
            "id": "late-model-title", "trackId": "picture",
            "type": "text", "startTime": 6, "duration": 2,
            "enabled": selected_range == "custom"})
        if edit is not None:
            edit(after)
        export = ({"range": "custom", "startSeconds": 0, "endSeconds": 6}
                  if selected_range == "custom" else {"range": "full"})
        return source_bound_visual_revision_export_state(
            [json.dumps(before)], [json.dumps(after)],
            active_timeline_id="source-native", export_inputs=export)

    def test_unchanged_real_native_master_bus_still_allows_proven_window_exclusion(self):
        self.assertEqual(self.evaluate()["status"], "outside_export_window")
        self.assertEqual(self.evaluate(selected_range="full")["status"],
                         "inactive_visual_revision")

    def test_master_gain_or_inserts_change_invalidates_custom_and_full_exclusions(self):
        def silence(t):
            t["masterAudio"]["volume"] = 0
        def insert(t):
            t["masterAudio"]["inserts"].append({
                "id": "fx-1", "type": "limiter", "enabled": True})
        for modification in (silence, insert):
            for selected_range in ("custom", "full"):
                with self.subTest(change=modification.__name__,
                                  range=selected_range):
                    self.assertEqual(
                        self.evaluate(edit=modification,
                                      selected_range=selected_range)["status"],
                        "unconfirmed")

    def test_native_transition_count_or_properties_change_invalidates_picture_exclusion(self):
        def add_transition(t):
            t["transitionCount"] = 1
            t["transitions"].append({
                "id": "transition-1", "type": "dissolve",
                "clipAId": "original-pic", "clipBId": "late-model-title"})
        def change_transition_with_same_count(t):
            t["transitions"].append({
                "id": "transition-1", "type": "dissolve"})
        for modification in (add_transition, change_transition_with_same_count):
            with self.subTest(change=modification.__name__):
                self.assertEqual(self.evaluate(edit=modification)["status"],
                                 "unconfirmed")

    def test_malformed_or_partial_live_master_and_transition_proof_fails_closed(self):
        def invalid_volume(t):
            t["masterAudio"]["volume"] = True
        def invalid_inserts(t):
            t["masterAudio"]["inserts"] = "not a list"
        def missing_master(t):
            t.pop("masterAudio")
        def missing_transition_count(t):
            t.pop("transitionCount")
        def bad_transition_count(t):
            t["transitionCount"] = True
        for modification in (invalid_volume, invalid_inserts, missing_master,
                             missing_transition_count, bad_transition_count):
            with self.subTest(change=modification.__name__):
                self.assertEqual(self.evaluate(edit=modification)["status"],
                                 "unconfirmed")

    def test_inconsistent_transition_count_and_details_cannot_certify_an_invisible_edit(self):
        # Pinned Velorn snapshot derives transitionCount from transitions.length.
        # The exact same contradictory receipt before/after is still untrusted.
        for count, transitions in (
                (1, []),
                (0, [{"id": "transition-1", "type": "dissolve"}])):
            with self.subTest(transition_count=count, entries=len(transitions)):
                before = native_timeline()
                before.update({
                    "width": 640, "height": 360, "fps": 24,
                    "masterAudio": {"volume": 100, "inserts": []},
                    "transitionCount": count,
                    "transitions": transitions,
                })
                after = json.loads(json.dumps(before))
                after["clips"].append({
                    "id": "late-model-title", "trackId": "picture",
                    "type": "text", "startTime": 6, "duration": 2,
                    "enabled": True,
                })
                result = source_bound_visual_revision_export_state(
                    [json.dumps(before)], [json.dumps(after)],
                    active_timeline_id="source-native",
                    export_inputs={"range": "custom",
                                   "startSeconds": 0, "endSeconds": 6})
                self.assertEqual(result["status"], "unconfirmed")


class UntrustedNativeRevisionReceiptSafetyTests(unittest.TestCase):
    """Untrusted source/clock receipts must fail closed, never crash G1."""

    @staticmethod
    def classify(before_text, after_text, *, export=None):
        return source_bound_visual_revision_export_state(
            [before_text], [after_text], active_timeline_id="source-native",
            export_inputs=export or {
                "range": "custom", "startSeconds": 0, "endSeconds": 6})

    @staticmethod
    def case():
        before = native_timeline()
        after = json.loads(json.dumps(before))
        after["clips"].append({
            "id": "late-model-title", "trackId": "picture",
            "type": "text", "startTime": 6, "duration": 2,
            "enabled": True})
        return before, after

    def test_enormous_native_master_gain_is_unconfirmed_not_overflow(self):
        for side in ("before", "after"):
            with self.subTest(side=side):
                before, after = self.case()
                (before if side == "before" else after)["masterAudio"] = {
                    "volume": 10 ** 310, "inserts": []}
                result = self.classify(json.dumps(before), json.dumps(after))
                self.assertEqual(result["status"], "unconfirmed")

    def test_enormous_native_visual_time_is_unconfirmed_not_overflow(self):
        for field in ("startTime", "duration"):
            with self.subTest(field=field):
                before, after = self.case()
                after["clips"][-1][field] = 10 ** 310
                result = self.classify(json.dumps(before), json.dumps(after))
                self.assertEqual(result["status"], "unconfirmed")

    def test_enormous_selected_export_clock_is_unconfirmed_not_overflow(self):
        before, after = self.case()
        for export in (
            {"range": "custom", "startSeconds": 10 ** 310, "endSeconds": 10 ** 311},
            {"range": "custom", "startSeconds": 0, "endSeconds": 10 ** 310},
        ):
            with self.subTest(export=export):
                result = self.classify(
                    json.dumps(before), json.dumps(after), export=export)
                self.assertEqual(result["status"], "unconfirmed")

    def test_malformed_utf8_surrogate_receipt_is_unconfirmed_not_unicode_crash(self):
        before, after = self.case()
        for side in ("before", "after"):
            with self.subTest(side=side):
                original = json.dumps(before)
                revised = json.dumps(after)
                if side == "before":
                    original += "\\ud800".encode("ascii").decode("unicode_escape")
                else:
                    revised += "\\ud800".encode("ascii").decode("unicode_escape")
                result = self.classify(original, revised)
                self.assertEqual(result["status"], "unconfirmed")


class NativeSnapshotConsistencyContractTests(unittest.TestCase):
    """Pinned Velorn snapshots count the full source track and clip arrays."""

    @staticmethod
    def pair():
        before = native_timeline()
        before.update({"trackCount": 2, "clipCount": 2,
                       "width": 640, "height": 360, "fps": 24})
        after = json.loads(json.dumps(before))
        after["clips"].append({
            "id": "late-text", "trackId": "picture", "type": "text",
            "startTime": 6, "duration": 2, "enabled": True})
        after["clipCount"] = 3
        return before, after

    @staticmethod
    def classify(before, after):
        return source_bound_visual_revision_export_state(
            [json.dumps(before)], [json.dumps(after)],
            active_timeline_id="source-native",
            export_inputs={"range": "custom", "startSeconds": 0,
                           "endSeconds": 6})

    def test_matching_real_native_counts_keep_existing_window_result(self):
        before, after = self.pair()
        self.assertEqual(self.classify(before, after)["status"],
                         "outside_export_window")

    def test_inconsistent_or_boolean_native_counts_cannot_certify_exclusion(self):
        for field, earlier, later in (
                ("clipCount", 3, 4),
                ("trackCount", 3, 3),
                ("clipCount", True, True),
                ("trackCount", False, False)):
            with self.subTest(field=field, earlier=earlier, later=later):
                before, after = self.pair()
                before[field] = earlier
                after[field] = later
                self.assertEqual(self.classify(before, after)["status"],
                                 "unconfirmed")

    def test_malformed_native_clip_track_reference_is_no_crash(self):
        for broken in ([], {"id": "picture"}):
            with self.subTest(broken_type=type(broken).__name__):
                before, after = self.pair()
                after["clips"][0]["trackId"] = broken
                self.assertEqual(self.classify(before, after)["status"],
                                 "unconfirmed")

    def test_invalid_native_video_profile_is_not_invisible_revision_proof(self):
        for field, value in (
                ("fps", "24"), ("fps", 0),
                ("width", True), ("width", -1), ("height", {"bad": 1})):
            with self.subTest(field=field, value=value):
                before, after = self.pair()
                before[field] = value
                after[field] = value
                self.assertEqual(self.classify(before, after)["status"],
                                 "unconfirmed")


class NativeWindowExactJsonTypeRegressionTests(unittest.TestCase):
    """Native JSON preserves bool/number and signed-zero distinctions.

    Do not declare all existing scene/audio state unchanged just because
    Python considers differently typed numeric fields equal.
    """

    def test_existing_native_scene_and_mixer_type_changes_are_not_ignored(self):
        def classify(before, after):
            return source_bound_visual_revision_export_state(
                [json.dumps(before)], [json.dumps(after)],
                active_timeline_id="source-native",
                export_inputs={"range": "custom", "startSeconds": 0,
                               "endSeconds": 6})

        for case in ("clip_enabled_bool_to_number",
                     "source_time_positive_to_negative_zero",
                     "native_master_insert_bool_to_number",
                     "native_existing_clip_integer_to_float"):
            with self.subTest(case=case):
                before, after = native_timeline(), native_timeline()
                after["clips"].append({
                    "id": "new-outside-film", "trackId": "picture",
                    "type": "text", "startTime": 6, "duration": 3,
                    "enabled": True,
                })
                if case == "clip_enabled_bool_to_number":
                    before["clips"][0]["enabled"] = True
                    after["clips"][0]["enabled"] = 1
                elif case == "source_time_positive_to_negative_zero":
                    after["clips"][0]["startTime"] = -0.0
                elif case == "native_master_insert_bool_to_number":
                    before["masterAudio"] = {
                        "volume": 100, "inserts": [{"enabled": True}],
                    }
                    after["masterAudio"] = {
                        "volume": 100, "inserts": [{"enabled": 1}],
                    }
                else:
                    after["clips"][0]["duration"] = 6
                self.assertEqual(classify(before, after)["status"], "unconfirmed")

    def test_byte_equal_native_state_keeps_outside_range_diagnostic(self):
        before, after = native_timeline(), native_timeline()
        after["clips"].append({
            "id": "new-outside-film", "trackId": "picture", "type": "text",
            "startTime": 6, "duration": 3, "enabled": True,
        })
        result = source_bound_visual_revision_export_state(
            [json.dumps(before)], [json.dumps(after)],
            active_timeline_id="source-native",
            export_inputs={"range": "custom", "startSeconds": 0,
                           "endSeconds": 6})
        self.assertEqual(result["status"], "outside_export_window")
