"""No-network RED/GREEN: reject NVIDIA dispatch before entire G1 offline CI passes."""
import copy
import json
from pathlib import Path
import tempfile
import unittest

from scripts.offline_nvidia_full_matrix import (
    EXPECTED_G1_WORKFLOW_NAMES, G1_BRANCH, OfflineMatrixError,
    validate_offline_matrix, load_offline_matrix,
    validate_offline_job_evidence, load_offline_job_evidence,
)

SHA = "a" * 40


def valid_matrix():
    return {"total_count": len(EXPECTED_G1_WORKFLOW_NAMES), "workflow_runs": [
        {"id": 1000 + i, "run_attempt": 1, "name": name,
         "head_sha": SHA, "head_branch": G1_BRANCH,
         "event": "pull_request", "status": "completed", "conclusion": "success"}
        for i, name in enumerate(sorted(EXPECTED_G1_WORKFLOW_NAMES))]}


def valid_job_evidence(matrix=None):
    matrix = matrix if matrix is not None else valid_matrix()
    receipts = []
    for run in matrix["workflow_runs"]:
        run_id = run["id"]
        jobs = [{
            "id": run_id * 10, "run_id": run_id,
            "head_sha": SHA, "run_attempt": 1, "name": "offline-contracts",
            "status": "completed", "conclusion": "success",
        }]
        if run["name"] in (
                "ZX7 NVIDIA — Genuine Native Editor Creative Revision Trial",
                "ZX7 BODY — Live Local Model Native Editor Trial"):
            jobs.append({
                "id": run_id * 10 + 1, "run_id": run_id,
                "head_sha": SHA, "run_attempt": 1,
                "name": ("real-model-native-editor-and-export" if
                         run["name"].startswith("ZX7 NVIDIA") else
                         "actual-local-model-and-native-editor"),
                "status": "completed", "conclusion": "skipped",
            })
        receipts.append({
            "run_id": run_id, "total_count": len(jobs), "jobs": jobs,
        })
    return {"jobs_by_run": receipts}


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

    def test_exact_head_jobs_are_executed_while_only_two_known_models_skip(self):
        report = validate_offline_job_evidence(
            valid_matrix(), valid_job_evidence(), head_sha=SHA)
        self.assertEqual(report["checked_workflows"], 30)
        self.assertEqual(report["verified_successful_job_count"], 30)
        self.assertEqual(report["separately_opt_in_model_jobs_skipped"], 2)
        self.assertIs(report["real_model_creative_acceptance_unproven"], True)

    def test_green_workflow_without_actual_executed_job_is_not_proof(self):
        original = valid_job_evidence()
        empty = copy.deepcopy(original)
        empty["jobs_by_run"][0]["jobs"] = []
        empty["jobs_by_run"][0]["total_count"] = 0
        only_skipped = copy.deepcopy(original)
        optional = next(r for r in only_skipped["jobs_by_run"] if
                        len(r["jobs"]) == 2)
        optional["jobs"] = [optional["jobs"][1]]
        optional["total_count"] = 1
        for case in (empty, only_skipped):
            with self.assertRaises(OfflineMatrixError):
                validate_offline_job_evidence(valid_matrix(), case, head_sha=SHA)

    def test_job_identity_failures_missing_and_unapproved_skips_block(self):
        baseline = valid_job_evidence()
        bad_cases = []
        missing = copy.deepcopy(baseline)
        missing["jobs_by_run"].pop()
        bad_cases.append(missing)
        duplicate = copy.deepcopy(baseline)
        duplicate["jobs_by_run"][1] = duplicate["jobs_by_run"][0]
        bad_cases.append(duplicate)
        forged = copy.deepcopy(baseline)
        forged["jobs_by_run"][0]["jobs"][0]["head_sha"] = "b" * 40
        bad_cases.append(forged)
        wrong_attempt = copy.deepcopy(baseline)
        wrong_attempt["jobs_by_run"][0]["jobs"][0]["run_attempt"] = 2
        bad_cases.append(wrong_attempt)
        failed = copy.deepcopy(baseline)
        failed["jobs_by_run"][0]["jobs"][0]["conclusion"] = "failure"
        bad_cases.append(failed)
        wrong_skip = copy.deepcopy(baseline)
        wrong_skip["jobs_by_run"][0]["jobs"][0]["conclusion"] = "skipped"
        bad_cases.append(wrong_skip)
        extra = copy.deepcopy(baseline)
        extra["jobs_by_run"].append(copy.deepcopy(extra["jobs_by_run"][0]))
        bad_cases.append(extra)
        paginated = copy.deepcopy(baseline)
        paginated["jobs_by_run"][0]["total_count"] += 1
        bad_cases.append(paginated)
        invalid_run_id = copy.deepcopy(baseline)
        invalid_run_id["jobs_by_run"][0]["run_id"] = True
        bad_cases.append(invalid_run_id)
        for i, case in enumerate(bad_cases):
            with self.subTest(i=i), self.assertRaises(OfflineMatrixError):
                validate_offline_job_evidence(valid_matrix(), case, head_sha=SHA)

    def test_strict_job_evidence_loader_checks_real_files(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            summary, jobs = root / "summary.json", root / "jobs.json"
            summary.write_text(json.dumps(valid_matrix()), encoding="utf-8")
            jobs.write_text(json.dumps(valid_job_evidence()), encoding="utf-8")
            self.assertEqual(load_offline_job_evidence(
                summary, jobs, head_sha=SHA)["verified_successful_job_count"], 30)
            jobs.write_text('{"jobs_by_run":[],"jobs_by_run":[]}', encoding="utf-8")
            with self.assertRaises(OfflineMatrixError):
                load_offline_job_evidence(summary, jobs, head_sha=SHA)
            alias = root / "alias.json"
            alias.symlink_to(jobs)
            with self.assertRaises(OfflineMatrixError):
                load_offline_job_evidence(summary, alias, head_sha=SHA)

    def test_explicit_stable_checkpoint_triggers_all_30_exact_head_offline_pr_workflows(self):
        root = Path(__file__).resolve().parents[1]
        checkpoint = ".github/zx7-full-offline-checkpoint.md"
        self.assertTrue((root / checkpoint).is_file())
        found = set()
        for workflow in sorted((root / ".github/workflows").glob("*.yml")):
            lines = workflow.read_text(encoding="utf-8").splitlines()
            name_line = next((line for line in lines if line.startswith("name: ")), None)
            if name_line is None:
                continue
            name = name_line.split(":", 1)[1].strip().strip('"').strip("'")
            if name not in EXPECTED_G1_WORKFLOW_NAMES:
                continue
            self.assertNotIn(name, found, "Duplicate registered workflow name")
            found.add(name)
            self.assertIn("  pull_request:", lines, workflow.name)
            pr = lines.index("  pull_request:")
            next_event = next((i for i in range(pr + 1, len(lines))
                               if lines[i].startswith("  ") and
                               not lines[i].startswith("    ") and
                               lines[i].strip() and not
                               lines[i].lstrip().startswith("#")), len(lines))
            block = lines[pr + 1:next_event]
            self.assertIn("    paths:", block, workflow.name)
            start = block.index("    paths:") + 1
            paths = []
            for line in block[start:]:
                if not line.startswith("      "):
                    break
                entry = line.strip()
                if entry.startswith("- "):
                    paths.append(entry[2:].strip().strip('"').strip("'"))
            self.assertIn(checkpoint, paths, workflow.name)
        self.assertEqual(found, EXPECTED_G1_WORKFLOW_NAMES)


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
        self.assertIn("--job-evidence-json", section)
        self.assertIn("actions/runs/{run_id}/jobs", section)
        self.assertIn("git rev-parse HEAD", section)
        self.assertNotIn("secrets.NVIDIA_API_KEY", section)
        self.assertIn("scripts.test_offline_nvidia_full_matrix", workflow)


if __name__ == "__main__":
    unittest.main()
