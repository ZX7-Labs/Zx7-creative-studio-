"""Real native timeline geometry used to describe a selected export window."""
import json
import unittest

from studio_next.native_creative_control import _native_export_graphics_exclusions


class NativeContentWindowTests(unittest.TestCase):
    @staticmethod
    def snapshot(**updates):
        data = {
            "id": "native-timeline", "clipLimitApplied": False,
            "clips": [
                {"id": "source", "type": "video", "enabled": True,
                 "startTime": 0, "duration": 6},
                {"id": "title", "type": "text", "enabled": True,
                 "startTime": 6, "duration": 6},
                {"id": "partial", "type": "shape", "enabled": True,
                 "startTime": 5, "duration": 2},
                {"id": "disabled", "type": "text", "enabled": False,
                 "startTime": 6, "duration": 6},
            ],
        }
        return [json.dumps({**data, **updates})]

    def inspect(self, start, end, texts=None, **options):
        return _native_export_graphics_exclusions(
            self.snapshot() if texts is None else texts,
            active_timeline_id="native-timeline",
            export_inputs={"range": "custom", "startSeconds": start,
                           "endSeconds": end, **options})

    def test_actual_six_second_range_omits_saved_title_at_boundary(self):
        self.assertEqual(self.inspect(0, 6), {
            "start_seconds": 0, "end_seconds": 6,
            "graphics_outside_selected_window": ["title"],
            "additional_graphics_outside_selected_window": 0,
            "timeline_id": "native-timeline",
        })

    def test_shifted_six_second_range_includes_title(self):
        self.assertIsNone(self.inspect(6, 12))

    def test_graphic_ending_on_selected_start_is_excluded(self):
        self.assertEqual(self.inspect(12, 18)["graphics_outside_selected_window"],
                         ["title", "partial"])

    def test_unknown_and_non_custom_ranges_do_not_claim_exclusions(self):
        for start, end, options in [
            (0, 6, {"range": "full"}), (0, 6, {"range": "workArea"}),
            (False, 6, {}), (0, float("inf"), {}), (6, 6, {}),
            (0, 6, {"previewOnly": True}),
        ]:
            with self.subTest(start=start, end=end, options=options):
                self.assertIsNone(self.inspect(start, end, **options))
        for texts in ([], self.snapshot(id="other"), self.snapshot(clipLimitApplied=True)):
            self.assertIsNone(self.inspect(0, 6, texts))

    def test_malformed_or_duplicate_native_clip_receipt_is_not_accepted(self):
        clip = {"id": "shape", "type": "shape", "enabled": True,
                "startTime": 6, "duration": 1}
        for clips in ([clip, clip], [{**clip, "duration": True}], [None]):
            with self.subTest(clips=clips):
                self.assertIsNone(self.inspect(0, 6, self.snapshot(clips=clips)))


if __name__ == "__main__":
    unittest.main()
