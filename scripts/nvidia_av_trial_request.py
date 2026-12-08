"""Admission for a NEW, explicitly reviewed, synthetic-only NVIDIA A/V trial.

No inference, API call, media inspection or secret access. The historical
visual-only request is spent and is deliberately not accepted for A/V.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re

from studio_next.nvidia_native_tool_model import NVIDIA_OMNI_AUDIO_MODEL_ID
from scripts.nvidia_smoke_request import SmokeRequestError, _unique_json
from scripts.run_nvidia_native_trial import _ALLOWED_MODEL, _QUALIFICATION_MAX_TURNS, _TRIAL_MAX_TURNS


_FIELDS = frozenset({
    "schema", "kind", "model_id", "synthetic_only",
    "cloud_synthetic_frames_allowed", "cloud_numerical_audio_diagnostics_allowed",
    "owner_media_allowed", "max_turns", "request_id", "run_authorized",
})
_KIND = "nvidia-synthetic-native-audiovisual-revision"


def validate_av_trial_request(path: Path, *, dispatch_request_id: str, qualification=False,
                              resume_bundle_sha256=None) -> str:
    """Require an exact, uniquely identified new grant before paid model access.

    Human-reviewed Git content plus matching explicit workflow_dispatch input
    is required. A request is NOT cryptographic authorisation or a durable
    one-use token; GitHub access policy and manual oversight remain essential.
    """
    if (type(dispatch_request_id) is not str or not
            re.fullmatch(r"[A-Za-z0-9_-]{16,80}", dispatch_request_id)):
        raise SmokeRequestError("Missing explicit bounded audiovisual dispatch identity")
    path = Path(path)
    if (path.is_symlink() or not path.is_file() or not
            0 < path.stat().st_size <= 2048):
        raise SmokeRequestError("No safe new audiovisual model request")
    try:
        value = json.loads(path.read_text(encoding="utf-8"),
                           object_pairs_hook=_unique_json)
    except (ValueError, UnicodeError):
        raise SmokeRequestError("Invalid new audiovisual model request JSON") from None
    omni = type(value) is dict and value.get("model_id") == NVIDIA_OMNI_AUDIO_MODEL_ID
    fields = _FIELDS | {"cloud_synthetic_wav_allowed"} if omni else _FIELDS
    if resume_bundle_sha256 is not None:
        if (omni or not isinstance(resume_bundle_sha256, str) or
                not re.fullmatch(r"[a-f0-9]{64}", resume_bundle_sha256) or
                not isinstance(value, dict) or value.get("resume_bundle_sha256") != resume_bundle_sha256):
            raise SmokeRequestError("Resume requires the exact admitted Super VL synthetic bundle SHA")
        fields |= {"resume_bundle_sha256"}

    if (type(value) is not dict or set(value) != fields or
            (omni and value["cloud_synthetic_wav_allowed"] is not True) or
            type(value["schema"]) is not int or value["schema"] != 1 or
            value["kind"] != ("nvidia-synthetic-native-audiovisual-qualification" if qualification else _KIND) or
            value["model_id"] not in (_ALLOWED_MODEL, NVIDIA_OMNI_AUDIO_MODEL_ID) or
            value["synthetic_only"] is not True or
            value["cloud_synthetic_frames_allowed"] is not True or
            value["cloud_numerical_audio_diagnostics_allowed"] is not True or
            value["owner_media_allowed"] is not False or
            type(value["max_turns"]) is not int or
            value["max_turns"] != (_QUALIFICATION_MAX_TURNS if qualification else _TRIAL_MAX_TURNS) or
            value["run_authorized"] is not True or
            type(value["request_id"]) is not str or
            value["request_id"] != dispatch_request_id):
        raise SmokeRequestError("A/V model request not newly approved for this exact dispatch")
    return value["model_id"]


def validate_workflow_av_trial_request(path: Path, *, dispatch_request_id: str,
                                       trial_profile: str, resume_artifact_id: str = "",
                                       resume_bundle_sha256: str = "") -> str:
    """Authorize one manual trial mode and bind optional synthetic resume bytes.

    Reject bad or extraneous inputs BEFORE installation, artifact retrieval or
    model credential exposure. This is admission, not one-time cryptographic proof.
    """
    if (type(trial_profile) is not str or
            trial_profile not in ("revision", "first_export", "resume_first_export", "resume_revision") or
            type(resume_artifact_id) is not str or type(resume_bundle_sha256) is not str):
        raise SmokeRequestError("Invalid manual audiovisual trial profile")
    resume = trial_profile in ("resume_first_export", "resume_revision")
    if resume:
        if (not re.fullmatch(r"[1-9][0-9]{0,19}", resume_artifact_id)
                or not re.fullmatch(r"[a-f0-9]{64}", resume_bundle_sha256)):
            raise SmokeRequestError("Resume requires a reviewed artifact identity and SHA")
    elif resume_artifact_id or resume_bundle_sha256:
        raise SmokeRequestError("Non-resume trial must not admit a source archive")
    return validate_av_trial_request(
        path, dispatch_request_id=dispatch_request_id,
        qualification=trial_profile in ("first_export", "resume_first_export"),
        resume_bundle_sha256=resume_bundle_sha256 if resume else None)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--print-model", action="store_true",
                        help="Print only the validated model ID for the workflow launcher")
    parser.add_argument("request_file", type=Path)
    parser.add_argument("--dispatch-request-id", required=True)
    parser.add_argument("--qualification", action="store_true")
    parser.add_argument("--resume-bundle-sha256")
    parser.add_argument("--trial-profile", choices=("revision", "first_export", "resume_first_export", "resume_revision"))
    parser.add_argument("--resume-artifact-id", default="")
    args = parser.parse_args(argv)
    if args.trial_profile is None:
        if args.resume_artifact_id:
            raise SmokeRequestError("Resume artifact requires the explicit workflow trial profile")
        model = validate_av_trial_request(
            args.request_file, dispatch_request_id=args.dispatch_request_id,
            qualification=args.qualification, resume_bundle_sha256=args.resume_bundle_sha256)
    else:
        if args.qualification:
            raise SmokeRequestError("Workflow trial profile must not be combined with legacy qualification")
        model = validate_workflow_av_trial_request(
            args.request_file, dispatch_request_id=args.dispatch_request_id,
            trial_profile=args.trial_profile, resume_artifact_id=args.resume_artifact_id,
            resume_bundle_sha256=args.resume_bundle_sha256 or "")
    print(model if args.print_model else f"New synthetic A/V trial admitted: {model}")


if __name__ == "__main__":
    main()
