"""Read-only native-state facts; fixtures never imply creative acceptance."""
import copy
import json
from pathlib import Path
import tempfile
import unittest

from studio_next.native_editor_diagnostics import (
    describe_native_text_semantics, inspect_native_content,
    native_overlay_warning,
    native_content_diagnostics_source_verified,
)


def timeline():
    return {"id": "actual-timeline", "clipLimitApplied": False,
            "tracks": [{"id": "v1", "type": "video", "visible": True},
                       {"id": "a1", "type": "audio", "muted": False}],
            "clips": [{"id": "title", "type": "text", "trackId": "v1",
                       "textProperties": {"text": "PRIVATE TITLE"},
                       "transform": {"opacity": 0}, "enabled": True}]}


def receipt(value):
    return {"isError": False, "content": [{"type": "text", "text": json.dumps(value)}]}


class NativeContentDiagnosticsTests(unittest.TestCase):
    def test_zero_base_and_baked_zero_envelope_are_facts_not_forced_fixes(self):
        for transform, curve, expected in (
                ({"opacity": 0}, None, True),
                ({"opacity": 100}, [{"time": 0, "value": 0}, {"time": 2, "value": 0}], True),
                ({"opacity": 0}, [{"time": 0, "value": 0}, {"time": 1, "value": 100}], False),
                ({"opacity": 100}, [], False)):
            data = timeline()
            data["clips"][0]["transform"] = transform
            if curve is not None:
                data["clips"][0]["keyframes"] = {"opacity": curve}
            before = copy.deepcopy(data)
            report = inspect_native_content(receipt(data))
            with self.subTest(transform=transform, curve=curve):
                self.assertEqual(report["warning_counts"].get("opacity_envelope_zero", 0), int(expected))
                self.assertEqual(data, before)
                self.assertFalse(report["automatic_repairs"])
                self.assertFalse(report["physical_output_inspected"])
                self.assertFalse(report["artistic_quality_approved"])

    def test_native_razor_shifted_offscreen_keyframes_are_valid_not_malformed(self):
        # The native keyframe evaluator samples the eased segment using
        # clip-relative time. A second-half razor shifts the original
        # left endpoint negative rather than resampling a new curve.
        data = timeline()
        data["clips"][0]["keyframes"] = {"opacity": [
            {"time": -3.0, "value": 0, "easing": "easeInOut"},
            {"time": 5.0, "value": 0, "easing": "hold"},
        ]}
        zero = inspect_native_content(receipt(data))
        self.assertEqual(zero["warning_counts"]["opacity_envelope_zero"], 1)
        data["clips"][0]["keyframes"]["opacity"][1]["value"] = 100
        live = inspect_native_content(receipt(data))
        self.assertEqual(live["warning_counts"].get("opacity_envelope_zero", 0), 0)
        self.assertFalse(live["physical_output_inspected"])

    def test_hidden_disabled_muted_and_absent_lanes_are_reported_without_claiming_silence(self):
        data = timeline()
        data["clips"][0]["enabled"] = False
        data["tracks"][0]["visible"] = False
        data["tracks"][1]["muted"] = True
        report = inspect_native_content(receipt(data))
        self.assertEqual(report["warning_counts"], {
            "audio_track_muted": 1, "visual_clip_disabled": 1,
            "visual_track_hidden": 1, "opacity_envelope_zero": 1,
            "no_audio_type_clips_embedded_video_audio_unassessed": 1})
        data["tracks"].pop()
        self.assertEqual(inspect_native_content(receipt(data))["warning_counts"]["no_audio_tracks"], 1)
        self.assertFalse(report["audio_semantically_heard"])

    def test_truncated_inventory_cannot_prove_absent_audio_clips(self):
        data = timeline()
        data["clipLimitApplied"] = True
        report = inspect_native_content(receipt(data))
        self.assertFalse(report["clip_inventory_complete"])
        self.assertNotIn("no_audio_type_clips_embedded_video_audio_unassessed", report["warning_counts"])

    def test_results_are_bounded_and_do_not_echo_private_source_fields(self):
        data = timeline()
        original = data["clips"][0]
        data["clips"] = [{**original, "id": f"clip-{i}", "url": "/PRIVATE/path.mp4"}
                         for i in range(1000)]
        report = inspect_native_content(receipt(data), warning_limit=2)
        self.assertEqual(len(report["warnings"]), 2)
        self.assertEqual(report["warning_counts"]["opacity_envelope_zero"], 1000)
        self.assertTrue(report["warnings_truncated"])
        self.assertNotIn("PRIVATE", json.dumps(report))
        self.assertLess(len(json.dumps(report)), 2000)

    def test_malformed_or_failed_receipts_do_not_yield_content_facts(self):
        good = receipt(timeline())
        invalid = [None, {}, {**good, "isError": True}, {**good, "isError": "false"},
                   {**good, "is_error": True}, {**good, "content": []},
                   {"content": [{"type": "text", "text": '{"id":"one","id":"two"}'}]},
                   {"content": [{"type": "text", "text": "x" * (2 * 1024 * 1024 + 1)}]}]
        for value in invalid:
            with self.subTest(value=str(value)[:50]), self.assertRaises(ValueError):
                inspect_native_content(value)
        for limit in (True, 0, 33, 1.5, "2"):
            with self.subTest(limit=limit), self.assertRaises(ValueError):
                inspect_native_content(good, warning_limit=limit)

    def test_ambiguous_inventory_and_animation_fail_closed(self):
        changes = [
            lambda d: d.pop("clipLimitApplied"),
            lambda d: d["tracks"].append(copy.deepcopy(d["tracks"][0])),
            lambda d: d["clips"].append(copy.deepcopy(d["clips"][0])),
            lambda d: d["clips"][0].update(trackId="missing"),
            lambda d: d["clips"][0].update(enabled="false"),
            lambda d: d["clips"][0].update(transform={"opacity": True}),
            lambda d: d["clips"][0].update(transform={"opacity": 10**1000}),
            lambda d: d["clips"][0].update(transform=[]),
            lambda d: d["clips"][0].update(keyframes=[]),
            lambda d: d["clips"][0].update(keyframes={"opacity": [{"time": 0, "value": None}]}),
            lambda d: d["clips"][0].update(keyframes={"opacity": "zero"}),
            lambda d: d["clips"][0].update(keyframes={"opacity": [{"time": float("nan"), "value": 0}]}),
        ]
        for change in changes:
            data = timeline()
            change(data)
            with self.subTest(data=str(data)[:100]), self.assertRaises(ValueError):
                inspect_native_content(receipt(data))

    def test_semantic_description_changes_do_not_rewrite_schema_rules_or_original(self):
        schema = {"type": "object", "properties": {
            "transform": {"type": "object", "properties": {
                "opacity": {"type": "number"}, "positionY": {"type": "number"}}},
            "animationPreset": {"type": "string", "enum": ["fade", "none"]}}}
        original = copy.deepcopy(schema)
        for native_name in ("add_text_clip", "update_text_clip"):
            enriched = describe_native_text_semantics(native_name, schema)
            self.assertEqual(schema, original)
            self.assertIn("steady-state target",
                          enriched["properties"]["transform"]["properties"]["opacity"]["description"])
            y_semantics = enriched["properties"]["transform"]["properties"]["positionY"]["description"]
            # In original genuine model #47838945566, an acknowledged
            # bottom-aligned text clip at native Y=+130 rendered exactly
            # the original MP4. The model later changed it to Y=-130,
            # making the title visible only on the final unreviewed export.
            # Source-attested canvas direction, not a host-chosen position,
            # must reach the model before any optional title placement.
            self.assertIn("down", y_semantics.lower())
            self.assertIn("bottom-aligned", y_semantics)
            self.assertIn("out of frame", y_semantics)
            self.assertIn("negative", y_semantics.lower())
            for node in (enriched["properties"]["transform"]["properties"]["opacity"],
                         enriched["properties"]["transform"]["properties"]["positionY"],
                         enriched["properties"]["animationPreset"]):
                node.pop("description")
            self.assertEqual(enriched, original)
        with self.assertRaises(ValueError):
            describe_native_text_semantics("add_text_clip", {"type": "object"})

    def test_y_direction_survives_model_facing_native_tool_schema(self):
        # A helper warning that never reaches the real model's function
        # parameters cannot prevent the genuine off-frame placement failure.
        # Exercise the same provider function mapping as the native model
        # adapter; do not call an external model or change its tool grants.
        from studio_next.nvidia_native_tool_model import NvidiaNativeToolCreativeModel
        for name in ("add_text_clip", "update_text_clip"):
            with self.subTest(name=name):
                original_schema = {"type": "object", "properties": {
                    "transform": {"type": "object", "properties": {
                        "opacity": {"type": "number"},
                        "positionY": {"type": "number"},
                    }},
                    "animationPreset": {"type": "string", "enum": ["fade", "none"]},
                }}
                native = {"name": name, "description": "Source-pinned native text tool",
                          "input_schema": describe_native_text_semantics(
                              name, original_schema)}
                functions, routes = NvidiaNativeToolCreativeModel._tool_surface({
                    "available_actions": ["invoke"],
                    "compact_tool_catalog": False,
                    "actual_granted_native_tools": [name],
                    "host_native_tool_contracts": [native]})
                self.assertEqual(routes, {"zx7_native_" + name: ("invoke", name)})
                parameters = functions[0]["function"]["parameters"]
                forwarded = parameters["properties"]["inputs"]["properties"][
                    "transform"]["properties"]["positionY"]
                self.assertEqual(forwarded["type"], "number")
                self.assertIn("down", forwarded["description"].lower())
                self.assertIn("out of frame", forwarded["description"])
                self.assertNotIn("description",
                                 original_schema["properties"]["transform"][
                                     "properties"]["positionY"])

    def test_source_pinned_overlay_tool_warning_reaches_actual_model_function_schema(self):
        from studio_next.nvidia_native_tool_model import NvidiaNativeToolCreativeModel
        for native_name in ("add_text_clip", "add_shape_clip"):
            with self.subTest(native_name=native_name):
                warning = native_overlay_warning(native_name, add_track_granted=True)
                self.assertIn("SAME-TRACK OVERWRITE", warning)
                self.assertIn("original footage", warning)
                self.assertIn("add_track", warning[:256])
                self.assertLessEqual(len(warning), 256)
                schema = {"type": "object", "properties": {
                    "trackId": {"type": "string"}}, "required": []}
                native = {"name": native_name, "description": warning + "Real native clip creator",
                          "input_schema": schema}
                model_functions, routes = NvidiaNativeToolCreativeModel._tool_surface({
                    "available_actions": ["invoke"], "compact_tool_catalog": False,
                    "actual_granted_native_tools": [native_name],
                    "host_native_tool_contracts": [native]})
                self.assertEqual(routes, {"zx7_native_" + native_name: ("invoke", native_name)})
                model_description = model_functions[0]["function"]["description"]
                self.assertIn("original footage", model_description)
                self.assertIn("add_track", model_description)
                self.assertEqual(model_functions[0]["function"]["parameters"][
                    "properties"]["inputs"], schema)
        hidden = native_overlay_warning("add_text_clip", add_track_granted=False)
        self.assertIn("not granted", hidden)
        self.assertNotIn("add_track", hidden)
        for tool in ("get_project", "update_text_clip", "add_track", "save_project"):
            self.assertEqual(native_overlay_warning(tool, add_track_granted=True), "")
        with self.assertRaises(ValueError):
            native_overlay_warning("add_text_clip", add_track_granted="true")

    def test_source_attestation_checks_real_pin_and_rejects_arbitrary_paths(self):
        source = Path(__file__).resolve().parents[1] / "third_party" / "velorn"
        self.assertTrue(native_content_diagnostics_source_verified(source))
        self.assertFalse(native_content_diagnostics_source_verified(source / "electron"))
        with tempfile.TemporaryDirectory() as scratch:
            self.assertFalse(native_content_diagnostics_source_verified(Path(scratch)))
        self.assertFalse(native_content_diagnostics_source_verified(str(source)))


if __name__ == "__main__":
    unittest.main()
