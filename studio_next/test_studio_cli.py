"""Owner workflow integration. Fixture model responses do not prove creativity."""
import contextlib
import hashlib
import io
import json
from http.client import BadStatusLine
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import stat
import select
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import AsyncMock, patch

from studio_next import studio_cli as studio


class StudioOwnerWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.source = self.base / "source"
        self.source.mkdir()
        self.root = self.base / "studio"

    def init(self, **changes):
        values = dict(source=self.source, model_id="local-fixture")
        values.update(changes)
        return studio.initialize_workspace(self.root, **values)

    def test_init_is_private_complete_and_never_overwrites(self):
        self.init()
        root, settings, grants = studio.load_workspace(self.root)
        self.assertEqual(settings["provider"], "local")
        self.assertTrue(grants.verify_native_exports)
        self.assertEqual(grants.outputs_root, root / "outputs")
        self.assertEqual(stat.S_IMODE(root.stat().st_mode), 0o700)
        self.assertEqual(stat.S_IMODE((root / "studio.json").stat().st_mode), 0o600)
        original = (root / "studio.json").read_bytes()
        with self.assertRaises(FileExistsError):
            self.init(model_id="changed")
        self.assertEqual((root / "studio.json").read_bytes(), original)

    def test_failed_initialization_leaves_destination_available_for_retry(self):
        write = studio._write_new

        def fail_second_file(path, value):
            if path.name == "studio.json":
                raise OSError("simulated config write failure")
            return write(path, value)

        with patch.object(studio, "_write_new", side_effect=fail_second_file):
            with self.assertRaisesRegex(OSError, "simulated config write failure"):
                self.init()
        self.assertFalse(self.root.exists())
        self.assertEqual(set(self.base.iterdir()), {self.source})
        self.init()
        self.assertEqual(studio.load_workspace(self.root)[0], self.root)

    def test_workspace_created_during_initialization_is_never_replaced(self):
        write = studio._write_new
        raced = None

        def race_after_config(path, value):
            nonlocal raced
            write(path, value)
            if path.name == "studio.json":
                self.root.mkdir(mode=0o700)
                raced = self.root.stat().st_ino

        with patch.object(studio, "_write_new", side_effect=race_after_config):
            with self.assertRaises(FileExistsError):
                self.init()
        self.assertIsNotNone(raced)
        self.assertEqual(self.root.stat().st_ino, raced)
        self.assertEqual(list(self.root.iterdir()), [])
        self.assertEqual(set(self.base.iterdir()), {self.source, self.root})

    def test_external_brain_workspace_needs_no_model_and_reports_exact_grants(self):
        from studio_next.studio_mcp import resolve_attachment_paths, prepare_attachment
        from importlib.util import find_spec
        with patch.object(studio, "_local_model_ids", side_effect=AssertionError("model probe")):
            self.init(provider="external", model_id=None)
            root, settings, _ = studio.load_workspace(self.root)
            self.assertEqual(settings["provider"], "external")
            self.assertIsNone(settings["model_id"])
            self.assertIsNone(settings["base_url"])
            config_path = root / "editor-grants.json"
            config = json.loads(config_path.read_text())
            config["allowed_access"] = ["read"]
            config_path.write_text(json.dumps(config))
            paths = resolve_attachment_paths(root, None, None, None)
            self.assertEqual(paths, (root, self.source, config_path, root / "state"))
            _, adapter, _ = prepare_attachment(root, config_path, root / "state",
                                              max_calls=8, max_writes=0)
            report = studio.doctor(root, inspect_installed_body=True)
            actual = adapter.trusted_grants()
            self.assertEqual(report["installed_body"]["operations"], sorted(actual))
            self.assertTrue(all(mode == "read" for mode in actual.values()))
            self.assertIn("body.timecode_format", actual)
            # Editor-only installations intentionally omit the optional PNG
            # decoder. The inventory must reflect both environments faithfully.
            self.assertEqual("body.observe_picture" in actual, find_spec("PIL") is not None)
            with patch("importlib.util.find_spec", side_effect=lambda name, *args, **kwargs:
                       None if name == "PIL" else find_spec(name, *args, **kwargs)):
                limited = adapter.trusted_grants()
                limited_report = studio.doctor(root, inspect_installed_body=True)
                self.assertNotIn("body.observe_picture", limited)
                self.assertEqual(limited_report["installed_body"]["operations"], sorted(limited))
                self.assertIn("body.timecode_format", limited)
            self.assertNotIn("body.visual_author", actual)
            self.assertFalse(report["model_connection_checked"])
            with self.assertRaisesRegex(ValueError, "external MCP"):
                studio.run_workspace(root, brief="fixture")
            self.assertEqual(list((root / "sessions").iterdir()), [])
            self.assertFalse((root / "vault").exists())

    def test_external_workspace_refuses_internal_model_configuration(self):
        for options in ({"model_id": "unexpected"}, {"model_id": None, "base_url": "http://127.0.0.1:9000"}):
            with self.subTest(options=options), self.assertRaises(ValueError):
                self.init(provider="external", **options)
            self.assertFalse(self.root.exists())

    def test_staging_refuses_original_mutation_with_restored_mtime(self):
        """Changing bytes and restoring mtime must not forge stable source custody."""
        original = self.base / "owned-source.bin"
        initial = b"original-media-bytes-for-verified-custody"
        original.write_bytes(initial)
        before = original.stat()
        staging = self.base / "stage"
        staging.mkdir()
        regular_open = Path.open
        mutated = []

        class MutatingReader:
            def __init__(self, stream):
                self.stream = stream

            def __enter__(self):
                self.stream.__enter__()
                return self

            def __exit__(self, *exc):
                return self.stream.__exit__(*exc)

            def fileno(self):
                return self.stream.fileno()

            def read(self, *args):
                data = self.stream.read(*args)
                if data and not mutated:
                    # Another local process modifies the already-open original
                    # without replacing its inode, then restores its mtime.
                    fd = os.open(original, os.O_WRONLY)
                    try:
                        os.pwrite(fd, b"X" * len(initial), 0)
                        os.fsync(fd)
                    finally:
                        os.close(fd)
                    os.utime(original, ns=(before.st_atime_ns, before.st_mtime_ns))
                    mutated.append(True)
                return data

        def open_with_mutation(path, *args, **kwargs):
            stream = regular_open(path, *args, **kwargs)
            if Path(path) == original and args and args[0] == "rb":
                return MutatingReader(stream)
            return stream

        with patch.object(Path, "open", open_with_mutation):
            with self.assertRaisesRegex(ValueError, "Source changed while staging"):
                studio._stage_asset(original, staging, "I own this source")
        self.assertTrue(mutated)
        self.assertEqual(original.stat().st_ino, before.st_ino)
        self.assertEqual(original.stat().st_mtime_ns, before.st_mtime_ns)
        self.assertNotEqual(original.read_bytes(), initial)
        self.assertFalse(list(staging.iterdir()), "No accepted source should remain")

    def test_staging_refuses_read_descriptor_not_matching_admitted_source(self):
        """Source pathname identity alone must not authenticate a different open fd."""
        admitted = self.base / "admitted.wav"
        substituted = self.base / "other.wav"
        admitted.write_bytes(b"original owned audio")
        substituted.write_bytes(b"untrusted other wav")
        staging = self.base / "stage"
        staging.mkdir()
        regular_open = Path.open

        def swap_open(path, *args, **kwargs):
            if Path(path) == admitted and args and args[0] == "rb":
                return regular_open(substituted, *args, **kwargs)
            return regular_open(path, *args, **kwargs)

        with patch.object(Path, "open", swap_open):
            with self.assertRaisesRegex(ValueError, "Source changed while staging"):
                studio._stage_asset(admitted, staging, "I own the original")
        self.assertFalse(list(staging.iterdir()))
        self.assertEqual(admitted.read_bytes(), b"original owned audio")

    def test_staging_intact_original_still_preserves_bytes_and_rights(self):
        original = self.base / "owned-original.wav"
        content = b"RIFF0000WAVE-source-validity-test"
        original.write_bytes(content)
        staging = self.base / "stage"
        staging.mkdir()
        receipt = studio._stage_asset(original, staging, "I own the sound")
        self.assertEqual(Path(receipt["path"]).read_bytes(), content)
        self.assertEqual(receipt["sha256"], hashlib.sha256(content).hexdigest())
        self.assertEqual(receipt["bytes"], len(content))
        self.assertEqual(receipt["rights"], "I own the sound")
        self.assertIs(receipt["rights_independently_verified"], False)
        self.assertEqual(original.read_bytes(), content)

    def test_doctor_checks_actual_local_server_model_inventory_without_inference(self):
        requests = []
        models = [{"id": "local-fixture"}]

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                requests.append(self.path)
                raw = json.dumps({"data": models}).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
            def log_message(self, *args):
                pass
        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        base_url = f"http://127.0.0.1:{server.server_port}"
        self.init(base_url=base_url, model_id=None)
        self.assertEqual(studio.load_workspace(self.root)[1]["model_id"], "local-fixture")
        report = studio.doctor(self.root)
        check = next(c for c in report["checks"] if c["name"] == "local_model")
        self.assertTrue(check["ready"])
        self.assertFalse(report["ready"])  # Real editor source/build still absent.
        self.assertEqual(requests, ["/v1/models", "/v1/models"])
        second = self.base / "second"
        models.append({"id": "another"})
        with self.assertRaisesRegex(ValueError, "--model-id"):
            studio.initialize_workspace(second, source=self.source, base_url=base_url)
        self.assertFalse(second.exists())
        models.clear()
        with self.assertRaisesRegex(ValueError, "no model"):
            studio.initialize_workspace(second, source=self.source, base_url=base_url)
        self.assertFalse(second.exists())
        self.assertEqual(requests, ["/v1/models"] * 4)

    def test_doctor_opt_in_reports_actual_installed_body_tools_without_writes(self):
        """One Studio reports host-executable engines, not artistic acceptance."""
        self.init()
        self.assertFalse((self.root / "vault").exists())
        self.assertFalse((self.root / ".zx7-host-private").exists())
        original = (self.root / "editor-grants.json").read_bytes()
        baseline = studio.doctor(self.root, check_model=False)
        self.assertNotIn("installed_body", baseline)
        observed = studio.doctor(
            self.root, check_model=False, inspect_installed_body=True)
        body = observed["installed_body"]
        self.assertEqual(body["scope"], "installed_host_granted_operations_only")
        self.assertGreater(body["operation_count"], 0)
        self.assertIn("body.timecode_format", body["operations"])
        self.assertEqual(body["operation_count"], len(body["operations"]))
        self.assertEqual(body["operations"], sorted(body["operations"]))
        self.assertFalse(body["professional_creative_acceptance_verified"])
        self.assertIn("installed_body_catalog", {x["name"] for x in observed["checks"]})
        self.assertEqual((self.root / "editor-grants.json").read_bytes(), original)
        self.assertFalse((self.root / "vault").exists())
        self.assertFalse((self.root / ".zx7-host-private").exists())

    def test_doctor_creative_inventory_refuses_hosted_provider_without_probe(self):
        from studio_next.native_editor_session import attest_owner_body_source
        self.init(provider="nvidia")
        with patch("studio_next.native_editor_session.attest_owner_body_source") as source:
            with self.assertRaisesRegex(ValueError, "local-only"):
                studio.doctor(self.root, check_model=False, inspect_installed_body=True)
            source.assert_not_called()

    def test_doctor_installed_body_cli_flag_is_explicit_and_read_only(self):
        self.init()
        result = io.StringIO()
        with contextlib.redirect_stdout(result):
            code = studio.main(["doctor", str(self.root), "--installed-body-tools"])
        report = json.loads(result.getvalue())
        self.assertIn("installed_body", report)
        self.assertFalse(report["installed_body"]["professional_creative_acceptance_verified"])
        self.assertEqual(code, 2, "No native editor or local model should be invented")

    def test_unreadable_local_model_inventory_does_not_create_workspace(self):
        with patch("studio_next.local_model_http.urlopen", side_effect=BadStatusLine("invalid")):
            with self.assertRaisesRegex(ValueError, "Could not read model inventory"):
                studio.initialize_workspace(self.root, source=self.source)
        self.assertFalse(self.root.exists())

    def test_cli_can_start_with_only_hosted_provider_when_editor_is_installed(self):
        from studio_next.nvidia_model import NvidiaModelSettings

        source = self.base / "share/zx7-studio/velorn"
        (source / "dist").mkdir(parents=True)
        (source / "dist/index.html").touch()
        (source / "package.json").touch()
        with patch.object(studio.sys, "prefix", str(self.base)), \
                patch("studio_next.local_model_http.urlopen", side_effect=AssertionError("local probe")), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(studio.main(["init", str(self.root), "--provider", "nvidia"]), 0)
        _, settings, _ = studio.load_workspace(self.root)
        self.assertEqual(settings["editor_source"], str(source))
        self.assertEqual(settings["model_id"], NvidiaModelSettings().model_id)
        self.assertNotIn("api_key", settings)

    def test_run_uses_canonical_native_session_preserves_asset_rights_and_result(self):
        from studio_next import native_editor_session
        self.init()
        original = self.base / "owned.bin"
        original.write_bytes(b"original fixture media, not a neural result")
        captured = []
        async def execute(args):
            captured.append(args)
            config = json.loads(args.config.read_text())
            self.assertEqual(config["projects_root"], str(self.root / "projects"))
            self.assertEqual(args.evaluation_evidence, "export")
            self.assertTrue(args.structured_actions)
            self.assertTrue(args.indexed_catalog)
            brief = args.brief_file.read_text()
            self.assertIn("मेरी फिल्म बनाओ", brief)
            self.assertNotIn("scene 1", brief)
            source = next(Path(config["staging_root"]).iterdir())
            self.assertEqual(source.read_bytes(), original.read_bytes())
            return {"status": "model_finished_unverified", "evaluation_evidence_satisfied": True}
        with patch.object(studio, "doctor", return_value={"ready": True}), \
                patch.object(native_editor_session, "run_native_session", side_effect=execute):
            result = studio.run_workspace(self.root, brief="मेरी फिल्म बनाओ",
                assets=[original], rights="I own this fixture")
        self.assertEqual(result["state"], "completed")
        self.assertEqual(len(captured), 1)
        self.assertEqual(original.read_bytes(), b"original fixture media, not a neural result")
        saved = studio.workspace_status(self.root)["sessions"]
        self.assertEqual(saved, [result])
        ledger = json.loads((self.root / "sessions" / result["session_id"] / "sources.json").read_text())
        self.assertEqual(ledger[0]["rights"], "I own this fixture")
        self.assertFalse(ledger[0]["rights_independently_verified"])

    def test_owner_opt_in_local_installed_body_reaches_same_native_session(self):
        from studio_next import native_editor_session
        self.init()
        mocked = AsyncMock(return_value={"evaluation_evidence_satisfied": False})
        with patch.object(studio, "doctor", return_value={"ready": True}), \
                patch.object(native_editor_session, "run_native_session", mocked):
            report = studio.run_workspace(
                self.root, brief="Use installed CGI and visual tools",
                enable_installed_body=True)
        self.assertEqual(report["state"], "needs_attention")
        args = mocked.await_args.args[0]
        self.assertEqual(args.body_workspace, self.root.resolve())
        self.assertTrue(args.indexed_catalog)
        self.assertEqual(args.provider, "local")
        self.assertEqual(mocked.await_count, 1)

    def test_native_run_staged_owner_source_is_in_body_vault_before_first_text_brain_decision(self):
        """Actual CLI/staging entrypoint, not just a direct MediaVault helper.

        The owner-supplied source is admitted before the native session opens
        and is available to a frozen text-only Brain's natural first turn.
        """
        from studio_next import native_editor_session
        from studio_next.body_sensory_ingress import (
            sense_existing_owner_workspace_for_brain)
        from studio_next.media_vault import sha256_file
        # Minimal real, CRC-valid PNG from stdlib: this admission regression
        # runs in Python 3.11/3.12/3.13 without optional Pillow, just like
        # the old native staging/permission tests.
        import struct
        import zlib

        def chunk(name, payload):
            return (struct.pack(">I", len(payload)) + name + payload +
                    struct.pack(">I", zlib.crc32(name + payload) & 0xffffffff))

        self.init()
        source = self.base / "owner-first-turn.png"
        width = height = 40
        scan = (b"\\x00" + bytes((80, 15, 25)) * width) * height
        source.write_bytes(
            b"\\x89PNG\\r\\n\\x1a\\n" +
            chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)) +
            chunk(b"IDAT", zlib.compress(scan)) + chunk(b"IEND", b""))
        original_digest = sha256_file(source)
        native_seen = []

        async def native_model_entry(args):
            native_seen.append(args)
            first_world = sense_existing_owner_workspace_for_brain(
                args.body_workspace, provider_id="local")
            self.assertEqual(len(first_world["sources"]), 1)
            self.assertEqual(first_world["sources"][0]["source_sha256"],
                             original_digest)
            self.assertEqual(first_world["sources"][0]["mime"], "image/png")
            self.assertFalse(first_world["semantic_visual_or_audio_understanding_certified"])
            return {"evaluation_evidence_satisfied": False}

        with patch.object(studio, "doctor", return_value={"ready": True}), \
                patch.object(native_editor_session, "run_native_session",
                             side_effect=native_model_entry):
            result = studio.run_workspace(
                self.root, brief="Use my actual original picture as your source",
                assets=[source], rights="I own this original image",
                enable_installed_body=True)
        self.assertEqual(result["state"], "needs_attention")
        self.assertEqual(len(native_seen), 1)
        self.assertEqual(native_seen[0].provider, "local")
        self.assertEqual(sha256_file(source), original_digest)
        receipt = self.root / "sessions" / result["session_id"] / \
                  "body-staged-source-attestations.json"
        certified = json.loads(receipt.read_text())
        self.assertEqual(certified[0]["asset_id"], original_digest)
        self.assertFalse(certified[0]["rights_independently_verified"])
        self.assertEqual(certified[0]["status"],
                         "owner_source_attested_for_body_first_turn")

    def test_owner_cli_explicit_body_flag_and_default_absence(self):
        from studio_next import native_editor_session
        self.init()
        mocked = AsyncMock(return_value={"evaluation_evidence_satisfied": False})
        with patch.object(studio, "doctor", return_value={"ready": True}), \
                patch.object(native_editor_session, "run_native_session", mocked), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(studio.main([
                "run", str(self.root), "--brief", "Make editable art",
                "--enable-installed-body-tools"]), 3)
            self.assertEqual(mocked.await_args.args[0].body_workspace,
                             self.root.resolve())
            self.assertEqual(studio.main([
                "run", str(self.root), "--brief", "Keep existing editor-only mode"]), 3)
            self.assertIsNone(mocked.await_args.args[0].body_workspace)

    def test_unreviewed_cloud_model_cannot_enable_private_body_tool_source(self):
        from studio_next import native_editor_session
        self.init(provider="nvidia", model_id="hosted-fixture")
        mocked = AsyncMock(return_value={"evaluation_evidence_satisfied": False})
        with patch.object(studio, "doctor", return_value={"ready": True}), \
                patch.object(native_editor_session, "run_native_session", mocked):
            with self.assertRaisesRegex(ValueError, "local-only"):
                studio.run_workspace(
                    self.root, brief="Do not transmit private rendering inputs",
                    enable_installed_body=True)
            with self.assertRaisesRegex(ValueError, "explicit host boolean"):
                studio.run_workspace(
                    self.root, brief="Invalid host grant",
                    enable_installed_body="true")
            mocked.assert_not_awaited()
        self.assertEqual(list((self.root / "sessions").iterdir()), [])

    def test_owner_revision_passes_selected_project_to_canonical_session(self):
        from studio_next import native_editor_session
        self.init()
        selected = self.root / "projects" / "owned-project"
        selected.mkdir()
        (selected / "project.comfystudio").write_text("{}")
        model = AsyncMock(return_value={"evaluation_evidence_satisfied": False})
        with patch.object(studio, "doctor", return_value={"ready": True}), \
                patch.object(native_editor_session, "run_native_session", model):
            report = studio.run_workspace(self.root, brief="Revise my title", project=selected,
                                          reviewed_revision=True)
        self.assertEqual(model.await_args.args[0].project, selected)
        self.assertEqual(model.await_args.args[0].evaluation_evidence, "reviewed-revision")
        self.assertEqual(report["state"], "needs_attention")
        self.assertTrue(Path(report["outputs_directory"]).is_dir())

    def test_owner_audiovisual_run_reuses_native_brain_and_snapshots_fresh_project(self):
        from studio_next import native_editor_session
        self.init()
        mocked = AsyncMock(return_value={
            "status": "model_finished_unverified",
            "evaluation_evidence_satisfied": False,
            "reviewed_native_audiovisual_pair": None,
        })
        with patch.object(studio, "doctor", return_value={"ready": True}), \
                patch.object(native_editor_session, "run_native_session", mocked):
            result = studio.run_workspace(
                self.root, brief="Create original edited picture and sound",
                reviewed_av_revision=True)
        self.assertEqual(result["state"], "needs_attention")
        args = mocked.await_args.args[0]
        self.assertEqual(args.evaluation_evidence, "reviewed-av-revision")
        self.assertTrue(args.fresh_trial_project)
        self.assertTrue(args.record_av_project_snapshots)
        self.assertFalse(args.allow_cloud_image_upload)
        self.assertFalse(args.allow_cloud_audio_diagnostics)
        self.assertEqual(args.provider, "local")
        self.assertEqual(result["session_id"], args.receipt.parent.name)

    def test_explicit_owner_delivery_target_is_bound_to_private_session_before_model_use(self):
        from studio_next import native_editor_session
        self.init()
        target = {"width": 640, "height": 360, "duration_seconds": 6.0}
        mocked = AsyncMock(return_value={"evaluation_evidence_satisfied": False})
        with patch.object(studio, "doctor", return_value={"ready": True}), \
                patch.object(native_editor_session, "run_native_session", mocked):
            result = studio.run_workspace(
                self.root, brief="An original motion and sound experiment",
                reviewed_av_revision=True, delivery_target=target)
        self.assertEqual(result["owner_delivery_target"], target)
        text = (self.root / "sessions" / result["session_id"] / "brief.txt").read_text()
        self.assertIn('"owner_delivery_target":', text)
        self.assertIn('"width": 640', text)
        count = len(list((self.root / "sessions").iterdir()))
        for invalid in (
            {"width": 640, "height": 360},
            {"width": True, "height": 360, "duration_seconds": 6.0},
            {"width": 640, "height": 360, "duration_seconds": float("inf")},
            {"width": 640, "height": 360, "duration_seconds": 6.0,
             "require_audio": False},
        ):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                studio.run_workspace(
                    self.root, brief="Must reject before side effects",
                    reviewed_av_revision=True, delivery_target=invalid)
        with self.assertRaises(ValueError):
            studio.run_workspace(
                self.root, brief="No A/V acceptance", delivery_target=target)
        self.assertEqual(len(list((self.root / "sessions").iterdir())), count)

    def test_owner_existing_project_audiovisual_revision_does_not_fake_freshness(self):
        from studio_next import native_editor_session
        self.init()
        project = self.root / "projects" / "owned-editable"
        project.mkdir()
        original = '{"timelines":[]}'
        (project / "project.comfystudio").write_text(original)
        unrelated = self.root / "projects" / "unrelated-editable"
        unrelated.mkdir()
        (unrelated / "project.comfystudio").write_text('{"timelines":[{"id":"other"}]}')
        mocked = AsyncMock(return_value={"evaluation_evidence_satisfied": False})
        with patch.object(studio, "doctor", return_value={"ready": True}), \
                patch.object(native_editor_session, "run_native_session", mocked):
            result = studio.run_workspace(
                self.root, brief="Revise sound and image", project=project,
                reviewed_av_revision=True)
        args = mocked.await_args.args[0]
        self.assertEqual(args.project, project)
        self.assertEqual(args.evaluation_evidence, "reviewed-av-revision")
        self.assertFalse(args.fresh_trial_project)
        self.assertTrue(args.record_av_project_snapshots)
        self.assertTrue(result["render_snapshots_required"])
        checkpoint = self.root / "sessions" / result["session_id"] / "prior-project.comfystudio"
        self.assertEqual(checkpoint.read_text(), original)
        self.assertEqual((unrelated / "project.comfystudio").read_text(),
                         '{"timelines":[{"id":"other"}]}')
        self.assertEqual(result["state"], "needs_attention")

    def test_owner_nvidia_audio_review_consent_precedes_any_workspace_side_effect(self):
        from studio_next import native_editor_session
        self.init(provider="nvidia", model_id="hosted-fixture")
        mocked = AsyncMock(return_value={"evaluation_evidence_satisfied": False})
        with patch.object(studio, "doctor", return_value={"ready": True}), \
                patch.object(native_editor_session, "run_native_session", mocked):
            for flags in (
                {"reviewed_av_revision": True},
                {"reviewed_av_revision": True, "allow_cloud_image_upload": True},
                {"allow_cloud_audio_diagnostics": True},
                {"reviewed_av_revision": True, "reviewed_revision": True},
            ):
                with self.subTest(flags=flags), self.assertRaisesRegex(
                        ValueError, "explicit|requires|Choose"):
                    studio.run_workspace(self.root, brief="Creative sound", **flags)
            self.assertEqual(list((self.root / "sessions").iterdir()), [])
            mocked.assert_not_awaited()
            studio.run_workspace(
                self.root, brief="Original sound and visuals", reviewed_av_revision=True,
                allow_cloud_image_upload=True,
                allow_cloud_audio_diagnostics=True)
        args = mocked.await_args.args[0]
        self.assertEqual(args.evaluation_evidence, "reviewed-av-revision")
        self.assertTrue(args.allow_cloud_audio_diagnostics)
        self.assertTrue(args.allow_cloud_image_upload)
        self.assertEqual(mocked.await_count, 1)

    def test_owner_cli_exposes_audiovisual_review_and_read_only_verifier(self):
        self.init()
        with patch("studio_next.studio_owner_delivery.verify_owner_audiovisual_delivery",
                   return_value={"technical": True}) as check, \
                contextlib.redirect_stdout(io.StringIO()) as output:
            code = studio.main(["verify", str(self.root), "a" * 24,
                                "--max-decode-seconds", "180"])
        self.assertEqual(code, 0)
        check.assert_called_once_with(self.root, "a" * 24,
                                      max_decode_seconds=180)
        self.assertEqual(json.loads(output.getvalue()), {"technical": True})
        with patch.object(studio, "doctor", return_value={"ready": True}), \
                patch("studio_next.native_editor_session.run_native_session",
                      new_callable=AsyncMock,
                      return_value={"evaluation_evidence_satisfied": False}) as model, \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(studio.main([
                "run", str(self.root), "--brief", "Compose and revise",
                "--reviewed-av-revision"]), 3)
        self.assertEqual(model.await_args.args[0].evaluation_evidence,
                         "reviewed-av-revision")

    def test_failed_revision_retains_exact_prior_saved_project(self):
        from studio_next import native_editor_session
        self.init()
        selected = self.root / "projects" / "owned-project"
        selected.mkdir()
        native = selected / "project.comfystudio"
        original = b'{"timelines":[{"id":"before","clips":[]}]}\n'
        native.write_bytes(original)

        async def interrupted_save(args):
            snapshot = args.receipt.parent / "prior-project.comfystudio"
            self.assertEqual(snapshot.read_bytes(), original)
            self.assertEqual(stat.S_IMODE(snapshot.stat().st_mode), 0o600)
            self.assertEqual(native.read_bytes(), original)
            native.write_bytes(b'{"timelines":[{"id":"after"}]}\n')
            raise RuntimeError("interrupted after native save")

        with patch.object(studio, "doctor", return_value={"ready": True}), \
                patch.object(native_editor_session, "run_native_session", side_effect=interrupted_save):
            with self.assertRaisesRegex(RuntimeError, "interrupted after native save"):
                studio.run_workspace(self.root, brief="Revise my title", project=selected)
        status = studio.workspace_status(self.root)["sessions"][0]
        self.assertEqual(status["state"], "failed")
        self.assertFalse(status["automatic_write_replay"])
        checkpoint = status["prior_project_checkpoint"]
        self.assertEqual(checkpoint["project"], str(selected))
        self.assertEqual(checkpoint["sha256"], hashlib.sha256(original).hexdigest())
        self.assertEqual(checkpoint["bytes"], len(original))
        self.assertEqual(Path(checkpoint["path"]).read_bytes(), original)
        self.assertIn(b'"after"', native.read_bytes())

    def test_revision_refuses_redirected_saved_project_before_editor_open(self):
        from studio_next import native_editor_session
        self.init()
        selected = self.root / "projects" / "owned-project"
        selected.mkdir()
        external = self.base / "external.comfystudio"
        external.write_text("{}")
        (selected / "project.comfystudio").symlink_to(external)
        model = AsyncMock(return_value={"evaluation_evidence_satisfied": False})
        with patch.object(studio, "doctor", return_value={"ready": True}), \
                patch.object(native_editor_session, "run_native_session", model):
            with self.assertRaisesRegex(ValueError, "Saved native project file must not be a symbolic link"):
                studio.run_workspace(self.root, brief="Revise my title", project=selected)
        model.assert_not_awaited()
        self.assertEqual(external.read_text(), "{}")

    def test_hosted_transport_uses_the_same_bounded_catalog_as_local(self):
        from studio_next import native_editor_session
        self.init(provider="nvidia", model_id="hosted-fixture")
        model = AsyncMock(return_value={"evaluation_evidence_satisfied": False})
        with patch.object(studio, "doctor", return_value={"ready": True}), \
                patch.object(native_editor_session, "run_native_session", model):
            studio.run_workspace(self.root, brief="An explicitly mocked transport fixture")
        args = model.await_args.args[0]
        self.assertEqual(args.provider, "nvidia")
        self.assertTrue(args.indexed_catalog)
        self.assertFalse(args.allow_cloud_image_upload)
        self.assertTrue(args.structured_actions)
        with self.assertRaisesRegex(ValueError, "explicit --allow-cloud-image-upload"):
            studio.run_workspace(self.root, brief="Review the export", reviewed_revision=True)

    def test_uncertain_native_failure_is_retained_without_second_submission(self):
        from studio_next import native_editor_session
        self.init()
        failed = AsyncMock(side_effect=RuntimeError("uncertain outcome fixture"))
        with patch.object(studio, "doctor", return_value={"ready": True}), \
                patch.object(native_editor_session, "run_native_session", failed):
            with self.assertRaises(RuntimeError):
                studio.run_workspace(self.root, brief="Create and export")
        self.assertEqual(failed.await_count, 1)
        report = studio.workspace_status(self.root)["sessions"][0]
        self.assertEqual(report["state"], "failed")
        self.assertFalse(report["automatic_write_replay"])
        self.assertFalse(report["artistic_quality_approved"])

    def test_owner_public_research_flags_require_consent_and_reach_session(self):
        from studio_next import native_editor_session
        self.init()
        runner = AsyncMock(return_value={"evaluation_evidence_satisfied": False})
        with patch.object(studio, "doctor", return_value={"ready": True}), \
                patch.object(native_editor_session, "run_native_session", runner):
            with self.assertRaisesRegex(ValueError, "explicit --allow-public-research"):
                studio.run_workspace(self.root, brief="Creative brief", searxng_url="http://127.0.0.1:8082")
            with self.assertRaises(ValueError):
                studio.run_workspace(self.root, brief="Creative brief", allow_public_research=True,
                                     searxng_url="http://192.168.1.4:8082")
            runner.assert_not_awaited()
            self.assertEqual(list((self.root / "sessions").iterdir()), [])
            studio.run_workspace(self.root, brief="Creative brief", allow_public_research=True,
                                 searxng_url="http://127.0.0.1:8082/")
        args = runner.await_args.args[0]
        self.assertTrue(args.allow_public_research)
        self.assertEqual(args.searxng_url, "http://127.0.0.1:8082")

    def test_invalid_rights_setup_and_project_do_not_launch_model_or_copy_media(self):
        from studio_next import native_editor_session
        self.init()
        media = self.base / "source.mov"
        media.write_bytes(b"fixture")
        with patch.object(native_editor_session, "run_native_session", AsyncMock()) as model:
            for changes in ({"assets": [media]}, {"project": self.base},
                            {"allow_cloud_image_upload": True}, {"max_turns": 0}):
                with self.subTest(changes=changes), self.assertRaises(ValueError):
                    studio.run_workspace(self.root, brief="Owner brief", **changes)
            with patch.object(studio, "doctor", return_value={"ready": False,
                    "checks": [{"name": "electron", "ready": False}]}), self.assertRaisesRegex(ValueError, "electron"):
                studio.run_workspace(self.root, brief="Owner brief")
            model.assert_not_awaited()
        self.assertEqual(list((self.root / "sessions").iterdir()), [])

    def test_redirected_roots_and_unsafe_configuration_are_refused(self):
        self.init()
        (self.root / "outputs").rmdir()
        (self.root / "outputs").symlink_to(self.base, target_is_directory=True)
        with self.assertRaises(ValueError):
            studio.load_workspace(self.root)
        (self.root / "outputs").unlink()
        (self.root / "outputs").mkdir(mode=0o700)
        (self.root / "studio.json").chmod(0o644)
        with self.assertRaisesRegex(ValueError, "private"):
            studio.load_workspace(self.root)

    def start_blocked_fixture_runner(self, phase="running", asset=None):
        # Real process + real workspace/session kernel locks. The sole session
        # function is an explicitly blocked fixture, never a model/API call.
        code = """
import asyncio, json, sys, threading
from pathlib import Path
from unittest.mock import patch
from studio_next import studio_cli as studio, native_editor_session
async def blocked(args):
    print(json.dumps({'session_id': args.receipt.parent.name}), flush=True)
    await asyncio.Event().wait()
def blocked_staging(path, destination, rights):
    print(json.dumps({'session_id': destination.name}), flush=True)
    threading.Event().wait()
kwargs = ({'assets': [Path(sys.argv[3])], 'rights': 'I own this fixture'}
          if sys.argv[2] == 'preparing' else {})
with patch.object(studio, 'doctor', return_value={'ready': True}), \
        patch.object(native_editor_session, 'run_native_session', blocked), \
        patch.object(studio, '_stage_asset', blocked_staging):
    studio.run_workspace(Path(sys.argv[1]), brief='Blocked process fixture; no model calls', **kwargs)
"""
        process = subprocess.Popen([sys.executable, "-c", code, str(self.root), phase, str(asset or "")],
            cwd=Path(__file__).resolve().parents[1], stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, text=True)
        def cleanup():
            if process.poll() is None:
                process.kill()
            process.communicate(timeout=10)
        self.addCleanup(cleanup)
        readable, _, _ = select.select([process.stdout], [], [], 15)
        self.assertTrue(readable, "Fixture did not enter its real locked run")
        line = process.stdout.readline()
        if not line:
            self.fail("Fixture exited before holding locks: " + process.stderr.read())
        return process, json.loads(line)["session_id"]

    def test_killed_runner_is_observed_without_rewriting_persisted_evidence(self):
        self.init()
        process, sid = self.start_blocked_fixture_runner()
        path = self.root / "sessions" / sid / "status.json"
        original = path.read_bytes()
        report = studio.workspace_status(self.root)
        live = report["sessions"][0]
        self.assertEqual(live["state"], "running")
        self.assertEqual(live["runner_liveness"]["status"], "active")
        self.assertEqual(report["runner_observation"]["bound_session_id"], sid)
        self.assertTrue(report["runner_observation"]["workspace_lock_held"])
        self.assertEqual(path.read_bytes(), original)
        process.kill()
        process.wait(timeout=10)
        stopped = studio.workspace_status(self.root)
        record = stopped["sessions"][0]
        self.assertEqual(record["state"], "running")  # Original persisted fact retained.
        self.assertEqual(record["runner_liveness"]["status"], "not_running")
        self.assertTrue(record["runner_liveness"]["requires_attention"])
        self.assertFalse(record["runner_liveness"]["automatic_write_replay"])
        self.assertFalse(stopped["runner_observation"]["workspace_lock_held"])
        self.assertEqual(path.read_bytes(), original)
        self.assertTrue((path.parent / "sources.json").is_file())

    def test_status_reads_complete_live_journal_records_without_rewriting_evidence(self):
        self.init()
        process, sid = self.start_blocked_fixture_runner()
        session = self.root / "sessions" / sid
        status = (session / "status.json").read_bytes()
        journal = session / "native-journal.jsonl"
        ack, export = "a" * 64, "b" * 64
        events = [
            {"kind": "session_started"},
            {"kind": "native_tool_submitted", "tool": "add_text_clip"},
            {"kind": "native_tool_result", "tool": "add_text_clip",
             "host_application_write_acknowledged": True,
             "host_application_write_receipt_sha256": ack, "text_sha256": [ack]},
            {"kind": "native_tool_submitted", "tool": "zx7_verify_native_export"},
            {"kind": "native_tool_result", "tool": "zx7_verify_native_export",
             "independently_verified_export_sha256": export},
            {"kind": "native_tool_submitted", "tool": "save_project"},
        ]
        prefix = b"".join((json.dumps({"sequence": i, **event}) + "\n").encode()
                          for i, event in enumerate(events))
        partial = prefix + b'{"sequence":6,"kind":"native_tool_result"'
        journal.write_bytes(partial)
        journal.chmod(0o600)
        report = studio.workspace_status(self.root)["sessions"][0]
        self.assertEqual(report["runner_liveness"]["status"], "active")
        self.assertEqual(report["native_progress"], {
            "state": "recorded", "complete_records": 6,
            "acknowledged_native_writes": 1, "recorded_export_verifications": 1,
            "last_event_kind": "native_tool_submitted", "pending_native_tool": "save_project",
        })
        self.assertNotIn(ack, json.dumps(report["native_progress"]))
        self.assertNotIn(export, json.dumps(report["native_progress"]))
        self.assertEqual(journal.read_bytes(), partial)
        self.assertEqual((session / "status.json").read_bytes(), status)

        journal.write_bytes(prefix + b'invalid journal record\n')
        invalid = studio.workspace_status(self.root)["sessions"][0]
        self.assertEqual(invalid["native_progress"], {"state": "unavailable"})
        self.assertEqual(invalid["runner_liveness"]["status"], "active")

        journal.unlink()
        os.mkfifo(journal, 0o600)
        unsafe = studio.workspace_status(self.root)["sessions"][0]
        self.assertEqual(unsafe["native_progress"], {"state": "unavailable"})
        self.assertIsNone(process.poll())

    def test_killed_preparing_runner_is_not_reported_as_active(self):
        self.init()
        asset = self.base / "original.mov"
        asset.write_bytes(b"Owner source fixture; staging not yet started")
        process, sid = self.start_blocked_fixture_runner("preparing", asset)
        path = self.root / "sessions" / sid / "status.json"
        original_status = path.read_bytes()
        active = studio.workspace_status(self.root)["sessions"][0]
        self.assertEqual(active["state"], "preparing")
        self.assertEqual(active["runner_liveness"]["status"], "active")
        process.kill()
        process.wait(timeout=10)
        stopped = studio.workspace_status(self.root)["sessions"][0]
        self.assertEqual(stopped["state"], "preparing")
        self.assertEqual(stopped["runner_liveness"]["status"], "not_running")
        self.assertEqual(path.read_bytes(), original_status)
        self.assertEqual(asset.read_bytes(), b"Owner source fixture; staging not yet started")

    def test_new_locked_session_does_not_make_old_orphan_look_active(self):
        from studio_next import native_editor_session
        self.init()
        first, old_sid = self.start_blocked_fixture_runner()
        first.kill()
        first.wait(timeout=10)
        old_path = self.root / "sessions" / old_sid / "status.json"
        old_bytes = old_path.read_bytes()
        second, new_sid = self.start_blocked_fixture_runner()
        self.assertNotEqual(old_sid, new_sid)
        report = studio.workspace_status(self.root)
        records = {r["session_id"]: r for r in report["sessions"]}
        self.assertEqual(records[old_sid]["runner_liveness"]["status"], "not_running")
        self.assertEqual(records[new_sid]["runner_liveness"]["status"], "active")
        self.assertEqual(report["runner_observation"]["bound_session_id"], new_sid)
        self.assertEqual(old_path.read_bytes(), old_bytes)
        # The status probe cannot release or replace the actual editing lock.
        fixture = AsyncMock()
        with patch.object(studio, "doctor", return_value={"ready": True}), \
                patch.object(native_editor_session, "run_native_session", fixture), \
                self.assertRaisesRegex(ValueError, "already running"):
            studio.run_workspace(self.root, brief="Must not start a competing model")
        fixture.assert_not_awaited()
        self.assertIsNone(second.poll())

    def test_stale_binding_during_new_owner_transition_never_revives_old_session(self):
        import fcntl
        self.init()
        old, new = "a" * 24, "b" * 24
        for sid in (old, new):
            directory = self.root / "sessions" / sid
            directory.mkdir(mode=0o700)
            studio._write_status(directory, {"session_id": sid, "state": "preparing"})
            studio._write_new(directory / ".runner.lock", {})
        studio._write_new(self.root / ".run.lock", {"schema": 1, "session_id": old})
        # Reproduce the tiny real acquisition transition: a new process owns
        # the workspace + its session lock, before replacing the stale binding.
        with open(self.root / ".run.lock") as workspace_lock, \
                open(self.root / "sessions" / new / ".runner.lock") as session_lock:
            fcntl.flock(workspace_lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            fcntl.flock(session_lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            records = {r["session_id"]: r for r in studio.workspace_status(self.root)["sessions"]}
        self.assertEqual(records[old]["runner_liveness"]["status"], "not_running")
        self.assertEqual(records[new]["runner_liveness"]["status"], "unknown")

    def test_unbound_live_workspace_lock_is_unknown_not_a_false_active_session(self):
        import fcntl
        self.init()
        session = self.root / "sessions" / ("a" * 24)
        session.mkdir(mode=0o700)
        saved = {"session_id": session.name, "state": "running"}
        studio._write_status(session, saved)
        with open(self.root / ".run.lock", "x", opener=lambda p, f:
                  os.open(p, f, 0o600)) as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            record = studio.workspace_status(self.root)["sessions"][0]
        self.assertEqual(record["runner_liveness"]["status"], "unknown")
        self.assertEqual(json.loads((session / "status.json").read_text()), saved)

    def test_owner_cli_reports_setup_failure_and_status(self):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(studio.main(["init", str(self.root), "--source", str(self.source),
                                         "--model-id", "local-fixture"]), 0)
        self.assertEqual(json.loads(out.getvalue())["status"], "initialized")
        with patch.object(studio, "doctor", return_value={"ready": False, "checks": []}), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(studio.main(["doctor", str(self.root)]), 2)
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(studio.main(["status", str(self.root)]), 0)
        self.assertEqual(json.loads(out.getvalue())["sessions"], [])


if __name__ == "__main__":
    unittest.main()
