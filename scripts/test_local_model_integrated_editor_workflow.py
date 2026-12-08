"""Fast standard-library-only source contract for OPTIONAL local CPU model lane.

No model weights, inference, editor process, GitHub secrets or media egress.
"""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class LocalModelIntegratedEditorWorkflowTests(unittest.TestCase):
    def test_opt_in_local_neural_route_builds_and_runs_exact_body_source(self):
        workflow = (ROOT / ".github/workflows/zx7-live-native-model.yml").read_text()
        job = workflow.split("  actual-local-model-and-native-editor:", 1)[1]
        self.assertIn("prepare-native-loss-aware-extract-candidate.sh", job)
        self.assertIn("loss_aware_extract_revision", job)
        self.assertIn("ZX7_LOCAL_NATIVE_SOURCE", job)
        self.assertIn('git -C "$editor" rev-parse HEAD', job)
        self.assertIn('git -C "$editor" diff --exit-code HEAD --', job)
        self.assertIn('cd "$editor"', job)
        self.assertIn("npm run build", job)
        self.assertIn('test -s dist/index.html', job)
        self.assertIn('--source "$ZX7_LOCAL_NATIVE_SOURCE"', job)
        self.assertNotIn('--source "$GITHUB_WORKSPACE/third_party/velorn"', job)
        self.assertIn('git -C "$ZX7_LOCAL_NATIVE_SOURCE" diff --exit-code HEAD --', job)

    def test_no_local_neural_dispatch_without_reviewed_request_or_manual_optin(self):
        workflow = (ROOT / ".github/workflows/zx7-live-native-model.yml").read_text()
        job = workflow.split("  actual-local-model-and-native-editor:", 1)[1]
        self.assertIn("needs.pr-local-model-opt-in.outputs.requested == 'true'", job)
        self.assertIn("timeout-minutes: 240", job)
        self.assertIn("if: always()", job)
        self.assertIn("No hosted inference, secrets, user media or paid runner", workflow)
        self.assertIn("branches: [main, workstream/g1-existing-owner-project-av-snapshot-20261115]", workflow)

    def test_default_pr_executes_this_test_without_downloads_or_credentials(self):
        workflow = (ROOT / ".github/workflows/zx7-live-native-model.yml").read_text()
        before = workflow.split("  pinned-candidate-manifest-contract:", 1)[1].split(
            "  pr-local-model-opt-in:", 1)[0]
        self.assertIn("scripts.test_local_model_integrated_editor_workflow", before)
        self.assertNotIn("run_native_model_trial.py", before)
        self.assertNotIn("actual-local-model-and-native-editor", before)


if __name__ == "__main__":
    unittest.main()
