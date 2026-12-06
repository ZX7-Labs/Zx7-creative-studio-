"""Exact native-before/after clip-window evidence; never a creative planner."""
from __future__ import annotations

import json
import math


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
            not 0 < len(texts[0].encode("utf-8")) <= 4_000_000):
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
                item.get("trackId") not in tracks):
            return None
        clips[item["id"]] = item
    profile = {key: body[key] for key in ("fps", "width", "height") if key in body}
    return tracks, clips, profile


def source_bound_visual_revision_export_state(
        before_texts, after_texts, *, active_timeline_id, export_inputs):
    """Check whether new native visual clips can intersect the MODEL export.

    Exactly matching old tracks/clip objects ensures ambiguous creative
    changes are never assumed invisible. Full-range exports only classify
    fully inactive additions; enabled pixels still require physical review.
    No model text or owner paths leak.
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
            (type(begin) not in (int, float) or type(end) not in (int, float) or
             not math.isfinite(begin) or not math.isfinite(end) or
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
    if (old_profile != new_profile or old_tracks != new_tracks or
            tuple(old_tracks) != tuple(new_tracks) or
            not set(old_clips).issubset(new_clips) or
            tuple(old_clips) != tuple(
                clip_id for clip_id in new_clips if clip_id in old_clips) or
            any(new_clips[key] != clip for key, clip in old_clips.items())):
        return unknown
    added = [clip for key, clip in new_clips.items() if key not in old_clips]
    if not added:
        return unknown
    timing = []
    active_inside = False
    inactive_inside = 0
    for clip in added:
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
        if (type(at) not in (int, float) or type(duration) not in (int, float) or
                not math.isfinite(at) or not math.isfinite(duration) or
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
    if inactive_inside:
        return {"status": "inactive_visual_revision",
                "added_visual_clip_count": len(timing),
                "inactive_visual_clip_count": inactive_inside,
                "no_host_selected_creative_edit": True}
    return {"status": "outside_export_window",
            "added_visual_clip_count": len(timing),
            "earliest_added_visual_start": min(at for at, _ in timing),
            "export_end_seconds": end,
            "no_host_selected_creative_edit": True}
