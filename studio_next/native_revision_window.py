"""Exact native-before/after clip-window evidence; never a creative planner."""
from __future__ import annotations

import json
import math

from .native_creative_revision import _same_native_json_value


def _finite_number(value):
    """Only representable finite native numbers; never coerce booleans."""
    if type(value) not in (int, float):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        # Arbitrarily large JSON integers cannot be physical media clocks.
        return False


def _unique(pairs):
    data = {}
    for key, value in pairs:
        if key in data:
            raise ValueError("Duplicate source key")
        data[key] = value
    return data


def _read(texts, active_id):
    if (not isinstance(texts, (tuple, list)) or len(texts) != 1 or
            type(texts[0]) is not str or
            not 0 < len(texts[0]) <= 4_000_000):
        return None
    try:
        if len(texts[0].encode("utf-8")) > 4_000_000:
            return None
    except UnicodeError:
        return None
    try:
        body = json.loads(
            texts[0], object_pairs_hook=_unique,
            parse_constant=lambda _: (_ for _ in ()).throw(ValueError()))
    except (ValueError, RecursionError, UnicodeError, TypeError):
        return None
    if (type(body) is not dict or body.get("id") != active_id or
            body.get("clipLimitApplied") is not False or
            type(body.get("tracks")) is not list or
            not 0 < len(body["tracks"]) <= 256 or
            type(body.get("clips")) is not list or len(body["clips"]) > 1000):
        return None
    # The pinned native snapshot derives these counts from the exact arrays.
    # A partial or contradictory receipt cannot establish source completeness.
    for count_name, list_name in (("trackCount", "tracks"),
                                  ("clipCount", "clips")):
        if count_name in body and (
                type(body[count_name]) is not int or
                body[count_name] != len(body[list_name])):
            return None
    # Profile fields are optional for legacy bounded fixtures but must be
    # physical, finite, positive source numbers whenever the editor supplies them.
    for field in ("fps", "width", "height"):
        if field in body and (
                not _finite_number(body[field]) or body[field] <= 0):
            return None
    tracks, clips = {}, {}
    for item in body["tracks"]:
        if (type(item) is not dict or type(item.get("id")) is not str or
                not item["id"] or item["id"] in tracks or
                item.get("type") not in ("video", "audio")):
            return None
        tracks[item["id"]] = item
    for item in body["clips"]:
        if (type(item) is not dict or type(item.get("id")) is not str or
                not item["id"] or item["id"] in clips or
                type(item.get("trackId")) is not str or
                item["trackId"] not in tracks):
            return None
        clips[item["id"]] = item
    # Pinned Velorn mcpSnapshot.buildTimelineSnapshot exposes the ACTUAL
    # master fader/insert chain and transitionCount even when get_timeline
    # omits optional transition details. A different mix or transition can
    # change decoded sound/picture without changing any clip or track.
    # Compare only export-affecting native fields, not volatile playhead,
    # selection, modified time, or automatically extended duration.
    master = body.get("masterAudio")
    if "masterAudio" in body:
        if (type(master) is not dict or
                not _finite_number(master.get("volume")) or
                not 0 <= master["volume"] <= 200 or
                type(master.get("inserts")) is not list or
                len(master["inserts"]) > 128 or
                any(type(item) is not dict for item in master["inserts"])):
            return None
    if "transitionCount" in body:
        count = body["transitionCount"]
        if type(count) is not int or not 0 <= count <= 10000:
            return None
    if "transitions" in body:
        entries = body["transitions"]
        if (type(entries) is not list or len(entries) > 10000 or
                any(type(entry) is not dict for entry in entries)):
            return None
        # Pinned Velorn calculates this count from the same transition list.
        # An internally inconsistent receipt cannot prove an invisible edit.
        if ("transitionCount" in body and
                body["transitionCount"] != len(entries)):
            return None
    profile = {key: body[key] for key in (
        "fps", "width", "height", "masterAudio",
        "transitionCount", "transitions") if key in body}
    return tracks, clips, profile


def source_bound_visual_revision_export_state(
        before_texts, after_texts, *, active_timeline_id, export_inputs):
    """Check whether new native visual clips can intersect the MODEL export.

    Exactly matching old tracks/clip objects and any provided native master
    audio, transition count and transition details ensures ambiguous creative
    changes are never assumed invisible. Full-range exports only classify
    fully inactive additions; enabled pixels still require physical review.
    No model text or owner paths leak.
    One source-pinned linked audio addition must also miss a custom export.
    A visible candidate is not rendered-pixel or artistic acceptance.
    """
    unknown = {"status": "unconfirmed"}
    if (type(active_timeline_id) is not str or not active_timeline_id or
            type(export_inputs) is not dict or
            export_inputs.get("range") not in ("custom", "full")):
        return unknown
    selection = export_inputs["range"]
    begin, end = export_inputs.get("startSeconds"), export_inputs.get("endSeconds")
    if (selection == "custom" and
            (not _finite_number(begin) or not _finite_number(end) or
             begin < 0 or end <= begin)):
        return unknown
    before, after = _read(before_texts, active_timeline_id), _read(after_texts, active_timeline_id)
    if before is None or after is None:
        return unknown
    old_tracks, old_clips, old_profile = before
    new_tracks, new_clips, new_profile = after
    # Python dict equality ignores insertion order, but Velorn keeps native
    # tracks/clips as ORDERED timeline arrays. A timeline reorder can change
    # layer compositing or same-track playback even when every old clip's ID
    # and metadata are byte-for-byte identical. Preserve old relative order;
    # legitimate newly inserted model clips may appear anywhere.
    if (tuple(old_tracks) != tuple(new_tracks) or
            not set(old_clips).issubset(new_clips) or
            tuple(old_clips) != tuple(
                clip_id for clip_id in new_clips if clip_id in old_clips)):
        return unknown
    # A native JSON boolean is not the numeric value 1, and -0.0 is not
    # necessarily the saved +0.0. Python's dict == silently equates them,
    # potentially calling a modified original clip/mixer "unchanged" and
    # misclassifying an out-of-range new clip as the *only* revision.
    # Reuse the exact value comparator already used for saved native edits.
    try:
        unchanged_existing_state = (
            _same_native_json_value(old_profile, new_profile) and
            _same_native_json_value(old_tracks, new_tracks) and
            all(_same_native_json_value(clip, new_clips[key])
                for key, clip in old_clips.items()))
    except RecursionError:
        return unknown
    if not unchanged_existing_state:
        return unknown
    added = [clip for key, clip in new_clips.items() if key not in old_clips]
    if not added:
        return unknown
    # Pinned Velorn add_asset_to_timeline (the ordinary video default) adds
    # one source video AND one embedded audio clip when source sound exists.
    # A picture-only classifier previously discarded that entire valid native
    # revision, even when neither clip intersected a model-selected export.
    # Admit this single exact-source pair ONLY from its live linked metadata.
    # Changed original media, extra standalone sound, malformed links, new
    # tracks and non-custom full-range assumptions remain unconfirmed.
    linked_audio = [clip for clip in added if clip.get("type") == "audio"]
    visual_added = [clip for clip in added if clip.get("type") != "audio"]
    if linked_audio:
        videos = [clip for clip in visual_added if clip.get("type") == "video"]
        if (selection != "custom" or len(linked_audio) != 1 or
                len(visual_added) != 1 or len(videos) != 1):
            return unknown
        audio, video = linked_audio[0], videos[0]
        metadata = audio.get("metadata")
        group = video.get("linkGroupId")
        sound_at, sound_length = audio.get("startTime"), audio.get("duration")
        source = video.get("assetId")
        if (new_tracks[audio["trackId"]].get("type") != "audio" or
                type(source) is not str or not 1 <= len(source) <= 128 or
                audio.get("assetId") != source or
                type(group) is not str or not 1 <= len(group) <= 128 or
                audio.get("linkGroupId") != group or
                type(metadata) is not dict or
                metadata.get("linkedVideoClipId") != video.get("id") or
                metadata.get("sourceTool") != "add_asset_to_timeline" or
                metadata.get("embeddedAudioFromVideoAsset") is not True or
                audio.get("enabled", True) is not True or
                not _finite_number(sound_at) or not _finite_number(sound_length) or
                sound_at < 0 or sound_length <= 0 or
                sound_at != video.get("startTime") or
                sound_length != video.get("duration")):
            return unknown
    timing = []
    active_inside = False
    inactive_inside = 0
    for clip in visual_added:
        kind = clip.get("type")
        if (kind not in ("text", "shape", "video", "image") or
                new_tracks[clip["trackId"]].get("type") != "video"):
            return unknown
        # Only actual source-backed media on a native video track may be
        # classified as a new visual candidate. Audio clips, malformed assets
        # and unknown creative operations remain unconfirmed.
        if kind in ("video", "image"):
            asset = clip.get("assetId")
            if (type(asset) is not str or not 1 <= len(asset) <= 128 or
                    asset != asset.strip() or any(ord(char) < 32 for char in asset)):
                return unknown
        at, duration = clip.get("startTime"), clip.get("duration")
        if (not _finite_number(at) or not _finite_number(duration) or
                at < 0 or duration <= 0):
            return unknown
        enabled = clip.get("enabled", True)
        visible = new_tracks[clip["trackId"]].get("visible", True)
        if type(enabled) is not bool or type(visible) is not bool:
            return unknown
        # A video clip can carry native source sound independently of its
        # picture visibility. Do not call a potentially audible A/V revision
        # inactive on picture flags alone; source sound needs separate proof.
        if (kind == "video" and (not enabled or not visible) and
                (selection == "full" or (at < end and at + duration > begin))):
            return unknown
        timing.append((at, duration))
        if selection == "full" or (at < end and at + duration > begin):
            if enabled and visible:
                active_inside = True
            else:
                inactive_inside += 1
    # An inactive inserted graphic cannot contribute pixels to ANY export.
    # Full-range bounds are not source-attested here: do not infer visibility
    # for an enabled graphic or invent a custom clock interval.
    if selection == "full":
        if active_inside:
            return unknown
        if inactive_inside:
            return {"status": "inactive_visual_revision",
                    "added_visual_clip_count": len(timing),
                    "inactive_visual_clip_count": inactive_inside,
                    "no_host_selected_creative_edit": True}
        return unknown
    if active_inside:
        return {"status": "visible_candidate", "no_host_selected_creative_edit": True}
    # An out-of-window picture can STILL change the exported soundtrack.
    # This one source-pinned linked audio clip must also be outside.
    if linked_audio and (
            linked_audio[0]["startTime"] < end and
            linked_audio[0]["startTime"] + linked_audio[0]["duration"] > begin):
        return unknown
    if inactive_inside:
        return {"status": "inactive_visual_revision",
                "added_visual_clip_count": len(timing),
                "inactive_visual_clip_count": inactive_inside,
                "no_host_selected_creative_edit": True}
    return {"status": "outside_export_window",
            "added_visual_clip_count": len(timing),
            **({"added_linked_audio_clip_count": 1} if linked_audio else {}),
            "earliest_added_visual_start": min(at for at, _ in timing),
            "export_end_seconds": end,
            "no_host_selected_creative_edit": True}
