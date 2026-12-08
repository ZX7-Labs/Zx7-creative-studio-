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
        spectrum = np.abs(np.fft.rfft(samples * np.hanning(count)))
        frequencies = np.fft.rfftfreq(count, 1 / rate)
        peak_index = int(np.argmax(spectrum[1:])) + 1 if count > 1 else 0
        dominant.append(round(float(frequencies[peak_index]), 3))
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


def sense_workspace_for_brain(coordinator, workspace_id, *, provider_id):
    """One authoritative owner-scoped sensing view before ANY Brain decision.

    No Brain tool call, artistic prioritization, model weights change or remote
    owner-media egress. Every result is freshly checked against rights.
    """
    if provider_id != "local":
        return {"schema": "zx7.body.natural_sensory_ingress.v1",
                "status": "remote_sensory_egress_not_authorized",
                "source_data_sent": False}
    workspace = coordinator._workspace(workspace_id)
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
                item["audiovisual"] = _video_stream_identity(original["path"])
            else:
                item["sensory_status"] = "original_source_verified_no_compatible_decoder"
        except (OSError, ValueError, ImportError) as exc:
            item["sensory_status"] = "original_preserved_peripheral_decode_unavailable"
            item["sensor_error_class"] = type(exc).__name__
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
