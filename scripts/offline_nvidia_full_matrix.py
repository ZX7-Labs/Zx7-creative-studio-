"""Fail-closed G1 exact-source FULL offline CI admission before any NVIDIA secret.

Consumes ONLY bounded, already-retrieved GitHub Actions metadata; it never
contacts an API, reads inference credentials, launches a model, or imports media.
The manual workflow fetches pull_request CI for the exact current G1 SHA.
Success here is deterministic CI evidence, NOT art/semantic/A–L acceptance.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys

G1_BRANCH = "workstream/g1-existing-owner-project-av-snapshot-20261115"
EXPECTED_G1_WORKFLOW_NAMES = frozenset((
    "ZX7 BODY — Genuine Native Editor MCP A/V, Export and Visual Evidence",
    "ZX7 BODY — Installed Package, Desktop and Physical Crash Proof",
    "ZX7 BODY — Internal 60s Native Editing Stress Proof",
    "ZX7 BODY — Live Local Model Native Editor Trial",
    "ZX7 BODY — Real Mobile Browser Acceptance",
    "ZX7 BODY — Real Original-Camera Native Export Discrimination",
    "ZX7 BODY — Real Source-Custody Editorial Proof",
    "ZX7 Canonical Project Brain — Offline Integrity",
    "ZX7 Creative Research — Offline PR Contracts and Manual Live APIs",
    "ZX7 G1 — Consent-Gated Original Sound to Omni (Offline)",
    "ZX7 G1 — Cross-Process Native Project Save Authority",
    "ZX7 G1 — Live Native Save Interleaving and Interrupted-Write Recovery",
    "ZX7 G1 — Model-Selectable Native Revision Evidence (Offline)",
    "ZX7 G1 — Model-Selected Native A/V Observation (Offline)",
    "ZX7 G1 — Native Async Save Ordering and No-Loss Close",
    "ZX7 G1 — Native Creative Revision and Collaboration Review",
    "ZX7 G1 — Physical Audiovisual Production Contract (Offline)",
    "ZX7 G1 — Source-Native Save Timestamp Authority",
    "ZX7 Loss-Aware Native Editorial — Offline Tests",
    "ZX7 MLT Editorial Native Research and Fidelity Gate",
    "ZX7 NVIDIA — Genuine Native Editor Creative Revision Trial",
    "ZX7 Native Atomic Range — Exact Source and Physical Media",
    "ZX7 Native Editorial Collaboration — Installed Save-Authoritative Source",
    "ZX7 Native MLT Video Renderer and Source Proof",
    "ZX7 Native Scene Collaboration — Save-Authoritative Revision",
    "ZX7 Native Video Audio: 108-case Exact Physical Sample Clock",
    "ZX7 Owner — Unified Installed Creative Tools (Offline)",
    "ZX7 Pull Request Source and Native Project Gate",
    "ZX7 Studio — Ubuntu Source Installer",
    "ZX7 — Native Editable Visual Authorship (Offline)",
))


# Only these two genuine model jobs are intentionally NOT run on ordinary PRs.
# Their skipped status never counts as real-model or creative acceptance.
_OPTIONAL_PR_SKIPPED_JOBS = {
    "ZX7 BODY — Live Local Model Native Editor Trial":
        frozenset({"actual-local-model-and-native-editor"}),
    "ZX7 NVIDIA — Genuine Native Editor Creative Revision Trial":
        frozenset({"real-model-native-editor-and-export"}),
}


class OfflineMatrixError(ValueError):
    """Source, completeness, or evidence is insufficient to admit inference."""


def validate_offline_matrix(snapshot, *, head_sha):
    """Reject any missing, incomplete or contradictory exact-SHA workflow.

    Never accept the in-flight manual workflow_dispatch as its own evidence.
    All accepted records must be pull_request event runs from the same G1
    branch and exact source SHA. Every known workflow must be successful.
    """
    if (type(head_sha) is not str or
            re.fullmatch(r"[a-f0-9]{40}", head_sha) is None):
        raise OfflineMatrixError("G1 source SHA is not exact")
    if type(snapshot) is not dict or set(snapshot) != {"total_count", "workflow_runs"}:
        raise OfflineMatrixError("Offline CI metadata is incomplete")
    total, runs = snapshot["total_count"], snapshot["workflow_runs"]
    if (type(total) is not int or
            not len(EXPECTED_G1_WORKFLOW_NAMES) <= total <= 100 or
            type(runs) is not list or len(runs) != total):
        raise OfflineMatrixError("Offline CI query is incomplete or paginated")
    seen_names, seen_ids = set(), set()
    for record in runs:
        if type(record) is not dict:
            raise OfflineMatrixError("Offline CI run metadata is invalid")
        name, run_id, attempt = (record.get("name"),
                                 record.get("id"),
                                 record.get("run_attempt"))
        if (type(name) is not str or name not in EXPECTED_G1_WORKFLOW_NAMES or
                name in seen_names or type(run_id) is not int or run_id <= 0 or
                run_id in seen_ids or type(attempt) is not int or attempt <= 0):
            raise OfflineMatrixError("Offline CI workflow identity is ambiguous")
        seen_names.add(name)
        seen_ids.add(run_id)
        if (record.get("head_sha") != head_sha or
                record.get("head_branch") != G1_BRANCH or
                record.get("event") != "pull_request"):
            raise OfflineMatrixError("Offline CI run is not from the admitted G1 source")
        if (record.get("status") != "completed" or
                record.get("conclusion") != "success"):
            raise OfflineMatrixError("One or more native offline CI gates have not passed")
    if seen_names != EXPECTED_G1_WORKFLOW_NAMES:
        raise OfflineMatrixError("Offline CI evidence lacks required domain coverage")
    return {
        "kind": "zx7_exact_source_offline_ci_admission",
        "source_sha": head_sha,
        "checked_workflows": len(seen_names),
        "all_passed": True,
        "not_a_semantic_model_or_professional_acceptance": True,
    }


def validate_offline_job_evidence(snapshot, job_evidence, *, head_sha):
    """Require real exact-head job executions, not only a green workflow label.

    A PR may legitimately skip two separately authorized real-model jobs.
    Every other job must actually complete successfully, and every workflow
    must contain at least one successfully executed job. A skipped job never
    certifies model competence or professional acceptance.
    """
    matrix = validate_offline_matrix(snapshot, head_sha=head_sha)
    if (type(job_evidence) is not dict or set(job_evidence) != {"jobs_by_run"}
            or type(job_evidence["jobs_by_run"]) is not list):
        raise OfflineMatrixError("Missing source-bound workflow job evidence")
    required = {run["id"]: run for run in snapshot["workflow_runs"]}
    receipts = job_evidence["jobs_by_run"]
    if len(receipts) != len(required):
        raise OfflineMatrixError("Job evidence is incomplete")
    seen_runs, seen_jobs = set(), set()
    successful, known_skipped = 0, 0
    for receipt in receipts:
        if (type(receipt) is not dict or
                set(receipt) != {"run_id", "total_count", "jobs"}):
            raise OfflineMatrixError("Malformed workflow job receipt")
        run_id = receipt["run_id"]
        if (type(run_id) is not int or run_id not in required
                or run_id in seen_runs):
            raise OfflineMatrixError("Job receipt is from an unknown or repeated run")
        seen_runs.add(run_id)
        count, jobs = receipt["total_count"], receipt["jobs"]
        if (type(count) is not int or not 1 <= count <= 100 or
                type(jobs) is not list or len(jobs) != count):
            raise OfflineMatrixError("Workflow jobs are missing or paginated")
        passed = 0
        permitted_skip = _OPTIONAL_PR_SKIPPED_JOBS.get(
            required[run_id]["name"], frozenset())
        for job in jobs:
            if (type(job) is not dict or
                    set(job) != {"id", "run_id", "head_sha",
                                 "run_attempt", "name", "status", "conclusion"}):
                raise OfflineMatrixError("Malformed individual job receipt")
            job_id, attempt = job["id"], job["run_attempt"]
            if (type(job_id) is not int or job_id <= 0 or
                    job_id in seen_jobs or job["run_id"] != run_id or
                    job["head_sha"] != head_sha or
                    type(attempt) is not int or
                    not 1 <= attempt <= required[run_id]["run_attempt"] or
                    type(job["name"]) is not str or not job["name"] or
                    job["status"] != "completed"):
                raise OfflineMatrixError("Job ID, source or completion is untrusted")
            seen_jobs.add(job_id)
            if job["conclusion"] == "success":
                passed += 1
            elif (job["conclusion"] == "skipped"
                    and job["name"] in permitted_skip):
                known_skipped += 1
            else:
                raise OfflineMatrixError(
                    "A required offline job failed or was skipped")
        if not passed:
            raise OfflineMatrixError(
                "A successful workflow had no executed successful jobs")
        successful += passed
    if seen_runs != set(required):
        raise OfflineMatrixError("Not every workflow has job-level proof")
    return {
        **matrix,
        "verified_successful_job_count": successful,
        "separately_opt_in_model_jobs_skipped": known_skipped,
        "workflow_success_without_executed_jobs_rejected": True,
        "real_model_creative_acceptance_unproven": True,
    }


def _no_duplicate_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise OfflineMatrixError("Duplicate CI metadata field")
        result[key] = value
    return result


def _no_nonfinite(value):
    raise OfflineMatrixError("Non-finite CI metadata value")


def _load_strict_metadata(path: Path):
    path = Path(path)
    try:
        if (path.is_symlink() or not path.is_file() or
                not 0 < path.stat().st_size <= 4_000_000):
            raise OfflineMatrixError("CI evidence file is missing or unsafe")
        return json.loads(path.read_bytes(), object_pairs_hook=_no_duplicate_keys,
                          parse_constant=_no_nonfinite)
    except (OSError, UnicodeError, ValueError, RecursionError):
        raise OfflineMatrixError("CI evidence JSON cannot be trusted") from None


def load_offline_matrix(path: Path, *, head_sha):
    """Read a bounded summary (use job evidence before paid dispatch)."""
    return validate_offline_matrix(_load_strict_metadata(path), head_sha=head_sha)


def load_offline_job_evidence(matrix_path: Path, jobs_path: Path, *, head_sha):
    """Source-locked workflow AND physical job verification."""
    return validate_offline_job_evidence(
        _load_strict_metadata(matrix_path), _load_strict_metadata(jobs_path),
        head_sha=head_sha)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ci_metadata_json", type=Path)
    parser.add_argument("--head-sha", required=True)
    parser.add_argument("--job-evidence-json", required=True, type=Path,
                        help="Exact current G1 SHA per-job completed execution receipts")
    args = parser.parse_args(argv)
    try:
        report = load_offline_job_evidence(
            args.ci_metadata_json, args.job_evidence_json, head_sha=args.head_sha)
    except OfflineMatrixError:
        print("NVIDIA dispatch blocked: full exact-source offline CI matrix not proven",
              file=sys.stderr)
        return 1
    print(json.dumps(report, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
