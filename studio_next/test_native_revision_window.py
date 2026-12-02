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
