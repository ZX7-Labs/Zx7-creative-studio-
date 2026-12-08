"""Domain-neutral MCP proxy admission tests; synthetic tools are NOT art."""
import tempfile
from pathlib import Path
from types import SimpleNamespace
import unittest

from studio_next.body_capability_adapter import connect_installed_zx7_body
from studio_next.capability_attempts import CapabilityAttemptStore, CapabilityAttemptError
from studio_next.capability_gateway import (CapabilityExecutionError, CapabilityGateway,
    CapabilityPreDispatchError, NativeReferencePreDispatchError)
from studio_next.capability_fabric import CapabilityContractError
from studio_next.capability_mcp_session import (CapabilityGatewayMcpSession,
    CombinedCapabilityMcpSession, _model_tool_description, _pre_dispatch_feedback)
from studio_next.capability_session_budget import CapabilitySessionBudget
from studio_next.native_creative_control import NativeCreativeControl
from studio_next.test_native_creative_control import ScriptedModel, decision


class LocalMcpSource:
    def __init__(self):
        self.names = ("read_native", "write_native", "forbidden_native")
        self.calls = []
        self.discoveries = 0

    async def list_tools(self):
        self.discoveries += 1
        return SimpleNamespace(nextCursor=None, tools=[
            SimpleNamespace(name=n, description="Installed native " + n,
                input_schema={"type": "object",
                    "properties": {"value": {"type": "integer"}},
                    "required": ["value"]})
            for n in self.names])

    async def call_tool(self, name, inputs):
        self.calls.append((name, inputs))
        return SimpleNamespace(
            is_error=False,
            content=[SimpleNamespace(type="text", text='{"success":true}')])


class GatewayMcpSessionTests(unittest.IsolatedAsyncioTestCase):
    async def _connect(self, source, budget=None, journal=None, grants=None):
        gateway = CapabilityGateway({
            "graphics": (source, grants or {
                "read_native": "read", "write_native": "write"}),
        }, session_budget=budget, attempt_store=journal)
        await gateway.refresh()
        return gateway

    async def test_discovery_preserves_host_access_and_typed_affordances(self):
        source = LocalMcpSource()
        gateway = CapabilityGateway({"graphics": (
            source, {"read_native": "read", "write_native": "write"},
            {"write_native": ["project_open"]}, lambda: {"project_open": True},
            {"write_native": ["timeline_ready"]})})
        await gateway.refresh()
        view = CombinedCapabilityMcpSession(gateway, "graphics")
        tools = {tool.name: tool for tool in (await view.list_tools()).tools}
        self.assertEqual(set(tools), {"read_native", "write_native"})
        self.assertEqual(tools["read_native"].access, "read")
        write = tools["write_native"]
        self.assertEqual(write.access, "write")
        self.assertEqual(write.requires, ["project_open"])
        self.assertEqual(write.may_enable, ["timeline_ready"])
        self.assertIn("Host access: write.", _model_tool_description(write))
        self.assertIn("Requires: project_open.", _model_tool_description(write))
        self.assertIn("May enable: timeline_ready.", _model_tool_description(write))
        self.assertNotIn("Requires:", _model_tool_description(tools["read_native"]))
        write.requires.append("fake")
        write.input_schema["properties"].clear()
        fresh = {tool.name: tool for tool in (await view.list_tools()).tools}
        self.assertEqual(fresh["write_native"].requires, ["project_open"])
        self.assertIn("value", fresh["write_native"].input_schema["properties"])
        self.assertEqual(source.calls, [])

    async def test_schema_and_budget_refusals_are_actionable_no_dispatch(self):
        source = LocalMcpSource()
        budget = CapabilitySessionBudget(max_calls=1, max_writes=0)
        gateway = await self._connect(source, budget)
        view = CapabilityGatewayMcpSession(gateway, "graphics")
        with self.assertRaises(CapabilityPreDispatchError) as invalid:
            await view.call_tool("read_native", {"value": "wrong"})
        self.assertEqual(invalid.exception.code, "invalid_native_parameters")
        self.assertIn("No native operation was dispatched.", _pre_dispatch_feedback(invalid.exception))
        self.assertEqual(budget.snapshot()["reserved_calls"], 0)
        with self.assertRaises(CapabilityPreDispatchError) as denied:
            await view.call_tool("write_native", {"value": 3})
        self.assertEqual(denied.exception.code, "host_session_write_budget_exhausted")
        self.assertIn("Stop writes", _pre_dispatch_feedback(denied.exception))
        self.assertEqual(source.calls, [])
        await view.call_tool("read_native", {"value": 3})
        with self.assertRaises(CapabilityPreDispatchError) as exhausted:
            await view.call_tool("read_native", {"value": 4})
        self.assertIn("new owner-authorized session", _pre_dispatch_feedback(exhausted.exception))
        self.assertEqual(source.calls, [("read_native", {"value": 3})])
        self.assertIsNone(_pre_dispatch_feedback(CapabilityPreDispatchError("private-source-text")))

    async def test_source_cannot_forge_no_dispatch_after_write_submission(self):
        for error in (CapabilityPreDispatchError("invalid_native_parameters"),
                      NativeReferencePreDispatchError("native_identity_model_observation_required")):
            with self.subTest(error=type(error).__name__):
                class AmbiguousSource(LocalMcpSource):
                    async def call_tool(self, name, inputs):
                        self.calls.append((name, inputs))
                        raise error
                source = AmbiguousSource()
                gateway = await self._connect(source)
                view = CapabilityGatewayMcpSession(gateway, "graphics")
                with self.assertRaisesRegex(CapabilityExecutionError,
                                            "outcome could not be confirmed") as caught:
                    await view.call_tool("write_native", {"value": 9})
                self.assertNotIsInstance(caught.exception, CapabilityPreDispatchError)
                self.assertNotIsInstance(caught.exception, NativeReferencePreDispatchError)
                self.assertEqual(source.calls, [("write_native", {"value": 9})])
                self.assertEqual(gateway._events[-1]["state"],
                                 "write_uncertain_reconciliation_required")

    async def test_one_brain_cannot_bypass_shared_write_or_call_ceiling(self):
        source=LocalMcpSource()
        budget=CapabilitySessionBudget(
            max_calls=2, max_writes=1, per_source={"graphics": 2})
        gateway=await self._connect(source,budget)
        session=CapabilityGatewayMcpSession(gateway,"graphics")
        visible=await session.list_tools()
        self.assertEqual({x.name for x in visible.tools},
            {"read_native","write_native"})
        self.assertIsNone(visible.nextCursor)
        self.assertTrue((await session.call_tool(
            "read_native", {"value":1})).content)
        self.assertTrue((await session.call_tool(
            "write_native", {"value":2})).content)
        with self.assertRaisesRegex(
                CapabilityExecutionError, "host_session_call_budget_exhausted"):
            await session.call_tool("write_native", {"value":3})
        self.assertEqual([name for name,_ in source.calls],
                         ["read_native","write_native"])
        self.assertEqual(gateway.host_budget_evidence()["reserved_calls"],2)
        self.assertEqual(gateway.host_budget_evidence()["reserved_writes"],1)

    async def test_existing_creative_controller_routes_model_selected_write_through_gateway(self):
        # Scripted model is a protocol fixture, not a real creative Brain.
        # The exact NativeCreativeControl used by the real Qwen trial consumes
        # the source-neutral MCP adapter without another tool runner.
        source=LocalMcpSource()
        budget=CapabilitySessionBudget(max_calls=1,max_writes=1)
        gateway=await self._connect(source,budget)
        proxy=CapabilityGatewayMcpSession(gateway,"graphics")
        model=ScriptedModel([
            decision("invoke",tool="write_native",inputs={"value":7}),
            decision("finish",summary="Protocol test; no native art was created"),
        ])
        result=await NativeCreativeControl(
            proxy,model,max_turns=2,
            host_tool_access={"read_native":"read","write_native":"write"}).run(
                "Use a native engine, with no prescribed creative steps")
        self.assertEqual(result["status"],"model_finished_unverified")
        self.assertEqual(source.calls,[("write_native",{"value":7})])
        self.assertEqual(gateway.host_budget_evidence()["reserved_writes"],1)
        self.assertEqual(gateway.host_budget_evidence()["reserved_calls"],1)
        self.assertFalse(result["native_editing_capability_complete"])

    async def test_live_model_trial_entry_uses_same_admitted_gateway_contract(self):
        # This covers the ACTUAL entrypoint factory now used by the local
        # model trial. Scripted protocol only; no neural model or artwork.
        from scripts.run_native_model_trial import admit_local_native_model_session
        source = LocalMcpSource()
        grants = {"read_native": "read", "write_native": "write"}
        with self.assertRaisesRegex(ValueError, "bounded positive integer"):
            await admit_local_native_model_session(
                source, grants, max_model_turns=True)
        with self.assertRaisesRegex(ValueError, "bounded positive integer"):
            await admit_local_native_model_session(
                source, grants, max_model_turns=0)
        admitted, gateway = await admit_local_native_model_session(
            source, grants, max_model_turns=1)
        visible = await admitted.list_tools()
        self.assertEqual({item.name for item in visible.tools},
                         {"read_native", "write_native"})
        await admitted.call_tool("read_native", {"value":3})
        await admitted.call_tool("write_native", {"value":7})
        with self.assertRaisesRegex(CapabilityExecutionError,
                                    "host_session_write_budget_exhausted"):
            await admitted.call_tool("write_native", {"value":8})
        with self.assertRaisesRegex(CapabilityExecutionError,
                                    "not granted"):
            await admitted.call_tool("forbidden_native", {"value":9})
        self.assertEqual(source.calls, [
            ("read_native", {"value":3}),
            ("write_native", {"value":7})])
        evidence = gateway.host_budget_evidence()
        self.assertEqual(evidence["limit_calls"], 12)
        self.assertEqual(evidence["limit_writes"], 1)
        self.assertEqual(evidence["reserved_calls"], 2)
        self.assertEqual(evidence["reserved_writes"], 1)
        self.assertTrue(evidence["does_not_measure_tokens_cost_or_native_commit"])

    async def test_ungranted_tool_never_reaches_real_source(self):
        source=LocalMcpSource()
        gateway=await self._connect(source)
        session=CapabilityGatewayMcpSession(gateway,"graphics")
        with self.assertRaisesRegex(
                CapabilityExecutionError,"not granted"):
            await session.call_tool("forbidden_native",{"value":1})
        self.assertEqual(source.calls,[])

    async def test_session_lease_rejects_refresh_and_live_grant_revocation(self):
        source=LocalMcpSource()
        grant_ref={"read_native":"read","write_native":"write"}
        gateway=await self._connect(source,grants=lambda:dict(grant_ref))
        session=CapabilityGatewayMcpSession(gateway,"graphics")
        grant_ref.pop("write_native")
        self.assertEqual([x.name for x in (await session.list_tools()).tools],
                         ["read_native"])
        with self.assertRaises((CapabilityExecutionError, CapabilityContractError)):
            await session.call_tool("write_native",{"value":2})
        self.assertEqual(source.calls,[])
        await gateway.refresh()
        with self.assertRaisesRegex(
                CapabilityExecutionError,"catalog changed"):
            await session.call_tool("read_native",{"value":1})
        self.assertEqual(source.calls,[])

    async def test_durable_write_identity_only_from_host_callback(self):
        with tempfile.TemporaryDirectory() as root:
            source=LocalMcpSource()
            ledger=CapabilityAttemptStore(Path(root)/"native.sqlite3")
            gateway=await self._connect(source,journal=ledger)
            with self.assertRaisesRegex(
                    CapabilityExecutionError,"host request-ID allocator"):
                CapabilityGatewayMcpSession(gateway,"graphics")
            given=[]
            def allocate(operation):
                given.append(operation)
                return "owner-issued-native-request-001"
            session=CapabilityGatewayMcpSession(
                gateway,"graphics",host_request_id_allocator=allocate)
            await session.call_tool("write_native",{"value":4})
            self.assertEqual(given,["graphics/write_native"])
            self.assertEqual(ledger.inspect(
                "owner-issued-native-request-001")["state"],
                "host_reported_success_unverified")
            # A duplicate host ID cannot cause a second native write.
            with self.assertRaisesRegex(
                    CapabilityAttemptError, "already admitted"):
                await session.call_tool("write_native",{"value":4})
            self.assertEqual(len(source.calls),1)

    async def test_genuine_installed_zx7_body_read_is_admitted_once(self):
        # Real installed native BODY operation, not a fake external renderer.
        with tempfile.TemporaryDirectory() as root:
            budget=CapabilitySessionBudget(max_calls=1,max_writes=0)
            gateway=await connect_installed_zx7_body(
                root,allowed_access=("read",),session_budget=budget)
            session=CapabilityGatewayMcpSession(gateway,"zx7")
            names={x.name for x in (await session.list_tools()).tools}
            self.assertIn("body.timecode_format",names)
            result=await session.call_tool("body.timecode_format",{
                "frame_index":48,"numerator":24,"denominator":1,
                "drop_frame":False})
            self.assertFalse(result.is_error)
            self.assertTrue(result.content[0].text)
            with self.assertRaisesRegex(
                    CapabilityExecutionError,"host_session_call_budget_exhausted"):
                await session.call_tool("body.timecode_format",{
                    "frame_index":48,"numerator":24,"denominator":1,
                    "drop_frame":False})
            self.assertEqual(gateway.host_budget_evidence()["reserved_calls"],1)


if __name__=="__main__":
    unittest.main()


class CrossDomainCreativeResearchAndNativeToolTests(unittest.IsolatedAsyncioTestCase):
    """One Brain and one admission boundary spanning research and native art."""

    async def test_one_model_selects_public_3d_research_and_native_creative_tool(self):
        import json
        from studio_next.creative_research import CreativeResearch
        from studio_next.creative_research_mcp import CreativeResearchMcpSession

        outbound = []

        def public_metadata(url):
            outbound.append(url)
            return {"results": [{"slug": "basalt_rock_public_01"}]}

        research = CreativeResearchMcpSession(
            allow_public_research=True,
            research_client=CreativeResearch(public_metadata),
            max_calls=2)
        graphic = LocalMcpSource()
        budget = CapabilitySessionBudget(
            max_calls=2, max_writes=1,
            per_source={"research": 1, "graphics": 1})
        gateway = CapabilityGateway({
            "research": (research, research.grants),
            "graphics": (graphic, {"read_native": "read",
                                   "write_native": "write"}),
        }, session_budget=budget)
        await gateway.refresh()
        view = CombinedCapabilityMcpSession(gateway, "research", "graphics")
        names = {tool.name for tool in (await view.list_tools()).tools}
        self.assertTrue({"research_assets", "research_studies",
                         "write_native", "read_native"}.issubset(names))
        self.assertEqual(outbound, [])
        self.assertEqual(graphic.calls, [])

        model = ScriptedModel([
            decision("invoke", tool="research_assets", inputs={
                "query": "public volcanic rock", "media": "3d",
                "provider": "poly_haven", "limit": 2}),
            decision("invoke", tool="write_native", inputs={"value": 7}),
            decision("finish", summary="Synthetic protocol only, no art acceptance"),
        ])
        result = await NativeCreativeControl(
            view, model, max_turns=3,
            host_tool_access={**research.grants,
                              "read_native": "read", "write_native": "write"}
        ).run("Discover a suitable original 3D material and operate a real tool")
        self.assertEqual(result["status"], "model_finished_unverified")
        self.assertFalse(result["native_editing_capability_complete"])
        self.assertEqual(len(outbound), 1)
        self.assertTrue(outbound[0].startswith("https://api.polyhaven.com/search?"))
        self.assertEqual(graphic.calls, [("write_native", {"value": 7})])
        self.assertEqual(gateway.host_budget_evidence()["reserved_calls"], 2)
        self.assertEqual(gateway.host_budget_evidence()["reserved_writes"], 1)
        self.assertEqual(len(model.observed), 3)
        # In full catalog mode the model sees actual_granted_native_tools;
        # selectable_native_tools is reserved for indexed discovery mode.
        self.assertIn("research_assets",
                      model.observed[0]["actual_granted_native_tools"])
        self.assertIn("write_native",
                      model.observed[1]["actual_granted_native_tools"])
        visible = json.loads(model.observed[1]["last_native_result_texts"][0])
        self.assertEqual(visible["provider"], "poly_haven")
        self.assertEqual(visible["results"][0]["rights_status"], "candidate_unverified")
        self.assertFalse(visible["import_authorized"])
        self.assertFalse(visible["rights_verified"])

    async def test_model_cannot_gain_public_network_by_adding_research_name(self):
        from studio_next.creative_research_mcp import CreativeResearchMcpSession
        from studio_next.creative_research import CreativeResearch

        requests = []

        def disallowed_network(url):
            requests.append(url)
            raise AssertionError("Research must not run without owner grant")

        with self.assertRaises(PermissionError):
            CreativeResearchMcpSession(
                allow_public_research=False,
                research_client=CreativeResearch(disallowed_network))
        graphic = LocalMcpSource()
        gateway = CapabilityGateway({
            "graphics": (graphic, {"read_native": "read",
                                   "write_native": "write"})})
        await gateway.refresh()
        view = CombinedCapabilityMcpSession(gateway, "graphics")
        self.assertNotIn("research_assets",
                         {tool.name for tool in (await view.list_tools()).tools})
        with self.assertRaises(CapabilityExecutionError):
            await view.call_tool("research_assets", {
                "query": "private client project",
                "media": "3d", "provider": "poly_haven"})
        self.assertEqual(requests, [])
        self.assertEqual(graphic.calls, [])
        self.assertEqual(gateway.evidence(), [])


    async def test_one_brain_research_then_actually_authors_and_renders_editable_2d_art(self):
        """Source-bound research and REAL BODY graph production in one session."""
        import json
        import shutil
        from studio_next.body_capability_adapter import InstalledBodyAdapter
        from studio_next.creative_research import CreativeResearch
        from studio_next.creative_research_mcp import CreativeResearchMcpSession
        from studio_next.test_body_visual_document import graph
        from PIL import Image

        if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
            self.skipTest("Physical BODY graph needs installed FFmpeg/FFprobe")
        requests = []

        def public_metadata(url):
            requests.append(url)
            return {"results": [{"slug": "texture_bark_public_01"}]}

        with tempfile.TemporaryDirectory() as td:
            research = CreativeResearchMcpSession(
                allow_public_research=True,
                research_client=CreativeResearch(public_metadata),
                max_calls=1)
            body = InstalledBodyAdapter(Path(td),
                                        allowed_access=("read", "write"))
            body_grants = body.trusted_grants()
            self.assertEqual(body_grants["body.visual_author"], "write")
            self.assertEqual(body_grants["body.visual_graph"], "write")
            budget = CapabilitySessionBudget(
                max_calls=3, max_writes=2,
                per_source={"research": 1, "zx7": 2})
            gateway = CapabilityGateway({
                "research": (research, research.grants),
                "zx7": (body, body_grants),
            }, session_budget=budget)
            await gateway.refresh()
            view = CombinedCapabilityMcpSession(gateway, "research", "zx7")
            file_name = "creative-graphs/original.json"
            plan = graph()
            model = ScriptedModel([
                decision("invoke", tool="research_assets", inputs={
                    "query": "wooden sculpture texture", "media": "texture",
                    "provider": "poly_haven", "limit": 2}),
                decision("invoke", tool="body.visual_author",
                         inputs={"document": plan, "out": file_name}),
                decision("invoke", tool="body.visual_graph",
                         inputs={"plan": file_name, "out": "verified.png"}),
                decision("finish", summary="Fixture: native 2D art, not neural creativity"),
            ])
            result = await NativeCreativeControl(
                view, model, max_turns=4,
                host_tool_access={**research.grants, **body_grants},
                required_evidence=("native_write_acknowledged",)).run(
                    "Research texture candidates and compose an editable original graphic")
            self.assertEqual(result["status"], "model_finished_unverified")
            self.assertFalse(result["native_editing_capability_complete"])
            self.assertEqual(len(requests), 1)
            self.assertTrue(requests[0].startswith(
                "https://api.polyhaven.com/search?"))
            self.assertEqual(gateway.host_budget_evidence()["reserved_calls"], 3)
            self.assertEqual(gateway.host_budget_evidence()["reserved_writes"], 2)
            self.assertEqual(json.loads((Path(td) / file_name).read_text()), plan)
            with Image.open(Path(td) / "verified.png") as rendered:
                rendered.load()
                self.assertEqual(rendered.size, (32, 24))
            writes = [e["tool"] for e in result["events"]
                      if e.get("host_application_write_acknowledged") is True]
            self.assertEqual(writes, ["body.visual_author", "body.visual_graph"])
            visible = json.loads(model.observed[1]["last_native_result_texts"][0])
            self.assertEqual(visible["provider"], "poly_haven")
            self.assertEqual(visible["results"][0]["rights_status"],
                             "candidate_unverified")
            self.assertFalse(visible["import_authorized"])


class IndexedCrossDomainBrainWorkflowTests(unittest.IsolatedAsyncioTestCase):
    """Large A–L native BODY catalog with one indexed model-driven workflow."""

    async def test_model_discovers_3d_research_then_physically_authors_2d_graph(self):
        import json
        import shutil
        import io
        from studio_next.body_capability_adapter import InstalledBodyAdapter
        from studio_next.creative_research import CreativeResearch
        from studio_next.creative_research_mcp import CreativeResearchMcpSession
        from studio_next.test_body_visual_document import graph
        from PIL import Image

        if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
            self.skipTest("Physical cross-domain graphic needs FFmpeg/FFprobe")
        called = []

        def public_metadata(url):
            called.append(url)
            return {"results": [{"slug": "open_material_bark_01"}]}

        with tempfile.TemporaryDirectory() as td:
            public = CreativeResearchMcpSession(
                allow_public_research=True,
                research_client=CreativeResearch(public_metadata), max_calls=1)
            installed = InstalledBodyAdapter(
                Path(td), allowed_access=("read", "write"))
            grants = {**public.grants, **installed.trusted_grants()}
            budget = CapabilitySessionBudget(
                max_calls=4, max_writes=2,
                per_source={"research": 1, "zx7": 3})
            gateway = CapabilityGateway({
                "research": (public, public.grants),
                "zx7": (installed, installed.trusted_grants()),
            }, session_budget=budget)
            await gateway.refresh()
            session = CombinedCapabilityMcpSession(gateway, "research", "zx7")
            project = "creative-graphs/source.json"
            # The model's later picture READ uses the real native render
            # receipt SHA, not an invented media link or model-supplied proof.
            class SourceBoundPictureChoosingModel(ScriptedModel):
                requires_indexed_native_function_contracts = True

                def decide(self, context):
                    if len(self.observed) == 7:
                        self.observed.append(context)
                        receipt = json.loads(context["last_native_result_texts"][0])
                        return decision("invoke", tool="body.observe_picture",
                                        inputs={"source": "proof.png",
                                                "source_sha256": receipt["sha256"]})
                    return super().decide(context)

                def decide_with_images(self, context, images):
                    self.images_observed.append((context, images))
                    return decision("finish", summary=(
                        "Picture bytes reached model fixture; meaning unverified"))

            model = SourceBoundPictureChoosingModel([
                decision("search", query="research_assets", limit=1),
                decision("invoke", tool="research_assets", inputs={
                    "query": "wood sculpture texture", "media": "texture",
                    "provider": "poly_haven", "limit": 1}),
                decision("search", query="body.visual_author", limit=1),
                decision("invoke", tool="body.visual_author",
                         inputs={"document": graph(), "out": project}),
                decision("search", query="body.visual_graph", limit=1),
                decision("invoke", tool="body.visual_graph",
                         inputs={"plan": project, "out": "proof.png"}),
                decision("search", query="body.observe_picture", limit=1),
            ])
            result = await NativeCreativeControl(
                session, model, max_turns=9, catalog_mode="indexed",
                host_tool_access=grants,
                required_evidence=("native_write_acknowledged",)).run(
                    "Research source artwork and author an editable native 2D graphic")
            self.assertEqual(result["status"], "model_finished_unverified")
            self.assertEqual(len(called), 1)
            self.assertTrue(called[0].startswith("https://api.polyhaven.com/search?"))
            self.assertEqual(gateway.host_budget_evidence()["reserved_calls"], 4)
            self.assertEqual(gateway.host_budget_evidence()["reserved_writes"], 2)
            self.assertEqual(json.loads((Path(td) / project).read_text()), graph())
            with Image.open(Path(td) / "proof.png") as final:
                final.load()
                self.assertEqual(final.size, (32, 24))
            self.assertEqual(
                [event["tool"] for event in result["events"]
                 if event.get("host_application_write_acknowledged") is True],
                ["body.visual_author", "body.visual_graph"])
            self.assertEqual(sum(e["kind"] == "capability_searched"
                                 for e in result["events"]), 4)
            self.assertEqual(model.observed[0]["actual_granted_native_tools"], [])
            for before, tool in ((1, "research_assets"),
                                 (3, "body.visual_author"),
                                 (5, "body.visual_graph"),
                                 (7, "body.observe_picture")):
                self.assertIn(tool, model.observed[before]["selectable_native_tools"])
                self.assertIn(tool,
                    {spec["name"] for spec in
                     model.observed[before]["host_native_tool_contracts"]})
            self.assertEqual(len(model.images_observed), 1)
            picture_context, pictures = model.images_observed[0]
            self.assertEqual(picture_context["native_picture_origin"],
                             "body_source_picture_not_verified_video_export")
            self.assertEqual(len(pictures), 1)
            self.assertEqual(pictures[0][0], "image/png")
            with Image.open(io.BytesIO(pictures[0][1])) as seen, Image.open(
                    Path(td) / "proof.png") as original:
                self.assertEqual(seen.convert("RGBA").tobytes(),
                                 original.convert("RGBA").tobytes())
            self.assertTrue(any(e.get("body_picture_source_sha256")
                                for e in result["events"]))
            self.assertFalse(any(e.get("observed_export_sha256")
                                 for e in result["events"]))
            receipt = json.loads(model.observed[2]["last_native_result_texts"][0])
            self.assertEqual(receipt["provider"], "poly_haven")
            self.assertFalse(receipt["import_authorized"])
            self.assertFalse(receipt["rights_verified"])
            self.assertEqual(receipt["results"][0]["rights_status"],
                             "candidate_unverified")
            self.assertFalse(result["native_editing_capability_complete"])
