"""Host-owned first-turn digital sensory transduction for a frozen language Brain.

Actual local original images and PCM are verified by existing MediaVault,
then decoded into auditable *peripheral* contrast/color and spectral signals.
The Brain, not this module, chooses what matters aesthetically or editorially.
This is NOT learned image/audio recognition, human perception or semantic
hearing, and never implies that the complete stored source fits model context.

Biological functional references:
NIH Webvision retinal ON/OFF / center-surround: NCBI NBK610611.
NIDCD cochlear basilar frequency organization: "How Do We Hear?"
No literal retina, cochlear hair-cell, spike or cortex simulation is claimed.
"""
from __future__ import annotations

import json
import math
import subprocess
import wave
from pathlib import Path

from .media_vault import MediaVault, MediaRightsWithdrawn, sha256_file
from .pcm_wave import inspect_pcm_wav

_MAX_SOURCE_SENSORS = 8           # Memory/compute gate, NEVER importance ranking
_MAX_IMAGE_PIXELS = 4_000_000
_MAX_WAVE_FRAMES = 384_000        # Physical frame budget; report coverage
_MAX_WAVE_CHANNEL_SAMPLES = 2_000_000  # Hard ceiling across all PCM channels
_MAX_SENSORY_CONTEXT_BYTES = 28_000


def _retinal_transduction(path):
    """Physical decoded pixel/color/contrast channels across a complete still.

    A model-facing grid is explicitly lossy. Exact original bytes remain in
    immutable rights-attested vault; no artistic 'interesting' region chosen.
    """
    import numpy as np
    from PIL import Image, ImageFilter

    with Image.open(path) as image:
        width, height = image.size
        if image.format != "PNG" or not 0 < width * height <= _MAX_IMAGE_PIXELS:
            return {"status": "retinal_decode_not_available_at_source_precision",
                    "width": width, "height": height,
                    "original_source_unmodified": True}
        image.load()
        # Raw encoded source still exists; RGB is a declared interpretation.
        pixels = np.asarray(image.convert("RGB"), dtype=np.float32)
        luma = (0.2126 * pixels[:, :, 0] +
                0.7152 * pixels[:, :, 1] +
                0.0722 * pixels[:, :, 2])
        # Biological analogy: center/surround ON and OFF signal polarities.
        # This Gaussian is only a computational approximation, NOT a neuron.
        gray = Image.fromarray(np.uint8(np.clip(np.rint(luma), 0, 255)))
        surround = np.asarray(gray.filter(ImageFilter.GaussianBlur(1.5)),
                              dtype=np.float32)
        contrast = luma - surround
        # Non-semantic opponent chromatic channels preserve color differences
        # that scalar luminance alone would discard.
        red_green = pixels[:, :, 0] - pixels[:, :, 1]
        blue_yellow = pixels[:, :, 2] - (
            pixels[:, :, 0] + pixels[:, :, 1]) / 2.
        # Every pixel is included in statistics. This modest grid is lossful;
        # state records exactly what is and is not in the model representation.
        grid = []
        for row in range(8):
            y0, y1 = (row * height // 8, (row + 1) * height // 8)
            line = []
            for col in range(8):
                x0, x1 = (col * width // 8, (col + 1) * width // 8)
                if y0 == y1 or x0 == x1:
                    line.append(None)
                    continue
                values = pixels[y0:y1, x0:x1].mean(axis=(0, 1))
                line.append([int(round(float(v))) for v in values])
            grid.append(line)
        return {
            "status": "physical_full_still_decoded",
            "width": width,
            "height": height,
            "decoded_pixel_coverage": width * height,
            "retinal_channels": {
                "minimum_luma_8bit": int(round(float(luma.min()))),
                "maximum_luma_8bit": int(round(float(luma.max()))),
                "on_center_max": round(max(0., float(contrast.max())), 3),
                "off_center_max": round(max(0., float(-contrast.min())), 3),
                "mean_luma_8bit": round(float(luma.mean()), 3),
                "red_green_opponent_min": round(float(red_green.min()), 3),
                "red_green_opponent_max": round(float(red_green.max()), 3),
                "blue_yellow_opponent_min": round(float(blue_yellow.min()), 3),
                "blue_yellow_opponent_max": round(float(blue_yellow.max()), 3),
                "rgb_means_8bit": [round(float(v), 3) for v in
                                  pixels.mean(axis=(0, 1))],
                "rgb_spatial_grid_8x8": grid,
            },
            "color_model": "source-decoded RGB; no color-management certification",
            "retinal_filter": "Gaussian center-surround difference, sigma 1.5 px",
            "all_pixels_probed_but_original_pixel_values_not_in_model_context": True,
            "underlying_original_fidelity": "immutable SHA256 source, retrievable",
            "object_shape_story_or_emotion_inferred": False,
        }


def _cochlear_transduction(path):
    """Physically read integer mono/multichannel PCM and compute frequency codes.

    FFT frequency analysis illustrates cochlear frequency separation, not
    an auditory nerve model, speech transcript, pitch perception or music taste.
    """
    import numpy as np

    details = inspect_pcm_wav(path)
    result = {"status": "verified_integer_pcm_source",
              "sample_rate_hz": details["sample_rate"],
              "channels": details["channels"],
              "sample_bits": details["sample_bits"],
              "total_frames": details["frames"],
              "source_duration_seconds": round(details["frames"] /
                                               details["sample_rate"], 9)}
    if details["sample_bits"] != 16:
        result["cochlear_channels"] = {
            "status": "unsupported_sample_precision_for_peripheral_fft",
            "original_pcm_preserved": True}
        return result
    try:
        with wave.open(str(path), "rb") as audio:
            if audio.getnchannels() != details["channels"]:
                raise ValueError("Trusted PCM WAV channel count changed")
            count = min(details["frames"], _MAX_WAVE_FRAMES,
                        _MAX_WAVE_CHANNEL_SAMPLES // details["channels"])
            raw = audio.readframes(count)
    except (wave.Error, EOFError) as exc:
        result["cochlear_channels"] = {
            "status": "verified_pcm_container_but_wave_decoder_incompatible",
            "original_pcm_preserved": True}
        return result
    expected = count * details["channels"] * 2
    if len(raw) != expected:
        raise ValueError("Original sensory PCM samples were truncated")
    pcm = np.frombuffer(raw, dtype="<i2").reshape(
        count, details["channels"]).astype(np.float32)
    dominant = []
    band_levels = []
    # Bank of 16 logarithmic intervals: a *measurable frequency map*, not
    # a physiological gammatone cochlear filter or learned sound-event output.
    rate = details["sample_rate"]
    high = min(16000.0, rate / 2)
    edges = np.geomspace(50., high, 17) if high > 50 else np.linspace(0, high, 17)
    for channel in range(details["channels"]):
        samples = pcm[:, channel] / 32768.
        # A constant or silent PCM signal has no periodic acoustic peak.
        # Removing DC before windowing also avoids fabricating low-frequency
        # energy through the Hann window's spectral leakage.
        spectrum = np.abs(np.fft.rfft(
            (samples - samples.mean()) * np.hanning(count)))
        frequencies = np.fft.rfftfreq(count, 1 / rate)
        peak_index = (int(np.argmax(spectrum[1:])) + 1
                      if count > 1 and np.any(spectrum[1:] > 0) else None)
        dominant.append(round(float(frequencies[peak_index]), 3)
                        if peak_index is not None else None)
        levels = []
        for k in range(16):
            selected = spectrum[(frequencies >= edges[k]) &
                                (frequencies < edges[k + 1])]
            levels.append(round(float(np.linalg.norm(selected)), 4))
        band_levels.append(levels)
    # Time-varying, exact-sample, per-channel envelope. This cannot
    # resolve every temporal feature; the full original remains recoverable.
    envelope = []
    stride = max(1, (count + 23) // 24)
    for first in range(0, count, stride):
        last = min(count, first + stride)
        sample_window = pcm[first:last] / 32768.
        power = np.sqrt(np.mean(sample_window ** 2, axis=0))
        peak = np.max(np.abs(sample_window), axis=0)
        envelope.append({
            "first_sample": first, "end_sample_exclusive": last,
            "per_channel_rms": [round(float(v), 6) for v in power],
            "per_channel_peak": [round(float(v), 6) for v in peak],
        })
    result["cochlear_channels"] = {
        "status": "physical_pcm_frequency_analysis",
        "timed_pcm_envelope": envelope,
        "sample_clock_hz": rate,
        "dominant_hz": dominant[0] if len(dominant) == 1 else dominant,
        "channel_dominant_hz": dominant,
        "frequency_band_edges_hz": [round(float(x), 2) for x in edges],
        "per_channel_band_magnitudes": band_levels,
        "seconds_observed": round(count / rate, 9),
        "whole_original_audio_covered": count == details["frames"],
        "windows_not_recognized_as_speech_music_or_emotion": True,
    }
    return result


def _video_stream_identity(path):
    """Read verified-original video/auditory stream identity without curation.

    MediaVault already fully decoded the original at admission; ffprobe
    rechecks timebase/layout only. Never call stream metadata 'movie sight'.
    """
    try:
        result = subprocess.run(
            ["ffprobe", "-v", "error", "-of", "json", "-show_entries",
             "format=duration:stream=index,codec_type,width,height,r_frame_rate,"
             "sample_rate,channels,nb_frames", str(path)],
            capture_output=True, timeout=20, check=False)
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return {"status": "video_sensor_unavailable",
                "original_source_unmodified": True}
    if result.returncode or len(result.stdout) > 100_000:
        return {"status": "video_stream_identity_unavailable",
                "original_source_unmodified": True}
    parsed = json.loads(result.stdout)
    return {"status": "source_stream_metadata_probed",
            "streams": parsed.get("streams", [])[:16],
            "format": parsed.get("format", {}),
            "continuous_picture_or_semantic_audio_observed": False,
            "original_source_unmodified": True}


def _attach_body_learned_semantic(item, path, perceptor):
    """Current source-matched local model *hypothesis*, not source truth.

    The trusted host opts in to a prevalidated exact local adapter. The
    replaceable creative Brain gets text only and has no perceptual adapter
    dependency. A broken/uninstalled specialist cannot invent scene facts.
    """
    if perceptor is None:
        return
    from .body_semantic_ingress import LocalSemanticPerceptor, LocalPerceptionUnavailable
    if type(perceptor) is not LocalSemanticPerceptor:
        raise ValueError("Owner semantic source transport requires exact local BODY adapter")
    if item["mime"] not in ("image/png", "image/jpeg", "audio/wav",
                            "video/mp4", "video/quicktime"):
        item["semantic_status"] = "no_local_semantic_decoder_for_source"
        return
    try:
        item["learned_semantic"] = perceptor.observe(
            path, mime=item["mime"], source_sha256=item["source_sha256"])
    except LocalPerceptionUnavailable:
        item["semantic_status"] = "local_semantic_model_unavailable_not_negative_observation"


def sense_workspace_for_brain(coordinator, workspace_id, *, provider_id, semantic_perceptor=None):
    """Original coordinator-based Brain attachment, with one shared vault reader."""
    if provider_id != "local":
        return {"schema": "zx7.body.natural_sensory_ingress.v1",
                "status": "remote_sensory_egress_not_authorized",
                "source_data_sent": False}
    return sense_existing_owner_workspace_for_brain(
        coordinator._workspace(workspace_id), provider_id=provider_id,
        semantic_perceptor=semantic_perceptor)


def sense_existing_owner_workspace_for_brain(owner_workspace_root, *, provider_id,
                                              semantic_perceptor=None):
    """Same current MediaVault rights/sensor contract for installed native BODY.

    The source root comes ONLY from the trusted, already-admitted installed
    BODY adapter. The source is never copied, the provider is never permitted
    to choose a workspace, and revocations are rechecked before every turn.
    """
    if provider_id != "local":
        return {"schema": "zx7.body.natural_sensory_ingress.v1",
                "status": "remote_sensory_egress_not_authorized",
                "source_data_sent": False}
    workspace = Path(owner_workspace_root)
    if (not workspace.is_absolute() or workspace.is_symlink() or
            (workspace.exists() and not workspace.is_dir()) or
            workspace.resolve() != workspace):
        raise PermissionError("Installed BODY sensor requires one actual owner workspace")
    vault_dir = workspace / "vault"
    # An attacker may not replace one user's vault directory with a symlink
    # into another project and have automatically attached Brain sensing it.
    if vault_dir.is_symlink() or (vault_dir.exists() and
                                  not vault_dir.is_dir()):
        raise PermissionError("Workspace sensor refuses linked or invalid vault")
    base = {"schema": "zx7.body.natural_sensory_ingress.v1",
            "status": "local_source_bound_peripheral_transduction",
            "brain_requested_sensory_read": False,
            "body_selected_artistic_importance": False,
            "full_original_bytes_preserved_in_vault": True,
            "semantic_visual_or_audio_understanding_certified": False,
            "sources": [], "rights_withdrawn_count": 0,
            "source_asset_total": 0, "source_assets_not_observed": 0}
    if not vault_dir.is_dir():
        return base
    vault = MediaVault(vault_dir)
    # Stable source custody order is NOT artistic prioritization. A withdrawn
    # attestation may never consume one of the finite ACTIVE sensory slots:
    # doing LIMIT before checking withdrawal can hide valid later originals.
    # Read counts and current eligible identities in one SQLite snapshot.
    with vault._connect() as db:
        db.execute("BEGIN")
        count, withdrawn_at_snapshot = db.execute(
            "SELECT (SELECT COUNT(*) FROM attestations), "
            "(SELECT COUNT(*) FROM withdrawn_attestations)").fetchone()
        rows = db.execute(
            "SELECT a.digest,a.attestation_id FROM attestations AS a "
            "WHERE NOT EXISTS ("
            "SELECT 1 FROM withdrawn_attestations AS w "
            "WHERE w.digest=a.digest AND w.attestation_id=a.attestation_id) "
            "ORDER BY a.digest,a.attestation_id LIMIT ?",
            (_MAX_SOURCE_SENSORS,)).fetchall()
        db.execute("COMMIT")
    base["source_asset_total"] = count
    base["rights_withdrawn_count"] = withdrawn_at_snapshot
    base["source_assets_not_observed"] = max(
        0, count - withdrawn_at_snapshot - len(rows))
    # Prune only BODY's short-lived semantic notes no longer backed by a
    # currently active owner grant. No revoked observation may survive in
    # the model view, and a later independently licensed reingest recomputes.
    if semantic_perceptor is not None:
        from .body_semantic_ingress import LocalSemanticPerceptor
        if type(semantic_perceptor) is not LocalSemanticPerceptor:
            raise ValueError("Semantic memory purge requires owner-attested local BODY")
        semantic_perceptor.retain_verified_sources({digest for digest, _ in rows})
    # Each later inspect independently rechecks revocation and source bytes.
    for position, (digest, attestation) in enumerate(rows):
        try:
            original = vault.inspect(digest, attestation_id=attestation)
        except MediaRightsWithdrawn:
            base["rights_withdrawn_count"] += 1
            continue
        item = {"source_sha256": digest, "source_rights_attestation_id": attestation,
                "mime": original["mime"], "bytes": original["size_bytes"],
                "original_source_is_not_a_model_summary": True}
        try:
            if original["mime"] == "image/png":
                item["visual"] = _retinal_transduction(original["path"])
            elif original["mime"] == "audio/wav":
                item["audio"] = _cochlear_transduction(original["path"])
            elif original["mime"].startswith("video/"):
                # Never tell a frozen Brain that stream metadata is video
                # perception. Preserve measured real decoded temporal pixels.
                item["audiovisual"] = _video_physical_temporal_observation(
                    original["path"])
            else:
                item["sensory_status"] = "original_source_verified_no_compatible_decoder"
        except (OSError, ValueError, ImportError) as exc:
            item["sensory_status"] = "original_preserved_peripheral_decode_unavailable"
            item["sensor_error_class"] = type(exc).__name__
        # BODY owns learned semantics. This never asks the creative Brain to
        # accept picture/audio tokens, choose a sensor, or supply a caption.
        _attach_body_learned_semantic(item, original["path"], semantic_perceptor)
        # Inference may take time: rights withdrawal during it must not leak
        # its old description into the Brain\'s next decision.
        try:
            vault.inspect(digest, attestation_id=attestation)
        except MediaRightsWithdrawn:
            base["rights_withdrawn_count"] += 1
            continue
        # Validate that the actual sensed bytes remain the exact owner-attested
        # source after physical decoding, not only before it began.
        if sha256_file(original["path"]) != digest:
            raise ValueError("Original sensory source changed while being read")
        base["sources"].append(item)
        if len(json.dumps(base, ensure_ascii=False, separators=(",", ":")).encode("utf-8")) > _MAX_SENSORY_CONTEXT_BYTES:
            base["sources"].pop()
            # Remaining *eligible* rows include this removed item; historical
            # withdrawals were counted before the candidate limit, not here.
            base["source_assets_not_observed"] += len(rows) - position
            base["status"] = "local_source_bound_peripheral_transduction_budget_limited"
            break
    # A finite text-only transport cannot represent all original film bytes.
    # Expose this hard boundary, do not pretend a verified vault is perception.
    base["complete_raw_picture_and_audio_bytes_sent_to_brain"] = False
    # This can be true only if every registered authorized source received an
    # actually complete supported peripheral analysis. Metadata is not sight.
    base["all_registered_sources_peripheral_analysis_complete"] = (
        base["source_assets_not_observed"] == 0
        and base["rights_withdrawn_count"] == 0
        and all(
            (s.get("visual", {}).get("status") == "physical_full_still_decoded"
             or (s.get("audio", {}).get("cochlear_channels", {}).get("status")
                 == "physical_pcm_frequency_analysis"
                 and s["audio"]["cochlear_channels"]["whole_original_audio_covered"]))
            for s in base["sources"])
    )
    return base


def _video_physical_temporal_observation(path):
    """Bounded actual decoded RGB evidence, not video understanding.

    The resampling grid is NOT original presentation timestamps or all frames.
    Original video remains byte-exact at the host; sample omission and
    unknown speech/objects/semantic movement are explicit in the result.
    """
    info = _video_stream_identity(path)
    if info.get("status") != "source_stream_metadata_probed":
        return info
    streams = [stream for stream in info["streams"]
               if stream.get("codec_type") == "video"]
    if len(streams) != 1:
        info["physical_video_sampling"] = {
            "status": "ambiguous_or_missing_video_stream",
            "continuous_original_frames_not_transmitted": True}
        return info
    # A stable uniform 2 Hz observation is a hard compute/transport budget.
    # 64 x 64 letterbox preserves aspect ratio, but is spatially lossy.
    command = [
        "ffmpeg", "-hide_banner", "-nostdin", "-loglevel", "error",
        "-threads", "1", "-i", str(path), "-map", "0:v:0",
        "-an", "-sn", "-dn", "-vf",
        "fps=2,scale=64:64:force_original_aspect_ratio=decrease,"
        "pad=64:64:(ow-iw)/2:(oh-ih)/2:black,format=rgb24",
        "-frames:v", "12", "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1",
    ]
    try:
        result = subprocess.run(command, capture_output=True, timeout=30,
                                check=False)
    except (FileNotFoundError, subprocess.TimeoutExpired):
        info["physical_video_sampling"] = {
            "status": "video_decoder_unavailable_or_budget_exhausted",
            "continuous_original_frames_not_transmitted": True}
        return info
    frame_size = 64 * 64 * 3
    if (result.returncode or not result.stdout or
            len(result.stdout) % frame_size or
            len(result.stdout) > 12 * frame_size):
        info["physical_video_sampling"] = {
            "status": "source_video_physical_sample_decode_failed",
            "continuous_original_frames_not_transmitted": True}
        return info

    import numpy as np
    raw = np.frombuffer(result.stdout, dtype=np.uint8)
    decoded = raw.reshape(-1, 64, 64, 3).astype(np.float32)
    # Full decoded 64x64 sample pixels contribute to each measured physical
    # quantity. A luminance centroid describes light, NOT tracked objects.
    luma = (0.2126 * decoded[:, :, :, 0] +
            0.7152 * decoded[:, :, :, 1] +
            0.0722 * decoded[:, :, :, 2])
    centroids = []
    coarse_luma = []
    differences = []
    for frame_no, frame in enumerate(luma):
        background = float(frame.min())
        energy = np.maximum(frame - background, 0.)
        total = float(energy.sum())
        positions = np.arange(64, dtype=np.float32)
        centroids.append(round(
            float((energy * positions[None, :]).sum() / total / 63)
            if total > 0 else 0.5, 5))
        coarse_luma.append([
            [int(round(float(frame[row * 8:(row + 1) * 8,
                                   col * 8:(col + 1) * 8].mean())))
             for col in range(8)] for row in range(8)])
        if frame_no:
            differences.append(round(
                float(np.mean(np.abs(frame - luma[frame_no - 1]))), 4))
    info["physical_video_sampling"] = {
        "status": "bounded_decoded_original_video_pixels",
        "sampled_frame_count": len(centroids),
        "nominal_resampling_rate_hz": 2,
        "nominal_sample_grid_seconds_not_original_pts": [
            frame_no / 2 for frame_no in range(len(centroids))],
        "luminance_centroid_x_normalized": centroids,
        "mean_absolute_luma_change_between_samples": differences,
        "spatial_luma_grid_8x8_each_sample": coarse_luma,
        "resampled_frame_width": 64,
        "resampled_frame_height": 64,
        "spatial_scaling": "letterboxed to 64x64; RGB->luma; source detail lost",
        "source_full_frame_and_audio_coverage_complete": False,
        "semantic_motion_speech_music_or_emotion_recognized": False,
        "original_bytes_remain_retrievable_at_host": True,
        "no_artistic_event_or_region_selected_by_body": True,
    }
    # Digital cochlear *signal* from an original video audio track; keep
    # distinct from speech/music meaning and from native source audio bytes.
    info["physical_audio_sampling"] = _video_audio_physical_observation(
        path, info["streams"])
    return info


def _video_audio_physical_observation(path, streams):
    """Physically decode one unequivocal original audio track, with loss labels.

    Original multichannel samples are never described as wholly transported:
    this bounded 16k mono resample is only a measurable acoustic projection.
    Missing stream is not synonymous with silence in a mixed final render.
    """
    tracks = [stream for stream in streams
              if stream.get("codec_type") == "audio"]
    if len(tracks) != 1:
        return {"status": ("original_container_has_no_audio_stream"
                           if not tracks else "multiple_source_audio_tracks_not_combined"),
                "original_audio_stream_count": len(tracks),
                "semantic_hearing_certified": False}
    try:
        process = subprocess.run([
            "ffmpeg", "-hide_banner", "-nostdin", "-loglevel", "error",
            "-threads", "1", "-i", str(path), "-map", "0:a:0",
            "-t", "4", "-vn", "-sn", "-dn", "-ac", "1", "-ar", "16000",
            "-f", "s16le", "pipe:1",
        ], capture_output=True, timeout=30, check=False)
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return {"status": "source_audio_decoder_unavailable_or_budget_exhausted",
                "semantic_hearing_certified": False}
    limit_bytes = 4 * 16000 * 2 + 4096
    if (process.returncode or not process.stdout or
            len(process.stdout) % 2 or len(process.stdout) > limit_bytes):
        return {"status": "source_audio_physical_decode_failed",
                "semantic_hearing_certified": False}
    import numpy as np
    pcm = np.frombuffer(process.stdout, dtype="<i2").astype(np.float32) / 32768.
    length = len(pcm)
    # Silence/DC is not a detected tone: never turn an empty spectral
    # observation into the first positive-frequency FFT bin.
    fft = np.abs(np.fft.rfft((pcm - pcm.mean()) * np.hanning(length)))
    frequencies = np.fft.rfftfreq(length, 1 / 16000)
    peak = (int(np.argmax(fft[1:])) + 1
            if length > 1 and np.any(fft[1:] > 0) else None)
    envelope = []
    for first in range(0, length, 16000):
        part = pcm[first:min(first + 16000, length)]
        envelope.append({
            "first_resampled_pcm_frame": first,
            "last_resampled_pcm_frame_exclusive": first + len(part),
            "rms": round(float(np.sqrt(np.mean(part ** 2))), 6),
            "peak": round(float(np.max(np.abs(part))), 6),
        })
    return {
        "status": "bounded_decoded_original_video_audio",
        "decoded_channel_layout": "mono 16kHz projection; original layout not preserved",
        "original_channel_count": tracks[0].get("channels"),
        "sampled_pcm_frames": length,
        "sample_rate_hz": 16000,
        "dominant_frequency_hz": (round(float(frequencies[peak]), 3)
                                  if peak is not None else None),
        "resampled_one_second_envelopes": envelope,
        "full_original_audio_covered": False,
        "original_pcm_exactness_claimed": False,
        "words_speakers_music_emotion_recognized": False,
        "original_media_bytes_preserved_by_host": True,
    }


def sense_native_originals_for_brain(originals, *, source_root,
                                     local_transport_admitted,
                                     semantic_perceptor=None):
    """Automatic truth-bound local Brain view of host-attested native originals.

    This is the native editor's EXISTING trusted synthetic original ledger,
    not a new database, tool, externally supplied model text or permission.
    Only a host-verified local inference adapter may receive any source data.
    Real owner-upload rights continue to use MediaVault instead of this
    synthetic-trial-only path. Every model decision rehashes source bytes.
    """
    if type(local_transport_admitted) is not bool:
        raise ValueError("Native sensory transport grant must be a boolean")
    if not local_transport_admitted:
        return {"schema": "zx7.body.native_sensory_ingress.v1",
                "status": "native_sensory_transport_not_authorized",
                "source_data_sent": False}
    if not isinstance(originals, (tuple, list)) or len(originals) > 32:
        raise ValueError("Bounded native source manifest required")
    root = Path(source_root)
    if root.is_symlink() or not root.is_dir() or root.resolve() != root:
        raise ValueError("Native sensory source root must be a real absolute directory")
    world = {
        "schema": "zx7.body.native_sensory_ingress.v1",
        "status": "verified_native_originals_peripheral_sensed",
        "brain_requested_sensory_read": False,
        "body_selected_artistic_importance": False,
        "semantic_visual_or_audio_understanding_certified": False,
        "complete_raw_picture_and_audio_bytes_sent_to_brain": False,
        "original_source_path_is_unchanged_not_copied": True,
        "source_asset_total": len(originals),
        "source_assets_not_observed": max(0, len(originals) - _MAX_SOURCE_SENSORS),
        "sources": [],
    }
    identities = set()
    for position, source in enumerate(originals[:_MAX_SOURCE_SENSORS]):
        if (not isinstance(source, dict) or set(source) !=
                {"path", "sha256", "rights"} or
                source["rights"] != "original generated neutral trial input" or
                not isinstance(source["path"], str) or
                not isinstance(source["sha256"], str) or
                len(source["sha256"]) != 64 or
                any(c not in "0123456789abcdef" for c in source["sha256"])):
            raise ValueError("Untrusted native synthetic original manifest")
        original = Path(source["path"])
        if (original.is_symlink() or not original.is_file() or
                original.resolve() != original or original.parent != root or
                source["sha256"] in identities):
            raise ValueError("Native synthetic original escapes source/identity custody")
        identities.add(source["sha256"])
        if sha256_file(original) != source["sha256"]:
            raise ValueError("Native original source SHA-256 mismatch before sensing")
        item = {"source_sha256": source["sha256"],
                "bytes": original.stat().st_size,
                "original_source_is_not_a_model_summary": True}
        suffix = original.suffix.lower()
        if suffix == ".png":
            item["mime"] = "image/png"
            item["visual"] = _retinal_transduction(original)
        elif suffix == ".wav":
            item["mime"] = "audio/wav"
            item["audio"] = _cochlear_transduction(original)
        elif suffix in (".mp4", ".mov"):
            item["mime"] = "video/mp4" if suffix == ".mp4" else "video/quicktime"
            item["audiovisual"] = _video_physical_temporal_observation(original)
        else:
            item["mime"] = "unsupported_native_original_type"
            item["sensory_status"] = "verified_original_no_supported_sensor"
        _attach_body_learned_semantic(item, original, semantic_perceptor)
        if sha256_file(original) != source["sha256"]:
            raise ValueError("Native original source changed during sensing")
        world["sources"].append(item)
        if len(json.dumps(world, ensure_ascii=False, separators=(",", ":")).encode(
                "utf-8")) > _MAX_SENSORY_CONTEXT_BYTES:
            world["sources"].pop()
            world["source_assets_not_observed"] += (
                min(len(originals), _MAX_SOURCE_SENSORS) - position)
            world["status"] = "verified_native_originals_sensory_budget_limited"
            break
    return world
