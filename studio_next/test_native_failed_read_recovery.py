"""Regression: repeated unchanged export failures must not survive metadata-only turns.

These are controller/host-receipt tests, not neural or professional A/V proof.
"""
import json
import unittest
from types import SimpleNamespace

from studio_next.body_editor_client import native_input_digest
from studio_next.body_editor_export import HOST_EXPORT_FAILURE_META
from studio_next.native_creative_control import NativeCreativeControl
from studio_next.test_native_creative_control import FakeSession, ScriptedModel, decision


_VERIFY = "zx7_verify_native_export"
_INPUTS = {"path": "/bound/export.mp4", "expected": {"require_audio": True}}


class SilentExportSession(FakeSession):
    def __init__(self, *, with_timeline=False):
        super().__init__()
        allowed = {_VERIFY, "get_timeline"} if with_timeline else {_VERIFY}
        self.tools = [tool for tool in self.tools if tool.name in allowed]
        self.verifications = 0

    async def call_tool(self, name, arguments):
        self.calls.append((name, arguments))
        if name != _VERIFY:
            return SimpleNamespace(is_error=False, content=[
                SimpleNamespace(type="text", text=json.dumps({
                    "success": True, "native_tool": name, "editable": True}))])
        self.verifications += 1
        return SimpleNamespace(is_error=True, content=[
            SimpleNamespace(type="text", text="UNTRUSTED private bridge error")],
            meta={HOST_EXPORT_FAILURE_META: {
                "inputs_sha256": native_input_digest(arguments),
                "export_sha256": "a" * 64,
                "missing_required_audio": True,
                "unchanged_already_inspected": self.verifications > 1,
            }})


def verify():
    return decision("invoke", tool=_VERIFY, inputs=_INPUTS)


class UnchangedExportRejectionTests(unittest.IsolatedAsyncioTestCase):
    async def test_metadata_discovery_cannot_restart_unchanged_failure_loop(self):
        # Prior 33-turn-style failure: a model interleaves innocuous discovery
        # with attempts to verify the same audibly incomplete physical export.
        # Neither discovery nor the new submit is native evidence or a repair.
        session = SilentExportSession()
        model = ScriptedModel([
            verify(), verify(), decision("discover"),
            verify(), decision("discover"), verify(), decision("discover"),
            verify(),
        ])
        result = await NativeCreativeControl(
            session, model, host_tool_access={_VERIFY: "read"},
            host_pre_dispatch_rejections=True, max_turns=8,
        ).run("Require an original audible video; do not accept a silent file")
        self.assertEqual(result["status"], "native_export_recovery_required")
        self.assertEqual(session.verifications, 3)
        self.assertEqual([n for n, _ in session.calls], [_VERIFY] * 3)
        self.assertEqual(sum(e["kind"] == "discovered" for e in result["events"]), 1)
        self.assertNotIn("UNTRUSTED private bridge error", json.dumps(result))
        self.assertFalse(any(e["kind"] == "native_tool_result" for e in result["events"]))

    async def test_new_native_read_resets_redundant_evidence_window(self):
        # Successful state inspection may change the Brain's reasoning.
        # Preserve its right to retry, but still stop a newly repeated failure.
        session = SilentExportSession(with_timeline=True)
        model = ScriptedModel([
            verify(), verify(),
            decision("invoke", tool="get_timeline", inputs={}),
            verify(), verify(),
        ])
        result = await NativeCreativeControl(
            session, model,
            host_tool_access={_VERIFY: "read", "get_timeline": "read"},
            host_pre_dispatch_rejections=True, max_turns=5,
        ).run("Reinspect current edit state before retrying the same output")
        self.assertEqual(result["status"], "native_export_recovery_required")
        self.assertEqual(session.verifications, 4)
        self.assertEqual([name for name, _ in session.calls],
                         [_VERIFY, _VERIFY, "get_timeline", _VERIFY, _VERIFY])


if __name__ == "__main__":
    unittest.main()
