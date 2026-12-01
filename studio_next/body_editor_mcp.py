"""Standard MCP stdio bridge to a host-granted local native editor.

The optional official SDK owns protocol negotiation and stdio framing. Native
schemas and results remain native; this module adds host grants, input-schema
validation and serial execution for the editor's single active project.
"""
from __future__ import annotations

import argparse
import asyncio
import base64
import copy
import json
import hashlib
import math
import subprocess
from pathlib import Path
import sys

from .body_editor_client import (
    EditorAccessError, EditorClientError, EditorToolError, _access_modes,
    EditorPreDispatchError, HOST_PRE_DISPATCH_META, native_input_digest, _load_json,
)
from .body_editor_policy import EditorPathPolicy
from .body_editor_export import HOST_EXPORT_FAILURE_META, NativeExportMissingAudio


def _local_schema_references(schema):
    """Validation must never fetch a schema or another hosted dependency."""
    if isinstance(schema, dict):
        for key, value in schema.items():
            if key in ("$ref", "$dynamicRef", "$recursiveRef") and (
                    not isinstance(value, str) or not value.startswith("#")):
                raise ValueError("Native schema has a nonlocal reference")
            _local_schema_references(value)
    elif isinstance(schema, list):
        for item in schema:
            _local_schema_references(item)


def native_admission_validator(schema, *, source_verified_export_aliases=False):
    """One strict, source-native JSON Schema boundary for every BODY path.

    The advertised native schema remains byte-for-byte unchanged; only
    model-authored TOP-LEVEL fields outside the declared interface are
    refused where upstream omitted additionalProperties. Nested artistic
    data keeps the source's intended extensibility and JSON Schema dialect.
    This does not grant tools, execute an operation or fetch remote schemas.
    """
    import jsonschema
    if not isinstance(schema, dict):
        raise ValueError("Native editor schema must be a JSON object")
    _local_schema_references(schema)
    admission = copy.deepcopy(schema)
    if (isinstance(admission.get("properties"), dict)
            and "additionalProperties" not in admission
            and "patternProperties" not in admission):
        # Only the pinned unscoped exporter has these undocumented aliases
        # (resolveExportTarget in upstream electron/mcpServer.js). Do not
        # extend explicit closed schemas or owner-constrained delivery.
        if source_verified_export_aliases:
            for alias in ("codec", "aspect", "preset"):
                admission["properties"].setdefault(alias, {"type": "string"})
            admission["properties"].setdefault("size", {"type": ["number", "string"]})
        admission["additionalProperties"] = False
    validator = jsonschema.validators.validator_for(admission)
    validator.check_schema(admission)
    return validator(admission)


def native_revision_schema_arguments(name, arguments, revision_bridge_tools):
    """Validate the private wire field without changing the dispatched payload.

    A token is allowed only for an explicitly granted, source-attested commit.
    The native renderer itself remains the authority on token freshness.
    """
    from .native_editor_identity import source_native_commit_intent
    if not isinstance(arguments, dict):
        raise ValueError("Native tool arguments must be an object")
    key = "__zx7ExpectedRevision"
    requires_revision = (name in revision_bridge_tools and
                         source_native_commit_intent(name, arguments))
    if not requires_revision:
        if key in arguments:
            raise ValueError("Native source revision is not permitted for this operation")
        return arguments
    token = arguments.get(key)
    if not isinstance(token, str) or not 38 <= len(token) <= 80:
        raise ValueError("Native source revision is missing or invalid")
    return {k: v for k, v in arguments.items() if k != key}


def create_editor_server(client, *, allowed_access=frozenset({"read"}),
                         export_verifier=None, frame_observer=None,
                         audio_observer=None, audio_timeline_observer=None,
                         native_source: Path | None = None,
                         required_export_delivery=None):
    """Return the official SDK server; discovery never expands host grants.

    Dependencies are imported here so the stdlib BODY remains usable without
    the optional ``editor`` extra. Schemas are checked once against actual
    discovery before the protocol server can advertise any operation.
    """
    import anyio
    import jsonschema
    from .body_editor_delivery import (
        admitted_owner_delivery, native_delivery_matches, owner_delivery_native_tool_hint)
    from mcp.server import Server
    from mcp import types

    access = _access_modes(allowed_access)
    from .native_editor_diagnostics import (
        CONTENT_DIAGNOSTICS_TOOL, native_content_diagnostics_source_verified,
        describe_native_text_semantics, inspect_native_content,
        native_overlay_warning,
    )
    semantic_source = native_source is not None
    if semantic_source and not native_content_diagnostics_source_verified(native_source):
        raise ValueError("Native semantic diagnostics require clean pinned editor source")
    native = {tool["name"]: tool for tool in client.list_tools()}
    grants = dict(client.allowed_tools)
    # A private bridge wire field, NOT a model-discovered schema property.
    # Only an exact clean collaboration source may receive it. The field
    # can restrict an already-granted edit, never grant a new native action.
    from .native_editor_identity import pinned_native_revision_tools
    revision_bridge_tools = pinned_native_revision_tools(native_source, grants)
    if set(grants) - set(native):
        raise ValueError("Host-granted native editor tool is absent from discovery")
    required_export_delivery = admitted_owner_delivery(required_export_delivery)
    tools = {}
    validators = {}
    for name, mode in grants.items():
        if mode not in access:
            continue
        schema = native[name]["inputSchema"]
        if semantic_source:
            schema = describe_native_text_semantics(name, schema)
        if (isinstance(getattr(client, "_policy", None), EditorPathPolicy) and
                name in ("export_timeline", "export_fcpxml")):
            # Pinned editor lists outputPath as optional, but BODY's actual
            # host-owned filesystem policy REQUIRES an explicit new output.
            # Real NVIDIA 120B run #42443385990 selected export_timeline
            # without outputPath; the host correctly rejected it BEFORE
            # native dispatch. Expose that SAME required field in the model
            # grammar instead of allowing an inevitable, costly rejection.
            # This tightens a known grant; it never supplies a path, chooses
            # an export, or grants filesystem authority to the model.
            if (type(schema) is not dict or
                    type(schema.get("properties")) is not dict or
                    type(schema["properties"].get("outputPath")) is not dict or
                    schema["properties"]["outputPath"].get("type") != "string"):
                raise ValueError(
                    "Native export schema does not expose host-required outputPath")
            existing_required = schema.get("required", [])
            if (type(existing_required) is not list or
                    any(type(field) is not str for field in existing_required)):
                raise ValueError("Native export has invalid required-field schema")
            schema = copy.deepcopy(schema)
            schema["required"] = list(dict.fromkeys(
                [*existing_required, "outputPath"]))
            # The upstream source describes this field as optional because
            # Velorn itself can default to its renders directory. BODY cannot
            # allow that implicit path: it needs an explicit scoped, new
            # destination to preserve source custody and avoid overwrites.
            # Never put a private workspace path into a static tool schema.
            schema["properties"]["outputPath"]["description"] = (
                "REQUIRED by the trusted BODY host: choose a new absolute "
                "output file path inside the authorized projects/outputs "
                "workspace, never an existing destination. The owner's "
                "creative brief supplies the actual permitted root.")
            schema["properties"]["outputPath"]["minLength"] = 1
        declared_description = native[name].get("description") or ""
        if semantic_source:
            # Source-pinned Velorn resolves same-track title/shape overlap by
            # trimming/removing existing footage. The direct NVIDIA adapter
            # sees only the FIRST 256 chars of this tool description; carry
            # that factual risk before generic creator text, without changing
            # native input grammar or authoring an editing decision.
            declared_description = (native_overlay_warning(
                name, add_track_granted=grants.get("add_track") == "write") +
                declared_description)
        if required_export_delivery is not None and name in (
                "export_timeline", "check_export_readiness"):
            # The direct NVIDIA tool adapter takes only the *first 256*
            # characters of each native tool description. Put the exact
            # owner-authorized profile and pinned preset precedence first;
            # otherwise a model sees the default 1080p instructions and
            # repeatedly wastes decisions on safe pre-dispatch rejections.
            # This is tool metadata only, not an action, export, new grant,
            # or override of the source-native read-only readiness check.
            guidance = owner_delivery_native_tool_hint(required_export_delivery)
            schema = copy.deepcopy(schema)
            schema["description"] = guidance
            declared_description = guidance + " " + declared_description
        if required_export_delivery is not None and name == "export_timeline":
            # Velorn accepts undocumented aliases such as codec and aspect.
            # Readiness projects onto declared fields, so reject extras before
            # the export can see an option that its preflight did not inspect.
            schema = {**schema, "additionalProperties": False}
        validators[name] = native_admission_validator(
            schema, source_verified_export_aliases=(semantic_source and
                name == "export_timeline" and required_export_delivery is None))
        tools[name] = types.Tool.model_validate({
            **native[name], "description": declared_description,
            "inputSchema": schema})
    verified_export_name = "zx7_verify_native_export"
    observed_frame_name = "zx7_observe_verified_export_frame"
    observed_samples_name = "zx7_observe_verified_export_samples"
    observed_audio_name = "zx7_observe_verified_export_audio"
    observed_audio_timeline_name = "zx7_observe_verified_export_audio_timeline"
    observed_av_window_name = "zx7_observe_verified_export_av_window"
    verified_exports = {}
    content_diagnostics = (semantic_source and "read" in access and
                           grants.get("get_timeline") == "read")
    export_readiness = (semantic_source and "read" in access and
                        grants.get("check_export_readiness") == "read")
    # The trusted owner contract cannot be enforced unless the exact native
    # source offers a granted read-only delivery preflight.
    if required_export_delivery is not None and (
            not export_readiness or grants.get("export_timeline") != "write" or
            "write" not in access):
        raise ValueError("Owner delivery gate requires native export write and attested readiness read")
    from .native_editor_source_pin import pinned_electron_asset_placement_previews
    placement_preflight = (pinned_electron_asset_placement_previews(native_source, grants)
                           if semantic_source and "write" in access else ())
    if CONTENT_DIAGNOSTICS_TOOL in native:
        raise ValueError("Native editor tool name collides with BODY content diagnostics")
    if content_diagnostics:
        read_schema = native["get_timeline"]["inputSchema"]
        properties = read_schema.get("properties", {})
        if (properties.get("includeClips", {}).get("type") != "boolean" or
                properties.get("limit", {}).get("type") != "integer" or
                not validators["get_timeline"].is_valid({"includeClips": True, "limit": 1000})):
            raise ValueError("Native timeline read schema differs from attested diagnostics")
        schema = {"type": "object", "properties": {
            "limit": {"type": "integer", "minimum": 1, "maximum": 32,
                      "description": "Maximum factual warning records; defaults to 16."}},
                  "additionalProperties": False}
        tools[CONTENT_DIAGNOSTICS_TOOL] = types.Tool(
            name=CONTENT_DIAGNOSTICS_TOOL,
            description=("Read the actual native timeline and report bounded factual content "
                         "warnings: zero opacity envelopes, hidden/disabled picture and "
                         "muted/absent audio lanes. No edits or artistic judgments; "
                         "embedded video audio and physical output are not assessed."),
            inputSchema=schema)
        validators[CONTENT_DIAGNOSTICS_TOOL] = jsonschema.Draft202012Validator(schema)
    if frame_observer is not None and (export_verifier is None or not callable(frame_observer)):
        raise ValueError("Frame observation requires a real host export verifier")
    if audio_observer is not None and (export_verifier is None or not callable(audio_observer)):
        raise ValueError("Audio observation requires a real host export verifier")
    if audio_timeline_observer is not None and (export_verifier is None or not callable(audio_timeline_observer)):
        raise ValueError("Audio timeline requires the full host export verifier")
    if any(tool in native for tool in (observed_frame_name, observed_samples_name,
                                       observed_audio_name, observed_audio_timeline_name,
                                       observed_av_window_name)):
        raise ValueError("Native editor tool name collides with BODY observation")
    if export_verifier is not None:
        if not callable(export_verifier) or verified_export_name in native:
            raise ValueError("Invalid host export verifier or native tool name collision")
        if "read" in access:
            schema = {"type": "object",
                      "properties": {
                          "path": {"type": "string"},
                          "expected": {"type": "object",
                                       "properties": {
                                           "width": {"type": "integer", "minimum": 1},
                                           "height": {"type": "integer", "minimum": 1},
                                           "duration_seconds": {"type": "number", "exclusiveMinimum": 0},
                                           "require_audio": {"type": "boolean"}},
                                       "additionalProperties": False}},
                      "required": ["path"], "additionalProperties": False}
            tools[verified_export_name] = types.Tool(
                name=verified_export_name,
                description="Decode and independently verify an authorized finished native video export; not an artistic-quality score",
                inputSchema=schema)
            validators[verified_export_name] = jsonschema.Draft202012Validator(schema)
    if frame_observer is not None and "read" in access:
        frame_schema = {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "at_seconds": {"type": "number", "minimum": 0}},
            "required": ["path", "at_seconds"], "additionalProperties": False}
        tools[observed_frame_name] = types.Tool(
            name=observed_frame_name,
            description="View one actual decoded bounded PNG from a previously verified native export; not full-motion review",
            inputSchema=frame_schema)
        validators[observed_frame_name] = jsonschema.Draft202012Validator(frame_schema)
        # A small, explicit sample set provides temporal context without
        # pretending to be a continuous video/audio playback interface.
        samples_schema = {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "at_seconds": {
                    "type": "array", "minItems": 2, "maxItems": 4,
                    "uniqueItems": True,
                    "items": {"type": "number", "minimum": 0}}},
            "required": ["path", "at_seconds"], "additionalProperties": False}
        tools[observed_samples_name] = types.Tool(
            name=observed_samples_name,
            description=("Observe 2-4 independently decoded frames from a fully verified "
                         "native editor export, in requested timestamp order; not proof "
                         "of continuous motion, sound or artistic quality"),
            inputSchema=samples_schema)
        validators[observed_samples_name] = jsonschema.Draft202012Validator(samples_schema)
    if audio_observer is not None and "read" in access:
        audio_schema = {"type": "object", "properties": {
            "path": {"type": "string"},
            "start_seconds": {"type": "number", "minimum": 0},
            "duration_seconds": {"type": "number", "exclusiveMinimum": 0,
                                 "maximum": 3.0}},
            "required": ["path", "start_seconds", "duration_seconds"],
            "additionalProperties": False}
        tools[observed_audio_name] = types.Tool(
            name=observed_audio_name,
            description=("Hear a bounded actual PCM WAV excerpt of a previously "
                         "fully verified native export; downmixed 16 kHz mono, "
                         "not spatial mastering, transcript or full-film listening"),
            inputSchema=audio_schema)
        validators[observed_audio_name] = jsonschema.Draft202012Validator(audio_schema)
    if audio_timeline_observer is not None and "read" in access:
        temporal_schema = {"type": "object", "properties": {
            "path": {"type": "string"},
            "start_seconds": {"type": "number", "minimum": 0},
            "duration_seconds": {"type": "number", "exclusiveMinimum": 0,
                                 "maximum": 300},
            "bins": {"type": "integer", "minimum": 2, "maximum": 256}},
            "required": ["path", "start_seconds", "duration_seconds", "bins"],
            "additionalProperties": False}
        tools[observed_audio_timeline_name] = types.Tool(
            name=observed_audio_timeline_name,
            description=("Observe independently decoded, per-time-bin native video audio "
                         "peak/RMS for a bounded interval; diagnostic 8 kHz mono, not "
                         "original PTS, LUFS, multichannel master or artistic quality"),
            inputSchema=temporal_schema)
        validators[observed_audio_timeline_name] = jsonschema.Draft202012Validator(temporal_schema)
    if (frame_observer is not None and audio_timeline_observer is not None and
            export_verifier is not None and "read" in access):
        # One model-selected time window, two independently decoded modalities
        # and one *previously verified* physical export identity. This is a
        # factual sensing instrument; it neither chooses a shot nor approves art.
        av_window_schema = {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "start_seconds": {"type": "number", "minimum": 0},
                "duration_seconds": {"type": "number", "exclusiveMinimum": 0,
                                     "maximum": 30},
                "frame_seconds": {"type": "array", "minItems": 2, "maxItems": 4,
                                  "uniqueItems": True,
                                  "items": {"type": "number", "minimum": 0}},
                "bins": {"type": "integer", "minimum": 2, "maximum": 64},
            },
            "required": ["path", "start_seconds", "duration_seconds",
                         "frame_seconds", "bins"],
            "additionalProperties": False,
        }
        # Raw source-bound PCM is an opt-in extension of this existing
        # model-selected read, never an implicit upload or added native grant.
        if audio_observer is not None:
            av_window_schema["properties"]["include_wav"] = {
                "type": "boolean",
                "description": "Also return a bounded original WAV excerpt from these verified export bytes, maximum 3 seconds. Requires an audio-capable Brain and separate egress consent.",
            }
        tools[observed_av_window_name] = types.Tool(
            name=observed_av_window_name,
            description=(
                ("Optional include_wav:true for <=3s returns the actual, same-export "
                 "original PCM alongside 2-4 verified picture samples, subject to "
                 "the Brain's separate audio and picture upload consents. "
                 if audio_observer is not None else "") +
                "Model-selected 0-30s creative problem window: examine 2-4 "
                "actual decoded frames and the same verified export's timed "
                "audio RMS/peaks in one source-bound read. Pick timestamps, "
                "window and bins independently to investigate a specific "
                "motion, transition, cutout or sound question. Requires prior "
                "zx7_verify_native_export on those exact bytes. Numerical "
                "audio and sparse stills are NOT listening, continuous motion, "
                "semantic video understanding or artistic approval. A window covering "
                "the independently verified full duration with separated samples can supply "
                "both technical picture and numeric-audio review receipts; partial windows cannot."),
            inputSchema=av_window_schema)
        validators[observed_av_window_name] = (
            jsonschema.Draft202012Validator(av_window_schema))
    lock = anyio.Lock()
    inspection_capacity = anyio.CapacityLimiter(1)

    def failed(message):
        return types.CallToolResult(is_error=True,
            content=[types.TextContent(type="text", text=message)])

    async def list_tools(_ctx, _params):
        return types.ListToolsResult(tools=list(tools.values()))

    def bounded_native_receipt(result):
        blocks = result["content"]
        if (len(blocks) != 1 or not isinstance(blocks[0], dict) or
                blocks[0].get("type") != "text" or
                not isinstance(blocks[0].get("text"), str) or
                len(blocks[0]["text"]) > 131072):
            raise ValueError("Native preflight did not return one bounded receipt")
        state = _load_json(blocks[0]["text"])
        if not isinstance(state, dict):
            raise ValueError("Native preflight did not return an object")
        return state

    def call_native(name, arguments):
        # The pinned exporter and this read use the same native readiness
        # function. A newly written clip may be saved before the published
        # snapshot contains it. Decline an unready render before submitting
        # its write, so the model can inspect or correct the current edit.
        if (export_readiness and name == "export_timeline" and
                arguments.get("previewOnly") is not True):
            fields = set(native["check_export_readiness"]["inputSchema"]["properties"])
            if required_export_delivery is None:
                # Use the same approved legacy aliases in readiness and export.
                # The scoped delivery contract still refuses undeclared aliases.
                fields.update(("codec", "aspect", "preset", "size"))
            read_args = {key: value for key, value in arguments.items() if key in fields}
            try:
                observed = client.call("check_export_readiness", read_args, allowed_access=access)
                state = bounded_native_receipt(observed)
                if state.get("ready") is not True or state.get("blockers") != []:
                    raise ValueError("Native readiness was not established")
            except (EditorClientError, EditorAccessError, ValueError):
                raise EditorPreDispatchError("export_readiness_unconfirmed") from None
            if (required_export_delivery is not None and
                    not native_delivery_matches(state, required_export_delivery)):
                # Outside the broad readiness-exception handler: preserve the
                # distinct trusted mismatch category for model correction.
                # No write has been submitted or automatically replayed.
                raise EditorPreDispatchError("export_delivery_mismatch")
        if name in placement_preflight and arguments.get("previewOnly") is False:
            # The pinned Electron handlers resolve the placement and exit
            # before performAction when previewOnly is true. Ask that same
            # resolver before passing on the original, model-selected edit.
            try:
                state = bounded_native_receipt(client.call(
                    name, {**{k: v for k, v in arguments.items()
                              if k != "__zx7ExpectedRevision"},
                           "previewOnly": True}, allowed_access=access))
                plan = state.get("plan")
                if (state.get("action") != name or state.get("previewOnly") is not True or
                        "success" in state or not isinstance(plan, dict) or
                        plan.get("previewOnly") is not True):
                    raise ValueError("Native placement preview was not established")
            except (EditorClientError, EditorAccessError, ValueError):
                raise EditorPreDispatchError("placement_plan_unconfirmed") from None
        return client.call(name, arguments, allowed_access=access)

    async def call_tool(_ctx, params):
        name = params.name
        if name not in tools:
            return failed("Native tool is not granted for this MCP session")
        arguments = params.arguments if params.arguments is not None else {}
        # The original editor schema never advertises this host-injected
        # revision. Strip it ONLY for schema validation, then forward it
        # unchanged to the verified source-native synchronous writer. Raw
        # clients cannot acquire more grants via this optional wire value.
        try:
            schema_arguments = native_revision_schema_arguments(
                name, arguments, revision_bridge_tools)
        except ValueError as exc:
            return failed(str(exc))
        try:
            validators[name].validate(schema_arguments)
        except jsonschema.ValidationError as exc:
            return failed("Invalid native tool arguments: " + exc.message)
        if name == CONTENT_DIAGNOSTICS_TOOL and content_diagnostics:
            try:
                # Share the SAME lock as native writes. Observation cannot
                # interleave a write, and never submits one itself.
                async with lock:
                    with anyio.CancelScope(shield=True):
                        result = await anyio.to_thread.run_sync(
                            lambda: client.call("get_timeline", {"includeClips": True, "limit": 1000},
                                                allowed_access=access), abandon_on_cancel=False)
                proof = inspect_native_content(result, warning_limit=arguments.get("limit", 16))
                return types.CallToolResult(is_error=False, content=[types.TextContent(
                    type="text", text=json.dumps(proof, allow_nan=False))])
            except (EditorAccessError, EditorClientError, ValueError):
                return failed("Native content diagnostic observation was unavailable or malformed")
        if name == verified_export_name:
            try:
                async with inspection_capacity:
                    with anyio.CancelScope(shield=True):
                        proof = await anyio.to_thread.run_sync(
                            lambda: export_verifier(arguments["path"], expected=arguments.get("expected")),
                            abandon_on_cancel=False)
                if proof.get("physical_export_verified") is not True or not isinstance(
                        proof.get("native_export_sha256"), str):
                    return failed("Independent export verifier produced no trusted source-bound receipt")
                verified_exports[str(Path(arguments["path"]).resolve())] = proof["native_export_sha256"]
                while len(verified_exports) > 16:
                    verified_exports.pop(next(iter(verified_exports)))
                return types.CallToolResult(is_error=False, content=[
                    types.TextContent(type="text", text=json.dumps(proof, allow_nan=False))])
            except NativeExportMissingAudio as exc:
                verified_exports.pop(str(Path(arguments["path"]).resolve()), None)
                return types.CallToolResult(is_error=True, content=[types.TextContent(
                    type="text", text=str(exc))], _meta={HOST_EXPORT_FAILURE_META: {
                        "inputs_sha256": native_input_digest(arguments),
                        "export_sha256": exc.sha256, "missing_required_audio": True,
                        "unchanged_already_inspected": exc.cached}})
            except (ValueError, OSError, subprocess.SubprocessError) as exc:
                return failed("Independent native export verification failed: " + str(exc))
        if name in (observed_frame_name, observed_samples_name):
            samples_mode = name == observed_samples_name
            times = arguments["at_seconds"] if samples_mode else [arguments["at_seconds"]]
            if (any(type(at) not in (int, float) or not math.isfinite(at)
                    for at in times) or
                    (samples_mode and any(a >= b for a, b in zip(times, times[1:])))):
                return failed("Frame sample times must be finite and strictly increasing")
            identity = str(Path(arguments["path"]).resolve())
            digest = verified_exports.get(identity)
            if digest is None:
                return failed("Independently verify these physical export bytes before observing a frame")
            try:
                async with inspection_capacity:
                    with anyio.CancelScope(shield=True):
                        # All frames are sampled under one bounded inspection
                        # lease. Never return partial images after any failure.
                        observations = await anyio.to_thread.run_sync(
                            lambda: [frame_observer(
                                arguments["path"], verified_sha256=digest,
                                at_seconds=at) for at in times],
                            abandon_on_cancel=False)
                total_bytes = 0
                for (png, receipt), at in zip(observations, times):
                    if not isinstance(png, bytes) or not isinstance(receipt, dict):
                        raise ValueError("Invalid independent decoder observation")
                    total_bytes += len(png)
                    if (
                            receipt.get("export_sha256") != digest or
                            receipt.get("png_sha256") != hashlib.sha256(png).hexdigest() or
                            receipt.get("sampled_video_seconds_requested") != at or
                            len(png) > 4 * 1024 * 1024 or
                            total_bytes > 8 * 1024 * 1024):
                        raise ValueError("Incomplete, stale or oversized visual evidence")
                if samples_mode:
                    receipt = {
                        "schema": 1,
                        "kind": "verified_native_editor_selected_frames",
                        "export_sha256": digest,
                        "samples": [sample_receipt for _, sample_receipt in observations],
                        "exact_presentation_timestamps_proven": False,
                        "continuous_motion_or_audio_proven": False,
                        "human_or_artistic_quality_approved": False,
                    }
                else:
                    receipt = observations[0][1]
                return types.CallToolResult(is_error=False, content=[
                    types.TextContent(type="text", text=json.dumps(receipt, allow_nan=False)),
                    *[types.ImageContent(
                        type="image", data=base64.b64encode(png).decode("ascii"),
                        mimeType="image/png") for png, _ in observations]])
            except (ValueError, OSError, subprocess.SubprocessError) as exc:
                verified_exports.pop(identity, None)
                return failed("Verified native frame observation failed: " + str(exc))
        if name == observed_av_window_name:
            # Semantic/temporal targeting is a MODEL choice; host merely checks
            # objective numbers and exact published source integrity.
            start = arguments["start_seconds"]
            duration = arguments["duration_seconds"]
            times = arguments["frame_seconds"]
            bins = arguments["bins"]
            include_wav = arguments.get("include_wav", False)
            if include_wav and (audio_observer is None or duration > 3.0):
                return failed("Joint original WAV observation requires installed audio read and a maximum three-second window")
            numeric = (start, duration, *times)
            if (any(type(v) not in (int, float) or not math.isfinite(v)
                    for v in numeric) or type(bins) is not int or
                    start + duration <= start or
                    any(a >= b for a, b in zip(times, times[1:])) or
                    times[0] < start or times[-1] >= start + duration):
                return failed("A/V window requires finite, ordered frames inside its selected interval")
            identity = str(Path(arguments["path"]).resolve())
            digest = verified_exports.get(identity)
            if digest is None:
                return failed("Independently verify these export bytes before targeted A/V observation")
            try:
                def decode_window():
                    frames = [frame_observer(
                        arguments["path"], verified_sha256=digest,
                        at_seconds=at) for at in times]
                    envelope = audio_timeline_observer(
                        arguments["path"], verified_sha256=digest,
                        start_seconds=start, duration_seconds=duration, bins=bins)
                    wav_result = (audio_observer(
                        arguments["path"], verified_sha256=digest,
                        start_seconds=start, duration_seconds=duration)
                        if include_wav else None)
                    return frames, envelope, wav_result
                async with inspection_capacity:
                    with anyio.CancelScope(shield=True):
                        frames, envelope, wav_result = await anyio.to_thread.run_sync(
                            decode_window, abandon_on_cancel=False)
                total_bytes = 0
                for (png, receipt), at in zip(frames, times):
                    if not isinstance(png, bytes) or not isinstance(receipt, dict):
                        raise ValueError("Missing physical frame observation")
                    total_bytes += len(png)
                    if (not 0 < len(png) <= 4 * 1024 * 1024 or
                            total_bytes > 8 * 1024 * 1024 or
                            receipt.get("export_sha256") != digest or
                            receipt.get("png_sha256") != hashlib.sha256(png).hexdigest() or
                            receipt.get("sampled_video_seconds_requested") != at):
                        raise ValueError("Untrusted, stale or oversized A/V frame")
                if (len(frames) != len(times) or not isinstance(envelope, dict) or
                        envelope.get("kind") != "verified_native_editor_audio_temporal_envelope" or
                        envelope.get("export_sha256") != digest or
                        envelope.get("requested_start_seconds") != start or
                        envelope.get("requested_duration_seconds") != duration or
                        envelope.get("preview_sample_rate") != 8000 or
                        type(envelope.get("observed_pcm_samples")) is not int or
                        envelope["observed_pcm_samples"] <= 0 or
                        not isinstance(envelope.get("preview_pcm_sha256"), str) or
                        len(envelope["preview_pcm_sha256"]) != 64 or
                        any(ch not in "0123456789abcdef"
                            for ch in envelope["preview_pcm_sha256"]) or
                        not isinstance(envelope.get("intervals"), list) or
                        len(envelope["intervals"]) != bins):
                    raise ValueError("Untrusted or incomplete source-bound A/V envelope")
                wav_bytes = None
                wav_receipt = None
                if include_wav:
                    if (not isinstance(wav_result, tuple) or len(wav_result) != 2):
                        raise ValueError("Combined picture and sound decode is incomplete")
                    wav_bytes, wav_receipt = wav_result
                    if (not isinstance(wav_bytes, bytes) or
                            not 44 <= len(wav_bytes) <= 128 * 1024 or
                            not wav_bytes.startswith(b"RIFF") or wav_bytes[8:12] != b"WAVE" or
                            not isinstance(wav_receipt, dict) or
                            wav_receipt.get("kind") !=
                            "verified_native_editor_bounded_audio_excerpt" or
                            wav_receipt.get("export_sha256") != digest or
                            wav_receipt.get("wav_sha256") !=
                            hashlib.sha256(wav_bytes).hexdigest() or
                            wav_receipt.get("requested_start_seconds") != start or
                            wav_receipt.get("requested_duration_seconds") != duration or
                            type(wav_receipt.get("observed_audio_duration_seconds")) not in
                            (int, float) or
                            not 0 < wav_receipt["observed_audio_duration_seconds"] <= duration + 0.05 or
                            wav_receipt.get("preview_downmixed_and_resampled") is not True or
                            wav_receipt.get("exact_original_audio_pts_proven") is not False):
                        raise ValueError("Joint original sound lacks exact physical source and timed custody")
                combined = {
                    "schema": 1,
                    "kind": "verified_native_editor_targeted_av_window",
                    "export_sha256": digest,
                    "requested_start_seconds": start,
                    "requested_duration_seconds": duration,
                    "samples": [receipt for _, receipt in frames],
                    "audio_timeline": envelope,
                    "sparse_frames_not_continuous_motion": True,
                    "numeric_audio_not_semantic_listening": True,
                    "human_or_artistic_quality_approved": False,
                    **({"source_bound_wav": wav_receipt,
                        "joint_picture_and_wav_not_semantic_quality_proof": True}
                       if include_wav else {}),
                }
                return types.CallToolResult(is_error=False, content=[
                    types.TextContent(type="text",
                                      text=json.dumps(combined, allow_nan=False)),
                    *[types.ImageContent(
                        type="image", data=base64.b64encode(png).decode("ascii"),
                        mimeType="image/png") for png, _ in frames],
                    *([types.AudioContent(
                        type="audio", data=base64.b64encode(wav_bytes).decode("ascii"),
                        mimeType="audio/wav")] if include_wav else []),
                ])
            except (ValueError, OSError, subprocess.SubprocessError) as exc:
                # Never return partial sensors; a re-verification is needed
                # because a stale/malformed decode must revoke prior trust.
                verified_exports.pop(identity, None)
                return failed("Targeted A/V observation failed: " + str(exc))
        if name == observed_audio_name:
            identity = str(Path(arguments["path"]).resolve())
            digest = verified_exports.get(identity)
            if digest is None:
                return failed("Independently verify these physical export bytes before listening")
            try:
                async with inspection_capacity:
                    with anyio.CancelScope(shield=True):
                        wav_bytes, receipt = await anyio.to_thread.run_sync(
                            lambda: audio_observer(
                                arguments["path"], verified_sha256=digest,
                                start_seconds=arguments["start_seconds"],
                                duration_seconds=arguments["duration_seconds"]),
                            abandon_on_cancel=False)
                if (not isinstance(wav_bytes, bytes) or
                        not 44 <= len(wav_bytes) <= 128 * 1024 or
                        not isinstance(receipt, dict) or
                        receipt.get("export_sha256") != digest or
                        receipt.get("wav_sha256") != hashlib.sha256(wav_bytes).hexdigest() or
                        receipt.get("requested_start_seconds") != arguments["start_seconds"] or
                        receipt.get("requested_duration_seconds") != arguments["duration_seconds"]):
                    raise ValueError("Audio excerpt lacks valid source-bound evidence")
                return types.CallToolResult(is_error=False, content=[
                    types.TextContent(type="text", text=json.dumps(receipt, allow_nan=False)),
                    types.AudioContent(type="audio",
                                       data=base64.b64encode(wav_bytes).decode("ascii"),
                                       mimeType="audio/wav")])
            except (ValueError, OSError, subprocess.SubprocessError) as exc:
                verified_exports.pop(identity, None)
                return failed("Verified native audio observation failed: " + str(exc))
        if name == observed_audio_timeline_name:
            identity = str(Path(arguments["path"]).resolve())
            digest = verified_exports.get(identity)
            if digest is None:
                return failed("Independently verify these physical export bytes before audio analysis")
            try:
                values = (arguments["start_seconds"], arguments["duration_seconds"])
                if any(type(v) not in (int, float) or not math.isfinite(v) for v in values):
                    raise ValueError("Audio timeline timestamps must be finite")
                async with inspection_capacity:
                    with anyio.CancelScope(shield=True):
                        receipt = await anyio.to_thread.run_sync(
                            lambda: audio_timeline_observer(
                                arguments["path"], verified_sha256=digest,
                                start_seconds=arguments["start_seconds"],
                                duration_seconds=arguments["duration_seconds"],
                                bins=arguments["bins"]),
                            abandon_on_cancel=False)
                if (not isinstance(receipt, dict) or
                        receipt.get("kind") != "verified_native_editor_audio_temporal_envelope" or
                        receipt.get("export_sha256") != digest or
                        receipt.get("requested_start_seconds") != arguments["start_seconds"] or
                        receipt.get("requested_duration_seconds") != arguments["duration_seconds"] or
                        not isinstance(receipt.get("intervals"), list) or
                        len(receipt["intervals"]) != arguments["bins"]):
                    raise ValueError("Audio timeline lacked source-bound temporal evidence")
                return types.CallToolResult(is_error=False, content=[
                    types.TextContent(type="text", text=json.dumps(receipt, allow_nan=False))])
            except (ValueError, OSError, subprocess.SubprocessError) as exc:
                verified_exports.pop(identity, None)
                return failed("Verified audio timeline failed: " + str(exc))
        try:
            # Do not abandon a possibly applied write on protocol cancellation.
            # The lock stays held until the bounded native HTTP call finishes.
            async with lock:
                with anyio.CancelScope(shield=True):
                    result = await anyio.to_thread.run_sync(
                        lambda: call_native(name, arguments),
                        abandon_on_cancel=False)
            return types.CallToolResult.model_validate(result)
        except EditorToolError as exc:
            return types.CallToolResult.model_validate(exc.result)
        except EditorPreDispatchError as exc:
            return types.CallToolResult(is_error=True,
                content=[types.TextContent(type="text", text=str(exc))],
                _meta={HOST_PRE_DISPATCH_META: {
                    "version": 1, "tool": name,
                    "inputs_sha256": native_input_digest(arguments), "code": exc.code}})
        except (EditorAccessError, PermissionError, ValueError) as exc:
            return failed(str(exc))
        except EditorClientError as exc:
            uncertain = (" A write may already have occurred; inspect native state before retrying."
                         if grants[name] == "write" else "")
            return failed(str(exc) + uncertain)

    return Server("zx7-native-editor", version="0.1.0",
                  on_list_tools=list_tools, on_call_tool=call_tool)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True, type=Path,
                        help="Host-owned editor grants and workspace roots")
    parser.add_argument("--print-launch-config", action="store_true",
                        help="Validate and print canonical roots without contacting the editor")
    parser.add_argument("--native-source", type=Path,
                        help="Opt into content diagnostics/parameter descriptions for clean pinned editor source")
    options = parser.parse_args(argv)
    try:
        from .body_editor_policy import load_editor_config
        config = load_editor_config(options.config)
        if options.print_launch_config:
            print(json.dumps({"endpoint": config.endpoint,
                              "projects_root": str(config.projects_root),
                              "staging_root": str(config.staging_root),
                              "outputs_root": str(config.outputs_root)}, allow_nan=False))
            return 0
        export_verifier = None
        frame_observer = None
        audio_observer = None
        audio_timeline_observer = None
        if config.verify_native_exports:
            from .body_editor_export import verify_native_editor_export
            from .body_editor_frame import observe_verified_export_frame
            from .body_editor_audio import observe_verified_export_audio
            from .body_editor_audio_timeline import observe_verified_export_audio_timeline
            missing_audio_cache = {}
            export_verifier = lambda path, expected=None: verify_native_editor_export(
                path, policy=config._policy, expected=expected,
                missing_audio_cache=missing_audio_cache)
            frame_observer = lambda path, verified_sha256, at_seconds: observe_verified_export_frame(
                path, policy=config._policy, verified_sha256=verified_sha256,
                at_seconds=at_seconds)
            audio_observer = lambda path, verified_sha256, start_seconds, duration_seconds: observe_verified_export_audio(
                path, policy=config._policy, verified_sha256=verified_sha256,
                start_seconds=start_seconds, duration_seconds=duration_seconds)
            audio_timeline_observer = lambda path, verified_sha256, start_seconds, duration_seconds, bins: observe_verified_export_audio_timeline(
                path, policy=config._policy, verified_sha256=verified_sha256,
                start_seconds=start_seconds, duration_seconds=duration_seconds,
                bins=bins)
        server = create_editor_server(config.client(native_source=options.native_source), allowed_access=config.allowed_access,
                                      export_verifier=export_verifier, frame_observer=frame_observer,
                                      audio_observer=audio_observer,
                                      audio_timeline_observer=audio_timeline_observer,
                                      native_source=options.native_source,
                                      required_export_delivery=config.required_export_delivery)

        async def serve():
            from mcp.server.stdio import stdio_server
            async with stdio_server() as (read, write):
                await server.run(read, write, server.create_initialization_options())

        asyncio.run(serve())
        return 0
    except (ValueError, OSError, EditorClientError, ImportError) as exc:
        print(f"Native editor MCP startup failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
