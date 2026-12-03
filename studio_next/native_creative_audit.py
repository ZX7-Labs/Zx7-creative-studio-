"""Independently audit the *technical* model-to-native-editor journal.

The audit is deliberately not an evaluator of creativity or model identity:
a passing journal only proves internal ordering and source-bound custody fields
under the host-issued MCP protocol. No manually fabricated model responses are
transformed into evidence of independent neural intelligence.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import re
import stat
from .body_editor_client import HOST_REJECTION_FEEDBACK
from .providers import MODEL_OUTPUT_REJECTION_CODES
from .body_picture_observation import TOOL as BODY_PICTURE_TOOL
from .native_render_evidence import (
    ACTIVE_AV_WINDOW, AUDIO_ENVELOPE, AV_PCM_FIELD, AV_REVIEW_FIELD, AV_WINDOW_AUDIO_FIELD,
    DESTINATION_FIELD, RENDER_TOOL,
    REVIEWED_AV_PAIR, REVIEWED_RENDER_PAIR, SAVED_RENDER_FAILURE, SAVED_RENDER_FIELD,
    SAVED_RENDER_MEDIA_FIELD, SAVED_RENDER_OPTIONS_FIELD, SCOPE_FIELD, TIMED_FRAMES,
    reviewed_render_pair,
    valid_av_review_values, av_window_audio_values,
)


_SHA256 = re.compile(r"[0-9a-f]{64}\Z")
_OBSERVERS = frozenset({
    "zx7_observe_verified_export_frame",
    "zx7_observe_verified_export_samples",
    "zx7_observe_verified_export_av_window",
    "zx7_observe_verified_export_audio",
    "zx7_observe_verified_export_audio_timeline",
})
_FRAME_OBSERVERS = frozenset({
    "zx7_observe_verified_export_frame",
    "zx7_observe_verified_export_samples",
    "zx7_observe_verified_export_av_window",
})
_EXPORT = "zx7_verify_native_export"
_COMPLETION_EVIDENCE_TYPES = frozenset({
    "native_write_acknowledged", "physical_export_verified",
    "post_observation_native_write_acknowledged",
    "verified_export_frame_observed",
    REVIEWED_RENDER_PAIR, REVIEWED_AV_PAIR,
})
_AUDIO = "zx7_observe_verified_export_audio"
_CRITICAL_END = frozenset({
    "native_tool_reported_error", "native_tool_uncertain_outcome",
    "native_observation_rejected", "model_finished",
    "model_decision_failed",
})


class NativeJournalError(ValueError):
    """Untrusted or incomplete native session ledger cannot be certified."""


def _sha(value):
    return isinstance(value, str) and _SHA256.fullmatch(value) is not None


def _strict_json(value):
    def unique(pairs):
        result = {}
        for key, item in pairs:
            if key in result:
                raise NativeJournalError("Duplicate journal JSON key")
            result[key] = item
        return result
    def finite_float(raw):
        value = float(raw)
        if not math.isfinite(value):
            raise NativeJournalError("Overflowed journal number")
        return value
    def reject_constant(_):
        raise NativeJournalError("Nonfinite journal number")
    try:
        return json.loads(value, object_pairs_hook=unique, parse_float=finite_float,
                          parse_constant=reject_constant)
    except NativeJournalError:
        # Preserve specific evidence of duplicate or nonfinite source fields.
        raise
    except (ValueError, RecursionError, UnicodeDecodeError) as exc:
        raise NativeJournalError("Invalid journal JSON") from exc


def read_native_journal(path: Path, *, live=False):
    """Read bounded JSONL. Live readers use only the complete private prefix."""
    path = Path(path)
    if path.is_symlink():
        raise NativeJournalError("Journal cannot be a symlink")
    flags = (os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) |
             getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0))
    try:
        fd = os.open(path, flags)
    except OSError as exc:
        raise NativeJournalError("Journal could not be opened as a regular file") from exc
    try:
        source_stat = os.fstat(fd)
        if (not stat.S_ISREG(source_stat.st_mode) or
                source_stat.st_size > 16 * 1024 * 1024):
            raise NativeJournalError("Journal must be a bounded regular file")
        if live and (source_stat.st_uid != os.getuid() or stat.S_IMODE(source_stat.st_mode) & 0o077):
            raise NativeJournalError("Live journal must be private and owner-controlled")
        with os.fdopen(fd, "rb", closefd=False) as source:
            raw = source.read(16 * 1024 * 1024 + 1)
        if len(raw) > 16 * 1024 * 1024:
            raise NativeJournalError("Journal grew past the audit limit")
    finally:
        os.close(fd)
    if live and not raw.endswith(b"\n"):
        raw = raw.rpartition(b"\n")[0]
    if live and not raw:
        return []
    lines = raw.splitlines()
    if not lines or len(lines) > 1024 or any(not line or len(line) > 128 * 1024
                                              for line in lines):
        raise NativeJournalError("Journal exceeds audit limits or has empty records")
    try:
        events = [_strict_json(line.decode("utf-8")) for line in lines]
    except UnicodeDecodeError as exc:
        raise NativeJournalError("Journal is not UTF-8") from exc
    return events


def native_journal_progress(path: Path):
    """Summarize recorded progress without returning receipts or authorizing replay."""
    try:
        events = read_native_journal(path, live=True)
    except (NativeJournalError, OSError):
        return {"state": "unavailable"}
    if not events:
        return {"state": "awaiting_first_record"}
    writes = 0
    exports = set()
    for index, event in enumerate(events):
        if (not isinstance(event, dict) or type(event.get("sequence")) is not int or
                event["sequence"] != index or not isinstance(event.get("kind"), str) or
                not re.fullmatch(r"[a-z_]{1,64}", event["kind"]) or
                (event["kind"] == "session_started") != (index == 0)):
            return {"state": "unavailable"}
        if event["kind"] != "native_tool_result":
            continue
        receipt = event.get("host_application_write_receipt_sha256")
        if (event.get("host_application_write_acknowledged") is True and
                _sha(receipt) and event.get("text_sha256") == [receipt]):
            writes += 1
        verified = event.get("independently_verified_export_sha256")
        if event.get("tool") == _EXPORT and _sha(verified):
            exports.add(verified)
    last = events[-1]
    progress = {"state": "recorded", "complete_records": len(events),
                "acknowledged_native_writes": writes, "recorded_export_verifications": len(exports),
                "last_event_kind": last["kind"]}
    tool = last.get("tool")
    if (last["kind"] == "native_tool_submitted" and isinstance(tool, str) and
            re.fullmatch(r"[A-Za-z0-9_.-]{1,128}", tool)):
        progress["pending_native_tool"] = tool
    return progress


def audit_native_journal(events, *, host_tool_access, expected_required_evidence=None,
                         host_content_revision_tools=(), host_pre_dispatch_rejections=False,
                         host_verified_preview_error_tools=()):
    """Check every transition and trace real export-to-observation identity.

    host_tool_access comes from the trusted owner grants, not from model text.
    A technically coherent journal is *not* proof of a real neural model, genuine
    edits or human-approved audiovisual quality: independent artifact/weight
    witnesses are a separate acceptance stage.
    """
    if (not isinstance(events, list) or not 1 <= len(events) <= 1024 or
            not isinstance(host_tool_access, dict) or
            any(not isinstance(k, str) or v not in ("read", "write")
                for k, v in host_tool_access.items())):
        raise NativeJournalError("Invalid event sequence or host access inventory")
    if not isinstance(events[0], dict) or events[0].get("kind") != "session_started":
        raise NativeJournalError("Journal lacks a session identity")
    if type(host_pre_dispatch_rejections) is not bool:
        raise NativeJournalError("Invalid independent host rejection policy")
    from .native_editor_source_pin import source_verified_preview_intent
    if (not isinstance(host_verified_preview_error_tools, (tuple, list, frozenset)) or
            any(not isinstance(name, str) or host_tool_access.get(name) != "write"
                for name in host_verified_preview_error_tools) or
            len(set(host_verified_preview_error_tools)) != len(host_verified_preview_error_tools) or
            any(not source_verified_preview_intent(name, {"previewOnly": True},
                    host_verified_preview_error_tools) for name in host_verified_preview_error_tools)):
        raise NativeJournalError("Invalid independent source-preview failure policy")
    preview_error_tools = frozenset(host_verified_preview_error_tools)
    required = events[0].get("required_completion_evidence", [])
    if (not isinstance(required, list) or
            any(not isinstance(item, str) or item not in _COMPLETION_EVIDENCE_TYPES
                for item in required) or required != sorted(set(required))):
        raise NativeJournalError("Unknown or malformed host completion requirements")
    requires_av_review = REVIEWED_AV_PAIR in required
    if requires_av_review and REVIEWED_RENDER_PAIR not in required:
        raise NativeJournalError("Audiovisual proof requires a reviewed native render pair")
    destination_reads = {_EXPORT} | _FRAME_OBSERVERS
    if requires_av_review:
        destination_reads |= {AUDIO_ENVELOPE}
    # Independent policy witness is supplied by the trusted host caller, not
    # copied from the journal being evaluated. Existing callers may omit it,
    # but that omission cannot certify the configured completion policy.
    if expected_required_evidence is not None:
        if (not isinstance(expected_required_evidence, (list, tuple, frozenset)) or
                any(not isinstance(item, str) or
                    item not in _COMPLETION_EVIDENCE_TYPES
                    for item in expected_required_evidence) or
                len(set(expected_required_evidence)) != len(expected_required_evidence)):
            raise NativeJournalError("Invalid independent host completion policy")
        if required != sorted(expected_required_evidence):
            raise NativeJournalError("Journal completion policy differs from trusted host")
    if (not isinstance(host_content_revision_tools, (list, tuple, frozenset)) or
            any(not isinstance(name, str) or not name or
                host_tool_access.get(name) != "write"
                for name in host_content_revision_tools) or
            len(set(host_content_revision_tools)) != len(host_content_revision_tools) or
            (set(required) & {"post_observation_native_write_acknowledged", REVIEWED_RENDER_PAIR}
             and not host_content_revision_tools)):
        raise NativeJournalError(
            "Independent review revision roles require trusted native write grants")
    host_content_revision_tools = frozenset(host_content_revision_tools)
    pending = None
    verified = set()
    observed = {}
    # Current-edit proof, distinct from the immutable historical custody ledger.
    fresh_verified = set()
    fresh_frames = set()
    # Immutable historic verification is not current delivery approval.
    # Bind only host-originated physical reads to their hashed destination.
    fresh_verified_by_destination = {}
    saw_verified_frame = False
    post_observation_write = False
    writes = []
    observed_then_written = []
    # Distinguish source-backed, non-invokable tied examples from
    # executable search matches; no journal claim creates host authority.
    latest_inspectable_tied_candidates = []
    model_protocol_rejections = 0
    last_model_protocol_rejection_turn = -1
    finished = False
    terminal = None

    def missing_evidence(prior_events):
        proven = set()
        if writes:
            proven.add("native_write_acknowledged")
        if post_observation_write:
            proven.add("post_observation_native_write_acknowledged")
        if fresh_verified:
            proven.add("physical_export_verified")
        if fresh_frames:
            proven.add("verified_export_frame_observed")
        if (REVIEWED_RENDER_PAIR in required and
                reviewed_render_pair(prior_events, host_content_revision_tools)):
            proven.add(REVIEWED_RENDER_PAIR)
        if requires_av_review and reviewed_render_pair(
                prior_events, host_content_revision_tools, audiovisual=True):
            proven.add(REVIEWED_AV_PAIR)
        return sorted(set(required) - proven)

    for i, event in enumerate(events):
        if not isinstance(event, dict) or type(event.get("sequence")) is not int or event["sequence"] != i:
            raise NativeJournalError("Journal event sequence is broken")
        kind = event.get("kind")
        if not isinstance(kind, str):
            raise NativeJournalError("Journal event kind missing")
        if finished:
            raise NativeJournalError("Unexpected events after a terminal outcome")
        if kind == "session_started":
            if i != 0 or not _sha(event.get("brief_sha256")):
                raise NativeJournalError("Duplicate or unbound creative session")
            continue
        if i == 0:
            continue
        if kind in ("host_project_bootstrap_observation", "host_project_bootstrap_error"):
            if (i != 1 or pending is not None or
                    event.get("tool") != "get_project" or
                    host_tool_access.get("get_project") != "read" or
                    event.get("host_attested_read_only") is not True):
                raise NativeJournalError("Host bootstrap project read lacks read-only evidence")
            if kind == "host_project_bootstrap_observation":
                text_hashes = event.get("text_sha256")
                if (not isinstance(text_hashes, list) or len(text_hashes) != 1 or
                        not all(_sha(x) for x in text_hashes) or
                        event.get("project_presence") not in ("unknown", "absent", "present") or
                        event.get("no_model_selected_mutation") is not True):
                    raise NativeJournalError("Project bootstrap did not preserve bounded host read proof")
            else:
                digest = event.get("error_sha256")
                oversized = event.get("error_text_exceeded_evidence_budget")
                etype = event.get("error_type")
                reported = (type(oversized) is bool and
                            ((digest is None) == oversized) and
                            (digest is None or _sha(digest)) and etype is None)
                exception = (isinstance(etype, str) and bool(etype) and
                             digest is None and oversized is None)
                if not (reported or exception):
                    raise NativeJournalError("Malformed failed project bootstrap evidence")
            continue
        if kind == "host_owner_delivery_readiness_observation":
            status = event.get("native_readiness_status")
            digest = event.get("text_sha256")
            elapsed = event.get("measured_host_read_wall_ms")
            if (pending is not None or event.get("tool") != "check_export_readiness" or
                    host_tool_access.get("check_export_readiness") != "read" or
                    host_tool_access.get(RENDER_TOOL) != "write" or
                    event.get("host_attested_read_only") is not True or
                    event.get("no_model_selected_mutation") is not True or
                    not _sha(event.get("inputs_sha256")) or
                    status not in ("matched", "not_ready", "profile_mismatch", "unconfirmed") or
                    not ((status == "unconfirmed" and digest is None) or _sha(digest)) or
                    type(elapsed) not in (int, float) or not math.isfinite(elapsed) or elapsed < 0):
                raise NativeJournalError("Owner delivery readiness lacks bounded host read evidence")
            continue
        if kind in ("host_placement_track_observation", "host_placement_asset_observation"):
            tool, count_field, limit = (("get_timeline", "observed_track_count", 32)
                if kind == "host_placement_track_observation" else ("get_assets", "observed_asset_count", 16))
            count, digest = event.get(count_field), event.get("text_sha256")
            if (pending is not None or event.get("tool") != tool or
                    host_tool_access.get(tool) != "read" or
                    event.get("host_attested_read_only") is not True or
                    event.get("no_model_selected_mutation") is not True or
                    not ((count is None and digest is None) or
                         (type(count) is int and 0 <= count <= limit and _sha(digest)))):
                raise NativeJournalError("Placement observation lacks bounded host read evidence")
            continue
        if kind in ("host_project_post_write_observation",
                    "host_project_post_write_error"):
            previous = events[i - 1] if i > 0 else {}
            attempt = event.get("read_attempt")
            if type(attempt) is not int or not 1 <= attempt <= 4:
                raise NativeJournalError("Unbounded post-write read attempt")
            # A second create read is only permitted after absent; a repeat
            # asset-import read is only permitted after the immediately
            # preceding signed journal observation reported a *lag*.
            # Every link must lead to a single original model-selected
            # acknowledged write. No intervening write or arbitrary tool.
            if attempt == 1:
                if previous.get("kind") != "native_tool_result":
                    raise NativeJournalError(
                        "First project read lacks acknowledged native write")
            elif previous.get("kind") == "host_project_post_write_asset_lag":
                if (previous.get("read_attempt") != attempt - 1 or
                        previous.get("triggered_by_native_tool") !=
                        event.get("triggered_by_native_tool")):
                    raise NativeJournalError("Asset lag read sequence is inconsistent")
            elif (attempt == 2 and
                  previous.get("kind") == "host_project_post_write_observation" and
                  previous.get("read_attempt") == 1 and
                  previous.get("project_presence") == "absent"):
                pass
            else:
                raise NativeJournalError("Repeated native read lacks valid predecessor")
            original_index = i - 1
            visited = 0
            while (original_index >= 0 and
                   events[original_index].get("kind") in (
                       "host_project_post_write_observation",
                       "host_project_post_write_asset_lag")):
                original_index -= 1
                visited += 1
                if visited > 7:
                    raise NativeJournalError("Unbounded project read chain")
            original_write = events[original_index] if original_index >= 0 else {}
            if (pending is not None or
                    original_write.get("kind") != "native_tool_result" or
                    original_write.get("host_application_write_acknowledged") is not True or
                    event.get("triggered_by_native_tool") != original_write.get("tool") or
                    host_tool_access.get(original_write.get("tool")) != "write" or
                    host_tool_access.get("get_project") != "read" or
                    event.get("tool") != "get_project" or
                    event.get("host_attested_read_only") is not True or
                    event.get("no_model_selected_mutation") is not True):
                raise NativeJournalError(
                    "Post-write project observation lacks a trusted read-after-write")
            if kind == "host_project_post_write_observation":
                hashes = event.get("text_sha256")
                if (not isinstance(hashes, list) or len(hashes) != 1 or
                        any(not _sha(x) for x in hashes) or
                        event.get("project_presence") not in ("unknown", "absent", "present")):
                    raise NativeJournalError("Post-write project state proof malformed")
            else:
                digest = event.get("error_sha256")
                oversized = event.get("error_text_exceeded_evidence_budget")
                etype = event.get("error_type")
                reported = (type(oversized) is bool and
                            ((digest is None) == oversized) and
                            (digest is None or _sha(digest)) and etype is None)
                exception = (isinstance(etype, str) and bool(etype) and
                             digest is None and oversized is None)
                if not (reported or exception):
                    raise NativeJournalError("Untrusted failed post-write project read")
            continue
        if kind == "host_project_post_write_asset_lag":
            previous = events[i - 1] if i > 0 else {}
            attempt = event.get("read_attempt")
            if (pending is not None or
                    previous.get("kind") != "host_project_post_write_observation" or
                    previous.get("project_presence") != "present" or
                    previous.get("read_attempt") != attempt or
                    type(attempt) is not int or not 1 <= attempt <= 4 or
                    event.get("triggered_by_native_tool") != "import_asset_from_path" or
                    previous.get("triggered_by_native_tool") !=
                        "import_asset_from_path" or
                    host_tool_access.get("import_asset_from_path") != "write" or
                    host_tool_access.get("get_project") != "read" or
                    type(event.get("expected_minimum_asset_count")) is not int or
                    event["expected_minimum_asset_count"] < 1 or
                    (event.get("observed_asset_count") is not None and
                     (type(event["observed_asset_count"]) is not int or
                      event["observed_asset_count"] < 0 or
                      event["observed_asset_count"] >=
                        event["expected_minimum_asset_count"])) or
                    event.get("host_attested_read_only") is not True or
                    event.get("no_model_selected_mutation") is not True or
                    event.get("no_automatic_write_retry") is not True):
                raise NativeJournalError("Untrusted native asset-inventory lag claim")
            continue
        if kind == "host_project_post_write_inconsistent":
            # Two READ observations saying absent after an acknowledged
            # project-opening write are contradictory, not proof of absence
            # and certainly not a license to replay the write.
            latest = events[i - 1] if i > 0 else {}
            first = events[i - 2] if i > 1 else {}
            applied = events[i - 3] if i > 2 else {}
            if (pending is not None or
                    latest.get("kind") != "host_project_post_write_observation" or
                    latest.get("read_attempt") != 2 or
                    latest.get("project_presence") != "absent" or
                    first.get("kind") != "host_project_post_write_observation" or
                    first.get("read_attempt") != 1 or
                    first.get("project_presence") != "absent" or
                    applied.get("kind") != "native_tool_result" or
                    host_tool_access.get(applied.get("tool")) != "write" or
                    latest.get("triggered_by_native_tool") != applied.get("tool") or
                    first.get("triggered_by_native_tool") != applied.get("tool") or
                    event.get("triggered_by_native_tool") != applied.get("tool") or
                    event.get("bounded_read_attempts") != 2 or
                    event.get("claimed_project_success_unconfirmed") is not True or
                    event.get("no_model_selected_mutation") is not True or
                    event.get("no_automatic_write_retry") is not True):
                raise NativeJournalError("Untrusted inconsistent post-write state claim")
            continue
        if kind == "model_protocol_response_rejected":
            # A malformed actual model JSON object is not a selected tool
            # action. Exactly two bounded text-only correction opportunities,
            # no native dispatch, no invented project state or write evidence.
            model_protocol_rejections += 1
            duration = event.get("measured_model_wall_ms")
            turn = event.get("turn")
            if (pending is not None or model_protocol_rejections > 2 or
                    type(turn) is not int or turn <= last_model_protocol_rejection_turn or
                    type(duration) not in (int, float) or
                    not math.isfinite(duration) or duration < 0 or
                    (type(event.get("reason_code")) is not str or
                     event["reason_code"] not in MODEL_OUTPUT_REJECTION_CODES) or
                    event.get("no_native_dispatch") is not True or
                    event.get("remaining_model_output_corrections") != (
                        2 - model_protocol_rejections) or
                    event.get("creative_quality_independently_approved") is not False):
                raise NativeJournalError("Unsafe or fabricated model-output recovery record")
            last_model_protocol_rejection_turn = turn
            continue
        if kind == "model_decision_failed":
            duration = event.get("measured_model_wall_ms")
            if (pending is not None or i != len(events) - 1 or
                    event.get("no_automatic_retry") is not True or
                    event.get("creative_quality_independently_approved") is not False or
                    not isinstance(event.get("error_type"), str) or
                    not event["error_type"] or
                    type(duration) not in (int, float) or
                    not math.isfinite(duration) or duration < 0):
                raise NativeJournalError("Model inference failure has invalid terminal evidence")
            # Keep prior immutable journals compatible: older terminal events
            # have no code. New code-bearing events must use the finite
            # provider protocol enumeration, never arbitrary model text.
            if ("reason_code" in event and
                    (type(event["reason_code"]) is not str or
                     event["reason_code"] not in MODEL_OUTPUT_REJECTION_CODES)):
                raise NativeJournalError("Invalid terminal model rejection category")
            terminal = kind
            finished = True
            continue
        if kind in ("discovered", "native_tool_schema"):
            if pending is not None:
                raise NativeJournalError("Tool catalog interleaved with unfinished native operation")
            if kind == "native_tool_schema":
                tied = event.get("selected_from_noninvokable_search_tie")
                if tied not in (None, False, True) or type(tied) not in (type(None), bool):
                    raise NativeJournalError("Malformed ambiguous candidate inspection claim")
                if tied is True:
                    if event.get("tool") not in latest_inspectable_tied_candidates:
                        raise NativeJournalError(
                            "Native schema was not chosen from a host-granted tied candidate")
                    latest_inspectable_tied_candidates = []
            continue
        if kind == "host_capability_frontier":
            tools = event.get("result_tool_names")
            prior = events[i - 1] if i > 0 else {}
            if (i != 2 or pending is not None or
                    prior.get("kind") != "host_project_bootstrap_observation" or
                    prior.get("project_presence") != "absent" or
                    event.get("trusted_machine_fact") != "project_open" or
                    event.get("host_observed_value") is not False or
                    not _sha(event.get("catalog_revision")) or
                    event.get("no_native_dispatch") is not True or
                    not isinstance(tools, list) or not 1 <= len(tools) <= 4 or
                    any(not isinstance(tool, str) or tool not in host_tool_access
                        for tool in tools) or len(set(tools)) != len(tools)):
                raise NativeJournalError("Untrusted or fabricated initial machine affordance")
            continue
        if kind == "capability_searched":
            tools = event.get("result_tool_names")
            inspected = event.get("inspectable_candidate_tool_names", [])
            if (pending is not None or
                    not _sha(event.get("query_sha256")) or
                    not _sha(event.get("catalog_revision")) or
                    event.get("no_native_dispatch") is not True or
                    not isinstance(tools, list) or len(tools) > 8 or
                    any(not isinstance(tool, str) or tool not in host_tool_access
                        for tool in tools) or len(set(tools)) != len(tools) or
                    not isinstance(inspected, list) or len(inspected) > 6 or
                    any(not isinstance(tool, str) or tool not in host_tool_access
                        for tool in inspected) or len(set(inspected)) != len(inspected) or
                    (inspected and (tools or set(inspected).intersection(tools)))):
                raise NativeJournalError("Search fabricated an ungranted native capability")
            latest_inspectable_tied_candidates = inspected[:]
            continue
        if kind == "model_finish_rejected":
            # This is a model-selected finish REFUSED by the owner host: no
            # native dispatch and no claim that artistic work was completed.
            missing = missing_evidence(events[:i])
            if (pending is not None or event.get("no_native_dispatch") is not True or
                    not missing or event.get("missing_completion_evidence") != missing):
                raise NativeJournalError("Unproven or fabricated completion refusal")
            continue
        if kind == "model_action_rejected":
            # Input-schema preflight rejected a model proposal BEFORE any RPC.
            # This is safe to correct, unlike an unknown native write result.
            # Never count preflight rejection as an editor operation.
            if (pending is not None or
                    event.get("tool") not in host_tool_access or
                    not _sha(event.get("inputs_sha256")) or
                    event.get("no_native_dispatch") is not True or
                    not isinstance(event.get("validation_keyword"), str) or
                    not 1 <= len(event["validation_keyword"]) <= 64 or
                    (event.get("schema_location") is not None and
                     (not isinstance(event["schema_location"], str) or
                      len(event["schema_location"]) > 512))):
                raise NativeJournalError("Model preflight rejection lacks proof of no native dispatch")
            continue
        if kind == "native_tool_submitted":
            if pending is not None:
                raise NativeJournalError("Second tool submitted before native outcome")
            tool = event.get("tool")
            # Historic receipts carry a plaintext reason. New receipts carry
            # a digest and exact byte length, so model-authored text (which
            # might quote private briefs/assets) does not leak into journals.
            old_reason = event.get("model_reason")
            private_reason = event.get("model_reason_sha256")
            private_len = event.get("model_reason_utf8_bytes")
            legacy = (isinstance(old_reason, str) and bool(old_reason.strip()) and
                      private_reason is None and private_len is None)
            hashed = (_sha(private_reason) and type(private_len) is int and
                      1 <= private_len <= 262144 and old_reason is None)
            if (not isinstance(tool, str) or tool not in host_tool_access or
                    not _sha(event.get("inputs_sha256")) or not (legacy or hashed)):
                raise NativeJournalError("Native operation lacks model intent or host grant")
            pending = (event.get("turn"), tool, host_tool_access[tool])
            continue
        if kind in ("native_tool_result", "native_tool_preview",
                    "native_tool_reported_error", "native_tool_uncertain_outcome",
                    "native_observation_rejected", "native_read_tool_reported_error",
                    "host_tool_rejected_before_dispatch"):
            if pending is None or (event.get("turn"), event.get("tool")) != pending[:2]:
                raise NativeJournalError("Native outcome does not match a submitted call")
            turn, tool, access = pending
            pending = None
            if kind == "host_tool_rejected_before_dispatch":
                if (not host_pre_dispatch_rejections or
                        events[0].get("host_pre_dispatch_rejections") is not True or
                        event.get("no_native_dispatch") is not True or
                        event.get("no_automatic_retry") is not True or
                        type(event.get("rejection_code")) is not str or
                        event["rejection_code"] not in HOST_REJECTION_FEEDBACK or
                        event.get("inputs_sha256") != events[i - 1].get("inputs_sha256") or
                        events[i - 1].get("kind") != "native_tool_submitted"):
                    raise NativeJournalError("Host pre-dispatch rejection lacks trusted bound receipt")
                continue
            if kind == "native_tool_preview":
                # The native application acknowledged *a proposed plan*, not
                # an applied edit. It has no authority to advance write proof.
                # Its exact bounded text remains hash-attested; physical
                # mutation proof requires a distinct later native result.
                hashes = event.get("text_sha256")
                if (access != "write" or
                        event.get("host_reported_preview_only") is not True or
                        event.get("no_accepted_write_evidence") is not True or
                        event.get("human_or_artistic_quality_approved") is not False or
                        not isinstance(hashes, list) or len(hashes) != 1 or
                        not all(_sha(x) for x in hashes)):
                    raise NativeJournalError("Native preview was forged as an applied write")
                continue
            if kind == "native_read_tool_reported_error":
                destination = event.get(DESTINATION_FIELD)
                if (destination is not None and (
                        not _sha(destination) or access != "read" or
                        tool not in destination_reads)):
                    raise NativeJournalError("Invalid failed native export read binding")
                # This branch is only valid for a host-attested READ. Failed
                # reads are not positive native evidence and grant no ability
                # to advance artistic/export/source-completion counters.
                digest = event.get("error_sha256")
                flag = event.get("error_text_exceeded_evidence_budget")
                preview_failure = event.get("host_source_attested_preview_only") is True
                if preview_failure:
                    if (access != "write" or tool not in preview_error_tools or
                            flag is not False or not _sha(digest) or
                            events[i - 1].get("kind") != "native_tool_submitted" or
                            events[i - 1].get("host_source_attested_preview_only") is not True or
                            event.get("no_automatic_retry") is not True or
                            event.get("no_accepted_write_evidence") is not True or
                            any(event.get(key) for key in (
                                "host_application_write_acknowledged",
                                "independently_verified_export_sha256", "observed_export_sha256"))):
                        raise NativeJournalError("Recoverable preview failure lacks independent source/intent proof")
                elif access != "read":
                    raise NativeJournalError("Write error cannot be audited as a failed read")
                if (event.get("host_attested_read_only") is not True or
                        event.get("no_successful_native_observation") is not True or
                        type(flag) is not bool or
                        ((digest is None) != flag) or
                        (digest is not None and not _sha(digest))):
                    raise NativeJournalError("Untrusted or malformed recoverable read failure")
                if destination is not None and (
                        tool == _EXPORT or tool in _FRAME_OBSERVERS):
                    revoked = fresh_verified_by_destination.pop(destination, None)
                    if revoked is not None:
                        # A single stale path cannot erase an independent
                        # verification of the same bytes at a different path.
                        if revoked not in fresh_verified_by_destination.values():
                            fresh_verified.discard(revoked)
                        # Re-observation is needed after any failed decoder
                        # read; an older preview cannot certify this file.
                        fresh_frames.discard(revoked)
                continue
            if kind == "native_tool_result":
                path, scope = event.get(DESTINATION_FIELD), event.get(SCOPE_FIELD)
                if ((path is not None and (not _sha(path) or
                        tool not in ({RENDER_TOOL} | destination_reads))) or
                        (scope is not None and (not _sha(scope) or path is None or tool != RENDER_TOOL)) or
                        (tool == RENDER_TOOL and path is not None and (scope is None or access != "write"))):
                    raise NativeJournalError("Invalid native render destination or timeline binding")
                if AV_REVIEW_FIELD in event and (not requires_av_review or path is None or
                        access != "read" or not valid_av_review_values(tool, event[AV_REVIEW_FIELD])):
                    raise NativeJournalError("Invalid native audiovisual review evidence")
                if ((AV_WINDOW_AUDIO_FIELD in event) !=
                        (tool == ACTIVE_AV_WINDOW and AV_REVIEW_FIELD in event) or
                        (AV_WINDOW_AUDIO_FIELD in event and av_window_audio_values(event) is None)):
                    raise NativeJournalError("Invalid combined audiovisual window evidence")
                if ((AV_PCM_FIELD in event) !=
                        (tool in (AUDIO_ENVELOPE, ACTIVE_AV_WINDOW) and AV_REVIEW_FIELD in event) or
                        (AV_PCM_FIELD in event and not _sha(event[AV_PCM_FIELD]))):
                    raise NativeJournalError("Invalid decoded audio checksum")
                if (SAVED_RENDER_FIELD in event) != (SAVED_RENDER_OPTIONS_FIELD in event):
                    raise NativeJournalError("Invalid saved project render binding")
                if (SAVED_RENDER_MEDIA_FIELD in event and
                        (SAVED_RENDER_FIELD not in event or
                         not _sha(event[SAVED_RENDER_MEDIA_FIELD]))):
                    raise NativeJournalError("Invalid render-time native media digest")
                if {SAVED_RENDER_FIELD, SAVED_RENDER_FAILURE} & event.keys():
                    if (not requires_av_review or tool != RENDER_TOOL or scope is None
                            or next((name for _, name in reversed(writes) if name != RENDER_TOOL),
                                    None) != "save_project"):
                        raise NativeJournalError("Invalid saved project render binding")
                    if SAVED_RENDER_FAILURE in event:
                        if (event[SAVED_RENDER_FAILURE] is not True or SAVED_RENDER_FIELD in event
                                or i != len(events) - 1):
                            raise NativeJournalError("Invalid or nonterminal render snapshot failure")
                        terminal = "native_render_snapshot_failed"
                        finished = True
                    elif not (_sha(event[SAVED_RENDER_FIELD]) and _sha(event[SAVED_RENDER_OPTIONS_FIELD])):
                        raise NativeJournalError("Invalid saved project render binding")
                if event.get("human_or_artistic_quality_approved") is not False:
                    raise NativeJournalError("Technical tool output cannot assert artistic approval")
                if (not isinstance(event.get("text_sha256"), list) or
                        any(not _sha(d) for d in event["text_sha256"]) or
                        not isinstance(event.get("image_sha256"), list) or
                        any(not _sha(d) for d in event["image_sha256"])):
                    raise NativeJournalError("Native data has malformed source checksums")
                if (tool == TIMED_FRAMES and AV_REVIEW_FIELD in event and
                        len(event["image_sha256"]) != len(event[AV_REVIEW_FIELD])):
                    raise NativeJournalError("Timed audiovisual evidence does not match frame count")
                new_sha = event.get("independently_verified_export_sha256")
                seen_sha = event.get("observed_export_sha256")
                if access == "write":
                    latest_inspectable_tied_candidates = []
                    # This auditor reads a bounded journal, not the raw host
                    # connection. Demand the control loop's explicit app-level
                    # acknowledgment and tie its receipt hash to the recorded
                    # native response digest before crediting a write. This
                    # remains journal *internal* proof, not a cryptographic
                    # signature from the upstream editor.
                    if (event.get("host_application_write_acknowledged") is not True or
                            len(event["text_sha256"]) != 1 or
                            event.get("host_application_write_receipt_sha256") !=
                            event["text_sha256"][0] or
                            event["image_sha256"] or
                            event.get("audio_sha256") is not None):
                        raise NativeJournalError(
                            "Native write has no bounded application acknowledgment receipt")
                    writes.append((i, tool))
                    if saw_verified_frame and tool in host_content_revision_tools:
                        post_observation_write = True
                    if observed:
                        observed_then_written.append((i, tool))
                    fresh_verified.clear()
                    fresh_frames.clear()
                    fresh_verified_by_destination.clear()
                if new_sha is not None:
                    if tool != _EXPORT or not _sha(new_sha):
                        raise NativeJournalError("Fake physical export verification attribution")
                    verified.add(new_sha)
                    fresh_verified.add(new_sha)
                    if path is not None:
                        previous = fresh_verified_by_destination.get(path)
                        if previous is not None and previous != new_sha:
                            if previous not in (digest for dest, digest in
                                    fresh_verified_by_destination.items() if dest != path):
                                fresh_verified.discard(previous)
                            fresh_frames.discard(previous)
                        fresh_verified_by_destination[path] = new_sha
                if seen_sha is not None:
                    if tool not in _OBSERVERS or not _sha(seen_sha) or seen_sha not in verified:
                        raise NativeJournalError("Unverified exported media was observed")
                    observed.setdefault(seen_sha, set()).add(tool)
                    if seen_sha in fresh_verified and tool in _FRAME_OBSERVERS:
                        fresh_frames.add(seen_sha)
                        saw_verified_frame = True
                if tool == _EXPORT and new_sha is None:
                    raise NativeJournalError("No physical export proof on successful verification")
                if tool in _OBSERVERS and seen_sha is None:
                    raise NativeJournalError("Native A/V observation lacks export provenance")
                # A source-pinned native timeline JPEG is a legitimate
                # read-only creative preview, NOT a physically decoded MP4.
                # Never allow its hash to satisfy observed_export_sha256 or
                # the stronger verified-export-frame completion evidence.
                timeline_preview = event.get(
                    "native_timeline_preview_unverified_export")
                if timeline_preview is not None and (
                        timeline_preview is not True or
                        tool != "inspect_timeline_frame" or access != "read" or
                        seen_sha is not None or new_sha is not None or
                        len(event.get("image_sha256", [])) != 1 or
                        event.get("audio_sha256") is not None):
                    raise NativeJournalError(
                        "Native timeline JPEG cannot masquerade as verified export")
                body_picture_sha = event.get("body_picture_source_sha256")
                if ((tool == BODY_PICTURE_TOOL) != (body_picture_sha is not None) or
                        (body_picture_sha is not None and (
                            not _sha(body_picture_sha) or access != "read" or
                            seen_sha is not None or new_sha is not None or
                            len(event.get("image_sha256", [])) != 1 or
                            event.get("audio_sha256") is not None))):
                    raise NativeJournalError("BODY picture cannot masquerade as verified video export")
                if bool(event.get("image_sha256")) != (
                        tool in _FRAME_OBSERVERS or timeline_preview is True or
                        body_picture_sha is not None):
                    raise NativeJournalError("Native visual evidence mismatches sensor identity")
                audio_sha = event.get("audio_sha256")
                if audio_sha is not None:
                    if tool != _AUDIO or not _sha(audio_sha):
                        raise NativeJournalError("Unknown tool forged an audio recording")
                if tool == _AUDIO and audio_sha is None:
                    raise NativeJournalError("Native WAV is absent")
            else:
                if access == "write" and kind == "native_observation_rejected":
                    # A rejected result might follow a completed write; cannot
                    # assume it was rolled back. Always terminate.
                    pass
                if not event.get("must_reconcile_native_state"):
                    raise NativeJournalError("Failed operation lacks reconciliation warning")
                if i != len(events) - 1:
                    raise NativeJournalError("Native error was followed by unsafe operations")
                terminal = kind
                finished = True
            continue
        if kind == "model_finished":
            if pending is not None or missing_evidence(events[:i]):
                raise NativeJournalError("Model finished with an unresolved native write")
            # Preserve old valid journal compatibility, but require new
            # private-summary receipts to have a real SHA and length, never
            # a mixture that hides an unexamined raw-text leakage.
            old_summary = event.get("summary")
            private_sha = event.get("summary_sha256")
            private_len = event.get("summary_utf8_bytes")
            legacy = (isinstance(old_summary, str) and bool(old_summary.strip()) and
                      private_sha is None and private_len is None)
            hashed = (_sha(private_sha) and type(private_len) is int and
                      1 <= private_len <= 262144 and old_summary is None)
            if (event.get("creative_quality_independently_approved") is not False or
                    i != len(events) - 1 or not (legacy or hashed)):
                raise NativeJournalError("Model statement cannot approve artistic quality")
            terminal = kind
            finished = True
            continue
        raise NativeJournalError("Unknown or unreviewed native journal event")

    if pending is not None:
        raise NativeJournalError("Native outcome absent; the last write may have occurred")
    report = {
        "schema": 1,
        "journal_chain_structurally_valid": True,
        "host_completion_policy_independently_matched": expected_required_evidence is not None,
        "event_count": len(events),
        "recorded_native_write_result_count": len(writes),
        "export_digests_independently_reported_by_native_host": sorted(verified),
        "observed_verified_export_digests": sorted(observed),
        "model_selected_writes_after_first_verified_observation": len(observed_then_written),
        "model_reported_end_state": terminal or "turn_budget_without_explicit_finish",
        "real_neural_model_weights_or_inference_independently_attested": False,
        "physical_media_bytes_redecoded_by_this_audit": False,
        "source_rights_independently_verified": False,
        "video_editing_capability_complete": False,
        "human_or_artistic_quality_approved": False,
    }
    if REVIEWED_RENDER_PAIR in required:
        report["reviewed_native_render_pair"] = reviewed_render_pair(events, host_content_revision_tools)
    if requires_av_review:
        report["reviewed_native_audiovisual_pair"] = reviewed_render_pair(
            events, host_content_revision_tools, audiovisual=True)
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--journal", type=Path, required=True)
    p.add_argument("--host-editor-config", type=Path, required=True)
    p.add_argument("--trust-host-pre-dispatch-rejections", action="store_true",
                   help="Attest the journal used the trusted BODY MCP bridge, not a raw native/plugin session")
    p.add_argument("--native-source", type=Path,
                   help="Independently attest pinned native content diagnostics used in this session")
    args = p.parse_args()
    from .body_editor_policy import load_editor_config
    # The SAME real policy loader that launches the editor validates grants
    # and roots. Extra ZX7 sensor names are inserted ONLY when the actual
    # host config enabled them and the read capability was owner-granted.
    config = load_editor_config(args.host_editor_config)
    grants = {name: access for name, access in config.allowed_tools.items()
              if access in config.allowed_access}
    if config.verify_native_exports and "read" in config.allowed_access:
        extras = {_EXPORT, *_OBSERVERS}
        if any(name in grants for name in extras):
            raise NativeJournalError("Namespaced BODY sensors collide with native grants")
        grants.update({name: "read" for name in extras})
    preview_error_tools = ()
    if args.native_source is not None:
        from .native_editor_diagnostics import native_content_diagnostics_source_verified
        if not native_content_diagnostics_source_verified(args.native_source):
            raise NativeJournalError("Native diagnostics source cannot be independently attested")
        from .native_editor_source_pin import (
            pinned_electron_marker_previews, pinned_electron_asset_placement_previews,
            pinned_electron_clip_edit_previews, pinned_electron_plan_previews,
        )
        preview_error_tools = (pinned_electron_marker_previews(args.native_source, grants) +
            pinned_electron_asset_placement_previews(args.native_source, grants) +
            pinned_electron_clip_edit_previews(args.native_source, grants) +
            pinned_electron_plan_previews(args.native_source, grants))
        if "read" in config.allowed_access and grants.get("get_timeline") == "read":
            grants["zx7_inspect_native_content"] = "read"
    outcome = audit_native_journal(read_native_journal(args.journal),
                                   host_tool_access=grants,
                                   host_pre_dispatch_rejections=args.trust_host_pre_dispatch_rejections,
                                   host_verified_preview_error_tools=preview_error_tools)
    print(json.dumps(outcome, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
