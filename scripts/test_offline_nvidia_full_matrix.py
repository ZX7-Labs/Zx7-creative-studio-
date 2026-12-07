"""No-network RED/GREEN: reject NVIDIA dispatch before entire G1 offline CI passes."""
import copy
import json
from pathlib import Path
import tempfile
import unittest

from scripts.offline_nvidia_full_matrix import (
    EXPECTED_G1_WORKFLOW_NAMES, G1_BRANCH, OfflineMatrixError,
    validate_offline_matrix, load_offline_matrix,
)

SHA = "a" * 40


def valid_matrix():
    return {"total_count": len(EXPECTED_G1_WORKFLOW_NAMES), "workflow_runs": [
        {"id": 1000 + i, "run_attempt": 1, "name": name,
         "head_sha": SHA, "head_branch": G1_BRANCH,
         "event": "pull_request", "status": "completed", "conclusion": "success"}
        for i, name in enumerate(sorted(EXPECTED_G1_WORKFLOW_NAMES))]}


class NvidiaFullOfflineMatrixFenceTests(unittest.TestCase):
    def test_every_expected_real_offline_domain_is_in_registry(self):
        self.assertEqual(len(EXPECTED_G1_WORKFLOW_NAMES), 30)
        for subject in ("Original-Camera", "Real Mobile Browser",
                        "Creative Research", "Source-Native Save Timestamp",
                        "Blender", "Installed", "Native Video Audio",
                        "NVIDIA", "Ubuntu Source Installer"):
            search = "Owner — Unified Installed Creative Tools" if subject == "Blender" else subject
            with self.subTest(subject=subject):
                self.assertTrue(any(search in name for name in EXPECTED_G1_WORKFLOW_NAMES))

    def test_accepts_exact_sha_30_completed_success_with_no_hosted_proof_claim(self):
        report = validate_offline_matrix(valid_matrix(), head_sha=SHA)
        self.assertEqual(report["source_sha"], SHA)
        self.assertEqual(report["checked_workflows"], 30)
        self.assertIs(report["all_passed"], True)
        self.assertIs(report["not_a_semantic_model_or_professional_acceptance"], True)

    def test_queued_failed_cancelled_or_skipped_anywhere_blocks_model(self):
        for status, conclusion in (
            ("queued", None), ("in_progress", None), ("waiting", None),
            ("completed", "failure"), ("completed", "cancelled"),
            ("completed", "skipped"), ("completed", "neutral"),
            ("completed", None), ("completed", "timed_out"),
        ):
            sample = valid_matrix()
            sample["workflow_runs"][17]["status"] = status
            sample["workflow_runs"][17]["conclusion"] = conclusion
            with self.subTest(status=status, conclusion=conclusion), self.assertRaises(OfflineMatrixError):
                validate_offline_matrix(sample, head_sha=SHA)

    def test_missing_duplicate_extra_or_incomplete_page_fails_closed(self):
        good = valid_matrix()
        cases = []
        missing = copy.deepcopy(good)
        missing["workflow_runs"].pop()
        missing["total_count"] -= 1
        cases.append(missing)
        duplicate = copy.deepcopy(good)
        duplicate["workflow_runs"][1]["name"] = duplicate["workflow_runs"][0]["name"]
        cases.append(duplicate)
        extra = copy.deepcopy(good)
        extra["workflow_runs"].append({**extra["workflow_runs"][0],
                                        "name": "unknown external workflow", "id": 9999})
        extra["total_count"] += 1
        cases.append(extra)
        incomplete = copy.deepcopy(good)
        incomplete["total_count"] += 1
        cases.append(incomplete)
        too_many = copy.deepcopy(good)
        too_many["total_count"] = 101
        cases.append(too_many)
        for i, sample in enumerate(cases):
            with self.subTest(i=i), self.assertRaises(OfflineMatrixError):
                validate_offline_matrix(sample, head_sha=SHA)

    def test_mismatched_source_branch_event_or_run_identity_never_bypasses(self):
        good = valid_matrix()
        for attr, bad in (
            ("head_sha", "b" * 40), ("head_branch", "main"),
            ("event", "workflow_dispatch"), ("run_attempt", True),
            ("id", 0), ("name", None), ("status", True),
        ):
            sample = copy.deepcopy(good)
            sample["workflow_runs"][5][attr] = bad
            with self.subTest(attr=attr), self.assertRaises(OfflineMatrixError):
                validate_offline_matrix(sample, head_sha=SHA)
        for invalid_sha in (True, "a" * 39, "g" * 40, "", None):
            with self.subTest(sha=invalid_sha), self.assertRaises(OfflineMatrixError):
                validate_offline_matrix(good, head_sha=invalid_sha)

    def test_bounded_file_rejects_symlink_duplicate_json_and_nonobject(self):
        with tempfile.TemporaryDirectory() as home:
            root = Path(home)
            source = root / "runs.json"
            source.write_text(json.dumps(valid_matrix()))
            self.assertTrue(load_offline_matrix(source, head_sha=SHA)["all_passed"])
            alias = root / "alias.json"
            alias.symlink_to(source)
            with self.assertRaises(OfflineMatrixError):
                load_offline_matrix(alias, head_sha=SHA)
            for malformed in ('{"total_count":30,"total_count":30,"workflow_runs":[]}',
                              "[]", "{bad", " " * 4_000_001):
                source.write_text(malformed)
                with self.subTest(malformed=malformed[:20]), self.assertRaises(OfflineMatrixError):
                    load_offline_matrix(source, head_sha=SHA)

    def test_real_workflow_checks_full_matrix_before_credentials_and_api(self):
        workflow = (Path(__file__).resolve().parents[1] /
                    ".github/workflows/zx7-nvidia-native-editor-trial.yml").read_text()
        first = workflow.index("Require a newly approved synthetic")
        full = workflow.index("Require entire exact-source offline G1 matrix")
        secret = workflow.index("NVIDIA_API_KEY: " + chr(36) + "{{ secrets.NVIDIA_API_KEY }}")
        self.assertLess(first, full)
        self.assertLess(full, secret)
        section = workflow[full:workflow.index("Fetch only the exact reviewed synthetic resume artifact")]
        self.assertIn("gh api", section)
        self.assertIn("head_sha=$GITHUB_SHA", section)
        self.assertIn("event=pull_request", section)
        self.assertIn("python -m scripts.offline_nvidia_full_matrix", section)
        self.assertIn("git rev-parse HEAD", section)
        self.assertNotIn("secrets.NVIDIA_API_KEY", section)
        self.assertIn("scripts.test_offline_nvidia_full_matrix", workflow)


if __name__ == "__main__":
    unittest.main()
