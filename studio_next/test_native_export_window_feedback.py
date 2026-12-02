"""Fail-closed non-creative host warning for omitted native graphic clips.

Reproduces genuine Super VL #46937082138: text at [6,12) was outside the
model-selected [0,6) H.264 delivery; two exports encoded identical pixels.
No model prompt, private media or untrusted HTML used in this fixture.
"""
import asyncio
import json
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock

from studio_next.native_creative_control import (
    NativeCreativeControl, _native_custom_export_window_content_coverage,
)


def native_timeline(*, visual_start=6, visual_duration=6, enabled=True, visible=True):
    return {
        "id": "source-timeline", "clipLimitApplied": False,
        "tracks": [
            {"id": "video-1", "type": "video", "visible": visible},
            {"id": "audio-1", "type": "audio", "visible": True},
        ],
        "clips": [
            {"id": "original-video", "type": "video", "trackId": "video-1",
             "enabled": True, "startTime": 0, "duration": 6, "assetId": "asset-v"},
            {"id": "original-audio", "type": "audio", "trackId": "audio-1",
             "enabled": True, "startTime": 0, "duration": 6, "assetId": "asset-a"},
            {"id": "model-added-text", "type": "text", "trackId": "video-1",
             "enabled": enabled, "startTime": visual_start, "duration": visual_duration},
        ],
    }


class ExportWindowObservationTests(unittest.TestCase):
    def observe(self, native=None, window=None, timeline_id="source-timeline"):
        return _native_custom_export_window_content_coverage(
            [json.dumps(native if native is not None else native_timeline())],
            active_timeline_id=timeline_id,
            export_inputs=window if window is not None else {
                "range": "custom", "startSeconds": 0, "endSeconds": 6})

    def test_exact_real_failure_visible_text_after_window_is_reported_not_repositioned(self):
        observed = self.observe()
        self.assertEqual(observed["selected_export_window_seconds"], {"start": 0, "end": 6})
        self.assertEqual(observed["visible_visual_clips_wholly_outside_export"], 1)
        self.assertEqual(observed["visible_text_clips_wholly_outside_export"], 1)
        self.assertEqual(observed["visible_visual_clips_inside_export"], 1)
        self.assertTrue(observed["source_is_host_read_only"])
        self.assertTrue(observed["no_automatic_edit_or_export_retry"])
        self.assertNotIn("model-added-text", json.dumps(observed))
        self.assertNotIn("asset-v", json.dumps(observed))

    def test_partial_intersection_and_other_model_selected_window_are_valid(self):
        for position, expected in ((5.75, 0), (6, 1), (0, 0), (12, 1)):
            with self.subTest(position=position):
                state = self.observe(native_timeline(visual_start=position))
                self.assertEqual(state["visible_text_clips_wholly_outside_export"], expected)
        # The model can choose a different delivery range; the host never
        # hard-codes 6 seconds as a global Creative Studio duration.
        shifted = self.observe(window={"range": "custom", "startSeconds": 6, "endSeconds": 12})
        self.assertEqual(shifted["visible_text_clips_wholly_outside_export"], 0)
        self.assertEqual(shifted["visible_visual_clips_inside_export"], 1)

    def test_disabled_or_hidden_graphics_are_not_reported_as_visible(self):
        for native in (native_timeline(enabled=False), native_timeline(visible=False)):
            with self.subTest(native=native):
                output = self.observe(native)
                self.assertEqual(output["visible_text_clips_wholly_outside_export"], 0)

    def test_incomplete_or_corrupted_timeline_is_unknown_not_invented_evidence(self):
        for broken in (
            {**native_timeline(), "clipLimitApplied": True},
            {**native_timeline(), "clips": "unknown"},
            {**native_timeline(), "id": "old-timeline"},
            {**native_timeline(), "clips": native_timeline()["clips"] + [native_timeline()["clips"][2]]},
            {**native_timeline(), "clips": [{**native_timeline()["clips"][2], "duration": float("nan")}]},
            {**native_timeline(), "clips": [{**native_timeline()["clips"][2], "startTime": -1}]},
            {**native_timeline(), "tracks": [{**native_timeline()["tracks"][0], "visible": "yes"}]},
        ):
            self.assertIsNone(self.observe(broken))
        for invalid in (
            {"range": "full"}, {"range": "custom", "startSeconds": 0, "endSeconds": 0},
            {"range": "custom", "startSeconds": True, "endSeconds": 6},
            {"range": "custom", "startSeconds": 0, "endSeconds": float("inf")},
        ):
            self.assertIsNone(self.observe(window=invalid))
        self.assertIsNone(self.observe(timeline_id="different-timeline"))


class HostPreexportIntegrationTests(unittest.IsolatedAsyncioTestCase):
    async def test_already_authorized_current_native_read_supplies_facts_no_new_read_or_write(self):
        session = SimpleNamespace()
        model = SimpleNamespace(decide=lambda *args: None)
        controller = NativeCreativeControl(
            session, model, host_tool_access={"get_timeline": "read"})
        # The actual host-only READ is mocked, never model-selected and not
        # a permission expansion; same source is already read for sound checks.
        response = SimpleNamespace(
            is_error=False, content=[SimpleNamespace(
                type="text", text=json.dumps(native_timeline()))])
        controller._host_preflight_read = AsyncMock(return_value=response)
        controller._trusted_project_active_timeline_id = lambda: "source-timeline"
        validator = SimpleNamespace(is_valid=lambda _: True)
        state = await controller._preexport_source_audio_state(
            {"get_timeline": validator},
            {"range": "custom", "startSeconds": 0, "endSeconds": 6})
        self.assertEqual(state, "present")
        self.assertEqual(controller._last_export_window_coverage[
            "visible_text_clips_wholly_outside_export"], 1)
        controller._host_preflight_read.assert_awaited_once_with(
            "get_timeline", {"includeClips": True, "limit": 1000})
        state = await controller._preexport_source_audio_state(
            {"get_timeline": validator}, {"range": "full"})
        self.assertEqual(state, "present")
        self.assertIsNone(controller._last_export_window_coverage)
