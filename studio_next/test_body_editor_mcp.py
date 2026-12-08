"""Interop tests use the official SDK and a real local HTTP editor fixture."""
import asyncio
import base64
import hashlib
import importlib.util
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest

from studio_next.body_editor_client import LocalEditorClient

HAS_MCP = importlib.util.find_spec("mcp") is not None
if HAS_MCP:
    import anyio
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    from mcp.shared.memory import create_client_server_memory_streams
    from studio_next.body_editor_mcp import create_editor_server


SCHEMA = {"type": "object", "properties": {
    "clipId": {"type": "string"},
    "text": {"anyOf": [{"type": "string"}, {"type": "null"}]}},
    "required": ["clipId"], "additionalProperties": False}
TOOLS = [
    {"name": "get_project", "description": "Native project",
     "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False}},
    {"name": "update_text_clip", "description": "Native text", "inputSchema": SCHEMA},
    {"name": "install_workflow_setup", "inputSchema": {"type": "object"}},
]


class OwnerDeliveryGuidanceTests(unittest.TestCase):
    def test_pinned_native_delivery_guidance_is_exact_and_bounded(self):
        from studio_next.body_editor_delivery import owner_delivery_native_tool_hint
        approved = {"width": 640, "height": 360, "fps": 24,
                    "max_duration": 6, "video_codec": "h264"}
        hint = owner_delivery_native_tool_hint(approved)
        self.assertIn("640x360", hint)
        self.assertIn("24fps", hint)
        self.assertIn("h264_project", hint)
        self.assertIn("resolution=project", hint)
        self.assertIn("h264_hd", hint)
        self.assertIn("readiness.deliveryTarget", hint)
        self.assertIn("new outputPath", hint)
        self.assertLessEqual(len(hint), 245)  # NVIDIA native tool description truncates at 256.
        self.assertNotIn("/home/", hint)

    def test_owner_delivery_guidance_is_absent_without_verified_host_profile(self):
        from studio_next.body_editor_delivery import owner_delivery_native_tool_hint
        self.assertIsNone(owner_delivery_native_tool_hint(None))
        with self.assertRaisesRegex(ValueError, "dimensions"):
            owner_delivery_native_tool_hint({"width": 641, "height": 360,
                "fps": 24, "max_duration": 6, "video_codec": "h264"})


class NativeAdmissionCompatibilityTests(unittest.TestCase):
    def test_only_source_verified_unconstrained_export_aliases_are_admitted(self):
        from studio_next.body_editor_mcp import native_admission_validator
        schema = {"type": "object", "properties": {"target": {"type": "string"}}}
        self.assertFalse(native_admission_validator(schema).is_valid({"codec": "h265"}))
        trusted = native_admission_validator(schema, source_verified_export_aliases=True)
        for name, value in (("codec", "h265"), ("aspect", "vertical"),
                            ("size", 720), ("preset", "h264_hd")):
            with self.subTest(name=name):
                self.assertTrue(trusted.is_valid({name: value}))
        self.assertFalse(trusted.is_valid({"fakePermission": "write"}))
        self.assertFalse(trusted.is_valid({"codec": {"bad": 1}}))
        self.assertFalse(trusted.is_valid({"__zx7ExpectedRevision": "x" * 40}))
        self.assertFalse(native_admission_validator(
            {**schema, "additionalProperties": False},
            source_verified_export_aliases=True).is_valid({"codec": "h265"}))
        self.assertEqual(schema, {"type": "object", "properties": {"target": {"type": "string"}}})

    def test_exact_revision_wire_projection_preserves_payload_and_rejects_spoof(self):
        from studio_next.body_editor_mcp import native_revision_schema_arguments
        revision = "x" * 40
        args = {"assetId": "real", "previewOnly": False,
                "__zx7ExpectedRevision": revision}
        granted = frozenset({"add_asset_to_timeline"})
        self.assertEqual(native_revision_schema_arguments("add_asset_to_timeline", args, granted),
                         {"assetId": "real", "previewOnly": False})
        self.assertEqual(args["__zx7ExpectedRevision"], revision)
        for name, bad, tools in (
            ("add_asset_to_timeline", args, frozenset()),
            ("get_project", args, granted),
            ("add_asset_to_timeline", {**args, "previewOnly": True}, granted),
            ("add_asset_to_timeline", {**args, "__zx7ExpectedRevision": "short"}, granted),
            ("add_asset_to_timeline", {"assetId": "real", "previewOnly": False}, granted),
        ):
            with self.subTest(name=name, args=bad, tools=tools):
                with self.assertRaises(ValueError):
                    native_revision_schema_arguments(name, bad, tools)
        preview = {"assetId": "real", "previewOnly": True}
        self.assertEqual(native_revision_schema_arguments("add_asset_to_timeline", preview, granted), preview)


@unittest.skipUnless(HAS_MCP, "Install the editor extra to test the official MCP protocol")
class EditorMCPTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.requests = []
        self.tools = TOOLS
        self.native_fail = False
        self.delay = 0
        self.active = 0
        self.max_active = 0
        self.hold = None
        self.entered = threading.Event()
        self.state_lock = threading.Lock()
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                owner.requests.append(request)
                if request["method"] == "tools/list":
                    result = {"tools": owner.tools}
                else:
                    with owner.state_lock:
                        owner.active += 1
                        owner.max_active = max(owner.max_active, owner.active)
                    try:
                        if owner.hold is not None and request["params"]["arguments"].get("clipId") == "a":
                            owner.entered.set()
                            owner.hold.wait(timeout=3)
                        time.sleep(owner.delay)
                        result = {"content": [{"type": "text", "text": getattr(owner, "native_text", "native")}],
                                  "_meta": {"native": "preserved"}, "isError": owner.native_fail}
                    finally:
                        with owner.state_lock:
                            owner.active -= 1
                body = json.dumps({"jsonrpc": "2.0", "id": request["id"], "result": result}).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        self.http = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.http.daemon_threads = True
        self.thread = threading.Thread(target=self.http.serve_forever, daemon=True)
        self.thread.start()
        self.endpoint = f"http://127.0.0.1:{self.http.server_port}/mcp"
        self.client = LocalEditorClient(self.endpoint, allowed_tools={
            "get_project": "read", "update_text_clip": "write"})

    def tearDown(self):
        self.http.shutdown()
        self.http.server_close()
        self.thread.join()

    async def with_session(self, check, *, access=frozenset({"read", "write"}),
                           export_verifier=None, frame_observer=None, audio_observer=None,
                           audio_timeline_observer=None, native_source=None,
                           required_export_delivery=None):
        server = create_editor_server(self.client, allowed_access=access,
                                      export_verifier=export_verifier,
                                      frame_observer=frame_observer,
                                      audio_observer=audio_observer,
                                      audio_timeline_observer=audio_timeline_observer,
                                      native_source=native_source,
                                      required_export_delivery=required_export_delivery)
        async with create_client_server_memory_streams() as (client_streams, server_streams):
            async with anyio.create_task_group() as group:
                group.start_soon(server.run, *server_streams, server.create_initialization_options())
                async with ClientSession(*client_streams) as session:
                    await session.initialize()
                    await check(session)
                group.cancel_scope.cancel()

    async def test_native_schema_grants_and_write_pass_through_official_protocol(self):
        async def check(session):
            tools = (await session.list_tools()).tools
            self.assertEqual([tool.name for tool in tools], ["get_project", "update_text_clip"])
            self.assertEqual(tools[1].input_schema, SCHEMA)
            result = await session.call_tool("update_text_clip", {"clipId": "native", "text": "Revised"})
            self.assertFalse(result.is_error)
            self.assertEqual(result.content[0].text, "native")
            self.assertEqual(result.meta, {"native": "preserved"})
            self.assertEqual(self.requests[-1]["params"], {
                "name": "update_text_clip", "arguments": {"clipId": "native", "text": "Revised"}})
        await self.with_session(check)

    async def test_source_attested_overlay_overwrite_warning_is_in_real_mcp_model_contract(self):
        """A genuine 120B trial lost original footage after adding a title on its
        only video lane. Exact source describes overwrite, not an auto-fix.
        """
        source = Path(__file__).resolve().parents[1] / "third_party" / "velorn"
        self.tools = [
            {"name": "add_track", "description": "Native add track", "inputSchema": {
                "type": "object", "properties": {"type": {"type": "string"}}}},
            {"name": "add_text_clip", "description": "Native title", "inputSchema": {
                "type": "object", "properties": {
                    "text": {"type": "string"}, "trackId": {"type": "string"},
                    "transform": {"type": "object", "properties": {
                        # Real pinned electron/mcpServer.js text schema has
                        # both fields. Do not weaken source-attested validation
                        # merely to accept an outdated miniature fixture.
                        "opacity": {"type": "number"},
                        "positionY": {"type": "number"}}},
                    "animationPreset": {"type": "string", "enum": ["fade", "none"]}},
                "required": ["text"]}},
            {"name": "add_shape_clip", "description": "Native shape", "inputSchema": {
                "type": "object", "properties": {"trackId": {"type": "string"}}}},
        ]
        from studio_next.nvidia_native_tool_model import NvidiaNativeToolCreativeModel

        async def check(session, *, expected_track_grant):
            catalog = {t.name: t for t in (await session.list_tools()).tools}
            for name in ("add_text_clip", "add_shape_clip"):
                self.assertIn("SAME-TRACK OVERWRITE", catalog[name].description[:256])
                self.assertIn("original footage", catalog[name].description[:256])
                if expected_track_grant:
                    self.assertIn("add_track", catalog[name].description[:256])
                else:
                    self.assertIn("not granted", catalog[name].description[:256])
                    self.assertNotIn("add_track", catalog[name].description[:256])
                specs, _ = NvidiaNativeToolCreativeModel._tool_surface({
                    "available_actions": ["invoke"], "compact_tool_catalog": False,
                    "actual_granted_native_tools": [name],
                    "host_native_tool_contracts": [{
                        "name": name, "description": catalog[name].description,
                        "input_schema": catalog[name].input_schema}]})
                self.assertIn("SAME-TRACK OVERWRITE", specs[0]["function"]["description"])
                if name == "add_text_clip":
                    # Verify model-visible native coordinate semantics at
                    # the actual source-attested MCP bridge boundary too.
                    y = specs[0]["function"]["parameters"]["properties"]["inputs"][
                        "properties"]["transform"]["properties"]["positionY"]
                    self.assertEqual(y["type"], "number")
                    self.assertIn("down", y["description"])
                    self.assertIn("out of frame", y["description"])
            self.assertFalse(any(r["method"] == "tools/call" for r in self.requests))

        self.client = LocalEditorClient(self.endpoint, allowed_tools={
            "add_track": "write", "add_text_clip": "write", "add_shape_clip": "write"})
        await self.with_session(lambda session: check(session, expected_track_grant=True),
                                native_source=source)
        self.client = LocalEditorClient(self.endpoint, allowed_tools={
            "add_text_clip": "write", "add_shape_clip": "write"})
        await self.with_session(lambda session: check(session, expected_track_grant=False),
                                native_source=source)

    async def test_source_attested_content_diagnostics_reads_native_state_without_writes(self):
        source = Path(__file__).resolve().parents[1] / "third_party" / "velorn"
        self.tools = [{"name": "get_timeline", "inputSchema": {
            "type": "object", "properties": {"includeClips": {"type": "boolean"},
                                               "limit": {"type": "integer"}}}}]
        self.client = LocalEditorClient(self.endpoint, allowed_tools={"get_timeline": "read"})
        self.native_text = json.dumps({"id": "timeline-actual", "clipLimitApplied": False,
            "tracks": [{"id": "v1", "type": "video", "visible": True, "muted": False},
                       {"id": "a1", "type": "audio", "muted": True}],
            "clips": [{"id": "title", "trackId": "v1", "type": "text",
                       "enabled": True, "textProperties": {"text": "PRIVATE OWNER TITLE"},
                       "transform": {"opacity": 100},
                       "keyframes": {"opacity": [{"time": 0, "value": 0},
                                                 {"time": 2, "value": 0}]}}]})
        async def check(session):
            tools = {t.name for t in (await session.list_tools()).tools}
            self.assertIn("zx7_inspect_native_content", tools)
            result = await session.call_tool("zx7_inspect_native_content", {"limit": 2})
            self.assertFalse(result.is_error)
            report = json.loads(result.content[0].text)
            self.assertEqual(report["warning_counts"]["opacity_envelope_zero"], 1)
            self.assertEqual(report["warning_counts"]["audio_track_muted"], 1)
            self.assertEqual(len(report["warnings"]), 2)
            self.assertNotIn("PRIVATE OWNER TITLE", result.content[0].text)
            self.assertFalse(report["artistic_quality_approved"])
            self.assertTrue(report["read_only"])
            calls = [r["params"] for r in self.requests if r["method"] == "tools/call"]
            self.assertEqual(calls, [{"name": "get_timeline", "arguments": {
                "includeClips": True, "limit": 1000}}])
        await self.with_session(check, native_source=source)

    async def test_content_diagnostics_needs_source_attestation_and_native_read_grant(self):
        source = Path(__file__).resolve().parents[1] / "third_party" / "velorn"
        self.tools = [TOOLS[0]]
        self.client = LocalEditorClient(self.endpoint, allowed_tools={"get_project": "read"})
        async def absent(session):
            self.assertNotIn("zx7_inspect_native_content",
                             [t.name for t in (await session.list_tools()).tools])
        await self.with_session(absent, native_source=source)
        self.tools = [{"name": "get_timeline", "inputSchema": {
            "type": "object", "properties": {"includeClips": {"type": "boolean"},
                                               "limit": {"type": "integer"}}}}]
        self.client = LocalEditorClient(self.endpoint, allowed_tools={"get_timeline": "read"})
        await self.with_session(absent)
        with tempfile.TemporaryDirectory() as scratch, self.assertRaisesRegex(
                ValueError, "clean pinned editor source"):
            create_editor_server(self.client, native_source=Path(scratch))

    async def test_failed_or_malformed_native_content_observation_is_not_a_report(self):
        source = Path(__file__).resolve().parents[1] / "third_party" / "velorn"
        self.tools = [{"name": "get_timeline", "inputSchema": {
            "type": "object", "properties": {"includeClips": {"type": "boolean"},
                                               "limit": {"type": "integer"}}}}]
        self.client = LocalEditorClient(self.endpoint, allowed_tools={"get_timeline": "read"})
        async def check(session):
            for self.native_fail, self.native_text in ((True, "PRIVATE PATH"), (False, "{}")):
                result = await session.call_tool("zx7_inspect_native_content", {})
                self.assertTrue(result.is_error)
                self.assertNotIn("PRIVATE", result.content[0].text)
            before = len(self.requests)
            result = await session.call_tool("zx7_inspect_native_content", {"limit": True})
            self.assertTrue(result.is_error)
            self.assertEqual(len(self.requests), before)
        await self.with_session(check, native_source=source)

    async def test_pinned_export_does_not_dispatch_before_native_readiness(self):
        source = Path(__file__).resolve().parents[1] / "third_party" / "velorn"
        self.tools = [
            {"name": "check_export_readiness", "inputSchema": {"type": "object",
                "properties": {"endSeconds": {"type": "number"}}}},
            {"name": "export_timeline", "inputSchema": {"type": "object",
                "properties": {"endSeconds": {"type": "number"},
                               "outputPath": {"type": "string"}}}},
        ]
        self.client = LocalEditorClient(self.endpoint, allowed_tools={
            "check_export_readiness": "read", "export_timeline": "write"})
        args = {"outputPath": "/authorized/new.mp4", "endSeconds": 2}

        async def check(session):
            for reply in ('{"ready": false, "blockers": ["Empty"]}',
                          '{"ready": true, "blockers": ["Contradiction"]}',
                          'not a readiness receipt'):
                self.native_text = reply
                result = await session.call_tool("export_timeline", args)
                self.assertTrue(result.is_error)
                self.assertEqual(result.meta["zx7.host/pre-dispatch-rejection"]["code"],
                                 "export_readiness_unconfirmed")
                self.assertEqual(self.requests[-1]["params"], {
                    "name": "check_export_readiness", "arguments": {"endSeconds": 2}})
            before = [r["params"]["name"] for r in self.requests if r["method"] == "tools/call"]
            self.assertEqual(before, ["check_export_readiness"] * 3)
            self.native_text = '{"ready": true, "blockers": []}'
            result = await session.call_tool("export_timeline", args)
            self.assertFalse(result.is_error)
            self.assertEqual(self.requests[-1]["params"], {"name": "export_timeline", "arguments": args})

        await self.with_session(check, native_source=source)

    async def test_owner_delivery_uses_source_read_before_any_native_export_write(self):
        """Real 120B run #42754872382 submitted five native 1080p outputs
        despite an owner's 640x360 brief. The pinned source defaults to HD;
        before writing, BODY must compare its ACTUAL export-readiness plan,
        not trust model prose or a '640x360' filename.
        """
        from studio_next.body_editor_policy import EditorPathPolicy
        source = Path(__file__).resolve().parents[1] / "third_party" / "velorn"
        with tempfile.TemporaryDirectory() as scratch:
            roots = [Path(scratch) / name for name in
                     ("projects", "staging", "outputs")]
            for root in roots:
                root.mkdir()
            self.tools = [
                {"name": "check_export_readiness", "inputSchema": {
                    "type": "object", "properties": {
                        "target": {"type": "string"}, "resolution": {"type": "string"},
                        "width": {"type": "integer"}, "height": {"type": "integer"},
                        "fps": {"type": "number"}, "endSeconds": {"type": "number"}}}},
                {"name": "export_timeline", "inputSchema": {
                    "type": "object", "properties": {
                        "outputPath": {"type": "string"}, "previewOnly": {"type": "boolean"},
                        "target": {"type": "string"}, "resolution": {"type": "string"},
                        "width": {"type": "integer"}, "height": {"type": "integer"},
                        "fps": {"type": "number"}, "endSeconds": {"type": "number"}}}},
            ]
            self.client = LocalEditorClient(self.endpoint, allowed_tools={
                "check_export_readiness": "read", "export_timeline": "write"},
                policy=EditorPathPolicy(*roots))
            owner = {"width": 640, "height": 360, "fps": 24,
                     "max_duration": 6, "video_codec": "h264"}
            args = {"outputPath": str(roots[2] / "model-created-640x360.mp4"),
                    "target": "h264_project", "resolution": "project",
                    "endSeconds": 6, "previewOnly": False}

            async def check(session):
                tools = {t.name: t for t in (await session.list_tools()).tools}
                for name in ("export_timeline", "check_export_readiness"):
                    metadata = tools[name]
                    self.assertIn("OWNER DELIVERY:", metadata.description)
                    self.assertIn("640x360", metadata.description[:256])
                    self.assertIn("target=h264_project", metadata.description[:256])
                    self.assertIn("resolution=project", metadata.description[:256])
                    self.assertIn("h264_hd default overrides custom", metadata.description[:256])
                    self.assertIn("check_export_readiness.deliveryTarget", metadata.description[:256])
                    self.assertIn("OWNER DELIVERY", metadata.input_schema["description"])
                def receipt(width=640, height=360, fps=24, duration=6, codec="h264"):
                    return json.dumps({
                        "ready": True, "blockers": [],
                        "deliveryTarget": {"container": "mp4",
                                           "videoCodec": codec,
                                           "width": width, "height": height,
                                           "fps": fps, "duration": duration}})

                # A source-accurate successful 'ready' flag is NOT enough;
                # its deliveryTarget may have silently defaulted to 1080p.
                for variant in (
                    receipt(1920, 1080), receipt(width="640"),
                    receipt(fps=30), receipt(duration=60),
                    receipt(codec="h265"), json.dumps({
                        "ready": True, "blockers": [], "deliveryTarget": {}}),
                ):
                    self.native_text = variant
                    before = len(self.requests)
                    rejected = await session.call_tool("export_timeline", args)
                    self.assertTrue(rejected.is_error)
                    self.assertEqual(rejected.meta[
                        "zx7.host/pre-dispatch-rejection"]["code"],
                        "export_delivery_mismatch")
                    new_calls = self.requests[before:]
                    self.assertEqual([r["params"]["name"] for r in new_calls
                                      if r["method"] == "tools/call"],
                                     ["check_export_readiness"])
                self.native_text = receipt()
                # Velorn's resolver honors undeclared aliases. The read-side
                # projection drops them, so they must never reach a write.
                for alias, value in (("codec", "h265"), ("aspect", "vertical"),
                                     ("size", 720), ("preset", "h264_hd")):
                    with self.subTest(alias=alias):
                        before = len(self.requests)
                        rejected = await session.call_tool(
                            "export_timeline", {**args, alias: value})
                        self.assertTrue(rejected.is_error)
                        self.assertEqual(self.requests[before:], [])
                before = len(self.requests)
                result = await session.call_tool("export_timeline", args)
                self.assertFalse(result.is_error)
                self.assertEqual([r["params"]["name"] for r in self.requests[before:]
                                  if r["method"] == "tools/call"],
                                 ["check_export_readiness", "export_timeline"])
                self.assertEqual(self.requests[-1]["params"]["arguments"], args)

            await self.with_session(check, native_source=source,
                                    required_export_delivery=owner)

            # When no owner delivery contract exists, native preset flexibility
            # is intentionally retained (e.g. 1080p commercial deliveries).
            self.requests.clear()
            self.native_text = json.dumps({
                "ready": True, "blockers": [], "deliveryTarget": {
                    "container": "mp4", "videoCodec": "h264",
                    "width": 1920, "height": 1080, "fps": 24, "duration": 6}})
            async def no_constraint(session):
                unscoped = {t.name: t for t in (await session.list_tools()).tools}
                for tool_name in ("check_export_readiness", "export_timeline"):
                    self.assertNotIn("OWNER DELIVERY", unscoped[tool_name].description or "")
                    self.assertNotIn("description", unscoped[tool_name].input_schema)
                unconstrained_args = {**args, "codec": "h265"}
                accepted = await session.call_tool("export_timeline", unconstrained_args)
                self.assertFalse(accepted.is_error)
                self.assertEqual(self.requests[-1]["params"], {
                    "name": "export_timeline", "arguments": unconstrained_args})
                self.assertEqual(self.requests[-2]["params"]["arguments"]["codec"], "h265")
                before = len(self.requests)
                denied = await session.call_tool("export_timeline", {**args, "fakePermission": "write"})
                self.assertTrue(denied.is_error)
                self.assertEqual(len(self.requests), before)
            await self.with_session(no_constraint, native_source=source)

    async def test_owner_delivery_fails_closed_without_native_readiness_authority(self):
        from studio_next.body_editor_delivery import admitted_owner_delivery
        profile = admitted_owner_delivery({
            "width": 640, "height": 360, "fps": 24,
            "max_duration": 6, "video_codec": "h264"})
        with self.assertRaisesRegex(ValueError, "requires native export write"):
            create_editor_server(self.client, allowed_access={"read", "write"},
                                 required_export_delivery=profile)
        self.assertFalse(any(
            request["method"] == "tools/call" for request in self.requests))

    async def test_pinned_asset_batch_requires_a_successful_read_only_plan(self):
        source = Path(__file__).resolve().parents[1] / "third_party" / "velorn"
        tool = "add_assets_to_timeline"
        self.tools = [{"name": tool, "inputSchema": {"type": "object", "properties": {
            "assetNames": {"type": "array", "items": {"type": "string"}},
            "previewOnly": {"type": "boolean"}}}}]
        self.client = LocalEditorClient(self.endpoint, allowed_tools={tool: "write"})
        proposal = {"assetNames": ["first.mp4", "unimported.mp4"], "previewOnly": False}

        async def check(session):
            self.native_fail = True
            self.native_text = 'No placeable asset matched "unimported.mp4".'
            blocked = await session.call_tool(tool, proposal)
            self.assertTrue(blocked.is_error)
            self.assertEqual(blocked.meta["zx7.host/pre-dispatch-rejection"]["code"],
                             "placement_plan_unconfirmed")
            self.assertEqual([r["params"]["arguments"] for r in self.requests if r["method"] == "tools/call"],
                             [{**proposal, "previewOnly": True}])
            self.native_fail = False
            self.native_text = json.dumps({"action": tool, "previewOnly": True,
                                           "plan": {"previewOnly": True}})
            corrected = {"assetNames": ["first.mp4"], "previewOnly": False}
            response = await session.call_tool(tool, corrected)
            self.assertFalse(response.is_error)
            self.assertEqual([r["params"]["arguments"] for r in self.requests if r["method"] == "tools/call"][-2:],
                             [{**corrected, "previewOnly": True}, corrected])

        await self.with_session(check, native_source=source)

    async def test_cas_placement_preflight_receipt_survives_actual_sdk_gateway(self):
        """Use the real HTTP/SDK bridge and gateway; only source pin is a fixture."""
        from unittest.mock import patch
        from studio_next.body_editor_client import host_pre_dispatch_rejection
        from studio_next.capability_gateway import CapabilityGateway
        from studio_next.capability_mcp_session import CapabilityGatewayMcpSession
        tool = "add_asset_to_timeline"
        grants = {tool: "write"}
        self.tools = [{"name": tool, "inputSchema": {"type": "object", "properties": {
            "assetId": {"type": "string"}, "previewOnly": {"type": "boolean"}}}}]
        self.client = LocalEditorClient(self.endpoint, allowed_tools=grants)
        public = {"assetId": "existing-video", "previewOnly": False}
        revision = "12345678-1234-1234-1234-123456789abc:123"
        policy = {"reader": lambda: {"assets": {"ids": ["existing-video"], "complete": True},
                                    "__zx7_live_revision": revision},
                  "rules": {tool: {"/assetId": "assets"}},
                  "fence": {tool: {"inventory_key": "__zx7_live_revision",
                      "argument_key": "__zx7ExpectedRevision",
                      "rejected_code": "ZX7_STALE_NATIVE_REVISION"}}}
        async def check(session):
            self.native_fail = True
            self.native_text = "No placeable asset matched fixture."
            gateway = CapabilityGateway({"editor": (session, grants, {}, None, {}, policy)},
                                        trusted_pre_dispatch_sources=("editor",))
            await gateway.refresh()
            view = CapabilityGatewayMcpSession(gateway, "editor")
            refused = await view.call_tool(tool, public)
            self.assertTrue(refused.is_error)
            self.assertEqual(host_pre_dispatch_rejection(refused, tool, public),
                             "placement_plan_unconfirmed")
            self.assertEqual(gateway.evidence()[-1]["state"], "host_rejected_no_native_write")
            self.assertEqual([r["params"]["arguments"] for r in self.requests
                              if r["method"] == "tools/call"],
                             [{**public, "previewOnly": True}])
        source = Path(__file__).resolve().parents[1] / "third_party" / "velorn"
        with patch("studio_next.native_editor_diagnostics.native_content_diagnostics_source_verified",
                   return_value=True), patch("studio_next.native_editor_identity.pinned_native_revision_tools",
                   return_value=frozenset({tool})), patch(
                       "studio_next.native_editor_source_pin.pinned_electron_asset_placement_previews",
                       return_value=frozenset({tool})):
            await self.with_session(check, native_source=source)

    async def test_rejected_export_path_can_be_corrected_without_replaying_a_write(self):
        """Real hosted runs spent turns on legitimate no-overwrite refusals.

        Exercise the actual filesystem policy, HTTP client, official MCP SDK
        and controller. The model stub tests protocol recovery, not creativity.
        """
        from studio_next.body_editor_policy import EditorPathPolicy
        from studio_next.native_creative_control import NativeCreativeControl
        from studio_next.native_creative_audit import audit_native_journal, NativeJournalError
        from studio_next.test_native_creative_control import ScriptedModel, decision
        import copy
        with tempfile.TemporaryDirectory() as scratch:
            roots = [Path(scratch) / n for n in ("projects", "staging", "outputs")]
            for root in roots:
                root.mkdir()
            old = roots[2] / "v1.mp4"
            old.write_bytes(b"preserved original export")
            self.tools = [{"name": "export_timeline", "inputSchema": {
                "type": "object", "properties": {"outputPath": {"type": "string"}}}}]
            self.native_text = json.dumps({"success": True,
                "native_tool": "export_timeline", "editable": True})
            self.client = LocalEditorClient(self.endpoint,
                allowed_tools={"export_timeline": "write"}, policy=EditorPathPolicy(*roots))
            async def check(session):
                refused = await session.call_tool("export_timeline", {"outputPath": str(old)})
                self.assertTrue(refused.is_error)
                # Host must preserve rejection phase, not generic is_error.
                self.assertIsInstance(refused.meta, dict)
                receipt = refused.meta["zx7.host/pre-dispatch-rejection"]
                self.assertEqual(receipt["code"], "output_exists")
                self.assertFalse(any(r["method"] == "tools/call" for r in self.requests))
                class FeedbackModel(ScriptedModel):
                    def decide(model, context):
                        if len(model.observed) != 1:
                            return super().decide(context)
                        model.observed.append(context)
                        feedback = context["last_rejected_native_action_feedback"]
                        candidate = Path(feedback["suggested_new_output_path"])
                        self.assertEqual(candidate.parent, old.parent)
                        self.assertEqual(candidate.suffix, old.suffix)
                        self.assertNotEqual(candidate, old)
                        self.assertFalse(candidate.exists())
                        self.assertFalse(any(r["method"] == "tools/call" for r in self.requests))
                        return decision("invoke", tool="export_timeline", inputs={"outputPath": str(candidate)})

                model = FeedbackModel([
                    decision("invoke", tool="export_timeline", inputs={"outputPath": str(old)}),
                    decision("finish", summary="Protocol fixture only"),
                ])
                grants = {"export_timeline": "write"}
                from studio_next.capability_gateway import CapabilityGateway
                from studio_next.capability_mcp_session import CapabilityGatewayMcpSession
                from studio_next.capability_session_budget import CapabilitySessionBudget
                budget = CapabilitySessionBudget(max_calls=2, max_writes=2)
                gateway = CapabilityGateway({"editor": (session, grants)}, session_budget=budget,
                                            trusted_pre_dispatch_sources=("editor",))
                await gateway.refresh()
                admitted = CapabilityGatewayMcpSession(gateway, "editor")
                outcome = await NativeCreativeControl(admitted, model, max_turns=3,
                    host_tool_access=grants, host_pre_dispatch_rejections=True).run("Revise export")
                self.assertEqual(outcome["status"], "model_finished_unverified")
                self.assertEqual(old.read_bytes(), b"preserved original export")
                calls = [r for r in self.requests if r["method"] == "tools/call"]
                self.assertEqual(len(calls), 1)
                feedback = model.observed[1]["last_rejected_native_action_feedback"]
                self.assertEqual(feedback["rejection_code"], "output_exists")
                self.assertTrue(feedback["no_native_dispatch"])
                self.assertEqual(calls[0]["params"]["arguments"],
                                 {"outputPath": feedback["suggested_new_output_path"]})
                events = outcome["events"]
                rejected = next(e for e in events if e["kind"] == "host_tool_rejected_before_dispatch")
                self.assertTrue(rejected["no_native_dispatch"])
                self.assertNotIn(str(old), json.dumps(events))
                self.assertNotIn(feedback["suggested_new_output_path"], json.dumps(events))
                self.assertEqual(sum(e.get("host_application_write_acknowledged") is True
                                     for e in events), 1)
                audit_native_journal(events, host_tool_access=grants,
                                     host_pre_dispatch_rejections=True)
                for key, value in (("inputs_sha256", "f" * 64),
                                   ("rejection_code", "made_up"),
                                   ("no_native_dispatch", False)):
                    corrupt = copy.deepcopy(events)
                    next(e for e in corrupt if e["kind"] == rejected["kind"])[key] = value
                    with self.subTest(key=key), self.assertRaises(NativeJournalError):
                        audit_native_journal(corrupt, host_tool_access=grants,
                                             host_pre_dispatch_rejections=True)
                with self.assertRaises(NativeJournalError):
                    audit_native_journal(events, host_tool_access=grants)
            await self.with_session(check)

    async def test_host_export_policy_and_model_native_schema_agree_before_dispatch(self):
        """Real hosted NVIDIA run #42443385990 failed at export_timeline
        because the model-visible native schema allowed missing outputPath,
        while BODY correctly requires a new explicit destination. The
        trusted schema must reflect the trusted host policy before inference,
        without silently picking a filename or authoring an export.
        """
        from studio_next.body_editor_policy import EditorPathPolicy
        with tempfile.TemporaryDirectory() as scratch:
            roots = [Path(scratch) / name for name in
                     ("projects", "staging", "outputs")]
            for root in roots:
                root.mkdir()
            native_exports = []
            for name in ("export_timeline", "export_fcpxml"):
                native_exports.append({
                    "name": name,
                    "description": "Actual source-pinned Velorn export",
                    "inputSchema": {
                        "type": "object",
                        "properties": {
                            "outputPath": {"type": "string"},
                            "previewOnly": {"type": "boolean"}},
                        "required": [],
                        "additionalProperties": False}})
            self.tools = [*TOOLS, *native_exports]
            self.client = LocalEditorClient(
                self.endpoint,
                allowed_tools={"get_project": "read",
                               "export_timeline": "write",
                               "export_fcpxml": "write"},
                policy=EditorPathPolicy(*roots))

            async def check(session):
                catalog = {x.name: x for x in (await session.list_tools()).tools}
                self.assertEqual(
                    set(catalog), {"get_project", "export_timeline", "export_fcpxml"})
                for name in ("export_timeline", "export_fcpxml"):
                    with self.subTest(name=name):
                        source = next(t for t in self.tools if t["name"] == name)
                        self.assertEqual(source["inputSchema"]["required"], [])
                        presented = catalog[name].input_schema
                        self.assertEqual(presented["required"], ["outputPath"])
                        self.assertEqual(
                            presented["properties"]["previewOnly"],
                            source["inputSchema"]["properties"]["previewOnly"])
                        self.assertEqual(
                            source["inputSchema"]["properties"]["outputPath"],
                            {"type": "string"})
                        self.assertEqual(
                            presented["properties"]["outputPath"]["minLength"], 1)
                        self.assertIn(
                            "REQUIRED by the trusted BODY host",
                            presented["properties"]["outputPath"]["description"])
                        # Exercise the exact provider-native function contract
                        # used by the real NVIDIA 120B run without any cloud
                        # inference, not a toy JSON Schema assertion alone.
                        from studio_next.nvidia_native_tool_model import (
                            NvidiaNativeToolCreativeModel)
                        functions, mapping = (
                            NvidiaNativeToolCreativeModel._tool_surface({
                                "available_actions": ["invoke"],
                                "compact_tool_catalog": False,
                                "actual_granted_native_tools": [name],
                                "host_native_tool_contracts": [{
                                    "name": name,
                                    "description": catalog[name].description,
                                    "input_schema": presented}],
                            }))
                        self.assertEqual(len(functions), 1)
                        self.assertEqual(mapping, {
                            "zx7_native_" + name: ("invoke", name)})
                        native_inputs = functions[0]["function"]["parameters"][
                            "properties"]["inputs"]
                        self.assertEqual(native_inputs["required"], ["outputPath"])
                        self.assertEqual(
                            native_inputs["properties"]["outputPath"]["minLength"], 1)
                        self.assertTrue((await session.call_tool(name, {})).is_error)
                        self.assertTrue((await session.call_tool(
                            name, {"outputPath": 42})).is_error)
                        self.assertTrue((await session.call_tool(
                            name, {"outputPath": "/etc/blocked.mp4"})).is_error)
                        self.assertFalse(any(
                            row["method"] == "tools/call"
                            for row in self.requests))
                        requested = {"outputPath": str(roots[2] / (
                            "model-selected-" + name + ".mp4")),
                                     "previewOnly": False}
                        applied = await session.call_tool(name, requested)
                        self.assertFalse(applied.is_error)
                        self.assertEqual(self.requests[-1]["params"],
                                         {"name": name, "arguments": requested})
                        self.requests.clear()
            await self.with_session(check)

            # Fail closed when the upstream editor removes/changes the actual
            # exported path field: do not advertise a fabricated ABI.
            self.tools = [TOOLS[0], {
                "name": "export_timeline", "description": "Wrong native ABI",
                "inputSchema": {"type": "object", "properties": {
                    "outputPath": {"type": "integer"}}}}, native_exports[1]]
            with self.assertRaisesRegex(
                    ValueError, "host-required outputPath"):
                create_editor_server(self.client, allowed_access={
                    "read", "write"})

            # Without the trusted EditorPathPolicy, generic native clients
            # must not secretly change the installed editor input contract.
            self.client = LocalEditorClient(
                self.endpoint,
                allowed_tools={"export_timeline": "write"})
            self.tools = [native_exports[0]]
            async def unmodified(session):
                exposed = (await session.list_tools()).tools
                self.assertEqual(exposed[0].input_schema["required"], [])
            await self.with_session(unmodified)

    async def test_read_only_host_cannot_advertise_or_call_writes(self):
        async def check(session):
            self.assertEqual([tool.name for tool in (await session.list_tools()).tools], ["get_project"])
            result = await session.call_tool("update_text_clip", {"clipId": "x"})
            self.assertTrue(result.is_error)
            self.assertFalse(any(row["method"] == "tools/call" for row in self.requests))
        await self.with_session(check, access=frozenset({"read"}))

    async def test_unknown_tools_and_invalid_arguments_never_reach_editor(self):
        async def check(session):
            for name, args in [("install_workflow_setup", {}), ("update_text_clip", {}),
                               ("update_text_clip", {"clipId": 2}),
                               ("update_text_clip", {"clipId": "x", "allowed_access": ["write"]})]:
                result = await session.call_tool(name, args)
                self.assertTrue(result.is_error)
            self.assertFalse(any(row["method"] == "tools/call" for row in self.requests))
            self.assertFalse((await session.call_tool("get_project", {})).is_error)
        await self.with_session(check)

    async def test_upstream_undeclared_native_parameters_never_reach_stateful_editor(self):
        import copy
        self.tools=copy.deepcopy(TOOLS)
        self.tools[1]["inputSchema"].pop("additionalProperties")
        async def check(session):
            advertised=[tool for tool in (await session.list_tools()).tools
                        if tool.name=="update_text_clip"][0].input_schema
            self.assertNotIn("additionalProperties",advertised)
            forbidden=await session.call_tool("update_text_clip",{
                "clipId":"real", "fakePermission":"write"})
            self.assertTrue(forbidden.is_error)
            self.assertFalse(any(row["method"]=="tools/call" for row in self.requests))
            permitted=await session.call_tool("update_text_clip",{
                "clipId":"real","text":None})
            self.assertFalse(permitted.is_error)
            self.assertEqual(sum(row["method"]=="tools/call" for row in self.requests),1)
        await self.with_session(check)

    async def test_nested_original_artistic_schema_not_accidentally_sealed(self):
        import copy
        self.tools=copy.deepcopy(TOOLS)
        self.tools[1]["inputSchema"]={
            "type":"object",
            "required":["clipId","visual"],
            "properties":{
                "clipId":{"type":"string"},
                "visual":{"type":"object","properties":{
                    "layer":{"type":"string"}}},
            },
        }
        async def check(session):
            allowed=await session.call_tool("update_text_clip",{
                "clipId":"real",
                "visual":{"layer":"title","original_artist_shader_parameters":{
                    "contrast":0.77,"custom":[1,2,3]}}})
            self.assertFalse(allowed.is_error)
            self.assertEqual(sum(row["method"]=="tools/call" for row in self.requests),1)
        await self.with_session(check)

    async def test_native_tool_error_is_preserved_and_session_remains_usable(self):
        async def check(session):
            self.native_fail = True
            result = await session.call_tool("get_project", {})
            self.assertTrue(result.is_error)
            self.assertEqual(result.meta, {"native": "preserved"})
            self.assertEqual(result.content[0].text, "native")
            self.native_fail = False
            self.assertFalse((await session.call_tool("get_project", {})).is_error)
        await self.with_session(check)

    async def test_native_calls_are_serialized(self):
        self.delay = .05
        async def check(session):
            await asyncio.gather(session.call_tool("update_text_clip", {"clipId": "a"}),
                                 session.call_tool("update_text_clip", {"clipId": "b"}))
            self.assertEqual(self.max_active, 1)
        await self.with_session(check)

    async def test_schema_id_and_local_defs_validate_without_schema_network_access(self):
        schema = {"$id": self.endpoint + "/schema", "type": "object",
                  "$defs": {"clip": {"type": "string"}},
                  "properties": {"clipId": {"$ref": "#/$defs/clip"}},
                  "required": ["clipId"]}
        self.tools = [TOOLS[0], {**TOOLS[1], "inputSchema": schema}]
        async def check(session):
            self.assertFalse((await session.call_tool("update_text_clip", {"clipId": "x"})).is_error)
            self.assertTrue((await session.call_tool("update_text_clip", {"clipId": 3})).is_error)
            self.assertEqual(len([row for row in self.requests if row["method"] == "tools/call"]), 1)
        await self.with_session(check)

    async def test_cancelled_queued_write_is_not_later_applied(self):
        self.hold = threading.Event()
        async def check(session):
            scopes, done = {}, {name: anyio.Event() for name in ("a", "b")}
            async def write(name):
                with anyio.CancelScope() as scope:
                    scopes[name] = scope
                    await session.call_tool("update_text_clip", {"clipId": name})
                done[name].set()
            try:
                async with anyio.create_task_group() as group:
                    group.start_soon(write, "a")
                    self.assertTrue(await anyio.to_thread.run_sync(lambda: self.entered.wait(timeout=2)))
                    group.start_soon(write, "b")
                    while "b" not in scopes:
                        await anyio.sleep(.001)
                    await anyio.sleep(.03)
                    scopes["b"].cancel()
                    await done["b"].wait()
                    await anyio.sleep(.03)
                    self.hold.set()
                    await done["a"].wait()
                    await anyio.sleep(.03)
                calls = [row for row in self.requests if row["method"] == "tools/call"]
                self.assertEqual([row["params"]["arguments"]["clipId"] for row in calls], ["a"])
            finally:
                self.hold.set()
        await self.with_session(check)

    async def test_cancelled_inflight_write_keeps_lock_until_native_response(self):
        self.hold = threading.Event()
        async def check(session):
            scopes, done = {}, {name: anyio.Event() for name in ("a", "b")}
            async def write(name):
                with anyio.CancelScope() as scope:
                    scopes[name] = scope
                    await session.call_tool("update_text_clip", {"clipId": name})
                done[name].set()
            try:
                async with anyio.create_task_group() as group:
                    group.start_soon(write, "a")
                    self.assertTrue(await anyio.to_thread.run_sync(lambda: self.entered.wait(timeout=2)))
                    scopes["a"].cancel()
                    await done["a"].wait()
                    group.start_soon(write, "b")
                    await anyio.sleep(.05)
                    calls = [row for row in self.requests if row["method"] == "tools/call"]
                    self.assertEqual(len(calls), 1)
                    self.hold.set()
                    await done["b"].wait()
                self.assertEqual(self.max_active, 1)
            finally:
                self.hold.set()
        await self.with_session(check)

    async def test_export_verifier_is_read_only_opt_in_and_no_native_rpc(self):
        observed = []
        def verifier(path, expected=None):
            observed.append((path, expected))
            if path != "/trusted/export.mp4":
                raise ValueError("outside selected export")
            return {"physical_export_verified": True, "artistic_quality_approved": False,
                    "native_export_sha256": "1" * 64}

        async def check(session):
            catalog = {tool.name: tool for tool in (await session.list_tools()).tools}
            self.assertIn("zx7_verify_native_export", catalog)
            good = await session.call_tool("zx7_verify_native_export", {
                "path": "/trusted/export.mp4", "expected": {"require_audio": True}})
            self.assertFalse(good.is_error)
            self.assertEqual(json.loads(good.content[0].text)["physical_export_verified"], True)
            self.assertEqual(observed, [("/trusted/export.mp4", {"require_audio": True})])
            for arguments in ({}, {"path": 12}, {"path": "/trusted/export.mp4", "expected": {"unknown": 1}},
                              {"path": "/etc/passwd"}):
                denied = await session.call_tool("zx7_verify_native_export", arguments)
                self.assertTrue(denied.is_error)
            self.assertFalse(any(x["method"] == "tools/call" for x in self.requests))
        await self.with_session(check, export_verifier=verifier)

        async def no_read(session):
            self.assertNotIn("zx7_verify_native_export", [
                tool.name for tool in (await session.list_tools()).tools])
            self.assertTrue((await session.call_tool("zx7_verify_native_export", {
                "path": "/trusted/export.mp4"})).is_error)
        await self.with_session(no_read, access=frozenset({"write"}), export_verifier=verifier)
        self.assertEqual(observed, [("/trusted/export.mp4", {"require_audio": True}),
                                    ("/etc/passwd", None)])

    async def test_missing_required_audio_returns_only_input_bound_host_evidence(self):
        from studio_next.body_editor_client import native_input_digest
        from studio_next.body_editor_export import HOST_EXPORT_FAILURE_META, NativeExportMissingAudio

        args = {"path": "/trusted/export.mp4", "expected": {"require_audio": True}}

        def verifier(path, expected=None):
            self.assertEqual((path, expected), (args["path"], args["expected"]))
            raise NativeExportMissingAudio("b" * 64, cached=True)

        async def check(session):
            result = await session.call_tool("zx7_verify_native_export", args)
            self.assertTrue(result.is_error)
            self.assertEqual(result.meta[HOST_EXPORT_FAILURE_META], {
                "inputs_sha256": native_input_digest(args), "export_sha256": "b" * 64,
                "missing_required_audio": True, "unchanged_already_inspected": True})
            self.assertFalse(any(x["method"] == "tools/call" for x in self.requests))

        await self.with_session(check, export_verifier=verifier)

    async def test_a_frame_is_only_visible_after_its_exact_export_was_verified(self):
        observers = []
        def verifier(path, expected=None):
            if path != "/trusted/movie.mp4":
                raise ValueError("No authorized native export")
            return {"physical_export_verified": True, "native_export_sha256": "a" * 64}
        def observer(path, verified_sha256, at_seconds):
            observers.append((path, verified_sha256, at_seconds))
            png = b"verified-image"
            return png, {"export_sha256": verified_sha256,
                         "png_sha256": hashlib.sha256(png).hexdigest(),
                         "sampled_video_seconds_requested": at_seconds,
                         "human_or_artistic_quality_approved": False}

        async def check(session):
            names = [tool.name for tool in (await session.list_tools()).tools]
            self.assertIn("zx7_observe_verified_export_frame", names)
            self.assertTrue((await session.call_tool("zx7_observe_verified_export_frame", {
                "path": "/trusted/movie.mp4", "at_seconds": 0.5})).is_error)
            self.assertFalse((await session.call_tool("zx7_verify_native_export", {
                "path": "/trusted/movie.mp4"})).is_error)
            seen = await session.call_tool("zx7_observe_verified_export_frame", {
                "path": "/trusted/movie.mp4", "at_seconds": 0.5})
            self.assertFalse(seen.is_error)
            self.assertEqual(seen.content[1].type, "image")
            self.assertEqual(seen.content[1].mime_type, "image/png")
            self.assertEqual(observers, [("/trusted/movie.mp4", "a" * 64, 0.5)])
            self.assertTrue((await session.call_tool("zx7_observe_verified_export_frame", {
                "path": "/trusted/other.mp4", "at_seconds": 0.5})).is_error)
            self.assertTrue((await session.call_tool("zx7_observe_verified_export_frame", {
                "path": "/trusted/movie.mp4", "at_seconds": -1})).is_error)
            self.assertFalse(any(x["method"] == "tools/call" for x in self.requests))
        await self.with_session(check, export_verifier=verifier, frame_observer=observer)

    async def test_multiple_frame_observations_have_ordered_source_evidence(self):
        observed_times = []
        digest = "b" * 64
        def verifier(path, expected=None):
            self.assertEqual(path, "/trusted/source.mp4")
            return {"physical_export_verified": True, "native_export_sha256": digest}

        def observer(path, verified_sha256, at_seconds):
            self.assertEqual((path, verified_sha256), ("/trusted/source.mp4", digest))
            observed_times.append(at_seconds)
            png = b"physical-image-" + repr(at_seconds).encode()
            return png, {"export_sha256": digest,
                         "png_sha256": hashlib.sha256(png).hexdigest(),
                         "sampled_video_seconds_requested": at_seconds,
                         "human_or_artistic_quality_approved": False}

        async def check(session):
            name = "zx7_observe_verified_export_samples"
            listed = {tool.name: tool for tool in (await session.list_tools()).tools}
            self.assertIn(name, listed)
            query = {"path": "/trusted/source.mp4", "at_seconds": [0.25, 1.25, 2.25]}
            self.assertTrue((await session.call_tool(name, query)).is_error)
            self.assertFalse((await session.call_tool(
                "zx7_verify_native_export", {"path": query["path"]})).is_error)
            result = await session.call_tool(name, query)
            self.assertFalse(result.is_error, result)
            self.assertEqual(len(result.content), 4)
            receipt = json.loads(result.content[0].text)
            self.assertEqual(receipt["kind"], "verified_native_editor_selected_frames")
            self.assertEqual(receipt["export_sha256"], digest)
            self.assertFalse(receipt["continuous_motion_or_audio_proven"])
            self.assertFalse(receipt["human_or_artistic_quality_approved"])
            self.assertEqual([s["sampled_video_seconds_requested"] for s in receipt["samples"]],
                             query["at_seconds"])
            for block, sample in zip(result.content[1:], receipt["samples"]):
                self.assertEqual(block.type, "image")
                self.assertEqual(block.mime_type, "image/png")
                self.assertEqual(hashlib.sha256(base64.b64decode(block.data)).hexdigest(),
                                 sample["png_sha256"])
            self.assertEqual(observed_times, query["at_seconds"])
            for times in ([1, 1], [3, 2], [1], [0, 1, 2, 3, 4]):
                denied = await session.call_tool(name, {
                    "path": query["path"], "at_seconds": times})
                self.assertTrue(denied.is_error, times)
            self.assertEqual(observed_times, query["at_seconds"])
            self.assertFalse(any(row["method"] == "tools/call" for row in self.requests))
        await self.with_session(check, export_verifier=verifier, frame_observer=observer)

        async def no_read(session):
            self.assertNotIn("zx7_observe_verified_export_samples",
                             [t.name for t in (await session.list_tools()).tools])
        await self.with_session(no_read, access=frozenset({"write"}),
                                export_verifier=verifier, frame_observer=observer)

    async def test_multi_frame_failure_never_returns_partial_images_and_drops_proof(self):
        def verifier(path, expected=None):
            return {"physical_export_verified": True, "native_export_sha256": "c" * 64}
        def observer(path, verified_sha256, at_seconds):
            if at_seconds == 2:
                raise ValueError("Actual decoder rejected second frame")
            png = b"first-frame"
            return png, {"export_sha256": verified_sha256,
                         "png_sha256": hashlib.sha256(png).hexdigest(),
                         "sampled_video_seconds_requested": at_seconds}

        async def check(session):
            self.assertFalse((await session.call_tool(
                "zx7_verify_native_export", {"path": "/trusted/movie.mp4"})).is_error)
            args = {"path": "/trusted/movie.mp4", "at_seconds": [1, 2]}
            failed = await session.call_tool("zx7_observe_verified_export_samples", args)
            self.assertTrue(failed.is_error)
            self.assertEqual(len(failed.content), 1)
            again = await session.call_tool("zx7_observe_verified_export_samples", args)
            self.assertTrue(again.is_error)
            self.assertIn("verify", again.content[0].text.lower())
        await self.with_session(check, export_verifier=verifier, frame_observer=observer)

    async def test_multi_frame_total_payload_limit_fails_closed(self):
        def verifier(path, expected=None):
            return {"physical_export_verified": True, "native_export_sha256": "d" * 64}
        def observer(path, verified_sha256, at_seconds):
            png = b"x" * (3 * 1024 * 1024)
            return png, {"export_sha256": verified_sha256,
                         "png_sha256": hashlib.sha256(png).hexdigest(),
                         "sampled_video_seconds_requested": at_seconds}

        async def check(session):
            self.assertFalse((await session.call_tool("zx7_verify_native_export",
                              {"path": "/trusted/movie.mp4"})).is_error)
            invalid = await session.call_tool("zx7_observe_verified_export_samples", {
                "path": "/trusted/movie.mp4", "at_seconds": [1, 2, 3]})
            self.assertTrue(invalid.is_error)
            self.assertEqual(len(invalid.content), 1)
            self.assertIn("oversized", invalid.content[0].text.lower())
        await self.with_session(check, export_verifier=verifier, frame_observer=observer)

    async def test_selected_av_window_is_one_source_bound_model_observation(self):
        name = "zx7_observe_verified_export_av_window"
        export_sha = "3" * 64
        seen = []
        def verifier(path, expected=None):
            self.assertEqual(path, "/trusted/motion-and-sound.mp4")
            return {"physical_export_verified": True,
                    "native_export_sha256": export_sha}
        def frames(path, verified_sha256, at_seconds):
            seen.append(("frame", at_seconds))
            png = ("actual-frame-" + str(at_seconds)).encode()
            return png, {
                "export_sha256": verified_sha256,
                "png_sha256": hashlib.sha256(png).hexdigest(),
                "sampled_video_seconds_requested": at_seconds,
            }
        def audio(path, verified_sha256, start_seconds, duration_seconds, bins):
            seen.append(("audio", start_seconds, duration_seconds, bins))
            return {
                "kind": "verified_native_editor_audio_temporal_envelope",
                "export_sha256": verified_sha256,
                "requested_start_seconds": start_seconds,
                "requested_duration_seconds": duration_seconds,
                "preview_sample_rate": 8000,
                "observed_pcm_samples": 40000,
                "preview_pcm_sha256": "4" * 64,
                "intervals": [{"rms_dbfs": -25.0} for _ in range(bins)],
            }
        query = {"path": "/trusted/motion-and-sound.mp4", "start_seconds": 8,
                 "duration_seconds": 5, "frame_seconds": [8.2, 10.5, 12.7],
                 "bins": 8}
        async def check(session):
            available = {x.name: x for x in (await session.list_tools()).tools}
            self.assertIn(name, available)
            self.assertEqual(available[name].input_schema["properties"][
                "frame_seconds"]["maxItems"], 4)
            self.assertTrue((await session.call_tool(name, query)).is_error)
            self.assertFalse((await session.call_tool("zx7_verify_native_export",
                {"path": query["path"]})).is_error)
            result = await session.call_tool(name, query)
            self.assertFalse(result.is_error, result)
            self.assertEqual(len(result.content), 4)
            receipt = json.loads(result.content[0].text)
            self.assertEqual(receipt["kind"], "verified_native_editor_targeted_av_window")
            self.assertEqual(receipt["export_sha256"], export_sha)
            self.assertFalse(receipt["human_or_artistic_quality_approved"])
            self.assertTrue(receipt["numeric_audio_not_semantic_listening"])
            self.assertEqual(len(receipt["audio_timeline"]["intervals"]), 8)
            self.assertEqual([v["sampled_video_seconds_requested"]
                              for v in receipt["samples"]], query["frame_seconds"])
            for block, proof in zip(result.content[1:], receipt["samples"]):
                self.assertEqual(block.type, "image")
                self.assertEqual(hashlib.sha256(base64.b64decode(block.data)).hexdigest(),
                                 proof["png_sha256"])
            for bad in (
                {**query, "frame_seconds": [8.2, 8.2]},
                {**query, "frame_seconds": [7.9, 10]},
                {**query, "frame_seconds": [9, 13]},
                {**query, "frame_seconds": [10, 9]},
                {**query, "frame_seconds": [9]},
                {**query, "frame_seconds": [9, 10, 11, 12, 12.2]},
                {**query, "start_seconds": float("nan")},
                {**query, "duration_seconds": 31},
                {**query, "bins": 0},
                {**query, "bins": True},
                {**query, "path": "/trusted/unverified.mp4"},
            ):
                with self.subTest(bad=bad):
                    self.assertTrue((await session.call_tool(name, bad)).is_error)
            self.assertEqual(len(seen), 4)
            self.assertFalse(any(x["method"] == "tools/call" for x in self.requests))
        await self.with_session(check, export_verifier=verifier,
                                frame_observer=frames, audio_timeline_observer=audio)
        async def no_read(session):
            self.assertNotIn(name, [x.name for x in (await session.list_tools()).tools])
        await self.with_session(no_read, access=frozenset({"write"}),
                                export_verifier=verifier,
                                frame_observer=frames, audio_timeline_observer=audio)

    async def test_joint_verified_av_read_is_one_atomic_source_bound_picture_wav_observation(self):
        """A selected read must not mix unrelated pictures, sound or grants."""
        import io
        import wave
        digest = "e" * 64
        sound = io.BytesIO()
        with wave.open(sound, "wb") as writer:
            writer.setnchannels(1)
            writer.setsampwidth(2)
            writer.setframerate(16000)
            writer.writeframes(b"\x01\x00" * 16000)
        wav = sound.getvalue()
        corrupt_wav = {"value": False}

        def verify(path, expected=None):
            return {"physical_export_verified": True, "native_export_sha256": digest}

        def frame(path, verified_sha256, at_seconds):
            png = b"sample-picture-" + str(at_seconds).encode()
            return png, {"export_sha256": verified_sha256,
                         "png_sha256": hashlib.sha256(png).hexdigest(),
                         "sampled_video_seconds_requested": at_seconds}

        def timeline(path, verified_sha256, start_seconds, duration_seconds, bins):
            return {"kind": "verified_native_editor_audio_temporal_envelope",
                    "export_sha256": verified_sha256, "requested_start_seconds": start_seconds,
                    "requested_duration_seconds": duration_seconds,
                    "preview_sample_rate": 8000, "observed_pcm_samples": 8000,
                    "preview_pcm_sha256": "a" * 64, "intervals": [{} for _ in range(bins)]}

        def original(path, verified_sha256, start_seconds, duration_seconds):
            return wav, {"kind": "verified_native_editor_bounded_audio_excerpt",
                         "export_sha256": verified_sha256,
                         "wav_sha256": ("0" * 64 if corrupt_wav["value"] else
                                        hashlib.sha256(wav).hexdigest()),
                         "requested_start_seconds": start_seconds,
                         "requested_duration_seconds": duration_seconds,
                         "observed_audio_duration_seconds": duration_seconds,
                         "preview_downmixed_and_resampled": True,
                         "exact_original_audio_pts_proven": False}

        query = {"path": "/trusted/joint.mp4", "start_seconds": 0,
                 "duration_seconds": 1, "frame_seconds": [0.2, 0.8],
                 "bins": 4, "include_wav": True}

        async def check(session):
            tools = {t.name: t for t in (await session.list_tools()).tools}
            self.assertEqual(tools["zx7_observe_verified_export_av_window"].input_schema[
                "properties"]["include_wav"]["type"], "boolean")
            self.assertIn("include_wav:true",
                          tools["zx7_observe_verified_export_av_window"].description)
            self.assertTrue((await session.call_tool(
                "zx7_observe_verified_export_av_window", query)).is_error)
            self.assertFalse((await session.call_tool(
                "zx7_verify_native_export", {"path": query["path"]})).is_error)
            result = await session.call_tool("zx7_observe_verified_export_av_window", query)
            self.assertFalse(result.is_error, result)
            self.assertEqual([b.type for b in result.content], ["text", "image", "image", "audio"])
            proof = json.loads(result.content[0].text)
            self.assertEqual(proof["source_bound_wav"]["export_sha256"], digest)
            self.assertEqual(proof["source_bound_wav"]["wav_sha256"], hashlib.sha256(wav).hexdigest())
            self.assertEqual(proof["audio_timeline"]["export_sha256"], digest)
            self.assertEqual(base64.b64decode(result.content[-1].data), wav)
            self.assertFalse(proof["human_or_artistic_quality_approved"])
            self.assertTrue((await session.call_tool(
                "zx7_observe_verified_export_av_window",
                {**query, "duration_seconds": 3.5, "frame_seconds": [0.2, 3.2]})).is_error)
            corrupt_wav["value"] = True
            invalid = await session.call_tool("zx7_observe_verified_export_av_window", query)
            self.assertTrue(invalid.is_error)
            self.assertEqual(len(invalid.content), 1, "Never expose partly decoded media")
            self.assertTrue((await session.call_tool(
                "zx7_observe_verified_export_av_window", query)).is_error,
                "Failed source proof must invalidate previous verification")
            self.assertFalse(any(row["method"] == "tools/call" for row in self.requests))
        await self.with_session(check, export_verifier=verify, frame_observer=frame,
                                audio_timeline_observer=timeline, audio_observer=original)

        async def not_granted(session):
            schema = {t.name: t for t in (await session.list_tools()).tools}
            self.assertNotIn("include_wav", schema[
                "zx7_observe_verified_export_av_window"].input_schema["properties"])
            self.assertNotIn("include_wav:true",
                             schema["zx7_observe_verified_export_av_window"].description)
            self.assertTrue((await session.call_tool(
                "zx7_observe_verified_export_av_window", query)).is_error)
        await self.with_session(not_granted, export_verifier=verify, frame_observer=frame,
                                audio_timeline_observer=timeline)

    async def test_selected_av_window_never_returns_partial_media_on_bad_sound(self):
        name = "zx7_observe_verified_export_av_window"
        calls = []
        def verifier(path, expected=None):
            return {"physical_export_verified": True,
                    "native_export_sha256": "a" * 64}
        def frame(path, verified_sha256, at_seconds):
            calls.append(at_seconds)
            png = b"some-image"
            return png, {
                "export_sha256": verified_sha256,
                "png_sha256": hashlib.sha256(png).hexdigest(),
                "sampled_video_seconds_requested": at_seconds,
            }
        def malformed(path, verified_sha256, start_seconds, duration_seconds, bins):
            return {
                "kind": "verified_native_editor_audio_temporal_envelope",
                "export_sha256": "b" * 64,  # different physical movie
                "requested_start_seconds": start_seconds,
                "requested_duration_seconds": duration_seconds,
                "preview_sample_rate": 8000, "observed_pcm_samples": 16000,
                "preview_pcm_sha256": "c" * 64,
                "intervals": [{} for _ in range(bins)],
            }
        args = {"path": "/trusted/film.mp4", "start_seconds": 0,
                "duration_seconds": 2, "frame_seconds": [0.1, 1.8], "bins": 8}
        async def check(session):
            self.assertFalse((await session.call_tool(
                "zx7_verify_native_export", {"path": args["path"]})).is_error)
            first = await session.call_tool(name, args)
            self.assertTrue(first.is_error)
            self.assertEqual(len(first.content), 1)
            second = await session.call_tool(name, args)
            self.assertTrue(second.is_error)
            self.assertIn("verify", second.content[0].text.lower())
            self.assertEqual(calls, [0.1, 1.8])
        await self.with_session(check, export_verifier=verifier,
                                frame_observer=frame, audio_timeline_observer=malformed)

    async def test_selected_av_window_physically_decodes_same_sound_and_frames(self):
        import shutil
        if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
            self.skipTest("Requires physical ffmpeg/ffprobe decoder")
        from studio_next.body_editor_export import verify_native_editor_export
        from studio_next.body_editor_frame import observe_verified_export_frame
        from studio_next.body_editor_audio_timeline import (
            observe_verified_export_audio_timeline)
        from studio_next.body_editor_audio import observe_verified_export_audio
        from studio_next.body_editor_policy import EditorPathPolicy
        from studio_next.media_vault import sha256_file
        with tempfile.TemporaryDirectory() as scratch:
            roots = [Path(scratch) / n for n in ("projects", "staging", "outputs")]
            for root in roots:
                root.mkdir()
            movie = roots[2] / "physical-window.mp4"
            subprocess.run([
                "ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin",
                "-f", "lavfi", "-i", "testsrc2=size=160x90:rate=12:duration=3",
                "-f", "lavfi", "-i", "sine=frequency=440:duration=3",
                "-map", "0:v:0", "-map", "1:a:0",
                "-c:v", "mpeg4", "-c:a", "aac", "-shortest", str(movie),
            ], check=True, timeout=40)
            policy = EditorPathPolicy(*roots)
            def verifier(path, expected=None):
                return verify_native_editor_export(path, policy=policy, expected=expected)
            def frames(path, verified_sha256, at_seconds):
                return observe_verified_export_frame(path, policy=policy,
                    verified_sha256=verified_sha256, at_seconds=at_seconds)
            def sound(path, verified_sha256, start_seconds, duration_seconds, bins):
                return observe_verified_export_audio_timeline(
                    path, policy=policy, verified_sha256=verified_sha256,
                    start_seconds=start_seconds, duration_seconds=duration_seconds,
                    bins=bins)
            def original_sound(path, verified_sha256, start_seconds, duration_seconds):
                return observe_verified_export_audio(
                    path, policy=policy, verified_sha256=verified_sha256,
                    start_seconds=start_seconds, duration_seconds=duration_seconds)
            async def check(session):
                query = {"path": str(movie), "start_seconds": 0.25,
                         "duration_seconds": 2.0,
                         "frame_seconds": [0.5, 1.0, 2.0], "bins": 8}
                self.assertTrue((await session.call_tool(
                    "zx7_observe_verified_export_av_window", query)).is_error)
                self.assertFalse((await session.call_tool(
                    "zx7_verify_native_export", {"path": str(movie)})).is_error)
                result = await session.call_tool(
                    "zx7_observe_verified_export_av_window", query)
                self.assertFalse(result.is_error, result)
                receipt = json.loads(result.content[0].text)
                self.assertEqual(receipt["export_sha256"], sha256_file(movie))
                self.assertEqual(receipt["audio_timeline"]["observed_pcm_samples"], 16000)
                self.assertEqual(len(result.content), 4)
                self.assertTrue(all(x["observed_picture_width"] == 160
                                    for x in receipt["samples"]))
                self.assertGreater(max(x["sample_peak_normalized"] for x
                                       in receipt["audio_timeline"]["intervals"]), 0.02)
                self.assertFalse(receipt["numeric_audio_not_semantic_listening"] is False)
                from studio_next.native_render_evidence import (
                    ACTIVE_AV_WINDOW, AUDIO_ENVELOPE, AV_REVIEW_FIELD,
                    AV_WINDOW_AUDIO_FIELD, AV_PCM_FIELD, av_review_values,
                    av_window_audio_values,
                )
                # Full actual three-second source, with the same decoder
                # evidence as the two existing separate read instruments.
                full = {**query, "start_seconds": 0, "duration_seconds": 3,
                        "frame_seconds": [0.5, 1.5, 2.5]}
                physical = await session.call_tool(ACTIVE_AV_WINDOW, full)
                self.assertFalse(physical.is_error, physical)
                proof = json.loads(physical.content[0].text)
                separate_frames = await session.call_tool(
                    "zx7_observe_verified_export_samples",
                    {"path": str(movie), "at_seconds": full["frame_seconds"]})
                separate_audio = await session.call_tool(AUDIO_ENVELOPE,
                    {k: full[k] for k in ("path", "start_seconds", "duration_seconds", "bins")})
                self.assertFalse(separate_frames.is_error, separate_frames)
                self.assertFalse(separate_audio.is_error, separate_audio)
                self.assertEqual(proof["samples"], json.loads(separate_frames.content[0].text)["samples"])
                self.assertEqual(proof["audio_timeline"], json.loads(separate_audio.content[0].text))
                actual_joint = await session.call_tool(ACTIVE_AV_WINDOW,
                                                     {**full, "include_wav": True})
                self.assertFalse(actual_joint.is_error, actual_joint)
                self.assertEqual([p.type for p in actual_joint.content],
                                 ["text", "image", "image", "image", "audio"])
                actual_joint_receipt = json.loads(actual_joint.content[0].text)
                self.assertEqual(actual_joint_receipt["samples"], proof["samples"])
                self.assertEqual(actual_joint_receipt["audio_timeline"], proof["audio_timeline"])
                original_wav = base64.b64decode(actual_joint.content[-1].data)
                self.assertEqual(actual_joint_receipt["source_bound_wav"]["wav_sha256"],
                                 hashlib.sha256(original_wav).hexdigest())
                single_sound = await session.call_tool(
                    "zx7_observe_verified_export_audio",
                    {"path": str(movie), "start_seconds": 0, "duration_seconds": 3})
                self.assertFalse(single_sound.is_error, single_sound)
                self.assertEqual(base64.b64decode(single_sound.content[-1].data),
                                 original_wav)
                receipt_event = {
                    "tool": ACTIVE_AV_WINDOW,
                    AV_REVIEW_FIELD: av_review_values(ACTIVE_AV_WINDOW, proof),
                    AV_WINDOW_AUDIO_FIELD: av_review_values(AUDIO_ENVELOPE, proof["audio_timeline"]),
                    AV_PCM_FIELD: proof["audio_timeline"]["preview_pcm_sha256"],
                    "image_sha256": [hashlib.sha256(base64.b64decode(block.data)).hexdigest()
                                     for block in physical.content[1:]],
                }
                self.assertEqual(av_window_audio_values(receipt_event), [0, 3])
                altered = movie.read_bytes() + b"post-verification mutation"
                movie.write_bytes(altered)
                failed = await session.call_tool(
                    "zx7_observe_verified_export_av_window", query)
                self.assertTrue(failed.is_error)
                self.assertEqual(len(failed.content), 1)
                self.assertTrue((await session.call_tool(
                    "zx7_observe_verified_export_av_window", query)).is_error)
            await self.with_session(check, export_verifier=verifier,
                                    frame_observer=frames, audio_timeline_observer=sound,
                                    audio_observer=original_sound)

    async def test_verified_native_audio_is_real_mcp_audio_content_not_only_a_metric(self):
        digest = "d" * 64
        wav_bytes = b"RIFF" + b"native-audio-wav-test" * 5
        heard = []
        def verifier(path, expected=None):
            self.assertEqual(path, "/trusted/audio-movie.mp4")
            return {"physical_export_verified": True, "native_export_sha256": digest}
        def observer(path, verified_sha256, start_seconds, duration_seconds):
            heard.append((path, verified_sha256, start_seconds, duration_seconds))
            return wav_bytes, {
                "kind": "verified_native_editor_bounded_audio_excerpt",
                "export_sha256": verified_sha256,
                "wav_sha256": hashlib.sha256(wav_bytes).hexdigest(),
                "requested_start_seconds": start_seconds,
                "requested_duration_seconds": duration_seconds,
                "full_film_listening_or_spatial_mix_verified": False,
                "human_or_artistic_quality_approved": False,
            }
        async def check(session):
            tool = "zx7_observe_verified_export_audio"
            catalog = {x.name for x in (await session.list_tools()).tools}
            self.assertIn(tool, catalog)
            query = {"path": "/trusted/audio-movie.mp4",
                     "start_seconds": .25, "duration_seconds": 1.25}
            self.assertTrue((await session.call_tool(tool, query)).is_error)
            self.assertFalse((await session.call_tool("zx7_verify_native_export", {
                "path": query["path"]})).is_error)
            result = await session.call_tool(tool, query)
            self.assertFalse(result.is_error, result)
            self.assertEqual(len(result.content), 2)
            self.assertEqual(result.content[1].type, "audio")
            self.assertEqual(result.content[1].mime_type, "audio/wav")
            self.assertEqual(base64.b64decode(result.content[1].data), wav_bytes)
            receipt = json.loads(result.content[0].text)
            self.assertFalse(receipt["full_film_listening_or_spatial_mix_verified"])
            self.assertEqual(receipt["wav_sha256"], hashlib.sha256(wav_bytes).hexdigest())
            self.assertEqual(heard, [(query["path"], digest, .25, 1.25)])
            for invalid in (
                {"path": query["path"], "start_seconds": -1, "duration_seconds": 1},
                {"path": query["path"], "start_seconds": 0, "duration_seconds": 4},
                {"path": query["path"], "start_seconds": 0, "duration_seconds": 0},
                {"path": "/trusted/other.mp4", "start_seconds": 0, "duration_seconds": 1},
            ):
                self.assertTrue((await session.call_tool(tool, invalid)).is_error)
            self.assertEqual(len(heard), 1)
            self.assertFalse(any(row["method"] == "tools/call" for row in self.requests))
        await self.with_session(check, export_verifier=verifier, audio_observer=observer)

        async def deny_no_read(session):
            catalog = {x.name for x in (await session.list_tools()).tools}
            self.assertNotIn("zx7_observe_verified_export_audio", catalog)
        await self.with_session(deny_no_read, access=frozenset({"write"}),
                                export_verifier=verifier, audio_observer=observer)

    async def test_invalid_audio_witness_invalidates_its_verified_source(self):
        def verifier(path, expected=None):
            return {"physical_export_verified": True, "native_export_sha256": "e" * 64}
        def invalid_observer(path, verified_sha256, start_seconds, duration_seconds):
            wav = b"RIFF" + b"a" * 50
            return wav, {"export_sha256": verified_sha256,
                         "wav_sha256": "0" * 64,
                         "requested_start_seconds": start_seconds,
                         "requested_duration_seconds": duration_seconds}
        async def check(session):
            self.assertFalse((await session.call_tool("zx7_verify_native_export", {
                "path": "/trusted/audio.mp4"})).is_error)
            query = {"path": "/trusted/audio.mp4", "start_seconds": 0.5,
                     "duration_seconds": 1}
            invalid = await session.call_tool("zx7_observe_verified_export_audio", query)
            self.assertTrue(invalid.is_error)
            self.assertEqual(len(invalid.content), 1)
            again = await session.call_tool("zx7_observe_verified_export_audio", query)
            self.assertTrue(again.is_error)
            self.assertIn("verify", again.content[0].text.lower())
        await self.with_session(check, export_verifier=verifier,
                                audio_observer=invalid_observer)

    async def test_verified_temporal_audio_proof_is_source_bound_and_read_only(self):
        digest = "9" * 64
        requests = []
        def verifier(path, expected=None):
            self.assertEqual(path, "/trusted/long-video.mp4")
            return {"physical_export_verified": True, "native_export_sha256": digest}
        def observer(path, verified_sha256, start_seconds, duration_seconds, bins):
            requests.append((path, verified_sha256, start_seconds, duration_seconds, bins))
            return {"kind": "verified_native_editor_audio_temporal_envelope",
                    "export_sha256": verified_sha256,
                    "requested_start_seconds": start_seconds,
                    "requested_duration_seconds": duration_seconds,
                    "intervals": [{"sample_peak_normalized": 0.1,
                                   "rms_dbfs": -25.0} for _ in range(bins)],
                    "exact_original_audio_pts_proven": False,
                    "human_or_artistic_quality_approved": False}
        async def check(session):
            name = "zx7_observe_verified_export_audio_timeline"
            self.assertIn(name, [tool.name for tool in (await session.list_tools()).tools])
            args = {"path": "/trusted/long-video.mp4",
                    "start_seconds": 3.5, "duration_seconds": 10.0, "bins": 12}
            self.assertTrue((await session.call_tool(name, args)).is_error)
            self.assertFalse((await session.call_tool("zx7_verify_native_export", {
                "path": args["path"]})).is_error)
            result = await session.call_tool(name, args)
            self.assertFalse(result.is_error, result)
            self.assertEqual(len(result.content), 1)
            receipt = json.loads(result.content[0].text)
            self.assertEqual(receipt["export_sha256"], digest)
            self.assertEqual(len(receipt["intervals"]), 12)
            self.assertFalse(receipt["human_or_artistic_quality_approved"])
            self.assertEqual(requests, [(args["path"], digest, 3.5, 10.0, 12)])
            for invalid in (
                {**args, "duration_seconds": 301}, {**args, "bins": 257},
                {**args, "bins": True}, {**args, "start_seconds": float("nan")},
                {**args, "start_seconds": -1}, {**args, "path": "/trusted/other.mp4"}):
                self.assertTrue((await session.call_tool(name, invalid)).is_error)
            self.assertEqual(len(requests), 1)
            self.assertFalse(any(x["method"] == "tools/call" for x in self.requests))
        await self.with_session(check, export_verifier=verifier, audio_timeline_observer=observer)
        async def deny_no_read(session):
            self.assertNotIn("zx7_observe_verified_export_audio_timeline",
                             [tool.name for tool in (await session.list_tools()).tools])
        await self.with_session(deny_no_read, access=frozenset({"write"}),
                                export_verifier=verifier, audio_timeline_observer=observer)

    async def test_bad_audio_timeline_receipt_clears_trust_without_partial_data(self):
        def verifier(path, expected=None):
            return {"physical_export_verified": True, "native_export_sha256": "a" * 64}
        def wrong(path, verified_sha256, start_seconds, duration_seconds, bins):
            return {"kind": "verified_native_editor_audio_temporal_envelope",
                    "export_sha256": "f" * 64,
                    "requested_start_seconds": start_seconds,
                    "requested_duration_seconds": duration_seconds,
                    "intervals": [1] * bins}
        async def check(session):
            self.assertFalse((await session.call_tool("zx7_verify_native_export", {
                "path": "/trusted/video.mp4"})).is_error)
            args = {"path": "/trusted/video.mp4", "start_seconds": 0,
                    "duration_seconds": 2, "bins": 4}
            bad = await session.call_tool("zx7_observe_verified_export_audio_timeline", args)
            self.assertTrue(bad.is_error)
            self.assertEqual(len(bad.content), 1)
            again = await session.call_tool("zx7_observe_verified_export_audio_timeline", args)
            self.assertTrue(again.is_error)
            self.assertIn("verify", again.content[0].text.lower())
        await self.with_session(check, export_verifier=verifier,
                                audio_timeline_observer=wrong)

    async def test_readonly_decode_does_not_block_native_editing(self):
        """Long-running physical inspection cannot monopolize editor RPC locks."""
        entered = threading.Event()
        release = threading.Event()
        def verifier(path, expected=None):
            entered.set()
            if not release.wait(timeout=5):
                raise ValueError("Timed out waiting for synthetic decode release")
            return {"physical_export_verified": True, "native_export_sha256": "e" * 64}

        async def check(session):
            finished = anyio.Event()
            async def verify():
                try:
                    receipt = await session.call_tool("zx7_verify_native_export", {
                        "path": "/trusted/isolated-output.mp4"})
                    self.assertFalse(receipt.is_error)
                finally:
                    finished.set()
            async with anyio.create_task_group() as group:
                group.start_soon(verify)
                try:
                    self.assertTrue(await anyio.to_thread.run_sync(
                        lambda: entered.wait(timeout=2)))
                    with anyio.fail_after(2):
                        current = await session.call_tool("get_project", {})
                    self.assertFalse(current.is_error)
                    self.assertFalse(finished.is_set())
                finally:
                    release.set()
                await finished.wait()
        await self.with_session(check, export_verifier=verifier)

    def test_missing_host_grant_or_remote_schema_reference_fails_closed(self):
        self.tools = [TOOLS[0]]
        with self.assertRaisesRegex(ValueError, "absent"):
            create_editor_server(self.client)
        self.tools = [TOOLS[0], {**TOOLS[1], "inputSchema": {"type": "object",
            "properties": {"x": {"$ref": "https://example.invalid/schema"}}}}]
        with self.assertRaisesRegex(ValueError, "reference"):
            create_editor_server(self.client, allowed_access=frozenset({"read", "write"}))

    async def test_real_stdio_client_initialize_list_and_call(self):
        with tempfile.TemporaryDirectory() as root:
            roots = {name: str(Path(root) / name) for name in ("projects", "staging", "outputs")}
            config = {"endpoint": self.endpoint, "projects_root": roots["projects"],
                      "staging_root": roots["staging"], "outputs_root": roots["outputs"],
                      "allowed_tools": {"get_project": "read", "update_text_clip": "write"},
                      "allowed_access": ["read", "write"]}
            path = Path(root) / "host.json"
            path.write_text(json.dumps(config))
            params = StdioServerParameters(command=sys.executable, args=["-m", "studio_next.body_editor_mcp",
                                            "--config", str(path)])
            async with stdio_client(params) as (read, write):
                async with ClientSession(read, write) as session:
                    initialized = await session.initialize()
                    self.assertEqual(initialized.server_info.name, "zx7-native-editor")
                    self.assertEqual((await session.list_tools()).tools[1].input_schema, SCHEMA)
                    self.assertFalse((await session.call_tool("get_project", {})).is_error)
                    self.assertFalse((await session.call_tool("update_text_clip", {"clipId": "x", "text": "stdio"})).is_error)
                    self.assertTrue((await session.call_tool("install_workflow_setup", {})).is_error)
            inspected = subprocess.run([sys.executable, "-m", "studio_next.body_editor_mcp", "--config", str(path),
                                        "--print-launch-config"], capture_output=True, text=True, timeout=10)
            self.assertEqual(inspected.returncode, 0, inspected.stderr)
            self.assertEqual(json.loads(inspected.stdout), {"endpoint": self.endpoint,
                "projects_root": roots["projects"], "staging_root": roots["staging"], "outputs_root": roots["outputs"]})


if __name__ == "__main__":
    unittest.main()
