"""Strict, numeric-only model/native turn and first-export budget diagnostics.

A diagnostic is not a creative acceptance certificate. Never echo model
arguments, prompts, source paths, hashes, native text or provider responses.
"""
from __future__ import annotations

import math
import re

_SHA = re.compile(r"[0-9a-f]{64}\Z")
_KINDS = re.compile(r"[a-z_]{1,64}\Z")
_ACTION = {
    "capability_searched": "search",
    "discovered": "discover",
    "native_tool_schema": "describe",
    "native_tool_submitted": "invoke",
    "model_action_rejected": "rejected",
    "host_tool_rejected_before_dispatch": "host_rejected",
    "model_finish_rejected": "finish_rejected",
    "model_finished": "finish",
    "model_protocol_response_rejected": "malformed_model_output",
    "model_decision_failed": "model_error",
}
_NATIVE_DURATION = {
    "native_tool_result", "native_tool_reported_error",
    "native_read_tool_reported_error", "native_tool_uncertain_outcome",
    "native_tool_preview", "native_observation_rejected",
}
_STATUS = {
    "turn_budget_exhausted", "model_finished_unverified",
    "model_decision_failed", "model_protocol_response_rejected",
    "native_tool_uncertain_outcome",
}


def _duration(value):
    if (type(value) not in (int, float) or not math.isfinite(value) or
            not 0 <= value <= 3_600_000):
        raise ValueError("Invalid bounded model/native timing")
    return float(value)


def _verified_pair(pair, verified):
    if type(pair) is not list or len(pair) != 2:
        return False
    exports, destinations = [], []
    for item in pair:
        fields = ("export_sha256", "destination_sha256", "timeline_sha256")
        if (type(item) is not dict or any(
                type(item.get(k)) is not str or _SHA.fullmatch(item[k]) is None
                for k in fields)):
            return False
        exports.append(item["export_sha256"])
        destinations.append(item["destination_sha256"])
    return (exports[0] != exports[1] and destinations[0] != destinations[1]
            and set(exports).issubset(verified))


def summarize_trial_decisions(events, evaluation):
    """Aggregate trusted host-journal categories without returning source text."""
    if (type(events) is not list or not 1 <= len(events) <= 1024 or
            type(evaluation) is not dict):
        raise ValueError("Missing bounded trial evidence")
    cap = evaluation.get("qualification_turn_cap")
    status = evaluation.get("status")
    first = evaluation.get("first_native_av_export_qualified")
    expected_sha = evaluation.get("qualified_export_sha256")
    host_satisfied = evaluation.get("host_evidence_satisfied")
    if (type(cap) is not int or not 1 <= cap <= 64 or
            type(status) is not str or status not in _STATUS or
            type(first) is not bool or type(host_satisfied) is not bool or
            type(evaluation.get("artistic_quality_approved")) is not bool or
            ((first and (type(expected_sha) is not str or
                         _SHA.fullmatch(expected_sha) is None)) or
             (not first and expected_sha is not None))):
        raise ValueError("Invalid or inconsistent native terminal evaluation")
    model_actions, model_turns = {}, set()
    model_ms = native_ms = 0.0
    verified, first_turn = set(), None
    acknowledged = 0
    for i, event in enumerate(events):
        if (type(event) is not dict or type(event.get("sequence")) is not int or
                event["sequence"] != i or type(event.get("kind")) is not str or
                _KINDS.fullmatch(event["kind"]) is None or
                (event["kind"] == "session_started") != (i == 0)):
            raise ValueError("Untrusted native journal sequence")
        kind = event["kind"]
        turn = event.get("turn")
        if "turn" in event and (type(turn) is not int or not 0 <= turn < cap):
            raise ValueError("Out-of-budget native model turn")
        if "measured_model_wall_ms" in event:
            wall = _duration(event["measured_model_wall_ms"])
            if kind in _ACTION:
                model_ms += wall
        if "measured_native_mcp_wall_ms" in event:
            wall = _duration(event["measured_native_mcp_wall_ms"])
            if kind in _NATIVE_DURATION:
                native_ms += wall
        if kind in _ACTION:
            if turn is None:
                raise ValueError("Model decision lacks a turn")
            key = _ACTION[kind]
            model_actions[key] = model_actions.get(key, 0) + 1
            model_turns.add(turn)
        if kind == "native_tool_result":
            if event.get("host_application_write_acknowledged") is True:
                acknowledged += 1
            sha = event.get("independently_verified_export_sha256")
            if type(sha) is str and _SHA.fullmatch(sha):
                verified.add(sha)
                if first and sha == expected_sha and first_turn is None:
                    first_turn = turn
    accepted = host_satisfied and _verified_pair(
        evaluation.get("reviewed_native_audiovisual_pair"), verified)
    return {
        "declared_turn_cap": cap,
        "observed_model_turns": len(model_turns),
        "model_wall_ms": round(model_ms, 3),
        "native_mcp_wall_ms": round(native_ms, 3),
        "model_actions": dict(sorted(model_actions.items())),
        "native_acknowledged_write_receipts": acknowledged,
        "distinct_native_verified_exports": len(verified),
        "first_export_verified_turn": first_turn,
        "remaining_model_turn_slots_after_first_export": (
            cap - first_turn - 1 if first_turn is not None else None),
        "source_backed_first_export_qualified": first and first_turn is not None,
        "terminal_model_status": status,
        "host_evidence_satisfied": host_satisfied,
        "autonomous_reviewed_pair_accepted": accepted,
        "professional_creative_quality_approved": False,
        "next_gate": ("independent_professional_quality_review" if accepted else
                      "model_observed_intentional_revised_av"),
    }
