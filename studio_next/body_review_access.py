"""Independent factual review-frame reader for future visual creative intelligence.

A physical review package was created by the authorized BODY renderer.
Read-only output exposes exactly the original decoded frame timestamps,
measured audio windows and source SHA. Pixel extraction checks both the
whole archive SHA and its per-PNG digest, then emits ONE lossless decoded
frame to an already-vetted fresh workspace pathname.

No stylistic inference, model-side Python, shell command or embedded HTML.
"""
from __future__ import annotations
import json
import os
import tempfile
import re
import zipfile
from pathlib import Path

from .body_observation import verify_review_bundle
from .media_vault import sha256_file
from .media_vault import verify_media_container

_DIGEST=re.compile(r"^[0-9a-f]{64}$")

def _verified_review(archive,expected_sha256,root):
    input_file=Path(archive).resolve()
    if (not input_file.is_file() or input_file.suffix.lower()!=".zxreview"
         or not input_file.is_relative_to(Path(root).resolve())):
        raise ValueError("Read only original verified studio review archives")
    if (not isinstance(expected_sha256,str) or not _DIGEST.fullmatch(expected_sha256)
            or sha256_file(input_file)!=expected_sha256):
        raise ValueError("Review package bytes differ from original release witness")
    verified=verify_review_bundle(input_file)
    if not verified["true_image_decoders_completed"]:
        raise ValueError("Original decoded review picture evidence failed")
    with zipfile.ZipFile(input_file) as zipped:
        manifest=json.loads(zipped.read("review.json"))
    return input_file,manifest

def read_verified_review(archive,expected_sha256,workspace):
    """Read only factual measurements, no claims about the creative result."""
    file,manifest=_verified_review(archive,expected_sha256,workspace)
    return {"path":str(file),"sha256":expected_sha256,"bytes":file.stat().st_size,
        "schema":2,
        "original_source_sha256":manifest["source_sha256"],
        "original_duration_seconds":manifest["source_original_duration_seconds"],
        "actual_picture_width":manifest["source_picture_width"],
        "actual_picture_height":manifest["source_picture_height"],
        "source_has_audio":manifest["source_has_actual_audio"],
        "frames":[{"index":idx,"at_seconds":item["time_seconds"],
                   "mean_luma_8bit":item["mean_luma_8bit"],
                   "mean_rgb_8bit":item["mean_rgb_8bit"],
                   "sample_to_previous_luma_difference":
                     item["sample_pair_mean_absolute_luma_difference"]}
                  for idx,item in enumerate(manifest["frames"],1)],
        "audio_windows":manifest["audio_window_evidence"],
        "original_review_package_sha256":expected_sha256,
        "has_physically_decoded_original_frames":True,
        "no_actor_continuity_or_narrative_understanding_claimed":True,
        "human_artistic_quality_approved":False}


def read_verified_perception_window(archive, expected_sha256, workspace,
                                    start_seconds, end_seconds):
    """One model-independent time query over *existing* physical A/V evidence.

    This is a queryable sensory-evidence bridge, not a scene recognizer.
    No model, silent transcript, feeling, continuity, or native edit is
    manufactured. A dBFS meter value belongs to its entire ORIGINAL measured
    window, never to an arbitrary intersection selected by the Brain.
    """
    import math

    if (type(start_seconds) not in (int, float) or
            type(end_seconds) not in (int, float) or
            not math.isfinite(start_seconds) or not math.isfinite(end_seconds)):
        raise ValueError("Perception window needs finite numeric timestamps")
    source_archive, manifest = _verified_review(archive, expected_sha256, workspace)
    start, end = float(start_seconds), float(end_seconds)
    duration = manifest["source_original_duration_seconds"]
    if not 0 <= start < end <= duration:
        raise ValueError("Perception window escaped the original movie clock")

    source_sha = manifest["source_sha256"]
    observations = []
    for frame_index, item in enumerate(manifest["frames"], 1):
        time = item["time_seconds"]
        if start <= time < end:
            observations.append({
                "kind": "sampled_picture",
                "at_seconds": time,
                "frame_index": frame_index,
                "original_decoded_png_sha256": item["sha256"],
                "mean_rgb_8bit": list(item["mean_rgb_8bit"]),
                "mean_luma_8bit": item["mean_luma_8bit"],
                # The difference may be to a sampled frame OUTSIDE this
                # request; it is not per-frame motion or story continuity.
                "previous_sample_at_seconds": (
                    manifest["frames"][frame_index - 2]["time_seconds"]
                    if frame_index > 1 else None),
                "sample_to_previous_luma_difference": item[
                    "sample_pair_mean_absolute_luma_difference"],
                "source_sha256": source_sha,
                "review_sha256": expected_sha256,
                "pixel_sample_not_complete_motion": True,
            })
    for window in manifest["audio_window_evidence"]:
        audio_start, audio_end = window["start_seconds"], window["end_seconds"]
        overlap_start, overlap_end = max(start, audio_start), min(end, audio_end)
        if overlap_start < overlap_end:
            observations.append({
                "kind": "metered_audio_window",
                "original_window_seconds": [audio_start, audio_end],
                "intersects_request_seconds": [overlap_start, overlap_end],
                "mean_dbfs": window["mean_dbfs"],
                "peak_dbfs": window["peak_dbfs"],
                "source_sha256": source_sha,
                "review_sha256": expected_sha256,
                "level_describes_full_original_window_not_intersection": True,
                "no_transcript_voice_identity_music_or_emotion_inferred": True,
            })
    observations.sort(key=lambda event: (
        event["at_seconds"] if event["kind"] == "sampled_picture"
        else event["intersects_request_seconds"][0],
        0 if event["kind"] == "metered_audio_window" else 1))
    return {
        "schema": "zx7.source_bound_perception_window.v1",
        "requested_seconds": [start, end],
        "source_original_duration_seconds": duration,
        "source_sha256": source_sha,
        "review_sha256": expected_sha256,
        "picture_sample_count": sum(event["kind"] == "sampled_picture"
                                    for event in observations),
        "audio_meter_count": sum(event["kind"] == "metered_audio_window"
                                 for event in observations),
        "observations": observations,
        "no_evidence_observed_in_requested_interval": not observations,
        "not_continuous_picture_or_semantic_hearing": True,
        "creative_emotional_effect_verified": False,
        "observations_are_from_verified_existing_archive_not_live_source_redecode": True,
    }

def extract_verified_review_frame(archive,expected_sha256,workspace,
                                  frame_index,output):
    """Publish a selected original picture, never a guessed/AI-made mockup."""
    if type(frame_index) is not int or frame_index<1:
        raise ValueError("Selected original review frame index must be positive integer")
    file,manifest=_verified_review(archive,expected_sha256,workspace)
    if frame_index>len(manifest["frames"]):
        raise ValueError("Original review frame index not present in licensed evidence")
    dest=Path(output).resolve()
    if (not dest.is_relative_to(Path(workspace).resolve()) or
            dest.suffix.lower()!=".png" or dest.exists() or dest.is_symlink()):
        raise ValueError("Original observation requires a new protected PNG artifact")
    row=manifest["frames"][frame_index-1]
    with zipfile.ZipFile(file) as zipped:
        picture=zipped.read(row["file"])
    import hashlib
    if hashlib.sha256(picture).hexdigest()!=row["sha256"] or len(picture)!=row["bytes"]:
        raise ValueError("Review picture differs from encoded source evidence")
    dest.parent.mkdir(parents=True,exist_ok=True)
    # Decode privately before publishing any director-visible PNG. A losing
    # reviewer may NOT delete an independently accepted competitor's image.
    dest.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".zx7-review-frame-",
                                      dir=dest.parent) as scratch:
        staged=Path(scratch)/"decoded-original-picture.png"
        with staged.open("xb") as native:
            native.write(picture)
            native.flush()
            os.fsync(native.fileno())
        verify_media_container(staged,"image/png")
        if sha256_file(file)!=expected_sha256:
            raise ValueError("Original review archive changed while decoding")
        os.link(staged,dest)
    return {"path":str(dest),"sha256":sha256_file(dest),
            "bytes":dest.stat().st_size,
            "source_film_sha256":manifest["source_sha256"],
            "source_review_sha256":expected_sha256,
            "original_time_seconds":row["time_seconds"],
            "selected_frame_index":frame_index,
            "human_artistic_quality_approved":False}
