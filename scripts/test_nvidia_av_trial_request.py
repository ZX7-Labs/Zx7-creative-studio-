"""No-provider/no-network tests of new G1 audiovisual consent and budget."""
from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

from scripts.nvidia_smoke_request import SmokeRequestError
from scripts.nvidia_av_trial_request import validate_av_trial_request, validate_workflow_av_trial_request
from scripts.run_nvidia_native_trial import _ALLOWED_MODEL, _TRIAL_MAX_TURNS

_ID = "NEW_EXPLICIT_AV_TRIAL_20261112"
_VALID = {
    "schema": 1, "kind": "nvidia-synthetic-native-audiovisual-revision",
    "model_id": _ALLOWED_MODEL, "synthetic_only": True,
    "cloud_synthetic_frames_allowed": True,
    "cloud_numerical_audio_diagnostics_allowed": True,
    "owner_media_allowed": False, "max_turns": _TRIAL_MAX_TURNS,
    "request_id": _ID, "run_authorized": True,
}


class ExplicitNvidiaAudiovisualAdmissionTests(unittest.TestCase):
    def validate(self, data, *, request_id=_ID):
        with tempfile.TemporaryDirectory() as raw:
            source = Path(raw) / "reviewed.json"
            source.write_text(json.dumps(data))
            return validate_av_trial_request(source, dispatch_request_id=request_id)

    def test_repo_scoped_resume_grant_requires_exact_artifact_and_manual_dispatch(self):
        # This staged request has no effect on PR/push: only canonical branch
        # workflow_dispatch with explicit inputs can expose the provider secret.
        # The grant is for one bounded *synthetic* attempt, not private media.
        request = (Path(__file__).resolve().parents[1] / "research" /
                   "nvidia-native-audiovisual-request.json")
        reviewed = json.loads(request.read_text(encoding="utf-8"))
        expected_id = "ZX7_G1_RESUME_REVISION_20261207_15647129404"
        digest = "4f7395bf6ce65a01a7a1ffc889f58f66276f7144f716b281c8afd894e2edbf99"
        self.assertEqual(reviewed["request_id"], expected_id)
        self.assertEqual(reviewed["resume_bundle_sha256"], digest)
        self.assertEqual(reviewed["model_id"], _ALLOWED_MODEL)
        self.assertEqual(reviewed["max_turns"], 48)
        self.assertIs(reviewed["synthetic_only"], True)
        self.assertIs(reviewed["cloud_synthetic_frames_allowed"], True)
        self.assertIs(reviewed["cloud_numerical_audio_diagnostics_allowed"], True)
        self.assertIs(reviewed["owner_media_allowed"], False)
        self.assertIs(reviewed["run_authorized"], True)
        self.assertEqual(validate_workflow_av_trial_request(
            request, dispatch_request_id=expected_id,
            trial_profile="resume_revision", resume_artifact_id="15647129404",
            resume_bundle_sha256=digest), _ALLOWED_MODEL)
        for wrong_id, wrong_sha, mode in (
                ("PENDING_UNAPPROVED_NO_EXECUTION", digest, "resume_revision"),
                (expected_id, "e" * 64, "resume_revision"),
                (expected_id, digest, "resume_first_export"),
                (expected_id, "", "revision")):
            with self.subTest(id=wrong_id, mode=mode):
                with self.assertRaises(SmokeRequestError):
                    validate_workflow_av_trial_request(
                        request, dispatch_request_id=wrong_id,
                        trial_profile=mode,
                        resume_artifact_id="15647129404" if mode.startswith("resume") else "",
                        resume_bundle_sha256=wrong_sha)


    def test_exact_new_approved_media_scope_and_manual_dispatch_identity(self):
        self.assertEqual(self.validate(_VALID), _ALLOWED_MODEL)
        with self.assertRaisesRegex(SmokeRequestError, "not newly approved"):
            self.validate(_VALID, request_id="DIFFERENT_EXPLICIT_RUN_20261112")

    def test_omni_requires_separate_synthetic_wav_scope(self):
        from studio_next.nvidia_native_tool_model import NVIDIA_OMNI_AUDIO_MODEL_ID
        request = dict(_VALID, model_id=NVIDIA_OMNI_AUDIO_MODEL_ID)
        with self.assertRaises(SmokeRequestError):
            self.validate(request)
        request["cloud_synthetic_wav_allowed"] = True
        self.assertEqual(self.validate(request), NVIDIA_OMNI_AUDIO_MODEL_ID)
        request["model_id"] = _ALLOWED_MODEL
        with self.assertRaises(SmokeRequestError):
            self.validate(request)

    def test_qualification_admission_cannot_authorize_a_full_run(self):
        from studio_next.nvidia_native_tool_model import NVIDIA_OMNI_AUDIO_MODEL_ID
        from scripts.run_nvidia_native_trial import _QUALIFICATION_MAX_TURNS
        request = dict(_VALID, kind="nvidia-synthetic-native-audiovisual-qualification",
                       model_id=NVIDIA_OMNI_AUDIO_MODEL_ID, cloud_synthetic_wav_allowed=True,
                       max_turns=_QUALIFICATION_MAX_TURNS)
        with tempfile.TemporaryDirectory() as raw:
            path = Path(raw) / "reviewed.json"
            path.write_text(json.dumps(request))
            self.assertEqual(validate_av_trial_request(
                path, dispatch_request_id=_ID, qualification=True), NVIDIA_OMNI_AUDIO_MODEL_ID)
            with self.assertRaises(SmokeRequestError):
                validate_av_trial_request(path, dispatch_request_id=_ID)
            path.write_text(json.dumps(dict(request, max_turns=_TRIAL_MAX_TURNS)))
            with self.assertRaises(SmokeRequestError):
                validate_av_trial_request(path, dispatch_request_id=_ID, qualification=True)
            visual = dict(request, model_id=_ALLOWED_MODEL)
            visual.pop("cloud_synthetic_wav_allowed")
            path.write_text(json.dumps(visual))
            self.assertEqual(validate_av_trial_request(
                path, dispatch_request_id=_ID, qualification=True), _ALLOWED_MODEL)
            path.write_text(json.dumps(dict(visual, cloud_synthetic_wav_allowed=True)))
            with self.assertRaises(SmokeRequestError):
                validate_av_trial_request(path, dispatch_request_id=_ID, qualification=True)

    def test_resume_admission_is_bound_to_a_separate_exact_source_digest(self):
        from scripts.run_nvidia_native_trial import _QUALIFICATION_MAX_TURNS
        sha = "a" * 64
        request = dict(_VALID, kind="nvidia-synthetic-native-audiovisual-qualification",
                       max_turns=_QUALIFICATION_MAX_TURNS, resume_bundle_sha256=sha)
        with tempfile.TemporaryDirectory() as raw:
            path = Path(raw) / "reviewed.json"
            path.write_text(json.dumps(request))
            self.assertEqual(validate_av_trial_request(path, dispatch_request_id=_ID,
                qualification=True, resume_bundle_sha256=sha), _ALLOWED_MODEL)
            for other in (None, "b" * 64):
                with self.assertRaises(SmokeRequestError):
                    validate_av_trial_request(path, dispatch_request_id=_ID,
                        qualification=True, resume_bundle_sha256=other)

    def test_resume_revision_preserves_full_acceptance_and_requires_exact_bundle(self):
        digest = "d" * 64
        with tempfile.TemporaryDirectory() as raw:
            request = Path(raw) / "request.json"
            value = dict(_VALID, resume_bundle_sha256=digest)
            request.write_text(json.dumps(value))
            def admit(sha):
                return validate_workflow_av_trial_request(
                    request, dispatch_request_id=_ID, trial_profile="resume_revision",
                    resume_artifact_id="15611949199", resume_bundle_sha256=sha)
            self.assertEqual(admit(digest), _ALLOWED_MODEL)
            for sha in ("", "e" * 64):
                with self.assertRaises(SmokeRequestError):
                    admit(sha)
            for changed in ({"max_turns": 20}, {"owner_media_allowed": True}):
                request.write_text(json.dumps({**value, **changed}))
                with self.assertRaises(SmokeRequestError):
                    admit(digest)

    def test_paid_dispatch_is_pinned_to_canonical_workstream_not_main(self):
        # Owner keeps main unchanged until all A-L integration/release gates.
        # A real model may only run on the explicitly reviewed workstream.
        workflow = (Path(__file__).resolve().parents[1] /
                    ".github/workflows/zx7-nvidia-native-editor-trial.yml").read_text()
        self.assertIn(
            "github.ref == 'refs/heads/workstream/g1-existing-owner-project-av-snapshot-20261115'",
            workflow)
        self.assertNotIn(
            "github.event_name == 'workflow_dispatch' && github.ref == 'refs/heads/main'",
            workflow)
        self.assertIn("if: github.event_name == 'workflow_dispatch'", workflow)
        self.assertIn("cancel-in-progress: false", workflow)

    def test_manual_workflow_modes_are_exactly_admitted_before_spend(self):
        from scripts.run_nvidia_native_trial import _QUALIFICATION_MAX_TURNS
        digest = "c" * 64
        valid_qualification = dict(
            _VALID, kind="nvidia-synthetic-native-audiovisual-qualification",
            max_turns=_QUALIFICATION_MAX_TURNS)
        with tempfile.TemporaryDirectory() as raw:
            request = Path(raw) / "request.json"

            def check(value, profile, artifact="", sha=""):
                request.write_text(json.dumps(value))
                return validate_workflow_av_trial_request(
                    request, dispatch_request_id=_ID, trial_profile=profile,
                    resume_artifact_id=artifact, resume_bundle_sha256=sha)

            self.assertEqual(check(_VALID, "revision"), _ALLOWED_MODEL)
            self.assertEqual(check(valid_qualification, "first_export"), _ALLOWED_MODEL)
            self.assertEqual(check(
                dict(valid_qualification, resume_bundle_sha256=digest),
                "resume_first_export", "15611949199", digest), _ALLOWED_MODEL)
            for profile, artifact, sha, value in [
                ("revision", "15611949199", digest, _VALID),
                ("first_export", "", digest, valid_qualification),
                ("resume_first_export", "", digest, dict(valid_qualification, resume_bundle_sha256=digest)),
                ("resume_first_export", "invalid; echo secret", digest, dict(valid_qualification, resume_bundle_sha256=digest)),
                ("resume_first_export", "15611949199", "f" * 64, dict(valid_qualification, resume_bundle_sha256=digest)),
                ("resume_first_export", "15611949199", digest, valid_qualification),
                ("revision", "", "", valid_qualification),
                ("first_export", "", "", _VALID),
                ("unknown", "", "", _VALID),
            ]:
                with self.subTest(profile=profile, artifact=artifact, sha=sha):
                    with self.assertRaises(SmokeRequestError):
                        check(value, profile, artifact, sha)

    def test_full_resume_revision_is_dispatchable_without_downgrading_acceptance(self):
        """An archived real first film must be eligible for the actual second-cut
        audition, not only the 20-turn *first-export* qualification route.

        The repo retains workflow_dispatch + exact approved SHA/request ID,
        and normal push/PR admission cannot access provider credentials.
        """
        workflow = (Path(__file__).resolve().parents[1] /
                    ".github/workflows/zx7-nvidia-native-editor-trial.yml").read_text()
        self.assertIn(
            "options: [revision, first_export, resume_first_export, resume_revision]",
            workflow)
        self.assertIn(
            "if: inputs.trial_profile == 'resume_first_export' || inputs.trial_profile == 'resume_revision'",
            workflow)
        self.assertIn(
            'if [[ "$TRIAL_PROFILE" == resume_first_export || "$TRIAL_PROFILE" == resume_revision ]]; then',
            workflow)
        self.assertIn(
            'if [[ "$TRIAL_PROFILE" == first_export || "$TRIAL_PROFILE" == resume_first_export ]]; then',
            workflow)
        self.assertIn('profile_flags+=(--qualification --indexed-catalog)', workflow)
        self.assertIn('profile_flags+=(--resume-bundle "$RUNNER_TEMP/zx7-synthetic-resume.zip")', workflow)
        self.assertIn('profile_flags+=(--resume-bundle-sha256 "$RESUME_BUNDLE_SHA256")', workflow)
        self.assertIn('github.event_name == \'workflow_dispatch\'', workflow)
        self.assertNotIn('on: push\n', workflow)

    def test_manual_workflow_wires_qualified_resume_without_automatic_cloud_calls(self):
        workflow = (Path(__file__).resolve().parents[1] /
                    ".github/workflows/zx7-nvidia-native-editor-trial.yml").read_text()
        for marker in (
            "trial_profile:", "resume_artifact_id:", "resume_bundle_sha256:",
            '--trial-profile "$TRIAL_PROFILE"',
            '--resume-artifact-id "$RESUME_ARTIFACT_ID"',
            '--resume-bundle-sha256 "$RESUME_BUNDLE_SHA256"',
            "--qualification", "--indexed-catalog", "--resume-bundle",
            "gh api", "sha256sum -c --status",
            "github.ref == 'refs/heads/workstream/g1-existing-owner-project-av-snapshot-20261115'",
            "if: github.event_name == 'workflow_dispatch'",
        ):
            with self.subTest(marker=marker):
                self.assertIn(marker, workflow)
        self.assertIn("run_authorized", Path(
            __file__).resolve().parents[1].joinpath(
                "research/nvidia-native-audiovisual-request.json").read_text())

    def test_refuses_reusing_prior_spent_visual_request(self):
        old = Path(__file__).resolve().parents[1] / "research" / "nvidia-native-trial-request.json"
        with self.assertRaises(SmokeRequestError):
            validate_av_trial_request(old, dispatch_request_id=_ID)

    def test_denies_inactive_broadened_expensive_or_injected_requests(self):
        denial = [
            {"run_authorized": False},
            {"cloud_numerical_audio_diagnostics_allowed": False},
            {"cloud_synthetic_frames_allowed": False},
            {"owner_media_allowed": True},
            {"synthetic_only": False},
            {"max_turns": _TRIAL_MAX_TURNS + 1},
            {"max_turns": True},
            {"schema": True},
            {"model_id": "unreviewed-model"},
            {"request_id": "unexpected"},
            {"kind": "nvidia-synthetic-native-editor-visual-revision"},
            {"extra_providercall": "yes"},
            {"api_key": "must-not-leak"},
            {"provider_endpoint": "https://malicious.invalid"},
        ]
        for change in denial:
            with self.subTest(change=change), self.assertRaises(SmokeRequestError):
                self.validate({**_VALID, **change})

    def test_refuses_missing_malformed_duplicate_fields_and_symlinks(self):
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            p = root / "approval.json"
            with self.assertRaises(SmokeRequestError):
                validate_av_trial_request(p, dispatch_request_id=_ID)
            p.write_text('{"schema":1,"schema":1}')
            with self.assertRaises(SmokeRequestError):
                validate_av_trial_request(p, dispatch_request_id=_ID)
            p.write_text("x" * 2049)
            with self.assertRaises(SmokeRequestError):
                validate_av_trial_request(p, dispatch_request_id=_ID)
            p.write_text(json.dumps(_VALID))
            link = root / "linked.json"
            link.symlink_to(p)
            with self.assertRaises(SmokeRequestError):
                validate_av_trial_request(link, dispatch_request_id=_ID)
            for wrong_id in ("", "x", "a\nb", "long_" * 30, None):
                with self.assertRaises(SmokeRequestError):
                    validate_av_trial_request(p, dispatch_request_id=wrong_id)


if __name__ == "__main__":
    unittest.main()
