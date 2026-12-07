"""Physical fixture and host admission checks for real NVIDIA native trial.

These tests do not simulate a neural edit or claim an artistic result.
"""
from __future__ import annotations

import asyncio
import json
import runpy
from pathlib import Path
import subprocess
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from scripts.nvidia_native_trial_request import validate_native_trial_request
from scripts.nvidia_smoke_request import SmokeRequestError

from scripts.run_nvidia_native_trial import (
    _ALLOWED_MODEL, _HOST_ALLOWED, _SOURCE_EDITOR, prepare_trial, run_trial,
)


class RealNvidiaTrialBootstrapTests(unittest.TestCase):
    def test_full_native_av_preflight_is_executed_offline_on_pr_before_any_cloud_trial(self):
        """Final 48-turn Brain gate must be reproducible without NVIDIA access."""
        source = (Path(__file__).resolve().parents[1] /
                  ".github/workflows/zx7-nvidia-native-editor-trial.yml").read_text()
        # Any changed native controller, review sensor or source-bound audio
        # dependency must actually trigger the offline gate. A runnable job
        # that is never triggered on these changes is not acceptance proof.
        push_paths = source.split("  push:", 1)[1].split("  workflow_dispatch:", 1)[0]
        pr_paths = source.split("  pull_request:", 1)[1].split("permissions:", 1)[0]
        for triggers in (push_paths, pr_paths):
            for dependency in (
                    "studio_next/native_*.py", "studio_next/test_native_*.py",
                    "studio_next/body_editor_*.py", "engines/velorn/**",
                    "studio_next/editor_runtime/**", "scripts/audit_native_av_trial.py",
                    "scripts/test_audit_native_av_trial.py"):
                with self.subTest(trigger=dependency):
                    self.assertIn(dependency, triggers)
        self.assertIn("  offline-native-av-preflight:", source)
        section = source.split("  offline-native-av-preflight:", 1)[1].split(
            "  real-model-native-editor-and-export:", 1)[0]
        self.assertIn("if: github.event_name != 'workflow_dispatch'", section)
        self.assertIn("needs: [request-admission-contract]", section)
        self.assertIn("permissions:", source)
        self.assertIn("persist-credentials: false", section)
        self.assertIn("python -m unittest -v", section)
        self.assertIn("test -z", section)
        self.assertIn("NVIDIA_API_KEY", section)
        self.assertIn("'.[editor,production]'", section)
        self.assertIn("ffmpeg", section)
        for suite in (
                "studio_next.test_native_creative_control",
                "studio_next.test_native_render_evidence",
                "studio_next.test_native_editor_diagnostics",
                "studio_next.test_native_revision_window",
                "studio_next.test_native_export_audio_preflight",
                "studio_next.test_native_audio_model_input",
                "studio_next.test_native_creative_audit",
                "scripts.test_audit_native_av_trial"):
            with self.subTest(suite=suite):
                self.assertIn(suite, section)
        self.assertNotIn("secrets.NVIDIA_API_KEY", section)
        self.assertNotIn(chr(92) + "${", section, "Do not escape shell variable expansion")
        self.assertNotIn("scripts.run_nvidia_native_trial --", section)
        self.assertNotIn("github.event_name == 'workflow_dispatch'", section)
        self.assertLess(
            source.index("  offline-native-av-preflight:"),
            source.index("  real-model-native-editor-and-export:"))

    def test_hosted_model_run_requires_broad_offline_native_av_gates_before_secret(self):
        """No costly hosted decision until the integrated controller is verified."""
        workflow = (Path(__file__).resolve().parents[1] /
                    ".github/workflows/zx7-nvidia-native-editor-trial.yml").read_text()
        step = "Preflight offline native model, picture, sound and revision contracts"
        self.assertIn(step, workflow)
        chunk = workflow.split(step, 1)[1].split("      - name:", 1)[0]
        for suite in (
                "studio_next.test_native_creative_control",
                "studio_next.test_native_render_evidence",
                "studio_next.test_native_editor_diagnostics",
                "studio_next.test_native_revision_window",
                "studio_next.test_native_export_audio_preflight",
                "studio_next.test_native_audio_model_input",
                "studio_next.test_native_creative_audit",
                "scripts.test_audit_native_av_trial"):
            with self.subTest(suite=suite):
                self.assertIn(suite, chunk)
        self.assertIn("python -m unittest", chunk)
        self.assertNotIn("NVIDIA_API_KEY", chunk)
        self.assertLess(workflow.index(step), workflow.index("NVIDIA_API_KEY: ${{ secrets.NVIDIA_API_KEY }}"))

    def test_integrated_trial_uses_exact_cumulative_native_source_not_bare_upstream(self):
        """Real neural proof must use the reviewed cumulative BODY editor."""
        from scripts.run_nvidia_native_trial import _PINNED_EDITOR
        with tempfile.TemporaryDirectory() as scratch:
            base = Path(scratch)
            integrated = base / "reviewed-native-source"
            integrated.mkdir()
            workspace = base / "separate-output"
            # An upstream-only checkout cannot impersonate the complete editor.
            fake_git = subprocess.CompletedProcess([], 0, _PINNED_EDITOR + "\n", "")
            with patch("scripts.run_nvidia_native_trial.subprocess.run",
                       return_value=fake_git):
                with self.assertRaisesRegex(ValueError, "Unpinned native editor source"):
                    prepare_trial(workspace, source=integrated,
                                  audiovisual=True, integrated_native=True)
            self.assertFalse(workspace.exists())

            # The actual native client, not only the preflight, must receive
            # this exact reviewed source. No hosted provider is called here.
            workspace.mkdir()
            roots = {"state": workspace / "state", "outputs": workspace / "outputs"}
            with patch("scripts.run_nvidia_native_trial.prepare_trial",
                       return_value=(roots, workspace / "host-grants.json")) as staged, patch(
                    "scripts.run_nvidia_native_trial.subprocess.run",
                    return_value=subprocess.CompletedProcess([], 1, "", "")) as child:
                with self.assertRaisesRegex(RuntimeError, "trial failed"):
                    run_trial(workspace, model_id=_ALLOWED_MODEL,
                              xvfb_binary="/usr/bin/Xvfb",
                              display="127.0.0.1:95",
                              audiovisual=True, allow_cloud_audio_diagnostics=True,
                              integrated_editor_source=integrated)
            staged.assert_called_once_with(
                workspace, source=integrated.resolve(),
                audiovisual=True, integrated_native=True)
            cli = child.call_args.args[0]
            self.assertEqual(cli[cli.index("--source") + 1], str(integrated.resolve()))
            workflow = (Path(__file__).resolve().parents[1] /
                        ".github/workflows/zx7-nvidia-native-editor-trial.yml").read_text()
            self.assertIn("prepare-native-loss-aware-extract-candidate.sh", workflow)
            self.assertIn('--integrated-editor-source "$ZX7_INTEGRATED_NATIVE_EDITOR"', workflow)

    def test_genuine_supervl_resumed_revision_refuses_indexed_search_loop_before_any_setup(self):
        """Real G1 #47781984888: 27 metadata searches among 44 turns;
        indexed catalog was an opt-in meant for qualification experiments,
        not a full 48-turn genuine creative revision after saved sources.
        Fail before staging, provider credentials, editor, or paid model.
        """
        from scripts.run_nvidia_native_trial import run_trial
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            with patch("scripts.run_nvidia_native_trial.prepare_trial") as prepare, patch(
                    "scripts.run_nvidia_native_trial.subprocess.run") as child:
                with self.assertRaisesRegex(
                        ValueError, "full resumed.*indexed catalog"):
                    run_trial(
                        root, model_id=_ALLOWED_MODEL,
                        xvfb_binary="/usr/bin/Xvfb", display="127.0.0.1:95",
                        audiovisual=True, allow_cloud_audio_diagnostics=True,
                        resume_bundle=root / "verified-synthetic.zip",
                        resume_bundle_sha256="a" * 64,
                        indexed_catalog=True, qualification=False)
                prepare.assert_not_called()
                child.assert_not_called()
                self.assertFalse((root / "brief.txt").exists())
                self.assertFalse((root / "native-journal.jsonl").exists())

    def test_resumed_revision_uses_saved_project_and_full_pair_contract(self):
        from scripts.run_nvidia_native_trial import _TRIAL_MAX_TURNS, RestoredNativeTrial
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            grants = root / "host.json"
            grants.write_text(json.dumps({"allowed_tools": {"create_project": "write"}}))
            archive, selected = root / "admitted.zip", root / "projects" / "native"
            prior_output = root / "outputs" / "cut-one-original-6s.mp4"
            prior_sha = "f" * 64
            with patch("scripts.run_nvidia_native_trial.prepare_trial",
                       return_value=({"state": root, "outputs": root / "outputs"}, grants)), patch(
                    "scripts.run_nvidia_native_trial.restore_qualified_trial_project",
                    return_value=RestoredNativeTrial(
                        selected, ((str(prior_output), prior_sha),))) as restore, patch(
                    "scripts.run_nvidia_native_trial.subprocess.run",
                    side_effect=RuntimeError("no provider called")) as child:
                with self.assertRaisesRegex(RuntimeError, "no provider called"):
                    run_trial(root, model_id=_ALLOWED_MODEL, xvfb_binary="/usr/bin/Xvfb",
                              display="127.0.0.1:95", audiovisual=True,
                              allow_cloud_audio_diagnostics=True, resume_bundle=archive,
                              resume_bundle_sha256="d" * 64)
            restore.assert_called_once_with(root, archive, "d" * 64)
            args = child.call_args.args[0]
            self.assertEqual(args[args.index("--project") + 1], str(selected))
            self.assertEqual(args[args.index("--max-turns") + 1], str(_TRIAL_MAX_TURNS))
            self.assertEqual(args[args.index("--evaluation-evidence") + 1], "reviewed-av-revision")
            self.assertIn("--record-av-project-snapshots", args)
            self.assertNotIn("--fresh-trial-project", args)
            self.assertEqual(json.loads(grants.read_text())["allowed_tools"], {"open_project": "write"})
            self.assertIn("two distinct", (root / "brief.txt").read_text())
            # In a true resume the exact verified prior MP4 path and digest
            # must reach model-visible context as historical read-only facts,
            # never as a new render or approved revision.
            self.assertIn(str(prior_output), (root / "brief.txt").read_text())
            self.assertIn(prior_sha, (root / "brief.txt").read_text())
            self.assertIn("historical", (root / "brief.txt").read_text().lower())
            self.assertIn("not a new render", (root / "brief.txt").read_text().lower())

    def test_omni_synthetic_wav_flag_reaches_only_the_exact_authorized_native_session(self):
        from studio_next.nvidia_native_tool_model import NVIDIA_OMNI_AUDIO_MODEL_ID

        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            args = dict(xvfb_binary="/usr/bin/Xvfb", display="127.0.0.1:95",
                        audiovisual=True, allow_cloud_audio_diagnostics=True)
            with patch("scripts.run_nvidia_native_trial.prepare_trial") as stage:
                for model, wav in [(_ALLOWED_MODEL, True), (NVIDIA_OMNI_AUDIO_MODEL_ID, False)]:
                    with self.assertRaises(ValueError):
                        run_trial(root, model_id=model, allow_cloud_synthetic_wav=wav, **args)
                stage.assert_not_called()
                stage.return_value = ({"state": root, "outputs": root}, root / "host.json")
                with patch("scripts.run_nvidia_native_trial.subprocess.run",
                           return_value=subprocess.CompletedProcess([], 1, "", "")) as child:
                    with self.assertRaisesRegex(RuntimeError, "trial failed"):
                        run_trial(root, model_id=NVIDIA_OMNI_AUDIO_MODEL_ID,
                                  allow_cloud_synthetic_wav=True, **args)
                cmd = child.call_args.args[0]
                self.assertIn("--allow-cloud-original-wav-upload", cmd)
                self.assertIn("--indexed-catalog", cmd)
                self.assertEqual(cmd[cmd.index("--model-id") + 1], NVIDIA_OMNI_AUDIO_MODEL_ID)

    def test_wav_decision_receipt_excludes_failed_or_missing_next_turn(self):
        from scripts.run_nvidia_native_trial import exports_with_wav_decisions

        def wav(turn, export):
            return dict(kind="native_tool_result", turn=turn, audio_sha256="a" * 64,
                        observed_export_sha256=export, audio_sent_to_model_for_next_decision=True)

        events = [wav(2, "first"), dict(turn=3, kind="model_finished", measured_model_wall_ms=2),
                  wav(5, "revised"), dict(turn=6, kind="model_decision_failed", measured_model_wall_ms=1),
                  wav(8, "unobserved")]
        self.assertEqual(exports_with_wav_decisions(events), {"first"})

    def test_terminal_model_error_keeps_physical_receipts_but_cannot_pass(self):
        from scripts.run_nvidia_native_trial import DecodedTrialExport

        with tempfile.TemporaryDirectory() as scratch:
            workspace = Path(scratch)
            outputs = workspace / "outputs"
            outputs.mkdir()
            export = outputs / "original.mp4"
            export.touch()
            journal = workspace / "native-journal.jsonl"
            started = {"kind": "session_started", "sequence": 0}
            failed = {"kind": "model_decision_failed", "sequence": 1, "turn": 25,
                      "error_type": "LocalModelOutputError", "no_automatic_retry": True}
            result = workspace / "native-evaluation.json"
            completed = subprocess.CompletedProcess([], 1, json.dumps({
                "status": "model_finished_unverified", "evaluation_evidence_satisfied": True,
            }), "provider error")
            decoded = DecodedTrialExport((str(export), "", 0, "", "a" * 64),
                                         (("0", "1/24", "b" * 64),),
                                         {"width": 640, "height": 360, "codec_name": "h264"})
            with patch("scripts.run_nvidia_native_trial.prepare_trial", return_value=(
                    {"outputs": outputs, "state": workspace}, workspace / "host.json")), patch(
                    "scripts.run_nvidia_native_trial.subprocess.run", return_value=completed), patch(
                    "scripts.run_nvidia_native_trial.decode_trial_export", return_value=decoded) as decode, patch(
                    "scripts.run_nvidia_native_trial.verify_saved_native_trial", return_value={}) as saved:
                for terminal in ({**failed, "sequence": 2}, {**failed, "turn": -1}, None):
                    with self.subTest(terminal=terminal):
                        journal.write_text("\n".join(map(json.dumps, [started, terminal])))
                        with self.assertRaisesRegex(RuntimeError, "trial failed"):
                            run_trial(workspace, model_id=_ALLOWED_MODEL,
                                      xvfb_binary="/usr/bin/Xvfb", display="127.0.0.1:95")
                        self.assertFalse(result.exists())
                decode.assert_not_called()
                journal.write_text("\n".join(map(json.dumps, [started, failed])))
                with self.assertRaisesRegex(RuntimeError, "partial native evidence saved"):
                    run_trial(workspace, model_id=_ALLOWED_MODEL,
                              xvfb_binary="/usr/bin/Xvfb", display="127.0.0.1:95")
            decode.assert_called_once_with(export)
            saved.assert_called_once_with(workspace, require_audio=False)
            evaluation = json.loads(result.read_text())
            self.assertEqual(evaluation["status"], "model_decision_failed")
            self.assertEqual(evaluation["native_client_exit_code"], 1)
            self.assertEqual(evaluation["terminal_model_failure_turn"], 25)
            self.assertTrue(evaluation["native_saved_project_verified"])
            self.assertEqual(evaluation["decoded_real_exports"][0]["sha256"], "a" * 64)
            self.assertFalse(evaluation["host_evidence_satisfied"])
            self.assertIsNone(evaluation["reviewed_native_render_pair"])

    def test_host_timeout_retains_decoded_and_rejected_exports_without_acceptance(self):
        from scripts.run_nvidia_native_trial import DecodedTrialExport

        with tempfile.TemporaryDirectory() as scratch:
            workspace = Path(scratch)
            outputs = workspace / "outputs"
            outputs.mkdir()
            complete = outputs / "1-complete.mp4"
            partial = outputs / "2-partial.mp4"
            complete.touch()
            partial.touch()
            # A plausible final stdout alone cannot authenticate a timeout.
            stdout = b'{"status":"model_finished_unverified","evaluation_evidence_satisfied":true}'
            timeout = subprocess.TimeoutExpired([], 1, output=stdout)
            decoded = DecodedTrialExport((str(complete), "", 0, "", "a" * 64),
                                         (("0", "1/24", "b" * 64),),
                                         {"width": 640, "height": 360, "codec_name": "h264"})
            with patch("scripts.run_nvidia_native_trial.prepare_trial", return_value=(
                    {"outputs": outputs, "state": workspace}, workspace / "host.json")), patch(
                    "scripts.run_nvidia_native_trial.subprocess.run", side_effect=timeout), patch(
                    "scripts.run_nvidia_native_trial.decode_trial_export",
                    side_effect=[decoded, subprocess.CalledProcessError(1, "ffprobe")]), patch(
                    "scripts.run_nvidia_native_trial.verify_saved_native_trial", return_value={}):
                with self.assertRaisesRegex(RuntimeError, "host wall time; partial evidence saved"):
                    run_trial(workspace, model_id=_ALLOWED_MODEL,
                              xvfb_binary="/usr/bin/Xvfb", display="127.0.0.1:95")
            result = json.loads((workspace / "native-evaluation.json").read_text())
            self.assertEqual(result["status"], "host_wall_time_exhausted")
            self.assertFalse(result["host_evidence_satisfied"])
            self.assertIsNone(result["reviewed_native_render_pair"])
            self.assertEqual(result["decoded_real_exports"][0]["sha256"], "a" * 64)
            self.assertEqual(result["undecodable_exports_at_timeout"][0]["path"], str(partial))
            self.assertEqual((workspace / "native-client-stdout.txt").read_bytes(), stdout)
            self.assertEqual((workspace / "native-client-stderr.txt").read_bytes(), b"")

    def test_bounded_history_exposes_revoked_audiovisual_pair_without_reaccepting_it(self):
        """Current technical readiness may be lost; only final proof can pass."""
        from scripts.run_nvidia_native_trial import native_trial_pair_history

        def write(tool, **fields):
            return dict(kind="native_tool_result", tool=tool,
                        host_application_write_acknowledged=True, **fields)

        def render(destination, digest, images):
            scope = {"native_export_destination_sha256": destination}
            def read(tool, **fields):
                return dict(kind="native_tool_result", tool=tool, **scope, **fields)
            return [
                write("export_timeline", native_export_timeline_sha256="same-timeline", **scope),
                read("zx7_verify_native_export", independently_verified_export_sha256=digest,
                     native_av_review=[6]),
                read("zx7_observe_verified_export_samples", observed_export_sha256=digest,
                     image_sha256=images, native_av_review=[1, 4]),
                read("zx7_observe_verified_export_audio_timeline", observed_export_sha256=digest,
                     native_av_review=[0, 6], native_av_pcm_sha256="c" * 64),
            ]

        before = render("first", "a" * 64, ["1" * 64, "2" * 64])
        revised = render("revised", "b" * 64, ["3" * 64, "2" * 64])
        sequence = before + [write("update_text_clip")] + revised + [write("add_track")]
        for number, event in enumerate(sequence, 1):
            event.update(sequence=number, turn=number)
            event["untrusted_raw_media_path"] = "/private/owner/never-in-diagnostic"
        result = native_trial_pair_history(sequence, audiovisual=True)
        self.assertEqual(result["status"], "replayed_existing_contract")
        self.assertEqual(result["qualified_count"], 1)
        self.assertFalse(result["current_pair"])
        self.assertEqual(result["transitions"], [{
            "qualified_sequence": 9, "qualified_turn": 9,
            "invalidating_sequence": 10, "invalidating_turn": 10,
            "invalidating_tool": "add_track",
        }])
        self.assertNotIn("/private/owner", json.dumps(result))
        self.assertTrue(native_trial_pair_history(sequence[:-1], audiovisual=True)["current_pair"])

        for kind in ("native_tool_uncertain_outcome", "native_tool_reported_error"):
            with self.subTest(kind=kind):
                uncertain = dict(kind=kind, tool="update_text_clip",
                                 sequence=10, turn=10)
                events = sequence[:-1] + [uncertain, dict(
                    kind="model_action_rejected", sequence=11, turn=11)]
                result = native_trial_pair_history(events, audiovisual=True)
                self.assertFalse(result["current_pair"])
                self.assertEqual(result["qualified_count"], 1)
                invalidation = result["transitions"][0]
                self.assertEqual(invalidation["invalidating_sequence"], 10)
                self.assertEqual(invalidation["invalidating_turn"], 10)
                self.assertEqual(invalidation["invalidating_tool"], "uncertain_native_write")

        # Container-only or disjoint native scope is no audiovisual revision.
        duplicate = before + [write("update_text_clip")] + render(
            "revised", "b" * 64, ["1" * 64, "2" * 64])
        self.assertEqual(native_trial_pair_history(
            duplicate, audiovisual=True)["qualified_count"], 0)
        incompatible = before + [write("update_text_clip")] + render(
            "revised", "b" * 64, ["3" * 64, "2" * 64])
        incompatible[-4]["native_export_timeline_sha256"] = "different-timeline"
        self.assertEqual(native_trial_pair_history(
            incompatible, audiovisual=True)["qualified_count"], 0)
        bounded = native_trial_pair_history([{"kind": "noop"}] * 513, audiovisual=True)
        self.assertEqual(bounded["status"], "event_budget_exceeded")
        self.assertEqual(bounded["qualified_count"], 0)
        with self.assertRaisesRegex(ValueError, "Malformed"):
            native_trial_pair_history([None], audiovisual=True)

    def test_host_only_grants_and_real_owned_media_are_created(self):
        with tempfile.TemporaryDirectory() as scratch:
            workspace = Path(scratch) / "fresh"
            roots, cfg = prepare_trial(workspace, source=_SOURCE_EDITOR)
            self.assertTrue(cfg.is_file())
            self.assertTrue((workspace / "brief.txt").is_file())
            self.assertEqual(list(roots["projects"].iterdir()), [])
            config = json.loads(cfg.read_text())
            self.assertEqual(set(config["allowed_tools"]), _HOST_ALLOWED)
            self.assertTrue(config["verify_native_exports"])
            self.assertEqual(config["required_export_delivery"], {
                "width": 640, "height": 360, "fps": 24,
                "max_duration": 6, "video_codec": "h264",
            })
            from studio_next.body_editor_policy import load_editor_config
            admitted = load_editor_config(cfg)
            self.assertEqual(dict(admitted.required_export_delivery),
                             config["required_export_delivery"])
            self.assertEqual(config["projects_root"], str(roots["projects"]))
            self.assertFalse("get_ai_review_passes" in config["allowed_tools"])
            src = roots["staging"] / "original-neutral-gradient.mp4"
            self.assertGreater(src.stat().st_size, 1000)
            subprocess.run(["ffmpeg", "-v", "error", "-i", str(src),
                            "-frames:v", "1", "-f", "null", "-"],
                           check=True, timeout=30)
            ledger = json.loads((workspace / "source-ledger.json").read_text())
            self.assertEqual(ledger[0]["path"], str(src))
            self.assertFalse(ledger[0]["preauthored_timeline"])
            with self.assertRaisesRegex(ValueError, "must not preexist"):
                prepare_trial(workspace, source=_SOURCE_EDITOR)

    def test_audiovisual_layer_writer_is_reachable_without_destructive_track_grants(self):
        """Source picture and titles need distinct native lanes, not replacement."""
        from scripts.run_nvidia_native_trial import AV_TRIAL_REVISION_TOOLS
        catalog = json.loads((Path(__file__).resolve().parents[1] /
                              "engines/velorn/editor.example.json").read_text(encoding="utf-8"))
        self.assertEqual(catalog["allowed_tools"]["add_track"], "write")
        self.assertIn("add_track", AV_TRIAL_REVISION_TOOLS)
        self.assertNotIn("add_track", _HOST_ALLOWED)
        self.assertIn("add_text_clip", AV_TRIAL_REVISION_TOOLS)
        for destructive in ("remove_track", "delete_clips", "restore_project_checkpoint"):
            self.assertNotIn(destructive, _HOST_ALLOWED | AV_TRIAL_REVISION_TOOLS)

    def test_cloud_media_consent_is_exactly_synthetic_and_bounded(self):
        request_path = (Path(__file__).resolve().parents[1] /
                        "research" / "nvidia-native-trial-request.json")
        self.assertEqual(validate_native_trial_request(request_path), _ALLOWED_MODEL)
        baseline = json.loads(request_path.read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as root:
            candidate = Path(root) / "request.json"
            for changes in (
                {"synthetic_only": False},
                {"cloud_synthetic_frames_allowed": False},
                {"model_id": "untrusted/remote-model"},
                {"max_turns": 800},
                {"max_turns": 40},  # cannot silently re-run a stale consent budget
                {"max_turns": True},
                {"kind": "upload-private-footage"},
                {"api_key": "not-a-permitted-field"},
            ):
                candidate.write_text(
                    json.dumps({**baseline, **changes}), encoding="utf-8")
                with self.subTest(changes=changes), self.assertRaises(SmokeRequestError):
                    validate_native_trial_request(candidate)

    def test_real_editor_child_does_not_inherit_cloud_provider_key(self):
        script = (Path(__file__).resolve().parents[1] / "engines" /
                  "velorn" / "native-model-client.py")
        module = runpy.run_path(str(script), run_name="native_client_test")
        given = {"PATH": "/usr/bin", "NVIDIA_API_KEY": "synthetic-secret-test-value",
                 "OPENAI_API_KEY": "synthetic-secret-test-value",
                 "OTHER_SETTING": "unapproved-host-environment"}
        child = module["native_editor_child_environment"](given)
        # The native child receives only trusted desktop/runtime keys. The
        # historical expectation that arbitrary host env survives was unsafe.
        self.assertNotIn("NVIDIA_API_KEY", child)
        self.assertNotIn("OPENAI_API_KEY", child)
        self.assertNotIn("OTHER_SETTING", child)
        self.assertEqual(child, {"PATH": "/usr/bin"})
        self.assertIn("NVIDIA_API_KEY", given)

    def test_pinned_real_electron_preview_attestation_requires_clean_exact_source(self):
        """No agent route may claim read-only marker semantics from a random
        editor checkout. Only the exact pinned clean Electron MCP source
        grants the strict top-level preview protocol to eligible tools.
        """
        script = (Path(__file__).resolve().parents[1] / "engines" /
                  "velorn" / "native-model-client.py")
        method = runpy.run_path(str(script), run_name="native_marker_contract_test")[
            "pinned_electron_marker_previews"]
        source = Path(__file__).resolve().parents[1] / "third_party" / "velorn"
        grants = {
            "add_timeline_markers": "write",
            "remove_timeline_markers": "read",
            "set_timeline_marker_properties": "write",
        }
        pin = "b3c02adbd5c0779feb8abf34978299e9502cc0e7"
        witnessed = []

        def git_response(argv, **options):
            witnessed.append((argv, options))
            if "rev-parse" in argv:
                return subprocess.CompletedProcess(argv, 0, f"{source.resolve()}\n{pin}\n", "")
            return subprocess.CompletedProcess(argv, 0, "", "")

        with patch("subprocess.run", side_effect=git_response):
            self.assertEqual(method(source, grants), (
                "add_timeline_markers", "set_timeline_marker_properties"))
        self.assertEqual(len(witnessed), 2)
        self.assertEqual(witnessed[1][0][-2:], ["--", "electron/mcpServer.js"])
        self.assertTrue(all("NVIDIA_API_KEY" not in opts["env"]
                            for _, opts in witnessed))

        def bad_commit(argv, **_):
            return subprocess.CompletedProcess(argv, 0, f"{source.resolve()}\ndifferent-revision\n", "")
        with patch("subprocess.run", side_effect=bad_commit):
            self.assertEqual(method(source, grants), ())

        def parent_checkout(argv, **_):
            return subprocess.CompletedProcess(argv, 0, f"{source.parent.resolve()}\n{pin}\n", "")
        with patch("subprocess.run", side_effect=parent_checkout):
            self.assertEqual(method(source, grants), ())

        def edited_source(argv, **_):
            return subprocess.CompletedProcess(
                argv, 0 if "rev-parse" in argv else 1,
                f"{source.resolve()}\n{pin}\n" if "rev-parse" in argv else "", "")
        with patch("subprocess.run", side_effect=edited_source):
            self.assertEqual(method(source, grants), ())

        with patch("subprocess.run", side_effect=FileNotFoundError):
            self.assertEqual(method(source, grants), ())
        with self.assertRaises(ValueError):
            method(source, {"add_timeline_markers": "unknown-access"})

    def test_pinned_clip_edit_previews_require_source_integrity_and_write_grant(self):
        """Default native move/trim/delete preview plans do not grant
        mutation authority to model text or unknown upstream editor builds.
        """
        from studio_next.native_editor_source_pin import (
            pinned_electron_clip_edit_previews)
        source = Path(__file__).resolve().parents[1] / "third_party" / "velorn"
        pin = "b3c02adbd5c0779feb8abf34978299e9502cc0e7"
        def clean(argv, **_):
            return subprocess.CompletedProcess(
                argv, 0, f"{source.resolve()}\n{pin}\n" if "rev-parse" in argv else "", "")
        grants = {"move_clips": "write", "trim_clips": "write",
                  "delete_clips": "read", "get_project": "read"}
        with patch("subprocess.run", side_effect=clean):
            self.assertEqual(pinned_electron_clip_edit_previews(
                source, grants), ("move_clips", "trim_clips"))
        with patch("subprocess.run", side_effect=lambda argv, **_: (
                subprocess.CompletedProcess(
                    argv, 0, f"{source.resolve()}\nunknown-revision\n" if "rev-parse" in argv
                    else "", ""))):
            self.assertEqual(pinned_electron_clip_edit_previews(
                source, grants), ())
        with self.assertRaises(ValueError):
            pinned_electron_clip_edit_previews(
                source, {"move_clips": "execute-all"})

    def test_pinned_timeline_jpeg_requires_exact_clean_source_and_two_read_grants(self):
        """An actual native timeline JPEG is not a physical-export
        verifier. Only the audited pinned Electron MCP entrypoint and
        actual read grants may enable this separate model observation.
        """
        from studio_next.native_editor_source_pin import (
            pinned_electron_timeline_frame_previews)
        source = Path(__file__).resolve().parents[1] / "third_party" / "velorn"
        pin = "b3c02adbd5c0779feb8abf34978299e9502cc0e7"

        def clean_source(argv, **kwargs):
            if "rev-parse" in argv:
                return subprocess.CompletedProcess(argv, 0, f"{source.resolve()}\n{pin}\n", "")
            return subprocess.CompletedProcess(argv, 0, "", "")

        grants = {"inspect_timeline_frame": "read", "get_project": "read"}
        with patch("subprocess.run", side_effect=clean_source):
            self.assertEqual(pinned_electron_timeline_frame_previews(source, grants),
                             ("inspect_timeline_frame",))
            self.assertEqual(pinned_electron_timeline_frame_previews(
                source, {"inspect_timeline_frame": "read"}), ())
            self.assertEqual(pinned_electron_timeline_frame_previews(
                source, {"inspect_timeline_frame": "write",
                         "get_project": "read"}), ())
        def modified_source(argv, **kwargs):
            return subprocess.CompletedProcess(
                argv, 0 if "rev-parse" in argv else 1,
                f"{source.resolve()}\n{pin}\n" if "rev-parse" in argv else "", "")
        with patch("subprocess.run", side_effect=modified_source):
            self.assertEqual(pinned_electron_timeline_frame_previews(source, grants), ())
        with self.assertRaises(ValueError):
            pinned_electron_timeline_frame_previews(
                source, {"inspect_timeline_frame": "promoted-to-write"})

    def test_native_contract_excludes_ungranted_tool_prerequisites(self):
        import runpy
        from studio_next.capability_fabric import CapabilityFabric
        script = (Path(__file__).resolve().parents[1] / "engines" /
                  "velorn" / "native-model-client.py")
        method = runpy.run_path(str(script), run_name="native_contract_test")[
            "trial_machine_contracts"]
        granted = {
            "create_project": "write", "import_asset_from_path": "write",
            "add_text_clip": "write", "save_project": "write",
            "export_timeline": "read",
        }
        requires, effects = method(granted, fresh=True)
        self.assertEqual(
            set(requires), {"import_asset_from_path", "add_text_clip", "save_project"})
        # RED in the previous NVIDIA entry point: the controller already
        # handled these native machine effects, but the hosted session omitted
        # the real import/placement frontier after project creation.
        self.assertEqual(effects, {
            "create_project": ["project_open"],
            "import_asset_from_path": ["project_assets_available"],
        })
        self.assertNotIn("add_asset_to_timeline", requires)
        with_asset = {**granted, "add_asset_to_timeline": "write",
                      "add_assets_to_timeline": "write",
                      "replace_clip_with_asset": "write"}
        source_rules, source_effects = method(with_asset, fresh=True)
        self.assertEqual(source_effects, {
            "create_project": ["project_open"],
            "import_asset_from_path": ["project_assets_available"],
            "add_asset_to_timeline": ["timeline_clips_available"],
            "add_assets_to_timeline": ["timeline_clips_available"],
        })
        self.assertNotIn("replace_clip_with_asset", source_effects)
        # Missing/read-only grants do not mint new executable possibilities.
        reduced = {**with_asset, "import_asset_from_path": "read",
                   "add_assets_to_timeline": "read"}
        _, reduced_effects = method(reduced, fresh=True)
        self.assertEqual(reduced_effects, {
            "create_project": ["project_open"],
            "add_asset_to_timeline": ["timeline_clips_available"],
        })
        self.assertEqual(method(with_asset, fresh=False), ({}, {}))
        self.assertEqual(source_rules["add_asset_to_timeline"],
                         ["project_open", "project_assets_available"])
        self.assertEqual(source_rules["replace_clip_with_asset"],
                         ["project_open", "project_assets_available"])
        tools = [{"name": name, "description": "", "inputSchema": {
            "type": "object", "properties": {}}} for name in granted]
        fabric = CapabilityFabric({
            "native": (tools, granted, requires, effects)})
        self.assertEqual(fabric.count, len(granted))
        with self.assertRaisesRegex(ValueError, "authorized project creator"):
            method({"save_project": "write"}, fresh=True)
        self.assertEqual(method({}, fresh=False), ({}, {}))

    def test_real_native_client_can_use_nvidia_function_tool_model(self):
        script = (Path(__file__).resolve().parents[1] / "engines" /
                  "velorn" / "native-model-client.py")
        factory = runpy.run_path(str(script), run_name="native_model_route_test")[
            "native_decision_model"]
        common = dict(provider="nvidia", base_url="http://127.0.0.1:8080",
                      model_id=_ALLOWED_MODEL, model_timeout=60,
                      allow_cloud_image_upload=False)
        with patch("studio_next.nvidia_model.NvidiaCreativeModel.verify_host_credentials") as check:
            structured = factory(SimpleNamespace(**common, structured_actions=True))
            legacy = factory(SimpleNamespace(**common, structured_actions=False))
        self.assertEqual(type(structured).__name__, "NvidiaNativeToolCreativeModel")
        self.assertEqual(type(legacy).__name__, "NvidiaCreativeModel")
        # Hosted API reasoning contract; self-hosted template knobs excluded.
        self.assertEqual(structured.settings.sampling["reasoning_effort"], "low")
        self.assertNotIn("chat_template_kwargs", structured.settings.sampling)
        self.assertEqual(structured.settings.sampling["temperature"], 1.0)
        self.assertEqual(structured.settings.sampling["top_p"], 0.95)
        self.assertEqual(structured.settings.max_tokens, 8192)
        self.assertEqual(legacy.settings.sampling["chat_template_kwargs"],
                         {"enable_thinking": False})
        self.assertEqual(legacy.settings.max_tokens, 2048)
        self.assertEqual(check.call_count, 2)
        with self.assertRaisesRegex(ValueError, "fixed"):
            factory(SimpleNamespace(**{**common, "base_url": "https://other.invalid"},
                                    structured_actions=True))

    def test_local_indexed_and_full_grammar_modes_both_use_live_host_context(self):
        script = (Path(__file__).resolve().parents[1] / "engines" /
                  "velorn" / "native-model-client.py")
        factory = runpy.run_path(str(script), run_name="native_local_route_test")[
            "native_decision_model"]
        common = dict(provider="local", base_url="http://127.0.0.1:8080",
                      model_id="test", model_timeout=15,
                      allow_cloud_image_upload=False)
        structured = factory(SimpleNamespace(**common, structured_actions=True))
        legacy = factory(SimpleNamespace(**common, structured_actions=False))
        self.assertEqual(type(structured).__name__, "LocalNativeStructuredCreativeModel")
        self.assertEqual(type(legacy).__name__, "LocalCreativeModel")
        self.assertNotIn("response_format", structured.settings.sampling)

    def test_actual_native_launcher_requires_media_consent_only_for_cloud_review(self):
        """Exercise launcher admission with real model factories, stopping
        before any editor process or model request can be started.
        """
        script = (Path(__file__).resolve().parents[1] / "engines" /
                  "velorn" / "native-model-client.py")
        entry = runpy.run_path(str(script), run_name="native_review_consent_test")["main"]

        class ReachedNativeLaunch(RuntimeError):
            pass

        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            state = root / "state"
            state.mkdir()
            config = root / "host.json"
            config.write_text(json.dumps({
                "verify_native_exports": True,
                "allowed_tools": {"get_project": "read", "update_text_clip": "write"},
            }))
            brief = root / "brief.txt"
            brief.write_text("Revise the editable project after observing its export.")
            common = dict(
                source=root, state=state, config=config, brief_file=brief,
                receipt=root / "receipt.jsonl", xvfb_binary=None,
                xvfb_lib_dir=None, display=None, software_gpu=False,
                no_sandbox=False, base_url="http://127.0.0.1:8080",
                model_id=_ALLOWED_MODEL, model_timeout=15,
                structured_actions=True, fresh_trial_project=False, max_turns=4)
            cases = (
                ("reviewed-revision", "local", False, False, None),
                ("reviewed-revision", "nvidia", False, False, "explicit synthetic image upload permission"),
                ("reviewed-revision", "local", True, False, "Cloud-media consent requires --provider nvidia"),
                ("reviewed-revision", "nvidia", True, False, None),
                ("none", "nvidia", False, False, None),
                ("export", "nvidia", False, False, None),
                ("reviewed-av-revision", "local", False, False, None),
                ("reviewed-av-revision", "nvidia", True, False, "explicit audio diagnostics consent"),
                ("reviewed-av-revision", "nvidia", False, True, "explicit synthetic image upload permission"),
                ("reviewed-av-revision", "nvidia", True, True, None),
                ("reviewed-revision", "nvidia", True, True, "require NVIDIA audiovisual review mode"),
            )
            for profile, provider, cloud_consent, audio_consent, refusal in cases:
                args = SimpleNamespace(**common, provider=provider,
                                       evaluation_evidence=profile,
                                       allow_cloud_image_upload=cloud_consent,
                                       allow_cloud_audio_diagnostics=audio_consent)
                with self.subTest(profile=profile, provider=provider, image=cloud_consent,
                                  audio=audio_consent), patch(
                        "studio_next.nvidia_model.NvidiaCreativeModel.verify_host_credentials"
                        ) as credentials, patch.dict(entry.__globals__, {
                            "stdio_client": MagicMock(),
                            "ClientSession": MagicMock(),
                            "CapabilityGateway": MagicMock(side_effect=ReachedNativeLaunch),
                        }):
                    launch = entry.__globals__["stdio_client"]
                    launch.return_value.__aenter__.return_value = (None, None)
                    session = entry.__globals__["ClientSession"]
                    session.return_value.__aenter__.return_value = SimpleNamespace(
                        initialize=AsyncMock())
                    gateway = entry.__globals__["CapabilityGateway"]
                    if refusal is None:
                        with self.assertRaises(ReachedNativeLaunch):
                            asyncio.run(entry(args))
                        launch.assert_called_once()
                        grants = gateway.call_args.args[0]["editor"][1]
                        self.assertEqual("zx7_observe_verified_export_audio" in grants,
                                         provider == "local")
                        self.assertEqual("zx7_observe_verified_export_audio_timeline" in grants,
                                         provider == "local" or audio_consent)
                    else:
                        with self.assertRaisesRegex(ValueError, refusal):
                            asyncio.run(entry(args))
                        launch.assert_not_called()
                        gateway.assert_not_called()
                    self.assertEqual(credentials.call_count,
                                     1 if provider == "nvidia" else 0)


    def test_public_nvidia_trial_artifact_is_a_strict_synthetic_allowlist(self):
        workflow = (Path(__file__).resolve().parents[1] /
                    ".github/workflows/zx7-nvidia-native-editor-trial.yml").read_text()
        upload = workflow.split("uses: actions/upload-artifact@v4", 1)[1]
        self.assertIn("include-hidden-files: false", upload)
        self.assertIn("          path: |", upload)
        paths = [line.strip() for line in upload.split("          path: |", 1)[1]
                 .split("          include-hidden-files:", 1)[0].splitlines()
                 if line.strip()]
        prefix = "${{ env.ZX7_TRIAL_WORKSPACE }}/"
        # The runtime root is chosen from fixed, sandboxed runner-temp
        # locations only, not from an owner/model-controlled path.
        self.assertIn('trial_workspace="$RUNNER_TEMP/zx7-nvidia-native-trial"', workflow)
        self.assertIn('trial_workspace="$RUNNER_TEMP/zx7-omni-native-trial"', workflow)
        self.assertIn('echo "ZX7_TRIAL_WORKSPACE=$trial_workspace" >> "$GITHUB_ENV"', workflow)
        self.assertTrue(all(p.startswith(prefix) for p in paths), paths)
        suffixes = [p[len(prefix):] for p in paths]
        # Every added forensic file requires explicit security review. Past
        # uploads of the entire root accidentally included Electron Cookies,
        # Chromium Cache and local-storage data from state/session-*/.
        self.assertEqual(len(suffixes), len(set(suffixes)))
        self.assertEqual(set(suffixes), {
            "host-grants.json", "brief.txt", "source-ledger.json",
            "native-evaluation.json", "native-journal.jsonl",
            "native-client-stdout.txt", "native-client-stderr.txt",
            "staging/original-neutral-gradient.mp4",
            "staging/original-synthetic-sound.wav",
            "outputs/*.mp4", "projects/**/*.comfystudio",
            "projects/**/assets/video/*.mp4",
            "projects/**/assets/audio/*.wav",
            "projects/**/project.thumbnail.webp",
        })
        self.assertNotIn("zx7-nvidia-native-trial/\n", upload)
        self.assertTrue(all(not p.startswith("state/") for p in suffixes))

    def test_offline_pr_admission_is_separate_from_single_hosted_api_lane(self):
        workflow = (Path(__file__).resolve().parents[1] /
                    ".github/workflows/zx7-nvidia-native-editor-trial.yml").read_text()
        group = workflow.split("concurrency:", 1)[1].split("jobs:", 1)[0]
        self.assertIn("github.event_name != 'workflow_dispatch'", group)
        self.assertIn("zx7-nvidia-offline-{0}", group)
        self.assertIn("'zx7-nvidia-native-creative-acceptance'", group)
        self.assertIn("cancel-in-progress: false", group)
        self.assertIn("if: github.event_name != 'workflow_dispatch'", workflow)
        self.assertIn(
            "if: github.event_name == 'workflow_dispatch' && "
            "github.ref == 'refs/heads/workstream/g1-existing-owner-project-av-snapshot-20261115' "
            "&& inputs.trial_mode == 'audiovisual'", workflow)
        self.assertIn('    branches: ["fix/g1-*"]', workflow)
        # Push/PR only test admission; no hosted secrets or neural run.
        self.assertNotIn("if: github.event_name == 'push' &&", workflow)
        self.assertNotIn("github.ref == 'refs/heads/main' && inputs.trial_mode", workflow)
        self.assertIn("approval_request_id:", workflow)
        self.assertIn("scripts.nvidia_av_trial_request", workflow)
        self.assertIn("--audiovisual-trial --allow-cloud-audio-diagnostics", workflow)
        self.assertLess(workflow.index("Require a newly approved synthetic"),
                        workflow.index("NVIDIA_API_KEY: ${{ secrets.NVIDIA_API_KEY }}"))
        self.assertNotIn("github.event_name == 'pull_request' && github.ref == 'refs/heads/main'",
                         workflow)

    def test_qualification_requires_current_saved_render_and_audible_bytes(self):
        from scripts.run_nvidia_native_trial import qualification_export
        from studio_next.native_render_evidence import (
            DESTINATION_FIELD, RENDER_TOOL, SAVED_RENDER_FIELD, SCOPE_FIELD,
            VERIFY_TOOL, destination_digest,
        )

        with tempfile.TemporaryDirectory() as scratch:
            path = str(Path(scratch) / "first.mp4")
            binding = {DESTINATION_FIELD: destination_digest(path)}
            saved = {"native_saved_project_verified": True,
                     "native_project_sha256": "a" * 64, "saved_native_timeline_sha256": "b" * 64}
            visible = {"source_original_visible_in_native_timeline": True}
            export = {"path": path, "sha256": "c" * 64, "decoded_audio_audible": True,
                      "synthetic_trial_delivery_profile_compliant": True}
            events = [
                {"sequence": 0, "kind": "session_started"},
                {"sequence": 1, "kind": "native_tool_result", "tool": RENDER_TOOL,
                 "host_application_write_acknowledged": True,
                 SAVED_RENDER_FIELD: saved["native_project_sha256"],
                 SCOPE_FIELD: saved["saved_native_timeline_sha256"], **binding},
                {"sequence": 2, "kind": "native_tool_result", "tool": VERIFY_TOOL,
                 "independently_verified_export_sha256": export["sha256"], **binding},
            ]
            self.assertEqual(qualification_export(events, [export], saved, visible), export["sha256"])
            self.assertIsNone(qualification_export(events[:2], [export], saved, visible))
            self.assertIsNone(qualification_export(
                events, [dict(export, decoded_audio_audible=False)], saved, visible))
            self.assertIsNone(qualification_export(
                events, [export], dict(saved, native_project_sha256="d" * 64), visible))
            for invalidation in (
                {"kind": "native_tool_uncertain_outcome"},
                {"kind": "native_tool_result", "tool": "save_project",
                 "host_application_write_acknowledged": True},
                {"kind": "native_read_tool_reported_error", "tool": VERIFY_TOOL, **binding},
            ):
                self.assertIsNone(qualification_export(
                    events + [dict(invalidation, sequence=3)], [export], saved, visible))

    def test_native_trial_actually_requests_structured_actions(self):
        with tempfile.TemporaryDirectory() as scratch:
            workspace = Path(scratch) / "trial"
            workspace.mkdir()
            roots = {"state": workspace / "state", "outputs": workspace / "out"}
            failed = subprocess.CompletedProcess([], 1, "", "test failure")
            with patch("scripts.run_nvidia_native_trial.prepare_trial",
                       return_value=(roots, workspace / "host.json")), patch(
                    "scripts.run_nvidia_native_trial.subprocess.run",
                    return_value=failed) as native_call:
                with self.assertRaisesRegex(RuntimeError, "trial failed"):
                    run_trial(workspace, model_id=_ALLOWED_MODEL,
                              xvfb_binary="/usr/bin/Xvfb", display="127.0.0.1:95")
            command = native_call.call_args.args[0]
            self.assertIn("--structured-actions", command)
            self.assertNotIn("--indexed-catalog", command)
            self.assertIn("--fresh-trial-project", command)
            self.assertEqual(command[command.index("--max-turns") + 1], "48")
            # Last verified remote 120B call timed out at 90s while reasoning.
            # Use bounded 180s patience, no extra model turns or retries.
            self.assertEqual(command[command.index("--model-timeout") + 1], "180")
            self.assertEqual(native_call.call_args.kwargs["timeout"], 1500)
            self.assertEqual(native_call.call_count, 1)
            self.assertLessEqual(
                native_call.call_args.kwargs["timeout"], 35 * 60 - 5 * 60)


    def test_explicit_indexed_av_trial_reuses_existing_native_frontier(self):
        with tempfile.TemporaryDirectory() as scratch:
            workspace = Path(scratch)
            roots = {"state": workspace / "state", "outputs": workspace / "out"}
            failed = subprocess.CompletedProcess([], 1, "", "fixture")
            with patch("scripts.run_nvidia_native_trial.prepare_trial",
                       return_value=(roots, workspace / "host.json")) as stage, patch(
                    "scripts.run_nvidia_native_trial.subprocess.run",
                    return_value=failed) as native_call:
                with self.assertRaisesRegex(RuntimeError, "trial failed"):
                    run_trial(workspace, model_id=_ALLOWED_MODEL,
                              xvfb_binary="/usr/bin/Xvfb", display="127.0.0.1:95",
                              audiovisual=True, allow_cloud_audio_diagnostics=True,
                              indexed_catalog=True)
                command = native_call.call_args.args[0]
                self.assertEqual(command.count("--indexed-catalog"), 1)
                self.assertIn("--structured-actions", command)
                self.assertEqual(command[command.index("--max-turns") + 1], "48")
                self.assertIn("--allow-cloud-audio-diagnostics", command)
                self.assertNotIn("--allow-cloud-original-wav-upload", command)
                self.assertEqual(native_call.call_count, 1)
                stage.reset_mock()
                native_call.reset_mock()
                for invalid, av in (("yes", True), (True, False)):
                    with self.assertRaises(ValueError):
                        run_trial(workspace, model_id=_ALLOWED_MODEL,
                                  xvfb_binary="/usr/bin/Xvfb", display="127.0.0.1:95",
                                  audiovisual=av, allow_cloud_audio_diagnostics=av,
                                  indexed_catalog=invalid)
                stage.assert_not_called()
                native_call.assert_not_called()

    def test_cli_indexed_av_trial_forwards_explicit_opt_in(self):
        from scripts.run_nvidia_native_trial import main
        with tempfile.TemporaryDirectory() as scratch:
            with patch("scripts.run_nvidia_native_trial.run_trial") as launch:
                main(["--workspace", scratch, "--audiovisual-trial",
                      "--allow-cloud-audio-diagnostics", "--indexed-catalog"])
                self.assertIs(launch.call_args.kwargs["indexed_catalog"], True)
                self.assertIs(launch.call_args.kwargs["allow_cloud_synthetic_wav"], False)

    def test_saved_native_trial_requires_active_real_source_clip(self):
        """Only a structural acceptance fixture, not model or video proof."""
        import hashlib
        import shutil
        from scripts.run_nvidia_native_trial import verify_saved_native_trial
        with tempfile.TemporaryDirectory() as tmp:
            workspace = Path(tmp)
            staging = workspace / "staging"
            staging.mkdir()
            source = staging / "original-neutral-gradient.mp4"
            source.write_bytes(b"unit test only; separately decoded physical video")
            sha = hashlib.sha256(source.read_bytes()).hexdigest()
            (workspace / "source-ledger.json").write_text(json.dumps([
                {"path": str(source), "sha256": sha}]))
            project_root = workspace / "projects" / "sample"
            copied = project_root / "assets" / "video" / source.name
            copied.parent.mkdir(parents=True)
            shutil.copyfile(source, copied)
            asset = {"id": "asset-1", "type": "video",
                     "path": "assets/video/" + source.name,
                     "settings": {"sourcePath": str(source)}}
            clip = {"id": "clip-1", "trackId": "video-1",
                    "assetId": "asset-1", "startTime": 0.0, "duration": 3.0}
            timeline = {"id": "timeline-1", "tracks": [
                {"id": "video-1", "type": "video"}], "clips": [clip]}
            project = {"currentTimelineId": "timeline-1",
                       "timelines": [timeline], "assets": [asset]}
            saved = project_root / "project.comfystudio"
            def write_project(value):
                saved.write_text(json.dumps(value), encoding="utf-8")
            write_project(project)
            result = verify_saved_native_trial(workspace)
            self.assertEqual(result["verified_source_backed_video_clips"], 1)
            self.assertEqual(result["saved_active_clip_count"], 1)
            self.assertFalse(result["artistic_quality_approved"])
            self.assertEqual(result["native_project_sha256"], hashlib.sha256(
                saved.read_bytes()).hexdigest())

            # Local trials stage two originals. A valid placed source must be
            # resolved by its ledger identity, independently of ledger order.
            second = staging / "second.mp4"
            second.write_bytes(b"another authorized test original")
            sources = [{"path": str(second), "sha256": hashlib.sha256(second.read_bytes()).hexdigest()},
                       {"path": str(source), "sha256": sha}]
            self.assertEqual(verify_saved_native_trial(workspace, source_ledger=sources,
                                                       max_clip_duration=8), result)
            second.write_bytes(b"changed staged source")
            with self.assertRaisesRegex(ValueError, "differs from owner SHA ledger"):
                verify_saved_native_trial(workspace, source_ledger=sources, max_clip_duration=8)

            # A source is still an active trial picture when it intersects
            # the delivery interval by a fraction of a second. This validates
            # source placement, not pixels being visible through other layers.
            partly_visible = {**clip, "startTime": 5.75}
            write_project({**project, "timelines": [
                {**timeline, "clips": [partly_visible]}]})
            self.assertEqual(
                verify_saved_native_trial(workspace)["verified_source_backed_video_clips"], 1)
            write_project(project)

            for change in (
                {"timelines": [{**timeline, "clips": []}]},
                {"currentTimelineId": "nonexistent"},
                {"timelines": [{**timeline, "clips": [
                    {**clip, "assetId": "unknown"}]}]},
                {"timelines": [{**timeline, "clips": [
                    {**clip, "duration": 0}]}]},
                {"timelines": [{**timeline, "clips": [
                    {**clip, "duration": float("inf")}]}]},
                {"timelines": [{**timeline, "clips": [
                    {**clip, "duration": 10 ** 400}]}]},
                {"timelines": [{**timeline, "clips": [
                    {**clip, "startTime": 6.0}]}]},
                {"timelines": [{**timeline, "clips": [
                    {**clip, "startTime": 60.0}]}]},
                {"timelines": [{**timeline, "clips": [
                    {**clip, "startTime": 10 ** 400}]}]},
                {"timelines": [{**timeline, "clips": [
                    {**clip, "startTime": -0.25}]}]},
                {"timelines": [{**timeline, "clips": [
                    {**clip, "startTime": float("nan")}]}]},
                {"timelines": [{**timeline, "clips": [
                    {**clip, "startTime": "0"}]}]},
                {"timelines": [{**timeline, "clips": [
                    {**clip, "startTime": True}]}]},
                {"timelines": [{**timeline, "clips": [
                    {key: value for key, value in clip.items()
                     if key != "startTime"}]}]},
                {"assets": [{**asset, "type": "image"}]},
                {"timelines": [{**timeline, "clips": [
                    {**clip, "enabled": False}]}]},
                {"timelines": [{**timeline, "tracks": [
                    {"id": "video-1", "type": "video", "visible": False}]}]},
                {"timelines": [{**timeline, "tracks": [
                    {"id": "video-1", "type": "video"},
                    {"id": "video-1", "type": "audio"}]}]},
                {"assets": [{**asset, "settings": {
                    "sourcePath": "/not-the-original.mp4"}}]},
            ):
                with self.subTest(change=change), self.assertRaises(ValueError):
                    write_project({**project, **change})
                    verify_saved_native_trial(workspace)
            write_project(project)
            copied.write_bytes(b"substituted bytes")
            with self.assertRaisesRegex(ValueError, "differ"):
                verify_saved_native_trial(workspace)
            shutil.copyfile(source, copied)
            (project_root / "assets" / "video" / "other.mp4").write_bytes(
                b"outsider")
            bad = {**project, "assets": [
                {**asset, "path": "../sample-not-valid.mp4"}]}
            write_project(bad)
            with self.assertRaises((ValueError, FileNotFoundError)):
                verify_saved_native_trial(workspace)
            write_project(project)
            saved.write_text('{"timelines":[],"timelines":[]}', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "duplicate"):
                verify_saved_native_trial(workspace)


    def test_recovered_original_footage_verifier_binds_live_native_source_without_claiming_pixels(self):
        """Recovered #179 source witness checks exact real project-owned source,
        not the movie's artistic quality or actual exported picture pixels.
        """
        from scripts import run_nvidia_native_trial as trial
        import hashlib
        import shutil
        with tempfile.TemporaryDirectory() as temp:
            workspace = Path(temp)
            staging = workspace / "staging"
            staging.mkdir()
            source = staging / "original-neutral-gradient.mp4"
            source.write_bytes(b"synthetic source identity fixture, not a decoded movie")
            sha = hashlib.sha256(source.read_bytes()).hexdigest()
            (workspace / "source-ledger.json").write_text(json.dumps([
                {"path": str(source), "sha256": sha, "media_kind": "video"}]))
            root = workspace / "projects" / "real-native"
            asset_path = root / "assets" / "video" / source.name
            asset_path.parent.mkdir(parents=True)
            shutil.copyfile(source, asset_path)
            native_path = root / "project.comfystudio"
            original_clip = {"id": "clip-source", "assetId": "asset-original",
                             "type": "video", "trackId": "video-1",
                             "startTime": 0.0, "duration": 6.0}
            native = {"currentTimelineId": "timeline-native",
                      "assets": [{"id": "asset-original", "type": "video",
                                  "path": "assets/video/" + source.name,
                                  "settings": {"sourcePath": str(source),
                                               "importedViaMcp": True}}],
                      "timelines": [{"id": "timeline-native", "duration": 6.0,
                                     "tracks": [{"id": "video-1", "type": "video",
                                                 "visible": True}],
                                     "clips": [original_clip]}]}
            native_path.write_text(json.dumps(native))
            witness = getattr(trial, "verify_native_original_picture_visibility", None)
            self.assertTrue(callable(witness), "Existing historical original-source verifier is not wired")
            valid = witness(workspace)
            self.assertTrue(valid["source_original_visible_in_native_timeline"])
            self.assertFalse(valid["source_original_rendered_pixels_verified"])
            self.assertEqual(valid["original_visible_video_clip_count"], 1)
            native["timelines"][0]["clips"][0] = {**original_clip, "enabled": False}
            native_path.write_text(json.dumps(native))
            hidden = witness(workspace)
            self.assertFalse(hidden["source_original_visible_in_native_timeline"])
            self.assertFalse(hidden["source_original_rendered_pixels_verified"])

    def test_native_export_revision_requires_changed_decoded_picture_not_new_container(self):
        """Actual FFmpeg decoder, not a mocked model or a filename assertion."""
        import hashlib
        import shutil
        from scripts.run_nvidia_native_trial import (
            decode_trial_export, decoded_video_frames_sha256,
            trial_delivery_profile_compliant, trial_picture_changed,
        )
        if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
            self.skipTest("Physical native-video proof requires FFmpeg and FFprobe")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            def make(color, title, filename, *, size="64x36", sar="1", matrix="bt709",
                     retime=False, rate=24, seconds=0.5):
                destination = root / filename
                filters = f"setsar={sar}" + (",setpts=2*PTS" if retime else "")
                subprocess.run(
                    ["ffmpeg", "-nostdin", "-hide_banner", "-v", "error",
                     "-f", "lavfi", "-i",
                     f"color=c={color}:s={size}:r={rate}:d={seconds}",
                     "-vf", filters, "-fps_mode", "passthrough",
                     "-metadata", f"title={title}",
                     "-c:v", "libx264", "-pix_fmt", "yuv420p",
                     "-color_primaries", "bt709", "-color_trc", "bt709",
                     "-colorspace", matrix, "-color_range", "tv",
                     "-y", str(destination)],
                    check=True, timeout=30)
                return destination
            original = make("blue", "original", "original.mp4")
            rewrapped = make("blue", "different metadata", "rewrapped.mp4")
            revised = make("red", "revision", "revised.mp4")
            resized = make("blue", "resized", "resized.mp4", size="128x72")
            stretched = make("blue", "stretched", "stretched.mp4", sar="4/3")
            color_tagged = make("blue", "color tagged", "color-tagged.mp4", matrix="smpte170m")
            # A pure retiming edit is a valid editorial revision even when
            # EVERY RGB frame is pixel-identical to the original.
            retimed = make("blue", "retimed", "retimed.mp4", retime=True)
            longer = make("blue", "longer", "longer.mp4", seconds=1.0)
            faster = make("blue", "faster", "faster.mp4", rate=30)
            self.assertNotEqual(
                hashlib.sha256(original.read_bytes()).digest(),
                hashlib.sha256(rewrapped.read_bytes()).digest())
            first = decoded_video_frames_sha256(original)
            self.assertEqual(first, decoded_video_frames_sha256(rewrapped))
            self.assertNotEqual(first, decoded_video_frames_sha256(revised))
            changed_timing = decoded_video_frames_sha256(retimed)
            self.assertEqual([row[2] for row in first],
                             [row[2] for row in changed_timing])
            self.assertNotEqual(first, changed_timing)
            self.assertEqual(len(first), 12)
            before = decode_trial_export(original)
            self.assertEqual(before.presentation, first)
            self.assertFalse(trial_picture_changed(before, decode_trial_export(rewrapped)))
            self.assertTrue(trial_picture_changed(before, decode_trial_export(revised)))
            self.assertTrue(trial_picture_changed(before, decode_trial_export(retimed)))
            # This is a synthetic resource-limit gate, NOT a product video
            # size restriction. Actual decoder timestamps must also comply.
            trial = lambda item: trial_delivery_profile_compliant(
                item, width=64, height=36, fps=24, max_seconds=0.5)
            self.assertTrue(trial(before))
            # The actual pinned 60-second Velorn H.264 proof has no SAR
            # metadata. It must not fail an otherwise sound 640x360 export.
            self.assertTrue(trial(before._replace(picture_profile={
                **before.picture_profile, "sample_aspect_ratio": None})))
            self.assertTrue(trial(decode_trial_export(revised)))
            self.assertFalse(trial_delivery_profile_compliant(before))
            self.assertFalse(trial(decode_trial_export(retimed)))
            self.assertFalse(trial(decode_trial_export(longer)))
            self.assertFalse(trial(decode_trial_export(faster)))
            resize_result = decode_trial_export(resized)
            self.assertNotEqual(before.presentation, resize_result.presentation)
            self.assertEqual(resize_result.picture_profile["width"], 128)
            self.assertEqual(resize_result.picture_profile["height"], 72)
            self.assertFalse(trial_picture_changed(before, resize_result))
            self.assertFalse(trial(resize_result))
            sar_result = decode_trial_export(stretched)
            self.assertEqual(sar_result.picture_profile["sample_aspect_ratio"], "4:3")
            self.assertFalse(trial_picture_changed(before, sar_result))
            self.assertFalse(trial(sar_result))
            color_result = decode_trial_export(color_tagged)
            self.assertEqual(color_result.picture_profile["color_space"], "smpte170m")
            self.assertFalse(trial_picture_changed(before, color_result))
            with self.assertRaises((subprocess.CalledProcessError, ValueError)):
                decoded_video_frames_sha256(root / "missing.mp4")

    def test_audio_cloud_consent_required_before_any_workspace_or_native_launch(self):
        """Do not promote an earlier visual-only allowance into cloud A/V usage."""
        with tempfile.TemporaryDirectory() as scratch:
            trial = Path(scratch) / "no-consent"
            with self.assertRaisesRegex(ValueError, "explicit audio diagnostics consent"):
                run_trial(trial, model_id=_ALLOWED_MODEL,
                          xvfb_binary="/usr/bin/Xvfb", display="127.0.0.1:95",
                          audiovisual=True)
            self.assertFalse(trial.exists())
            with self.assertRaisesRegex(ValueError, "require audiovisual"):
                run_trial(trial, model_id=_ALLOWED_MODEL,
                          xvfb_binary="/usr/bin/Xvfb", display="127.0.0.1:95",
                          allow_cloud_audio_diagnostics=True)
            self.assertFalse(trial.exists())

    def test_resumed_native_archive_has_real_saved_project_and_rejects_wrong_source(self):
        """Offline restore through actual custody rules; never send model media."""
        import hashlib
        from zipfile import ZipFile, ZIP_DEFLATED
        import warnings

        from scripts.run_nvidia_native_trial import (
            restore_qualified_trial_project, verify_saved_native_trial,
        )

        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            workspace = root / "zx7-omni-native-trial"
            sources = [
                ("video", "original-neutral-gradient.mp4", b"synthetic-test-picture-bytes"),
                ("audio", "original-synthetic-sound.wav", b"synthetic-test-sound-bytes"),
            ]
            ledger = []
            assets = []
            clips = []
            entries = {}
            for kind, name, data in sources:
                staged = workspace / "staging" / name
                ledger.append({
                    "path": str(staged), "sha256": hashlib.sha256(data).hexdigest(),
                    "media_kind": kind, "rights": "local generated fixture",
                    "preauthored_timeline": False,
                })
                entries[f"staging/{name}"] = data
                entries[f"projects/unit/assets/{kind}/{name}"] = data
                assets.append({
                    "id": f"asset-{kind}", "type": kind,
                    "path": f"assets/{kind}/{name}",
                    "settings": {"sourcePath": str(staged)},
                })
                clips.append({
                    "id": f"clip-{kind}", "assetId": f"asset-{kind}",
                    "trackId": f"track-{kind}", "enabled": True,
                    "startTime": 0.0, "duration": 4.0,
                })
            native = {
                "currentTimelineId": "timeline",
                "timelines": [{
                    "id": "timeline",
                    "tracks": [
                        {"id": "track-video", "type": "video"},
                        {"id": "track-audio", "type": "audio"},
                    ],
                    "clips": clips,
                }],
                "assets": assets,
            }
            project_bytes = json.dumps(native).encode("utf-8")
            entries["projects/unit/project.comfystudio"] = project_bytes
            entries["source-ledger.json"] = json.dumps(ledger).encode("utf-8")
            entries["native-evaluation.json"] = json.dumps({
                "native_saved_project_verified": True,
                "source_original_visible_in_native_timeline": True,
                "private_owner_media_sent_to_model": False,
                "native_project_sha256": hashlib.sha256(project_bytes).hexdigest(),
            }).encode("utf-8")

            # Create a real independently decodable picture+sound export.
            # Its existing verified bytes must survive project-only resume,
            # without silently becoming a new in-session model review receipt.
            import shutil
            physical_export = None
            if shutil.which("ffmpeg") and shutil.which("ffprobe"):
                first = root / "physical-first-cut.mp4"
                subprocess.run([
                    "ffmpeg", "-nostdin", "-hide_banner", "-v", "error",
                    "-f", "lavfi", "-i", "color=c=blue:s=640x360:r=24:d=1",
                    "-f", "lavfi", "-i",
                    "sine=frequency=520:sample_rate=48000:duration=1",
                    "-t", "1", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-ac", "2", "-shortest",
                    "-y", str(first)], check=True, timeout=45)
                physical_export = first.read_bytes()
                entries["outputs/cut-one-original-6s.mp4"] = physical_export
                original_evidence = json.loads(entries["native-evaluation.json"])
                original_evidence["decoded_real_exports"] = [{
                    "path": str(workspace / "outputs" / "cut-one-original-6s.mp4"),
                    "sha256": hashlib.sha256(physical_export).hexdigest(),
                    "bytes": len(physical_export),
                    "synthetic_trial_delivery_profile_compliant": True,
                    "decoded_audio_audible": True,
                }]
                entries["native-evaluation.json"] = json.dumps(
                    original_evidence).encode("utf-8")

            def make_bundle(name, members):
                bundle = root / name
                with ZipFile(bundle, "w", compression=ZIP_DEFLATED) as archive:
                    for location, data in members.items():
                        archive.writestr(location, data)
                return bundle, hashlib.sha256(bundle.read_bytes()).hexdigest()

            bundle, digest = make_bundle("valid.zip", entries)
            restored = restore_qualified_trial_project(workspace, bundle, digest)
            self.assertEqual(restored.project_directory, workspace / "projects" / "unit")
            measured = verify_saved_native_trial(workspace, require_audio=True)
            self.assertEqual(measured["verified_source_backed_audio_clips"], 1)
            self.assertEqual(measured["verified_source_backed_video_clips"], 1)
            self.assertEqual(measured["native_project_sha256"],
                             hashlib.sha256(project_bytes).hexdigest())
            # Restore must return the exact already-verified historical output
            # identities so the real Brain can find, inspect and independently
            # judge the first cut without guessing an old filename.
            self.assertEqual(restored.project_directory, workspace / "projects" / "unit")
            if physical_export is not None:
                self.assertEqual(restored.historical_export_paths, (
                    (str(workspace / "outputs" / "cut-one-original-6s.mp4"),
                     hashlib.sha256(physical_export).hexdigest()),))
            else:
                self.assertEqual(restored.historical_export_paths, ())
            if physical_export is not None:
                # First saved cut is retained as immutable inspectable media,
                # NOT a credential, resumed journal, or claimed second cut.
                self.assertEqual(
                    (workspace / "outputs" / "cut-one-original-6s.mp4").read_bytes(),
                    physical_export)
                self.assertFalse((workspace / "native-journal.jsonl").exists())

                # The real authenticated 7 Dec Super VL 48-turn run exported
                # FIVE SHA-bound playable synthetic A/V files (three unique
                # picture sequences). The previous four-record preflight would
                # reject even this honest completed fixture before the next
                # model could inspect the already-saved editable project.
                # Expand only the bounded source-verified resume inventory,
                # not model acceptance, playback trust, or owner-media scope.
                continued = dict(entries)
                original_receipt = json.loads(continued["native-evaluation.json"])
                for index in range(1, 5):
                    name = f"cut-current-verified-{index}.mp4"
                    continued[f"outputs/{name}"] = physical_export
                    original_receipt["decoded_real_exports"].append({
                        "path": str(workspace / "outputs" / name),
                        "sha256": hashlib.sha256(physical_export).hexdigest(),
                        "bytes": len(physical_export),
                        "synthetic_trial_delivery_profile_compliant": True,
                        "decoded_audio_audible": True,
                    })
                continued["native-evaluation.json"] = json.dumps(
                    original_receipt).encode("utf-8")
                multi, multi_sha = make_bundle("five-physically-verified-exports.zip", continued)
                resumed = restore_qualified_trial_project(workspace, multi, multi_sha)
                self.assertEqual(len(resumed.historical_export_paths), 5)
                self.assertEqual({identity for _, identity in resumed.historical_export_paths},
                                 {hashlib.sha256(physical_export).hexdigest()})
                self.assertFalse((workspace / "native-journal.jsonl").exists())

                # Count is still strictly bounded; eight outputs may be
                # independently source-checked, but nine are not an open-ended
                # migration or authorization to process arbitrary media.
                over = dict(continued)
                extra = json.loads(over["native-evaluation.json"])
                for index in range(5, 9):
                    name = f"cut-extra-{index}.mp4"
                    over[f"outputs/{name}"] = physical_export
                    extra["decoded_real_exports"].append({
                        "path": str(workspace / "outputs" / name),
                        "sha256": hashlib.sha256(physical_export).hexdigest(),
                        "bytes": len(physical_export),
                        "synthetic_trial_delivery_profile_compliant": True,
                        "decoded_audio_audible": True,
                    })
                over["native-evaluation.json"] = json.dumps(extra).encode("utf-8")
                too_many, too_many_sha = make_bundle("nine-outputs-rejected.zip", over)
                with self.assertRaisesRegex(ValueError, "historical export evidence exceeds"):
                    restore_qualified_trial_project(workspace, too_many, too_many_sha)

                wrong_output = dict(entries)
                claimed = json.loads(wrong_output["native-evaluation.json"])
                claimed["decoded_real_exports"][0]["sha256"] = "0" * 64
                wrong_output["native-evaluation.json"] = json.dumps(claimed).encode()
                bad_export, bad_export_sha = make_bundle(
                    "false-output-receipt.zip", wrong_output)
                with self.assertRaisesRegex(ValueError, "historical export"):
                    restore_qualified_trial_project(
                        workspace, bad_export, bad_export_sha)

                escaped = dict(entries)
                claim = json.loads(escaped["native-evaluation.json"])
                claim["decoded_real_exports"][0]["path"] = (
                    str(workspace.parent / "not-allowed.mp4"))
                escaped["native-evaluation.json"] = json.dumps(claim).encode()
                escaped_file, escaped_sha = make_bundle(
                    "export-path-escape.zip", escaped)
                with self.assertRaisesRegex(ValueError, "historical export"):
                    restore_qualified_trial_project(
                        workspace, escaped_file, escaped_sha)
            with self.assertRaisesRegex(ValueError, "bundle does not match"):
                restore_qualified_trial_project(workspace, bundle, "0" * 64)

            corrupted = dict(entries)
            corrupted["staging/original-synthetic-sound.wav"] = b"changed-sound"
            bad, bad_sha = make_bundle("mutated-sound.zip", corrupted)
            with self.assertRaisesRegex(ValueError, "source bytes"):
                restore_qualified_trial_project(workspace, bad, bad_sha)

            redirected = dict(entries)
            wrong_ledger = [dict(item) for item in ledger]
            wrong_ledger[0]["path"] = "/private/owner/video.mp4"
            redirected["source-ledger.json"] = json.dumps(wrong_ledger).encode()
            bad, bad_sha = make_bundle("redirected-source.zip", redirected)
            with self.assertRaisesRegex(ValueError, "Resume paths"):
                restore_qualified_trial_project(workspace, bad, bad_sha)

            repeated = root / "duplicate.zip"
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", UserWarning)
                with ZipFile(repeated, "w") as archive:
                    for location, data in entries.items():
                        archive.writestr(location, data)
                    archive.writestr("source-ledger.json", entries["source-ledger.json"])
            repeated_sha = hashlib.sha256(repeated.read_bytes()).hexdigest()
            with self.assertRaisesRegex(ValueError, "invalid entries"):
                restore_qualified_trial_project(workspace, repeated, repeated_sha)

    def test_real_synthetic_audiovisual_bootstrap_and_model_selection(self):
        """Two original signals, no model-directed shot list or paid request."""
        import hashlib
        from scripts.run_nvidia_native_trial import AV_TRIAL_REVISION_TOOLS
        with tempfile.TemporaryDirectory() as scratch:
            workspace = Path(scratch) / "av"
            roots, config_path = prepare_trial(
                workspace, source=_SOURCE_EDITOR, audiovisual=True)
            config = json.loads(config_path.read_text(encoding="utf-8"))
            self.assertEqual(set(config["allowed_tools"]),
                             _HOST_ALLOWED | AV_TRIAL_REVISION_TOOLS)
            ledger = json.loads((workspace / "source-ledger.json").read_text())
            self.assertEqual(len(ledger), 2)
            self.assertEqual({Path(item["path"]).suffix for item in ledger},
                             {".mp4", ".wav"})
            self.assertTrue(all(not x["preauthored_timeline"] for x in ledger))
            for item in ledger:
                path = Path(item["path"])
                self.assertTrue(path.is_file())
                self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(),
                                 item["sha256"])
                subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-xerror",
                                "-i", str(path), "-f", "null", "-"],
                               check=True, timeout=30)
            self.assertIn("timed sound diagnostics",
                          (workspace / "brief.txt").read_text())
            with self.assertRaisesRegex(ValueError, "must not preexist"):
                prepare_trial(workspace, source=_SOURCE_EDITOR, audiovisual=True)

        # Nothing launches the model. Verify exact planned CLI arguments
        # before accepting a future separately consented hosted experiment.
        with tempfile.TemporaryDirectory() as scratch:
            workspace = Path(scratch) / "trial"
            workspace.mkdir()
            roots = {"state": workspace / "state", "outputs": workspace / "out"}
            with patch("scripts.run_nvidia_native_trial.prepare_trial",
                       return_value=(roots, workspace / "host.json")) as staged, patch(
                    "scripts.run_nvidia_native_trial.subprocess.run",
                    return_value=subprocess.CompletedProcess([], 1, "", "offline stop")
            ) as child:
                with self.assertRaisesRegex(RuntimeError, "trial failed"):
                    run_trial(workspace, model_id=_ALLOWED_MODEL,
                              xvfb_binary="/usr/bin/Xvfb",
                              display="127.0.0.1:95", audiovisual=True,
                              allow_cloud_audio_diagnostics=True)
            staged.assert_called_once_with(
                workspace, source=_SOURCE_EDITOR, audiovisual=True)
            command = child.call_args.args[0]
            self.assertEqual(command[command.index("--evaluation-evidence") + 1],
                             "reviewed-av-revision")
            self.assertIn("--allow-cloud-audio-diagnostics", command)
            self.assertIn("--record-av-project-snapshots", command)
            self.assertIn("--structured-actions", command)
            self.assertEqual(child.call_count, 1)

    def test_audiovisual_native_source_custody_requires_original_active_sound(self):
        """The saved project must contain actual video AND audio originals."""
        import hashlib
        import shutil
        from scripts.run_nvidia_native_trial import verify_saved_native_trial
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            stage = root / "staging"
            stage.mkdir()
            video = stage / "original-neutral-gradient.mp4"
            sound = stage / "original-synthetic-sound.wav"
            video.write_bytes(b"source video unit bytes")
            sound.write_bytes(b"source sound unit bytes")
            ledger = [{"path": str(p),
                       "sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
                       "media_kind": kind}
                      for p, kind in ((video, "video"), (sound, "audio"))]
            (root / "source-ledger.json").write_text(json.dumps(ledger))
            project_root = root / "projects" / "unit"
            copies = []
            assets = []
            clips = []
            for index, (source, kind) in enumerate(((video, "video"), (sound, "audio"))):
                relative = f"assets/{kind}/{source.name}"
                target = project_root / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, target)
                copies.append(target)
                assets.append({"id": f"asset-{kind}", "type": kind,
                               "path": relative,
                               "settings": {"sourcePath": str(source)}})
                clips.append({"id": f"clip-{kind}", "assetId": f"asset-{kind}",
                              "trackId": f"track-{kind}", "enabled": True,
                              "startTime": 0.0, "duration": 4.0})
            base = {"currentTimelineId": "timeline",
                    "timelines": [{"id": "timeline",
                                   "tracks": [{"id": "track-video", "type": "video"},
                                              {"id": "track-audio", "type": "audio"}],
                                   "clips": clips}],
                    "assets": assets}
            saved = project_root / "project.comfystudio"
            def run(project):
                saved.write_text(json.dumps(project), encoding="utf-8")
                return verify_saved_native_trial(root, require_audio=True)
            result = run(base)
            self.assertEqual(result["verified_source_backed_audio_clips"], 1)
            self.assertEqual(result["verified_source_backed_video_clips"], 1)
            self.assertFalse(result["artistic_quality_approved"])
            # Native Velorn's exported mix uses visibility, audio solo,
            # track faders and master fader in addition to stored clip
            # presence. Real physical source custody must reject a silent
            # original even if a different soundtrack later makes the MP4
            # audible. The existing controller pre-export check already
            # applies these rules; the independent saved-project evaluator
            # must not contradict it.
            original_timeline = base["timelines"][0]
            original_tracks = original_timeline["tracks"]
            for change in (
                {"volume": 0},
                {"visible": False},
                {"solo": False, "volume": 0},
            ):
                with self.subTest(source_track=change):
                    tracks = [original_tracks[0],
                              {**original_tracks[1], **change}]
                    with self.assertRaisesRegex(
                            ValueError, "source-backed audible clip"):
                        run({**base, "timelines": [
                            {**original_timeline, "tracks": tracks}]})

            # Soloing another empty audio track suppresses the original,
            # even if that soloed track is itself muted. Solo on the actual
            # original track or on a video track does not silence it.
            other_audio = {"id": "other-audio", "type": "audio",
                           "solo": True, "muted": True, "volume": 100}
            with self.assertRaisesRegex(ValueError, "source-backed audible clip"):
                run({**base, "timelines": [
                    {**original_timeline, "tracks": [*original_tracks, other_audio]}]})
            for tracks in (
                [original_tracks[0], {**original_tracks[1], "solo": True},
                 other_audio],
                [{**original_tracks[0], "solo": True}, original_tracks[1]],
            ):
                self.assertEqual(run({**base, "timelines": [
                    {**original_timeline, "tracks": tracks}]})[
                        "verified_source_backed_audio_clips"], 1)
            with self.assertRaisesRegex(ValueError, "source-backed audible clip"):
                run({**base, "timelines": [
                    {**original_timeline, "masterAudioVolume": 0}]})
            self.assertEqual(run({**base, "timelines": [
                {**original_timeline, "masterAudioVolume": 100}]})[
                    "verified_source_backed_audio_clips"], 1)

            # Do not interpret bool/string, NaN/Inf or out-of-range
            # mixer readings as permission to certify source audio.
            import math
            for bad in (False, "100", float("nan"), float("inf"), -1, 201):
                with self.subTest(track_volume=repr(bad)):
                    # json.loads rejects NaN/Inf before native mixer preflight.
                    refusal = ("Nonfinite native project JSON" if
                               type(bad) is float and not math.isfinite(bad)
                               else "mixer")
                    with self.assertRaisesRegex(ValueError, refusal):
                        run({**base, "timelines": [{
                            **original_timeline,
                            "tracks": [original_tracks[0],
                                       {**original_tracks[1], "volume": bad}]}]})
            for bad in (0, "false", None):
                with self.subTest(track_solo=repr(bad)):
                    with self.assertRaisesRegex(ValueError, "mixer"):
                        run({**base, "timelines": [{
                            **original_timeline,
                            "tracks": [original_tracks[0],
                                       {**original_tracks[1], "solo": bad}]}]})
            for bad in (False, "0", float("nan"), 201):
                with self.subTest(master_volume=repr(bad)):
                    refusal = ("Nonfinite native project JSON" if
                               type(bad) is float and not math.isfinite(bad)
                               else "mixer")
                    with self.assertRaisesRegex(ValueError, refusal):
                        run({**base, "timelines": [
                            {**original_timeline,
                             "masterAudioVolume": bad}]})

            for change in (
                [{"id": "track-video", "type": "video"},
                 {"id": "track-audio", "type": "audio", "muted": True}],
                [{"id": "track-video", "type": "video"},
                 {"id": "track-audio", "type": "video"}],
            ):
                with self.subTest(tracks=change), self.assertRaisesRegex(
                    ValueError, "source-backed audible clip"
                ):
                    run({**base, "timelines": [{**base["timelines"][0],
                                               "tracks": change}]})
            with self.assertRaisesRegex(ValueError, "source-backed audible clip"):
                run({**base, "timelines": [{**base["timelines"][0],
                                           "clips": clips[:1]}]})
            with self.assertRaisesRegex(ValueError, "source-backed audible clip"):
                run({**base, "timelines": [{**base["timelines"][0],
                                           "clips": [clips[0], {**clips[1], "startTime": 6.0}]}]})
            run(base)
            # Pinned Velorn audioMixEligibility.mjs: countExpectedAudioMixClips
            # intentionally excludes reverse=true audio from the final mix.
            # A byte-perfect imported WAV on an audible mixer track therefore
            # cannot by itself certify an audible ORIGINAL in the delivery.
            for changes in (
                {"reverse": True},
                {"reverse": "false"},
                {"playbackWindowStart": 4, "playbackWindowEnd": 4},
                {"playbackWindowStart": 4.01, "playbackWindowEnd": 5},
                {"playbackWindowStart": 2, "playbackWindowEnd": 1},
                {"playbackWindowStart": 0, "playbackWindowEnd": 0},
                {"playbackWindowStart": "0", "playbackWindowEnd": 4},
            ):
                with self.subTest(sound_clip=changes):
                    revised = [{**clips[0]}, {**clips[1], **changes}]
                    with self.assertRaisesRegex(
                            ValueError, "source-backed audible clip"):
                        run({**base, "timelines": [{
                            **base["timelines"][0], "clips": revised}]})
            # A genuinely forward, partly visible edit is valid; playback
            # metadata absent/null is the pinned native default range.
            for changes in (
                {"reverse": False},
                {"playbackWindowStart": 1, "playbackWindowEnd": 2},
                {"playbackWindowStart": None, "playbackWindowEnd": None},
            ):
                with self.subTest(valid_sound_clip=changes):
                    revised = [{**clips[0]}, {**clips[1], **changes}]
                    self.assertEqual(run({**base, "timelines": [{
                        **base["timelines"][0], "clips": revised}]})[
                            "verified_source_backed_audio_clips"], 1)
            run(base)
            # Source identities are typed by the host, not guessed from
            # filenames. Swapping a manifest's audio/video role is rejected
            # even if all physical SHA-256 values still match.
            swapped = [
                {**ledger[0], "media_kind": "audio"},
                {**ledger[1], "media_kind": "video"},
            ]
            (root / "source-ledger.json").write_text(json.dumps(swapped))
            with self.assertRaisesRegex(ValueError, "contradicts"):
                verify_saved_native_trial(root, require_audio=True)
            (root / "source-ledger.json").write_text(json.dumps(ledger))
            copies[1].write_bytes(b"substituted sound")
            with self.assertRaisesRegex(ValueError, "differ"):
                verify_saved_native_trial(root, require_audio=True)

    def test_physical_audio_decode_rejects_missing_silence_and_wrong_timing(self):
        """Real FFmpeg PCM decoding; never infer sound from MP4 metadata."""
        import shutil
        from scripts.run_nvidia_native_trial import decode_trial_audio
        if not shutil.which("ffmpeg"):
            self.skipTest("Physical PCM proof requires FFmpeg")
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            def render(name, tone):
                target = root / name
                subprocess.run([
                    "ffmpeg", "-nostdin", "-v", "error",
                    "-f", "lavfi", "-i", "color=c=navy:s=64x36:r=24:d=0.5",
                    "-f", "lavfi", "-i",
                    ("sine=frequency=440:sample_rate=48000:duration=0.5"
                     if tone else
                     "anullsrc=channel_layout=mono:sample_rate=48000:d=0.5"),
                    "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-shortest", str(target)
                ], check=True, timeout=30)
                return target
            good = render("audible.mp4", True)
            silent = render("silent.mp4", False)
            present = decode_trial_audio(good, expected_video_seconds=0.5,
                                         max_seconds=1)
            self.assertTrue(present.audible)
            # The decoder must limit PCM generation BEFORE capture_output,
            # not after loading potentially unbounded audio into memory.
            with patch("scripts.run_nvidia_native_trial.subprocess.run",
                       return_value=subprocess.CompletedProcess(
                           [], 0, b"\0" * 8000, b"")) as bounded:
                staged = decode_trial_audio(good, expected_video_seconds=0.5,
                                            max_seconds=1)
            self.assertFalse(staged.audible)
            command = bounded.call_args.args[0]
            self.assertEqual(command[command.index("-t") + 1], "2")
            self.assertNotIn("NVIDIA_API_KEY", bounded.call_args.kwargs["env"])
            self.assertEqual(present.sample_rate, 8000)
            self.assertGreater(present.sample_count, 3000)
            self.assertFalse(
                decode_trial_audio(silent, expected_video_seconds=0.5,
                                   max_seconds=1).audible)
            with self.assertRaisesRegex(ValueError, "aligned"):
                decode_trial_audio(good, expected_video_seconds=0.25,
                                   max_seconds=1)
            with self.assertRaisesRegex(ValueError, "budget"):
                decode_trial_audio(good, expected_video_seconds=float("nan"))
            no_sound = root / "video-only.mp4"
            subprocess.run([
                "ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi",
                "-i", "color=c=navy:s=64x36:r=24:d=0.5",
                "-c:v", "libx264", str(no_sound)
            ], check=True, timeout=30)
            with self.assertRaisesRegex(ValueError, "missing"):
                decode_trial_audio(no_sound, expected_video_seconds=0.5,
                                   max_seconds=1)

    def test_failed_model_audiovisual_export_retains_negative_audio_receipt(self):
        """A model-reported success cannot erase absent sound from forensic output."""
        import hashlib
        from scripts.run_nvidia_native_trial import (
            DecodedTrialAudio, DecodedTrialExport)
        from studio_next.native_render_evidence import destination_digest
        with tempfile.TemporaryDirectory() as scratch:
            workspace = Path(scratch) / "run"
            workspace.mkdir()
            outputs = workspace / "outputs"
            outputs.mkdir()
            first, second = (outputs / x for x in ("before.mp4", "after.mp4"))
            first.write_bytes(b"synthetic-video-a")
            second.write_bytes(b"synthetic-video-b")
            def sha(path):
                return hashlib.sha256(path.read_bytes()).hexdigest()
            def pair_entry(path):
                return {"destination_sha256": destination_digest(str(path)),
                        "export_sha256": sha(path), "timeline_sha256": "fixed-scope"}
            model_result = {
                "status": "model_finished_unverified",
                "evaluation_evidence_satisfied": True,
                "reviewed_native_audiovisual_pair": [pair_entry(first), pair_entry(second)],
                "model_selected_write_receipts": 2,
                "independently_verified_export_receipts": 2,
            }
            completed = subprocess.CompletedProcess(
                args=[], returncode=0, stdout=json.dumps(model_result) + "\n", stderr="")
            def video(path):
                return DecodedTrialExport(
                    (str(path), "", path.stat().st_size, "", sha(path)),
                    ((str(path.name), "1/24", sha(path)),),
                    {"width": 640, "height": 360, "codec_name": "h264"})
            def audio(path, **_):
                if path == second:
                    raise ValueError("Decoded audio absent")
                return DecodedTrialAudio("f" * 64, 8000, 4000, 0.5, .1, True)
            saved = {"saved_native_timeline_sha256": "fixed-scope",
                     "verified_source_backed_video_clips": 1,
                     "verified_source_backed_audio_clips": 1}
            roots = {"outputs": outputs, "state": workspace / "state"}
            with patch("scripts.run_nvidia_native_trial.prepare_trial",
                       return_value=(roots, workspace / "config.json")), patch(
                    "scripts.run_nvidia_native_trial.subprocess.run",
                    return_value=completed), patch(
                    "scripts.run_nvidia_native_trial.decode_trial_export",
                    side_effect=video), patch(
                    "scripts.run_nvidia_native_trial.decode_trial_audio",
                    side_effect=audio), patch(
                    "scripts.run_nvidia_native_trial.verify_saved_native_trial",
                    return_value=saved) as project_check, patch(
                    "scripts.run_nvidia_native_trial.trial_delivery_profile_compliant",
                    return_value=True):
                with self.assertRaisesRegex(RuntimeError, "visual-revision-export proof"):
                    run_trial(workspace, model_id=_ALLOWED_MODEL,
                              xvfb_binary="/usr/bin/Xvfb",
                              display="127.0.0.1:95", audiovisual=True,
                              allow_cloud_audio_diagnostics=True)
            project_check.assert_called_once_with(workspace, require_audio=True)
            evaluation = json.loads(
                (workspace / "native-evaluation.json").read_text(encoding="utf-8"))
            self.assertTrue(evaluation["native_saved_project_verified"])
            self.assertEqual(evaluation["historical_reviewed_pair_state"]["status"], "unavailable")
            self.assertEqual(evaluation["decoded_audio_errors"], 1)
            self.assertFalse(evaluation["reviewed_pair_audible_audio_acceptable"])
            self.assertEqual(
                [item["decoded_audio_rejection"]
                 for item in evaluation["decoded_real_exports"]
                 if "decoded_audio_rejection" in item],
                ["audio_missing_or_decode_or_sync_failed"])
            self.assertFalse(evaluation["artistic_quality_approved"])

    def test_unknown_remote_model_is_refused_before_writing_files(self):
        with tempfile.TemporaryDirectory() as scratch:
            workspace = Path(scratch) / "not-created"
            with self.assertRaisesRegex(ValueError, "audited fixed"):
                run_trial(workspace, model_id="untrusted/paid-model",
                          xvfb_binary="/usr/bin/Xvfb", display="127.0.0.1:95")
            self.assertFalse(workspace.exists())


if __name__ == "__main__":
    unittest.main()
