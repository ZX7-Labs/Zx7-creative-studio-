"""Offline physical first export from an actual archived native A/V model project.

No inference, no authored creative revision, no owner media or model input.
Only the declared host-owned delivery profile is used for this one fixture.
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import math
import os
from pathlib import Path
import struct
import subprocess
import sys
import time

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from scripts.run_nvidia_native_trial import (
    decode_trial_export, trial_delivery_profile_compliant, verify_saved_native_trial,
)
from studio_next.native_creative_control import _native_source_audio_preexport_state
from studio_next.native_editor_identity import pinned_native_editor_identity_policy
from studio_next.native_editor_session import (
    attest_owner_body_source, editor_runtime_path, native_editor_child_environment,
    native_session_grants,
)
from studio_next.capability_gateway import CapabilityGateway
from studio_next.capability_mcp_session import CombinedCapabilityMcpSession
from studio_next.capability_session_budget import CapabilitySessionBudget


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def receipt(response, tool):
    """Parse one trusted-host MCP text receipt; never print raw native media."""
    if response.is_error or len(response.content) != 1:
        raise RuntimeError("Native operation refused or ambiguous: " + tool)
    block = response.content[0]
    if block.type != "text" or not isinstance(block.text, str) or len(block.text) > 4_000_000:
        raise RuntimeError("Native operation returned unsupported receipt: " + tool)
    try:
        value = json.loads(block.text)
    except (ValueError, TypeError):
        raise RuntimeError("Native operation returned invalid JSON: " + tool) from None
    if not isinstance(value, dict):
        raise RuntimeError("Native receipt is not a JSON object: " + tool)
    return value


def audio_rms(path: Path) -> tuple[int, float]:
    decoded = subprocess.run(
        ["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-i", str(path),
         "-map", "0:a:0", "-vn", "-ac", "1", "-ar", "48000",
         "-f", "f32le", "-"], timeout=45, check=True, capture_output=True).stdout
    if not 0 < len(decoded) <= 8 * 1024 * 1024 or len(decoded) % 4:
        raise ValueError("Native export has invalid audio PCM length")
    frames = len(decoded) // 4
    total = 0.0
    for item in struct.iter_unpack("<f", decoded):
        sample = item[0]
        if not math.isfinite(sample):
            raise ValueError("Native export has nonfinite audio")
        total += sample * sample
    rms = math.sqrt(total / frames)
    if not (0.0001 < rms < 1):
        raise ValueError("Native export has absent or digitally silent sound")
    return frames, rms


async def verify_native_export(workspace: Path, editor_source: Path,
                               xvfb: str, display: str, expected_project_sha: str) -> dict:
    workspace = workspace.resolve(strict=True)
    editor_source = editor_source.resolve(strict=True)
    if workspace.is_symlink() or not workspace.is_dir() or editor_source.is_symlink():
        raise ValueError("Native source and workspace must be real isolated directories")
    before = verify_saved_native_trial(workspace, require_audio=True)
    if (before["native_project_sha256"] != expected_project_sha or
            before["verified_source_backed_video_clips"] != 1 or
            before["verified_source_backed_audio_clips"] != 1):
        raise ValueError("Saved trial project/source identity differs from admitted archive")
    projects = list((workspace / "projects").glob("*/project.comfystudio"))
    if len(projects) != 1 or projects[0].is_symlink():
        raise ValueError("Restore must contain exactly one saved native project")
    project = projects[0].parent.resolve(strict=True)
    output = workspace / "outputs" / "resumed-native-source-first-cut.mp4"
    if output.exists() or output.is_symlink():
        raise ValueError("Never overwrite an earlier native output")

    config_path = workspace / "host-grants.json"
    settings = json.loads(config_path.read_text(encoding="utf-8"))
    allowed = settings.get("allowed_tools")
    if (not isinstance(allowed, dict) or allowed.get("get_project") != "read" or
            allowed.get("get_timeline") != "read" or allowed.get("export_timeline") != "write" or
            allowed.get("create_project") != "write"):
        raise ValueError("Native fixture does not have expected scoped host grants")
    del allowed["create_project"]
    allowed["open_project"] = "write"
    config_path.write_text(json.dumps(settings, indent=2), encoding="utf-8")

    grants = native_session_grants(settings, editor_source)
    body = attest_owner_body_source(workspace, configuration=settings, provider="local")
    params = StdioServerParameters(
        command="node", args=[
            str(editor_runtime_path("mcp.mjs")),
            "--source", str(editor_source),
            "--config", str(config_path),
            "--state", str(workspace / "state"),
            "--python", sys.executable,
            "--xvfb-binary", xvfb,
            "--display", display,
        ], cwd=Path(__file__).resolve().parents[1],
        env=native_editor_child_environment(),
    )
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write, read_timeout_seconds=120) as raw:
            await raw.initialize()
            budget = CapabilitySessionBudget(max_calls=85, max_writes=2)
            identity = pinned_native_editor_identity_policy(
                editor_source, grants, raw,
                reserve_read=lambda: budget.reserve(source="editor", access="read"))
            if not identity or not identity.get("fence"):
                raise RuntimeError("Pinned native identity admission refused")
            gateway = CapabilityGateway({
                "editor": (raw, grants, {}, None, {}, identity),
                "zx7": (body, body.trusted_grants),
            }, session_budget=budget)
            await gateway.refresh()
            session = CombinedCapabilityMcpSession(
                gateway, "editor", "zx7",
                require_model_native_observation_for=("editor",))
            tools = {t.name for t in (await session.list_tools()).tools}
            required = {"open_project", "get_project", "get_timeline",
                        "export_timeline", "zx7_verify_native_export"}
            if not required.issubset(tools):
                raise RuntimeError("Pinned native source is missing declared export tools")

            async def invoke(name, inputs):
                return receipt(await session.call_tool(name, inputs), name)

            opened = await invoke("open_project", {
                "projectPath": str(project), "previewOnly": False})
            if opened.get("success") is not True or opened.get("action") != "open_project":
                raise RuntimeError("Native editor did not acknowledge owner-selected project")
            for attempt in range(12):
                current = await invoke("get_project", {})
                observed = current.get("project")
                actual_path = observed.get("path") if isinstance(observed, dict) else None
                if isinstance(actual_path, str) and Path(actual_path).resolve() == project:
                    break
                if attempt == 11:
                    raise RuntimeError("Native project open was not confirmed; never replay write")
                await asyncio.sleep(.2)
            timeline = await invoke("get_timeline", {"includeClips": True, "limit": 1000})
            if (type(timeline.get("clips")) is not list or
                    len(timeline["clips"]) != 2):
                raise RuntimeError("Opened saved project lost its editable original clips")
            export_inputs = {
                "outputPath": str(output), "target": "h264_project",
                "width": 640, "height": 360, "fps": 24,
                "range": "custom", "startSeconds": 0, "endSeconds": 6,
                "includeAudio": True, "previewOnly": False,
            }
            if _native_source_audio_preexport_state(
                    [json.dumps(timeline)], active_timeline_id=timeline.get("id"),
                    export_inputs=export_inputs) != "present":
                raise ValueError("Native pre-export read did not prove active source audio")
            if digest(project / "project.comfystudio") != expected_project_sha:
                raise RuntimeError("Native editor modified saved source before owner export")

            export_ack = await invoke("export_timeline", export_inputs)
            if not export_ack:
                raise RuntimeError("Native export did not return an acknowledgment")
            # Only poll physical outputs. Repeating an uncertain export is prohibited.
            deadline = time.monotonic() + 110
            decoded = None
            while time.monotonic() < deadline:
                if output.is_file() and not output.is_symlink() and output.stat().st_size > 4000:
                    try:
                        candidate = decode_trial_export(output)
                        if trial_delivery_profile_compliant(candidate):
                            decoded = candidate
                            break
                    except (ValueError, OSError, subprocess.CalledProcessError):
                        pass
                await asyncio.sleep(.5)
            if decoded is None:
                raise RuntimeError("Actual native editor produced no independently decoded 6-second cut")
            audio_samples, rms = audio_rms(output)
            checked = await invoke("zx7_verify_native_export", {
                "path": str(output),
                "expected": {"width": 640, "height": 360,
                             "duration_seconds": 6, "require_audio": True},
            })
            if (checked.get("physical_export_verified") is not True or
                    checked.get("native_export_sha256") != digest(output)):
                raise RuntimeError("Host/native independent verification did not bind export bytes")
            after = verify_saved_native_trial(workspace, require_audio=True)
            if after["native_project_sha256"] != expected_project_sha:
                raise RuntimeError("Native export mutated the verified original saved project")
            return {
                "selected_saved_project_sha256": expected_project_sha,
                "source_video_clips": after["verified_source_backed_video_clips"],
                "source_audio_clips": after["verified_source_backed_audio_clips"],
                "first_real_native_export_sha256": digest(output),
                "independently_decoded_picture_frames": len(decoded.presentation),
                "first_export_profile_compliant": True,
                "decoded_sound_mono_samples": audio_samples,
                "decoded_sound_rms": round(rms, 6),
                "model_creative_decisions": 0,
                "host_only_mechanical_export": True,
                "professional_creative_acceptance": False,
            }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--xvfb-binary", required=True)
    parser.add_argument("--display", required=True)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--expected-project-sha256", required=True)
    args = parser.parse_args()
    result = asyncio.run(verify_native_export(
        args.workspace, args.source, args.xvfb_binary, args.display,
        args.expected_project_sha256))
    if args.evidence.exists() or args.evidence.is_symlink():
        raise ValueError("Refusing to overwrite existing native proof")
    args.evidence.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print("ACTUAL RESTORED NATIVE PROJECT REOPEN + SOURCE-BOUND AUDIBLE EXPORT VERIFIED")
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
