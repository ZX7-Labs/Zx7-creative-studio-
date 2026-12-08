"""Credential-free contracts for native typed NVIDIA model -> common BODY."""
import base64
import hashlib
import json
from io import BytesIO
import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from studio_next.nvidia_native_tool_model import (
    NvidiaNativeToolCreativeModel, NvidiaOmniNativeToolCreativeModel,
    NVIDIA_OMNI_AUDIO_MODEL_ID, NATIVE_DIRECT_TOOL_SYSTEM, _provider_function,
)
from studio_next.nvidia_model import NvidiaConfigurationError, NvidiaModelSettings
from studio_next.providers import LocalModelOutputError


def _context(compact=False):
    return {
        "available_actions": ["search", "describe", "invoke"] if compact else
                             ["discover", "describe", "invoke"],
        "compact_tool_catalog": compact,
        "actual_granted_native_tools": ["get_project", "add_asset_to_timeline"],
        "selectable_native_tools": ["add_asset_to_timeline"] if compact else [],
        "inspectable_native_tools": [],
        "host_native_tool_contracts": [
            {"name": "add_asset_to_timeline",
             "description": "Add a real imported asset to the timeline",
             "input_schema": {"type": "object", "properties": {
                 "assetId": {"type": "string"},
                 "previewOnly": {"type": "boolean"}},
                 "required": ["assetId"], "additionalProperties": False}},
        ] if compact else [
            {"name": "get_project", "description": "Actual project state",
             "input_schema": {"type": "object", "properties": {},
                              "additionalProperties": False}},
            {"name": "add_asset_to_timeline",
             "description": "Place one imported asset",
             "input_schema": {"type": "object", "properties": {
                 "assetId": {"type": "string"},
                 "previewOnly": {"type": "boolean"}},
                 "required": ["assetId"], "additionalProperties": False}},
        ],
    }


def _reply(name, arguments, *, extra_calls=None):
    calls = [{"id": "call-1", "type": "function",
              "function": {"name": name, "arguments": arguments}}]
    calls.extend(extra_calls or [])
    return BytesIO(json.dumps({
        "choices": [{"finish_reason": "tool_calls", "message": {"tool_calls": calls}}],
        "usage": {"prompt_tokens": 111, "completion_tokens": 12, "total_tokens": 123},
    }).encode())


class NativeTypedNvidiaTransportTests(unittest.TestCase):
    def test_omni_joint_picture_wav_requires_both_consents_and_exact_shared_source(self):
        """Offline request formatting never certifies provider acceptance or semantics."""
        from io import BytesIO
        import wave
        sound = BytesIO()
        with wave.open(sound, "wb") as writer:
            writer.setnchannels(1)
            writer.setsampwidth(2)
            writer.setframerate(16000)
            writer.writeframes(b"\x02\x00" * 16000)
        wav = sound.getvalue()
        png = b"\x89PNG\r\n\x1a\n" + b"safe-picture-payload"
        digest = "a" * 64
        context = {"brief": "Assess the same scene's picture and original sound",
                   "native_picture_origin": "independently_verified_export_frame",
                   "observed_picture_sha256": [hashlib.sha256(png).hexdigest()],
                   "observed_picture_export_sha256": digest,
                   "audio_evidence": {
                       "export_sha256": digest,
                       "wav_sha256": hashlib.sha256(wav).hexdigest(),
                       "requested_start_seconds": 0,
                       "requested_duration_seconds": 1,
                       "observed_audio_duration_seconds": 1,
                       "preview_downmixed_and_resampled": True,
                       "exact_original_audio_pts_proven": False,
                   }}
        def make(image_ok, audio_ok):
            return NvidiaOmniNativeToolCreativeModel(
                NvidiaModelSettings(model_id=NVIDIA_OMNI_AUDIO_MODEL_ID),
                system_prompt=NATIVE_DIRECT_TOOL_SYSTEM,
                allow_image_upload=image_ok,
                allow_original_audio_upload=audio_ok)
        model = make(True, True)
        self.assertTrue(model.supports_joint_verified_av_input)
        messages = model._messages_with_audio(context, [("image/png", png)], [("audio/wav", wav)])
        parts = messages[1]["content"]
        self.assertEqual([p["type"] for p in parts], [
            "text", "text", "image_url", "text", "audio_url"])
        self.assertEqual(base64.b64decode(parts[2]["image_url"]["url"].split(",")[1]), png)
        self.assertEqual(base64.b64decode(parts[4]["audio_url"]["url"].split(",")[1]), wav)
        for consent in ((False, True), (True, False)):
            with self.subTest(consent=consent), self.assertRaises(NvidiaConfigurationError):
                make(*consent)._messages_with_audio(context, [("image/png", png)], [("audio/wav", wav)])
        for altered in (
            {**context, "observed_picture_export_sha256": "b" * 64},
            {**context, "observed_picture_sha256": ["c" * 64]},
            {**context, "native_picture_origin": "unverified_frame"},
            {**context, "audio_evidence": {**context["audio_evidence"], "export_sha256": "b" * 64}},
        ):
            with self.subTest(altered=altered), self.assertRaises(NvidiaConfigurationError):
                model._messages_with_audio(altered, [("image/png", png)], [("audio/wav", wav)])

    def test_real_host_schema_is_sent_as_provider_native_function_not_generic_envelope(self):
        captured = []
        class Opener:
            def open(self, request, timeout):
                captured.append(json.loads(request.data))
                return _reply(_provider_function("add_asset_to_timeline"),
                              '{"inputs":{"assetId":"native-source","previewOnly":false},'
                              '"reason":"Place original source"}')
        context = _context()
        with patch.dict(os.environ, {"NVIDIA_API_KEY": "nvapi-"+"A"*32}), patch(
                "studio_next.nvidia_model.build_opener", return_value=Opener()):
            model = NvidiaNativeToolCreativeModel(system_prompt="injected legacy instructions")
            decision = model.decide(context)
        self.assertEqual(decision, {
            "action": "invoke",
            "arguments": {"tool": "add_asset_to_timeline",
                          "inputs": {"assetId": "native-source", "previewOnly": False}},
            "reason": "Place original source"})
        self.assertEqual(model.last_call_usage["total_tokens"], 123)
        body = captured[0]
        self.assertEqual(body["tool_choice"], "required")
        self.assertFalse(body["parallel_tool_calls"])
        names = {t["function"]["name"] for t in body["tools"]}
        self.assertEqual(names, {_provider_function("get_project"),
                                 _provider_function("add_asset_to_timeline")})
        typed = next(t["function"]["parameters"] for t in body["tools"]
                     if t["function"]["name"] == _provider_function("add_asset_to_timeline"))
        self.assertEqual(list(typed["properties"]), ["inputs", "reason"])
        self.assertEqual(typed["properties"]["inputs"], context[
            "host_native_tool_contracts"][1]["input_schema"])
        self.assertNotIn("host_native_tool_contracts",
                         body["messages"][1]["content"])
        self.assertNotIn("nvapi-", json.dumps(body))
        self.assertNotIn("response_format", body)
        self.assertEqual(len(context["host_native_tool_contracts"]), 2)

    def test_super_vl_truncation_uses_bounded_direct_recovery_only_for_host_rejection(self):
        # Genuine Super VL #45731089541 spent two bounded recovery turns
        # generating truncated reasoning instead of one native tool call.
        # The provider documents a no-reasoning setting for this model.
        # Recover ONLY a host-recorded truncation; do not change ordinary
        # creative thinking, other providers, consent, or native grants.
        settings = NvidiaModelSettings(
            model_id="nvidia/nemotron-3.5-super-vl-120b-a12b",
            max_tokens=8192, sampling={"temperature": 1.0,
                                        "reasoning_effort": "low"})
        model = NvidiaNativeToolCreativeModel(settings, system_prompt="Native proof")
        base = _context()
        rejected = {"previous_model_json_rejected": True,
                    "reason_code": "truncated_tool_decision",
                    "no_native_dispatch": True,
                    "remaining_model_output_corrections": 1,
                    "return_one_unambiguous_json_object": True}
        cases = [
            (base, "low"),
            (dict(base, last_rejected_model_output_feedback=rejected), "none"),
            (dict(base, last_rejected_model_output_feedback={
                **rejected, "remaining_model_output_corrections": 0}), "none"),
            (dict(base, last_rejected_model_output_feedback={
                **rejected, "no_native_dispatch": False}), "low"),
            (dict(base, last_rejected_model_output_feedback={
                **rejected, "reason_code": "native_function_inputs_shape"}), "low"),
        ]
        wire = []

        class Opener:
            def open(self, request, timeout):
                wire.append(json.loads(request.data))
                return _reply(_provider_function("get_project"),
                              '{"inputs":{},"reason":"Observe the real project"}')

        for context, expected in cases:
            with self.subTest(expected=expected, feedback=context.get(
                    "last_rejected_model_output_feedback")), patch.dict(
                    os.environ, {"NVIDIA_API_KEY": "nvapi-" + "A" * 32}), patch(
                    "studio_next.nvidia_model.build_opener", return_value=Opener()):
                previous = len(wire)
                result = model.decide(context)
                self.assertEqual(len(wire), previous + 1)
                self.assertEqual(result["arguments"]["tool"], "get_project")
                self.assertEqual(wire[-1]["reasoning_effort"], expected)
                self.assertEqual(wire[-1]["max_tokens"], 8192)
                self.assertNotIn("chat_template_kwargs", wire[-1])
        self.assertEqual(model.settings.sampling["reasoning_effort"], "low")

        other = NvidiaNativeToolCreativeModel(
            NvidiaModelSettings(model_id="nvidia/nemotron-3-ultra-550b-a55b",
                                sampling={"reasoning_effort": "low"}),
            system_prompt="Independent provider")
        with patch.object(other, "_open_request", return_value=_reply(
                _provider_function("get_project"),
                '{"inputs":{},"reason":"Inspect current state"}')) as transport:
            other.decide(dict(base, last_rejected_model_output_feedback=rejected))
        self.assertEqual(transport.call_args.args[0]["reasoning_effort"], "low")

    def test_super_vl_verified_delivery_shortens_reasoning_without_forcing_finish(self):
        """Real G1: after a verified A/V pair, extra 8192-token reasoning
        can truncate a tool call and destroy the opportunity to deliver.
        Host evidence must be current, and the Brain must still choose which
        one of its currently offered functions to call.
        """
        model = NvidiaNativeToolCreativeModel(
            NvidiaModelSettings(
                model_id="nvidia/nemotron-3.5-super-vl-120b-a12b",
                max_tokens=8192,
                sampling={"temperature": 1.0, "reasoning_effort": "low"}),
            system_prompt=NATIVE_DIRECT_TOOL_SYSTEM)
        base = _context(compact=True)
        valid = {
            "available_actions": ["search", "describe", "invoke", "finish"],
            "current_required_host_evidence_satisfied": True,
            "delivery_decision": {"state": "ready_to_finish", "ready_since_turn": 26},
            "decision_turn_budget": {"maximum": 48, "remaining_including_current": 21},
        }
        cases = [
            ("current-pair", dict(base, **valid), "none"),
            ("model-still-can-edit", dict(base, **valid), "none"),
            ("pair-revoked", dict(base, **{**valid,
                "delivery_decision": {"state": "verification_required_again",
                                      "ready_since_turn": 26}}), "low"),
            ("no-host-attestation", dict(base, **{**valid,
                "current_required_host_evidence_satisfied": False}), "low"),
            ("finish-not-offered", dict(base, **{**valid,
                "available_actions": ["search", "describe", "invoke"]}), "low"),
            ("no-readiness-state", dict(base,
                available_actions=valid["available_actions"],
                current_required_host_evidence_satisfied=True), "low"),
        ]
        wire = []
        class Opener:
            def __init__(self, function):
                self.function = function
            def open(self, request, timeout):
                wire.append(json.loads(request.data))
                return _reply(
                    self.function,
                    '{"summary":"Deliver verified synthetic revision","reason":"Checked actual A/V"}'
                    if self.function == "zx7_finish_verified_session" else
                    '{"inputs":{"assetId":"native-source","previewOnly":false},'
                    '"reason":"Model chooses further native editing"}')

        for label, context, expected in cases:
            function = ("zx7_finish_verified_session" if label == "current-pair"
                        else _provider_function("add_asset_to_timeline"))
            with self.subTest(case=label), patch.dict(
                    os.environ, {"NVIDIA_API_KEY": "nvapi-" + "A" * 32}), patch(
                    "studio_next.nvidia_model.build_opener",
                    return_value=Opener(function)):
                decision = model.decide(context)
                self.assertEqual(wire[-1]["reasoning_effort"], expected)
                self.assertEqual(wire[-1]["max_tokens"], 8192)
                self.assertEqual(wire[-1]["tool_choice"], "required")
                offered = {t["function"]["name"] for t in wire[-1]["tools"]}
                self.assertIn(_provider_function("add_asset_to_timeline"), offered)
                self.assertEqual("zx7_finish_verified_session" in offered,
                                 "finish" in context["available_actions"])
                self.assertEqual(decision["action"],
                                 "finish" if label == "current-pair" else "invoke")
        self.assertEqual(model.settings.sampling["reasoning_effort"], "low")

    def test_latest_native_read_reuses_only_one_exact_wire_snapshot(self):
        model = NvidiaNativeToolCreativeModel(system_prompt="Native test")
        latest = ["Native timeline with current clip identity"]
        snapshot = {"tool": "get_timeline", "result_texts": latest.copy()}
        for snapshots, linked in (
                ([snapshot], True),
                ([{"tool": "get_timeline", "result_texts": ["Partial timeline"]}], False),
                ([snapshot, dict(snapshot, tool="get_project")], False)):
            with self.subTest(snapshots=snapshots):
                context = dict(_context(), last_native_result_texts=latest,
                               native_read_snapshot_cache=snapshots)
                reply = _reply(_provider_function("get_project"),
                               '{"inputs":{},"reason":"Inspect project"}')
                with patch.object(model, "_open_request", return_value=reply) as request:
                    model.decide(context)
                sent = json.loads(request.call_args.args[0]["messages"][1]["content"])
                self.assertEqual(sent["native_read_snapshot_cache"], snapshots)
                if linked:
                    self.assertNotIn("last_native_result_texts", sent)
                    self.assertEqual(sent["last_native_result_texts_in_read_snapshot"],
                                     "get_timeline")
                else:
                    self.assertEqual(sent["last_native_result_texts"], latest)
                    self.assertNotIn("last_native_result_texts_in_read_snapshot", sent)
                self.assertEqual(context["last_native_result_texts"], latest)

    def test_native_recovery_requests_one_function_call_instead_of_plain_json(self):
        model = NvidiaNativeToolCreativeModel(system_prompt="Native test")
        feedback = {"return_one_unambiguous_json_object": True,
                    "reason_code": "native_function_inputs_shape",
                    "no_native_dispatch": True,
                    "remaining_model_output_corrections": 1}
        context = dict(_context(), last_rejected_model_output_feedback=feedback)
        reply = _reply(_provider_function("get_project"),
                       json.dumps({"inputs": {}, "reason": "Inspect project"}))
        with patch.object(model, "_open_request", return_value=reply) as request:
            model.decide(context)
        payload = request.call_args.args[0]
        sent = json.loads(payload["messages"][1]["content"])["last_rejected_model_output_feedback"]
        self.assertNotIn("return_one_unambiguous_json_object", sent)
        self.assertTrue(sent["choose_one_offered_function_call"])
        self.assertEqual(sent["required_native_function_arguments"],
                         {"inputs": "object (use {} for no inputs)", "reason": "nonempty string"})
        self.assertEqual(sent["reason_code"], feedback["reason_code"])
        self.assertEqual(sent["remaining_model_output_corrections"], 1)
        self.assertTrue(sent["no_native_dispatch"])
        self.assertTrue(feedback["return_one_unambiguous_json_object"])

    def test_omni_shape_recovery_uses_only_actual_offered_function_fields(self):
        """Use one native argument shape after a real hybrid response."""
        model = NvidiaNativeToolCreativeModel(
            NvidiaModelSettings(model_id=NVIDIA_OMNI_AUDIO_MODEL_ID, sampling={}),
            system_prompt=NATIVE_DIRECT_TOOL_SYSTEM)
        feedback = {"return_one_unambiguous_json_object": True,
                    "reason_code": "native_function_inputs_shape",
                    "no_native_dispatch": True,
                    "remaining_model_output_corrections": 1}
        context = dict(_context(), last_rejected_model_output_feedback=feedback)
        reply = _reply(_provider_function("add_asset_to_timeline"),
                       '{"inputs":{"assetId":"original","previewOnly":false},"reason":"Place source"}')
        with patch.object(model, "_open_request", return_value=reply) as remote:
            selected = model.decide(context)
        self.assertEqual(selected["arguments"], {
            "tool": "add_asset_to_timeline",
            "inputs": {"assetId": "original", "previewOnly": False},
        })
        payload = remote.call_args.args[0]
        native_function = next(
            x["function"] for x in payload["tools"]
            if x["function"]["name"] == _provider_function("add_asset_to_timeline"))
        self.assertEqual(set(native_function["parameters"]["properties"]),
                         {"inputs", "reason"})
        self.assertEqual(native_function["parameters"]["properties"]["inputs"],
                         context["host_native_tool_contracts"][1]["input_schema"])
        self.assertIn("Use an inputs property ONLY if", payload["messages"][0]["content"])
        sent = json.loads(payload["messages"][1]["content"])[
            "last_rejected_model_output_feedback"]
        self.assertEqual(sent["required_native_function_arguments"],
                         {"inputs": "object (use {} for no inputs)", "reason": "nonempty string"})
        mixed = _reply(_provider_function("add_asset_to_timeline"),
                       '{"inputs":{"assetId":"original"},"previewOnly":false,"reason":"Place source"}')
        with patch.object(model, "_open_request", return_value=mixed):
            with self.assertRaisesRegex(LocalModelOutputError, "native_function_inputs_shape"):
                model.decide(context)
        self.assertEqual(sent["remaining_model_output_corrections"], 1)
        self.assertTrue(sent["no_native_dispatch"])
        self.assertTrue(feedback["return_one_unambiguous_json_object"])

    def test_omni_missing_reason_keeps_wrapped_format_on_final_correction(self):
        model = NvidiaNativeToolCreativeModel(
            NvidiaModelSettings(model_id=NVIDIA_OMNI_AUDIO_MODEL_ID, sampling={}),
            system_prompt=NATIVE_DIRECT_TOOL_SYSTEM)
        context = dict(_context(), last_rejected_model_output_feedback={
            "return_one_unambiguous_json_object": True,
            "reason_code": "native_function_missing_reason",
            "no_native_dispatch": True,
            "remaining_model_output_corrections": 0,
        })
        reply = _reply(_provider_function("get_project"),
                       '{"inputs":{},"reason":"Inspect current project"}')
        with patch.object(model, "_open_request", return_value=reply) as remote:
            result = model.decide(context)
        self.assertEqual(result["arguments"], {"tool": "get_project", "inputs": {}})
        payload = remote.call_args.args[0]
        functions = [item["function"] for item in payload["tools"]
                     if item["function"]["name"].startswith("zx7_native_")]
        self.assertTrue(functions)
        for function in functions:
            self.assertEqual(function["parameters"]["required"], ["inputs", "reason"])
            self.assertEqual(set(function["parameters"]["properties"]), {"inputs", "reason"})
        sent = json.loads(payload["messages"][1]["content"])["last_rejected_model_output_feedback"]
        self.assertEqual(sent["required_native_function_arguments"],
                         {"inputs": "object (use {} for no inputs)", "reason": "nonempty string"})
        with patch.object(model, "_open_request", return_value=_reply(
                _provider_function("get_project"), '{"inputs":{}}')):
            with self.assertRaisesRegex(LocalModelOutputError, "native_function_missing_reason"):
                model.decide(context)

    def test_selected_indexed_tools_are_the_only_native_functions_and_search_is_available(self):
        context = _context(compact=True)
        functions, mapping = NvidiaNativeToolCreativeModel._tool_surface(context)
        self.assertEqual({x["function"]["name"] for x in functions},
                         {_provider_function("add_asset_to_timeline"),
                          "zx7_search_host_capabilities"})
        self.assertNotIn(_provider_function("get_project"), mapping)
        # The host-authorized multi-tool path is discoverable to the actual
        # indexed NVIDIA transport; no new provider function/API is invented.
        batch = next(x["function"] for x in functions
                     if x["function"]["name"] == "zx7_search_host_capabilities")
        self.assertIn("ids:native/get_timeline,native/set_clip_style",
                      batch["description"])
        self.assertEqual(set(batch["parameters"]["properties"]),
                         {"query", "limit", "reason"})
        self.assertEqual(set(batch["parameters"]["required"]),
                         {"query", "reason"})
        self.assertTrue(batch["parameters"]["additionalProperties"] is False)

    def test_host_grant_mismatch_duplicate_names_and_bad_schemas_rejected_before_network(self):
        model = NvidiaNativeToolCreativeModel(system_prompt="ignored")
        failing = [
            dict(_context(), host_native_tool_contracts=[
                {"name": "delete_all", "description": "", "input_schema": {"type": "object"}}]),
            dict(_context(), host_native_tool_contracts=
                 _context()["host_native_tool_contracts"] * 2),
            dict(_context(), host_native_tool_contracts=[
                {"name": "get_project", "description": "",
                 "input_schema": {"type": "array"}}]),
            dict(_context(), actual_granted_native_tools=["get_project"]),
            dict(_context(), compact_tool_catalog="false"),
        ]
        with patch("studio_next.nvidia_model.build_opener") as opener:
            for context in failing:
                with self.subTest(context=str(context)[:40]), self.assertRaises(
                        NvidiaConfigurationError):
                    model.decide(context)
            opener.assert_not_called()

    def test_wire_context_exposes_only_current_provider_function_surface(self):
        # The controller may retain a real host grant/search candidate after
        # a one-shot/current save becomes ineligible. The provider's tools
        # array is authoritative for this decision, not historical names.
        import copy
        for compact in (False, True):
            with self.subTest(compact=compact):
                context = _context(compact)
                context["host_native_tool_contracts"] = [
                    spec for spec in context["host_native_tool_contracts"]
                    if spec["name"] == "add_asset_to_timeline"]
                grant_key = ("selectable_native_tools" if compact
                             else "actual_granted_native_tools")
                context[grant_key].append("save_project")
                context["host_selected_native_input_hints"] = [
                    {"tool": "save_project", "input_properties": []}]
                context["last_native_result_texts"] = ["A previous save was acknowledged."]
                before = copy.deepcopy(context)
                model = NvidiaNativeToolCreativeModel(
                    NvidiaModelSettings(model_id=NVIDIA_OMNI_AUDIO_MODEL_ID,
                                        sampling={}),
                    system_prompt=NATIVE_DIRECT_TOOL_SYSTEM)
                with patch.object(model, "_open_request", return_value=_reply(
                        _provider_function("add_asset_to_timeline"),
                        '{"assetId":"original","previewOnly":false,"reason":"Place source"}')) as remote:
                    chosen = model.decide(context)
                self.assertEqual(chosen["arguments"]["tool"], "add_asset_to_timeline")
                payload = remote.call_args.args[0]
                sent = json.loads(payload["messages"][1]["content"])
                self.assertEqual(sent["current_provider_function_names"],
                                 [t["function"]["name"] for t in payload["tools"]])
                self.assertEqual(sent["selectable_native_tools"], ["add_asset_to_timeline"])
                self.assertEqual(set(sent["available_actions"]),
                                 {"invoke", "search"} if compact else {"invoke"})
                self.assertNotIn("actual_granted_native_tools", sent)
                self.assertNotIn("host_selected_native_input_hints", sent)
                self.assertEqual(sent["last_native_result_texts"], before["last_native_result_texts"])
                self.assertEqual(context, before)

    def test_invalid_provider_function_envelopes_have_distinct_value_free_classification(self):
        context = _context()
        context["actual_granted_native_tools"].append("save_project")
        for function, code in (
            ({"name": _provider_function("save_project"), "arguments": "{}"},
             "native_function_not_currently_offered"),
            ({"name": "OWNER_PRIVATE_UNRECOGNIZED_NAME", "arguments": "{}"},
             "unknown_or_ungranted_native_function"),
            ({"name": _provider_function("get_project"), "arguments": {"private": "OWNER_PRIVATE"}},
             "invalid_native_function_arguments"),
            ({"name": ["OWNER_PRIVATE"], "arguments": "{}"}, "invalid_native_tool_envelope"),
            ("OWNER_PRIVATE", "invalid_native_tool_envelope"),
        ):
            with self.subTest(code=code, shape=type(function).__name__):
                reply = BytesIO(json.dumps({"choices": [{"finish_reason": "tool_calls",
                    "message": {"tool_calls": [{"type": "function", "function": function}]}}]}).encode())
                model = NvidiaNativeToolCreativeModel(system_prompt="Offline test")
                with patch.object(model, "_open_request", return_value=reply):
                    with self.assertRaises(LocalModelOutputError) as raised:
                        model.decide(context)
                self.assertEqual(raised.exception.code, code)
                self.assertNotIn("OWNER_PRIVATE", str(raised.exception))

    def test_unknown_or_double_tool_call_never_creates_native_decision(self):
        for bad_name, extra in (
            ("unknown_tool", None),
            (_provider_function("get_project"), [
                {"id": "call-2", "type": "function", "function": {
                    "name": _provider_function("get_project"), "arguments": "{}"}}]),
        ):
            class Opener:
                def open(self, request, timeout):
                    return _reply(bad_name,
                                  '{"inputs":{},"reason":"actual model choice"}',
                                  extra_calls=extra)
            with self.subTest(bad_name=bad_name), patch.dict(
                    os.environ, {"NVIDIA_API_KEY": "nvapi-"+"B"*32}), patch(
                    "studio_next.nvidia_model.build_opener", return_value=Opener()):
                with self.assertRaises(LocalModelOutputError):
                    NvidiaNativeToolCreativeModel(system_prompt="test").decide(_context())

    def test_json_duplicate_keys_untyped_inputs_and_fake_reason_never_execute(self):
        malformed = [
            '{"inputs":{},"reason":"A","reason":"B"}',
            '{"inputs":[],"reason":"A"}',
            '{"inputs":{},"reason":"   "}',
            '{"inputs":{},"reason":"A","unexpected":"arg"}',
        ]
        for value in malformed:
            class Opener:
                def open(self, request, timeout):
                    return _reply(_provider_function("get_project"), value)
            with self.subTest(value=value), patch.dict(
                    os.environ, {"NVIDIA_API_KEY": "nvapi-"+"C"*32}), patch(
                    "studio_next.nvidia_model.build_opener", return_value=Opener()):
                with self.assertRaises(LocalModelOutputError):
                    NvidiaNativeToolCreativeModel(system_prompt="test").decide(_context())

    def test_native_malformed_argument_layout_never_leaks_model_values(self):
        """Only typed/count metadata crosses the rejected-provider boundary."""
        failures = (
            ({"assetId": "OWNER_PRIVATE_MEDIA", "previewOnly": False,
              "reason": "OWNER_PRIVATE_REASON"},
             "inputs=missing reason=string native_direct=2 unknown=0 nested_native=0"),
            ({"inputs": ["OWNER_PRIVATE_MEDIA"], "reason": "OWNER_PRIVATE_REASON"},
             "inputs=array reason=string native_direct=0 unknown=0 nested_native=0"),
            ({"inputs": {"assetId": "OWNER_PRIVATE_MEDIA"},
              "reason": "OWNER_PRIVATE_REASON",
              "OWNER_PRIVATE_FIELD": "OWNER_PRIVATE_MEDIA"},
             "inputs=object reason=string native_direct=0 unknown=1 nested_native=1"),
        )
        for args, expected in failures:
            response = _reply(_provider_function("add_asset_to_timeline"),
                              json.dumps(args))
            model = NvidiaNativeToolCreativeModel(system_prompt="Offline fixture")
            with self.subTest(expected=expected), patch.object(
                    model, "_open_request", return_value=response):
                with self.assertRaises(LocalModelOutputError) as raised:
                    model.decide(_context())
                detail = str(raised.exception)
                self.assertEqual(raised.exception.code, "native_function_inputs_shape")
                self.assertIn(expected, detail)
                for private in ("OWNER_PRIVATE_MEDIA", "OWNER_PRIVATE_REASON",
                                "OWNER_PRIVATE_FIELD"):
                    self.assertNotIn(private, detail)

    def test_host_finish_requires_actual_evidence_not_a_model_claim(self):
        context = _context()
        functions, mapping = NvidiaNativeToolCreativeModel._tool_surface(context)
        self.assertNotIn("zx7_finish_verified_session", mapping)
        context["available_actions"].append("finish")
        functions, mapping = NvidiaNativeToolCreativeModel._tool_surface(context)
        self.assertIn("zx7_finish_verified_session", mapping)
        self.assertIn("zx7_finish_verified_session",
                      [x["function"]["name"] for x in functions])
        finish = next(x["function"] for x in functions
                      if x["function"]["name"] == "zx7_finish_verified_session")
        self.assertNotIn("verified revision", finish["description"])

    def test_provider_receives_ready_and_revoked_delivery_choices(self):
        model = NvidiaNativeToolCreativeModel(system_prompt="Native proof")
        context = _context(compact=True)
        edit = _provider_function("add_asset_to_timeline")
        finish = "zx7_finish_verified_session"
        for state, ready in (("ready_to_finish", True),
                             ("verification_required_again", False)):
            with self.subTest(state=state):
                context["delivery_decision"] = {"state": state, "ready_since_turn": 30}
                if ready:
                    context["available_actions"].append("finish")
                else:
                    context["available_actions"].remove("finish")
                response = (_reply(finish, '{"summary":"Current cut","reason":"Fulfills brief"}')
                            if ready else _reply(edit, '{"inputs":{"assetId":"source"},'
                                                 '"reason":"Improve current composition"}'))
                with patch.object(model, "_open_request", return_value=response) as request:
                    decision = model.decide(context)
                payload = request.call_args.args[0]
                message = json.loads(payload["messages"][1]["content"])
                functions = {item["function"]["name"]: item["function"] for item in payload["tools"]}
                self.assertEqual(message["delivery_decision"], context["delivery_decision"])
                self.assertEqual(finish in functions, ready)
                self.assertIn(edit, functions)
                if ready:
                    self.assertIn("current verified revision", functions[finish]["description"])
                self.assertEqual(decision["action"], "finish" if ready else "invoke")

    def test_real_native_jpeg_is_sent_with_correct_provenance_and_no_export_claim(self):
        """Source-pinned editable-timeline JPEG is visually reviewable by
        NVIDIA but must never impersonate a verified decoded export frame.
        A mocked HTTP boundary proves transport formatting, NOT live vision
        quality or model autonomy.
        """
        import base64
        import hashlib
        jpeg = b"\xff\xd8\xff\xe0" + b"synthetic-renderer-JPEG" + b"\xff\xd9"
        sha = hashlib.sha256(jpeg).hexdigest()
        ctx = {**_context(),
               "native_picture_origin":
                   "live_editable_timeline_preview_not_verified_export",
               "observed_picture_sha256": [sha],
               "missing_completion_evidence": [
                   "physical_export_verified", "verified_export_frame_observed"]}
        recorded = []
        class Opener:
            def open(self, request, timeout):
                recorded.append(json.loads(request.data))
                return _reply(_provider_function("get_project"),
                              '{"inputs":{},"reason":"Read current native project"}')
        with patch.dict(os.environ, {"NVIDIA_API_KEY": "nvapi-"+"E"*32}), patch(
                "studio_next.nvidia_model.build_opener", return_value=Opener()):
            model = NvidiaNativeToolCreativeModel(
                system_prompt="Trusted actual editor model",
                allow_image_upload=True)
            answer = model.decide_with_images(ctx, [("image/jpeg", jpeg)])
        self.assertEqual(answer["arguments"]["tool"], "get_project")
        self.assertEqual(len(recorded), 1)
        payload = recorded[0]
        self.assertEqual(payload["tool_choice"], "required")
        self.assertFalse(payload["parallel_tool_calls"])
        text, label, image = payload["messages"][1]["content"]
        self.assertEqual(text["type"], "text")
        facts = json.loads(text["text"])
        self.assertEqual(facts["native_picture_origin"],
                         "live_editable_timeline_preview_not_verified_export")
        self.assertIn("physical_export_verified",
                      facts["missing_completion_evidence"])
        self.assertEqual(json.loads(label["text"])["sha256"], sha)
        self.assertEqual(image["type"], "image_url")
        self.assertEqual(image["image_url"]["url"].split(",", 1)[0],
                         "data:image/jpeg;base64")
        self.assertEqual(base64.b64decode(
            image["image_url"]["url"].split(",", 1)[1]), jpeg)
        self.assertNotIn("nvapi-", json.dumps(payload))
        self.assertFalse(ctx.get("physical_export_verified", False))

    def test_synthetic_image_upload_only_with_explicit_host_permission(self):
        from hashlib import sha256
        img = b"\\x89PNG\\r\\n\\x1a\\n" + b"synthetic-test-frame"
        entry = {"job_id": "export-test", "path": "frame.png", "sha256": sha256(img).hexdigest()}
        ctx = dict(_context(), picture_evidence=[entry])
        model = NvidiaNativeToolCreativeModel(system_prompt="ignored")
        with self.assertRaises(NvidiaConfigurationError):
            model.decide_with_images(ctx, [("image/png", img)])
        model = NvidiaNativeToolCreativeModel(system_prompt="ignored", allow_image_upload=True)
        with patch.dict(os.environ, {"NVIDIA_API_KEY": "nvapi-"+"D"*32}):
            with self.assertRaises(NvidiaConfigurationError):
                model.decide_with_images(
                    dict(ctx, picture_evidence=[dict(entry, sha256="0"*64)]),
                    [("image/png", img)])


class OmniOriginalWavNativeToolTests(unittest.TestCase):
    @staticmethod
    def _wav():
        from io import BytesIO
        import wave
        output = BytesIO()
        with wave.open(output, "wb") as track:
            track.setnchannels(1)
            track.setsampwidth(2)
            track.setframerate(16000)
            track.writeframes(bytes([1, 0]) * 400)
        return output.getvalue()

    @staticmethod
    def _model(*, allowed=False):
        return NvidiaOmniNativeToolCreativeModel(
            NvidiaModelSettings(
                model_id=NVIDIA_OMNI_AUDIO_MODEL_ID,
                sampling={"chat_template_kwargs": {"enable_thinking": False}}),
            system_prompt="Inspect authorized native footage and sound",
            allow_original_audio_upload=allowed)

    @staticmethod
    def _timed_evidence(sample):
        return {
            "wav_sha256": hashlib.sha256(sample).hexdigest(),
            "export_sha256": "a" * 64,
            "requested_start_seconds": 1.5,
            "requested_duration_seconds": 0.025,
            "observed_audio_duration_seconds": 0.025,
            "preview_downmixed_and_resampled": True,
            "exact_original_audio_pts_proven": False,
        }

    def test_omni_uses_auto_preserves_schema_and_rejects_text_only(self):
        model = self._model()
        ctx = _context()
        schema = ctx["host_native_tool_contracts"][1]["input_schema"]
        schema["properties"]["frames"] = {"type": "array", "uniqueItems": True,
                                          "items": {"type": "number"}}
        reply = BytesIO(b'{"choices":[{"message":{"content":"done"}}]}')
        with patch.object(model, "_open_request", return_value=reply) as remote:
            with self.assertRaisesRegex(LocalModelOutputError, "missing_or_multiple"):
                model.decide(ctx)
        body = remote.call_args.args[0]
        self.assertEqual(body["tool_choice"], "auto")
        self.assertEqual(body["tools"][1]["function"]["parameters"]["properties"]["frames"],
                         schema["properties"]["frames"])

    def test_omni_required_native_fields_are_direct_and_lossless(self):
        model = self._model()
        ctx = _context()
        schema = ctx["host_native_tool_contracts"][1]["input_schema"]
        reply = _reply(_provider_function("add_asset_to_timeline"),
                       '{"assetId":"native-source","previewOnly":false,"reason":"Place source"}')
        with patch.object(model, "_open_request", return_value=reply) as remote:
            decision = model.decide(ctx)
        self.assertEqual(decision["arguments"], {"tool": "add_asset_to_timeline",
                         "inputs": {"assetId": "native-source", "previewOnly": False}})
        parameters = remote.call_args.args[0]["tools"][1]["function"]["parameters"]
        self.assertEqual(parameters["properties"]["assetId"], schema["properties"]["assetId"])
        self.assertEqual(parameters["required"], ["assetId", "reason"])
        self.assertNotIn("inputs", parameters["properties"])
        self.assertFalse(parameters["additionalProperties"])

    def test_omni_direct_native_fields_reject_unknown_missing_or_mixed_shapes(self):
        model = self._model()
        for args in ({"reason": "edit"}, {"previewOnly": False, "reason": "edit"},
                     {"assetId": "x", "reason": "edit", "extra": True},
                     {"assetId": "x", "inputs": {}, "reason": "edit"},
                     {"inputs": {}, "reason": "edit"}):
            with self.subTest(args=args), patch.object(model, "_open_request",
                    return_value=_reply(_provider_function("add_asset_to_timeline"), json.dumps(args))):
                with self.assertRaisesRegex(LocalModelOutputError, "native_function_inputs_shape"):
                    model.decide(_context())

    def test_omni_optional_direct_fields_and_explicit_empty_wrapper(self):
        model = self._model()
        ctx = _context()
        ctx["host_native_tool_contracts"][0]["input_schema"] = {
            "type": "object", "properties": {"previewOnly": {"type": "boolean"}}}
        for args, expected in (({"previewOnly": False, "reason": "inspect"}, {"previewOnly": False}),
                               ({"inputs": {}, "reason": "inspect"}, {})):
            with self.subTest(args=args), patch.object(model, "_open_request",
                    return_value=_reply(_provider_function("get_project"), json.dumps(args))):
                self.assertEqual(model.decide(ctx)["arguments"]["inputs"], expected)

    def test_omni_exact_empty_schema_reason_only_is_a_complete_decision(self):
        model = self._model()
        for extra in ({}, {"additionalProperties": False},
                      {"additionalProperties": False, "required": []}):
            with self.subTest(extra=extra):
                ctx = _context()
                # Pinned Velorn get_project omits additionalProperties;
                # controller preflight explicitly closes declared objects.
                ctx["host_native_tool_contracts"][0]["input_schema"] = {
                    "type": "object", "properties": {}, **extra}
                reply = _reply(_provider_function("get_project"),
                               '{"reason":"Inspect project"}')
                with patch.object(model, "_open_request", return_value=reply) as remote:
                    decision = model.decide(ctx)
                self.assertEqual(decision, {"action": "invoke", "arguments": {
                    "tool": "get_project", "inputs": {}}, "reason": "Inspect project"})
                parameters = remote.call_args.args[0]["tools"][0]["function"]["parameters"]
                self.assertEqual(set(parameters["properties"]), {"reason"})
                self.assertEqual(parameters["required"], ["reason"])
                self.assertFalse(parameters["additionalProperties"])

    def test_omni_omitted_arguments_never_guess_native_values(self):
        model = self._model()
        for schema in (
            {"type": "object", "properties": {"assetId": {"type": "string"}},
             "required": ["assetId"], "additionalProperties": False},
            {"type": "object", "properties": {"previewOnly": {"type": "boolean"}},
             "additionalProperties": False},
            {"type": "object", "properties": {}, "additionalProperties": True},
            {"type": "object", "properties": {}, "additionalProperties": False,
             "minProperties": 1},
        ):
            ctx = _context()
            ctx["host_native_tool_contracts"][0]["input_schema"] = schema
            with self.subTest(schema=schema), patch.object(model, "_open_request",
                    return_value=_reply(_provider_function("get_project"),
                                        '{"reason":"Inspect project"}')):
                with self.assertRaisesRegex(LocalModelOutputError, "native_function_inputs_shape"):
                    model.decide(ctx)

    def test_omni_exact_empty_schema_rejects_extra_or_nonempty_arguments(self):
        model = self._model()
        for value in ('{"reason":"Inspect","unexpected":1}',
                      '{"reason":"Inspect","inputs":{"assetId":"x"}}',
                      '{"reason":"Inspect","inputs":null}'):
            with self.subTest(value=value), patch.object(model, "_open_request",
                    return_value=_reply(_provider_function("get_project"), value)):
                with self.assertRaisesRegex(LocalModelOutputError, "native_function_inputs_shape"):
                    model.decide(_context())

    def test_consent_false_wrong_model_and_ambiguous_custody_reject_before_network(self):
        sample = self._wav()
        digest = hashlib.sha256(sample).hexdigest()
        context = {**_context(), "audio_evidence": self._timed_evidence(sample)}
        with self.assertRaises(NvidiaConfigurationError):
            NvidiaOmniNativeToolCreativeModel(
                NvidiaModelSettings(), system_prompt="no",
                allow_original_audio_upload=True)
        with patch("studio_next.nvidia_model.build_opener") as network:
            model = self._model()
            with self.assertRaises(NvidiaConfigurationError):
                model.decide_with_audio(context, [("audio/wav", sample)])
            permitted = self._model(allowed=True)
            for evidence, raw in (
                ({**context["audio_evidence"], "wav_sha256": "b" * 64}, sample),
                ({**context["audio_evidence"], "export_sha256": "malformed"}, sample),
                ({**context["audio_evidence"], "requested_start_seconds": True}, sample),
                ({**context["audio_evidence"], "requested_duration_seconds": -1}, sample),
                ({**context["audio_evidence"], "requested_duration_seconds": 5}, sample),
                ({**context["audio_evidence"], "observed_audio_duration_seconds": 5}, sample),
                ({**context["audio_evidence"], "exact_original_audio_pts_proven": True}, sample),
                ({**context["audio_evidence"], "preview_downmixed_and_resampled": False}, sample),
                (context["audio_evidence"], b"Not a real wave"),
            ):
                with self.subTest(evidence=evidence, size=len(raw)):
                    with self.assertRaises(NvidiaConfigurationError):
                        permitted.decide_with_audio(
                            {**_context(), "audio_evidence": evidence},
                            [("audio/wav", raw)])
            with self.assertRaises(NvidiaConfigurationError):
                permitted.decide_with_audio(context, [("audio/wav", sample)] * 2)
            network.assert_not_called()

    def test_sha_bound_raw_wav_enters_only_separately_opted_in_omni_tool_request(self):
        sample = self._wav()
        digest = hashlib.sha256(sample).hexdigest()
        original = {**_context(), "audio_evidence": self._timed_evidence(sample)}
        captured = []
        class Opener:
            def open(self, request, timeout):
                captured.append(json.loads(request.data))
                return _reply(_provider_function("get_project"),
                              '{"inputs":{},"reason":"Inspect timed real audio evidence"}')
        with patch.dict(os.environ, {"NVIDIA_API_KEY": "nvapi-" + "Z" * 32}), patch(
                "studio_next.nvidia_model.build_opener", return_value=Opener()):
            result = self._model(allowed=True).decide_with_audio(
                original, [("audio/wav", sample)])
        self.assertEqual(result["action"], "invoke")
        self.assertEqual(result["arguments"], {"tool": "get_project", "inputs": {}})
        parts = captured[0]["messages"][1]["content"]
        self.assertEqual([part["type"] for part in parts], ["text", "text", "audio_url"])
        sound_receipt = json.loads(parts[1]["text"])
        self.assertEqual(sound_receipt["original_wav_sha256"], digest)
        self.assertEqual(sound_receipt["requested_start_seconds"], 1.5)
        self.assertEqual(sound_receipt["requested_duration_seconds"], 0.025)
        self.assertEqual(sound_receipt["observed_audio_duration_seconds"], 0.025)
        self.assertTrue(sound_receipt["preview_downmixed_and_resampled"])
        self.assertFalse(sound_receipt["exact_original_audio_pts_proven"])
        self.assertEqual(base64.b64decode(parts[2]["audio_url"]["url"].split(",", 1)[1]),
                         sample)
        self.assertNotIn("host_native_tool_contracts", parts[0]["text"])
        self.assertNotIn("nvapi-", json.dumps(captured))
        self.assertEqual(original["audio_evidence"]["wav_sha256"], digest)


    def test_native_session_selects_omni_only_with_separate_wav_consent(self):
        from studio_next.native_editor_session import native_decision_model
        args = SimpleNamespace(
            provider="nvidia", base_url="http://127.0.0.1:8080",
            structured_actions=True, model_id=NVIDIA_OMNI_AUDIO_MODEL_ID,
            model_timeout=180, allow_cloud_image_upload=False,
            allow_cloud_original_wav_upload=False, allow_public_research=False)
        with patch.dict(os.environ, {"NVIDIA_API_KEY": "nvapi-" + "Q" * 32}):
            disabled = native_decision_model(args)
            self.assertIsInstance(disabled, NvidiaOmniNativeToolCreativeModel)
            self.assertFalse(disabled.allow_original_audio_upload)
            args.allow_cloud_original_wav_upload = True
            enabled = native_decision_model(args)
            self.assertIsInstance(enabled, NvidiaOmniNativeToolCreativeModel)
            self.assertTrue(enabled.allow_original_audio_upload)
            self.assertEqual(enabled.settings.model_id, NVIDIA_OMNI_AUDIO_MODEL_ID)
            args.model_id = "nvidia/nemotron-3.5-super-vl-120b-a12b"
            with self.assertRaisesRegex(ValueError, "Original cloud WAV"):
                native_decision_model(args)

    def test_owner_and_native_parsers_keep_raw_wav_consent_disabled_by_default(self):
        from studio_next.native_editor_session import build_parser as native_parser
        from studio_next.studio_cli import main as owner_main
        # Native parser requires no remote request, files or model credentials.
        required = ["--source", "/tmp/test-source",
                    "--config", "/tmp/grants.json", "--state", "/tmp/native-state",
                    "--brief-file", "/tmp/brief.txt", "--receipt", "/tmp/receipt.jsonl",
                    "--model-id", NVIDIA_OMNI_AUDIO_MODEL_ID]
        args = native_parser().parse_args(required)
        self.assertFalse(args.allow_cloud_original_wav_upload)
        self.assertTrue(native_parser().parse_args(
            required + ["--allow-cloud-original-wav-upload"]).allow_cloud_original_wav_upload)
        # This is a parser-level safety assertion; no run/HTTP is requested.
        from unittest.mock import patch as mock_patch
        with mock_patch("studio_next.studio_cli.run_workspace") as run:
            run.return_value = {"state": "completed"}
            self.assertEqual(owner_main(["run", "/tmp/nonexistent-owner", "--brief", "test"]), 0)
            kwargs = run.call_args.kwargs
        self.assertFalse(kwargs["allow_cloud_original_wav_upload"])




    def test_host_media_grants_require_separate_sensory_permissions(self):
        from studio_next.native_editor_session import (
            nvidia_media_observation_grants)
        original = {
            "zx7_observe_verified_export_frame": "read",
            "zx7_observe_verified_export_audio": "read",
            "zx7_observe_verified_export_audio_timeline": "read",
            "zx7_observe_verified_export_av_window": "read",
            "update_shape_clip": "write",
        }
        for image in (False, True):
            for diagnostics in (False, True):
                for wav in (False, True):
                    with self.subTest(image=image, diagnostics=diagnostics, wav=wav):
                        admitted = nvidia_media_observation_grants(
                            original, image_upload=image,
                            audio_diagnostics=diagnostics,
                            original_wav_upload=wav)
                        self.assertEqual(
                            "zx7_observe_verified_export_av_window" in admitted,
                            image and diagnostics)
                        self.assertEqual(
                            "zx7_observe_verified_export_audio_timeline" in admitted,
                            diagnostics)
                        self.assertEqual(
                            "zx7_observe_verified_export_audio" in admitted, wav)
                        self.assertEqual(admitted["update_shape_clip"], "write")
                        self.assertEqual(
                            original["zx7_observe_verified_export_av_window"], "read")
        for v in (None, 1, "true", [], {}):
            with self.subTest(invalid=v), self.assertRaises(ValueError):
                nvidia_media_observation_grants(
                    original, image_upload=v, audio_diagnostics=False,
                    original_wav_upload=False)
        with self.assertRaises(ValueError):
            nvidia_media_observation_grants(
                {"unguarded": "admin"}, image_upload=True,
                audio_diagnostics=True, original_wav_upload=True)


if __name__ == "__main__":
    unittest.main()
