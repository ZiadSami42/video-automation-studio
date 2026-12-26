"""Premiere Pro 2025 compatible FCP7 XML (xmeml v4) rough-cut timeline generator."""

from __future__ import annotations

import urllib.parse
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any
from xml.dom import minidom

from .timing_and_srt import SceneTiming

ASPECT_DIMENSIONS: dict[str, tuple[int, int]] = {
    "9:16": (1080, 1920),
    "4:5": (1080, 1350),
    "16:9": (1920, 1080),
}

SUPPORTED_VISUAL_EXTS = (".jpg", ".jpeg", ".png", ".webp", ".mp4", ".mov")


def _path_to_premiere_url(path: Path) -> str:
    """Convert a local filesystem path to Premiere Pro's canonical FCP7 file://localhost/ URL.

    On Windows, encodes drive colon (`D:` -> `D%3a`) as strictly required by Premiere Pro 2025's
    FCP7 XML importer so it never throws 'The Importer reported a generic error'.
    """
    resolved = path.resolve()
    posix = resolved.as_posix()
    # Encode Windows drive colon (e.g. D:/foo -> /D%3a/foo)
    if len(posix) >= 2 and posix[1] == ":":
        posix = "/" + posix[0] + "%3a" + posix[2:]
    elif not posix.startswith("/"):
        posix = "/" + posix
    # Quote spaces & non-ASCII while preserving '/' and already-encoded '%3a'
    parts = posix.split("/")
    encoded_parts = [
        p if (len(p) == 4 and p[1:] == "%3a") else urllib.parse.quote(p, safe="")
        for p in parts
    ]
    return "file://localhost" + "/".join(encoded_parts)


def _find_scene_asset(assets_dir: Path, scene_id: int) -> Path | None:
    """Look for a user-supplied asset like assets/scene_01.jpg or scene_01.mp4."""
    if not assets_dir.exists():
        return None
    prefix = f"scene_{scene_id:02d}"
    for ext in SUPPORTED_VISUAL_EXTS:
        candidate = assets_dir / f"{prefix}{ext}"
        if candidate.exists():
            return candidate
    # Also accept any file starting with scene_01_
    for p in sorted(assets_dir.iterdir()):
        if p.is_file() and p.name.lower().startswith(prefix) and p.suffix.lower() in SUPPORTED_VISUAL_EXTS:
            return p
    return None


def _add_rate(parent: ET.Element, fps: int) -> None:
    rate = ET.SubElement(parent, "rate")
    ET.SubElement(rate, "timebase").text = str(fps)
    ET.SubElement(rate, "ntsc").text = "FALSE"


def generate_premiere_xml(
    project_name: str,
    scenes: list[dict[str, Any]],
    scene_timings: list[SceneTiming],
    assets_dir: Path,
    output_xml_path: Path,
    audio_path: Path | None = None,
    aspect_ratio: str = "9:16",
    fps: int = 30,
) -> dict[str, Any]:
    """Generate a valid FCP7 XML (xmeml v4) sequence importable into Premiere Pro 2025."""
    width, height = ASPECT_DIMENSIONS.get(aspect_ratio, (1080, 1920))
    total_sec = scene_timings[-1].end_sec if scene_timings else 30.0
    total_frames = max(1, int(round(total_sec * fps)))

    xmeml = ET.Element("xmeml", version="4")
    sequence = ET.SubElement(xmeml, "sequence", id="sequence-1")
    ET.SubElement(sequence, "name").text = project_name
    ET.SubElement(sequence, "duration").text = str(total_frames)
    _add_rate(sequence, fps)

    timecode = ET.SubElement(sequence, "timecode")
    _add_rate(timecode, fps)
    ET.SubElement(timecode, "string").text = "00:00:00:00"
    ET.SubElement(timecode, "frame").text = "0"
    ET.SubElement(timecode, "displayformat").text = "NDF"

    # Sequence-level markers for every scene (visible right on the Premiere timeline ruler!)
    if audio_path is None:
        m0 = ET.SubElement(sequence, "marker")
        ET.SubElement(m0, "name").text = "MANUAL VOICEOVER NEEDED"
        ET.SubElement(m0, "comment").text = (
            "Drop voiceover.wav or voiceover.mp3 in voiceover/ and re-run pipeline for exact sync."
        )
        ET.SubElement(m0, "in").text = "0"
        ET.SubElement(m0, "out").text = "-1"

    scene_by_id = {int(s["scene_id"]): s for s in scenes}
    for st in scene_timings:
        sc = scene_by_id.get(st.scene_id, {})
        marker = ET.SubElement(sequence, "marker")
        role = sc.get("role", "body")
        ET.SubElement(marker, "name").text = f"Scene {st.scene_id:02d} [{role}]"
        desc = sc.get("visual_description", "")
        fb = sc.get("fallback_visual", "")
        ET.SubElement(marker, "comment").text = f"{desc} | Fallback: {fb}"
        ET.SubElement(marker, "in").text = str(int(round(st.start_sec * fps)))
        ET.SubElement(marker, "out").text = "-1"

    media = ET.SubElement(sequence, "media")

    # --- VIDEO SECTION ---
    video = ET.SubElement(media, "video")
    v_format = ET.SubElement(video, "format")
    v_sc = ET.SubElement(v_format, "samplecharacteristics")
    _add_rate(v_sc, fps)
    ET.SubElement(v_sc, "width").text = str(width)
    ET.SubElement(v_sc, "height").text = str(height)
    ET.SubElement(v_sc, "anamorphic").text = "FALSE"
    ET.SubElement(v_sc, "pixelaspectratio").text = "square"
    ET.SubElement(v_sc, "fielddominance").text = "none"

    v_track = ET.SubElement(video, "track")
    linked_assets = 0
    placeholder_clips = 0

    for st in scene_timings:
        sc = scene_by_id.get(st.scene_id, {})
        start_f = int(round(st.start_sec * fps))
        end_f = max(start_f + 1, int(round(st.end_sec * fps)))
        dur_f = end_f - start_f

        asset_file = _find_scene_asset(assets_dir, st.scene_id)
        role = sc.get("role", "body").upper()

        if asset_file is not None:
            linked_assets += 1
            clip = ET.SubElement(v_track, "clipitem", id=f"clipitem-v-{st.scene_id}")
            ET.SubElement(clip, "name").text = f"Scene_{st.scene_id:02d}_{role}_{asset_file.name}"
            ET.SubElement(clip, "enabled").text = "TRUE"
            ET.SubElement(clip, "duration").text = str(dur_f)
            _add_rate(clip, fps)
            ET.SubElement(clip, "start").text = str(start_f)
            ET.SubElement(clip, "end").text = str(end_f)
            ET.SubElement(clip, "in").text = "0"
            ET.SubElement(clip, "out").text = str(dur_f)

            f_el = ET.SubElement(clip, "file", id=f"file-v-{st.scene_id}")
            ET.SubElement(f_el, "name").text = asset_file.name
            ET.SubElement(f_el, "pathurl").text = _path_to_premiere_url(asset_file)
            _add_rate(f_el, fps)
            ET.SubElement(f_el, "duration").text = str(dur_f)
            f_media = ET.SubElement(f_el, "media")
            f_vid = ET.SubElement(f_media, "video")
            f_vsc = ET.SubElement(f_vid, "samplecharacteristics")
            ET.SubElement(f_vsc, "width").text = str(width)
            ET.SubElement(f_vsc, "height").text = str(height)
        else:
            # Clean Premiere-compatible Slug/Placeholder generator clip
            placeholder_clips += 1
            gen = ET.SubElement(v_track, "generatoritem", id=f"gen-v-{st.scene_id}")
            ET.SubElement(gen, "name").text = f"SCENE_{st.scene_id:02d}_{role}_PLACEHOLDER"
            ET.SubElement(gen, "enabled").text = "TRUE"
            ET.SubElement(gen, "duration").text = str(dur_f)
            _add_rate(gen, fps)
            ET.SubElement(gen, "start").text = str(start_f)
            ET.SubElement(gen, "end").text = str(end_f)
            ET.SubElement(gen, "in").text = "0"
            ET.SubElement(gen, "out").text = str(dur_f)
            eff = ET.SubElement(gen, "effect")
            ET.SubElement(eff, "name").text = "Slug"
            ET.SubElement(eff, "effectid").text = "Slug"
            ET.SubElement(eff, "effectcategory").text = "Video"
            ET.SubElement(eff, "effecttype").text = "generator"
            ET.SubElement(eff, "mediatype").text = "video"

    # --- AUDIO SECTION ---
    audio = ET.SubElement(media, "audio")
    ET.SubElement(audio, "numOutputChannels").text = "2"
    a_format = ET.SubElement(audio, "format")
    a_sc = ET.SubElement(a_format, "samplecharacteristics")
    ET.SubElement(a_sc, "depth").text = "16"
    ET.SubElement(a_sc, "samplerate").text = "48000"

    a_track = ET.SubElement(audio, "track")
    if audio_path is not None and audio_path.exists():
        aclip = ET.SubElement(a_track, "clipitem", id="clipitem-a-voiceover")
        ET.SubElement(aclip, "name").text = audio_path.name
        ET.SubElement(aclip, "enabled").text = "TRUE"
        ET.SubElement(aclip, "duration").text = str(total_frames)
        _add_rate(aclip, fps)
        ET.SubElement(aclip, "start").text = "0"
        ET.SubElement(aclip, "end").text = str(total_frames)
        ET.SubElement(aclip, "in").text = "0"
        ET.SubElement(aclip, "out").text = str(total_frames)

        af = ET.SubElement(aclip, "file", id="file-a-voiceover")
        ET.SubElement(af, "name").text = audio_path.name
        ET.SubElement(af, "pathurl").text = _path_to_premiere_url(audio_path)
        _add_rate(af, fps)
        ET.SubElement(af, "duration").text = str(total_frames)
        af_media = ET.SubElement(af, "media")
        af_aud = ET.SubElement(af_media, "audio")
        ET.SubElement(af_aud, "channelcount").text = "2"

        st_el = ET.SubElement(aclip, "sourcetrack")
        ET.SubElement(st_el, "mediatype").text = "audio"
        ET.SubElement(st_el, "trackindex").text = "1"

    # Pretty-print XML with DOCTYPE
    rough_bytes = ET.tostring(xmeml, encoding="utf-8")
    dom = minidom.parseString(rough_bytes)
    pretty = dom.toprettyxml(indent="  ", encoding="utf-8").decode("utf-8")
    # Insert standard xmeml DOCTYPE right after XML declaration
    lines = pretty.splitlines()
    if lines and lines[0].startswith("<?xml"):
        lines.insert(1, "<!DOCTYPE xmeml>")
    output_xml_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    return {
        "total_frames": total_frames,
        "total_sec": round(total_sec, 3),
        "linked_assets": linked_assets,
        "placeholder_clips": placeholder_clips,
        "has_audio": bool(audio_path and audio_path.exists()),
    }


def generate_full_premiere_xml_from_director(
    project_name: str,
    scene_props: list[dict[str, Any]],
    public_dir: Path,
    premiere_assets_dir: Path,
    output_xml_path: Path,
    *,
    voiceover_rel: str | None = None,
    bgm_rel: str | None = None,
    sfx_rel: str | None = None,
    logo_white_rel: str | None = None,
    total_duration_sec: float = 30.0,
    aspect_ratio: str = "9:16",
    fps: int = 30,
) -> dict[str, Any]:
    """Generate a complete, self-contained multi-track Premiere Pro 2025 FCP7 XML project:
      - V1: Actual selected Video & Photo clips (including sub-cuts) copied into premiere_assets/
      - V2: Transparent Brand Logo overlay spanning content scenes
      - A1: Mastered Voiceover (-14 LUFS)
      - A2: Mastered BGM (-16 LUFS)
      - A3: Mastered Transition SFX (-18 LUFS) at every scene cut
    """
    import shutil

    premiere_assets_dir.mkdir(parents=True, exist_ok=True)
    width, height = ASPECT_DIMENSIONS.get(aspect_ratio, (1080, 1920))
    total_frames = max(1, int(round(total_duration_sec * fps)))

    def _copy_asset(rel: str | None, dest_name: str | None = None) -> Path | None:
        if not rel:
            return None
        src = public_dir / rel
        if not src.exists():
            return None
        dst = premiere_assets_dir / (dest_name or src.name)
        shutil.copy2(src, dst)
        return dst

    xmeml = ET.Element("xmeml", version="4")
    sequence = ET.SubElement(xmeml, "sequence", id="sequence-1")
    ET.SubElement(sequence, "name").text = f"{project_name}_full_editable"
    ET.SubElement(sequence, "duration").text = str(total_frames)
    _add_rate(sequence, fps)

    tc = ET.SubElement(sequence, "timecode")
    _add_rate(tc, fps)
    ET.SubElement(tc, "string").text = "00:00:00:00"
    ET.SubElement(tc, "frame").text = "0"
    ET.SubElement(tc, "displayformat").text = "NDF"

    for sc in scene_props:
        m = ET.SubElement(sequence, "marker")
        ET.SubElement(m, "name").text = f"Scene {sc['scene_id']} [{sc.get('role', 'body')}]"
        ET.SubElement(m, "comment").text = (
            f"{sc.get('narration_text', '')} | layout={sc.get('layout', '')} | "
            f"media={sc.get('media_type', '')}"
        )
        ET.SubElement(m, "in").text = str(int(round(float(sc["start_sec"]) * fps)))
        ET.SubElement(m, "out").text = "-1"

    media = ET.SubElement(sequence, "media")
    video = ET.SubElement(media, "video")
    vf = ET.SubElement(video, "format")
    vsc = ET.SubElement(vf, "samplecharacteristics")
    _add_rate(vsc, fps)
    ET.SubElement(vsc, "width").text = str(width)
    ET.SubElement(vsc, "height").text = str(height)
    ET.SubElement(vsc, "anamorphic").text = "FALSE"
    ET.SubElement(vsc, "pixelaspectratio").text = "square"
    ET.SubElement(vsc, "fielddominance").text = "none"

    # Track V1: Real Video & Photo clips
    v1 = ET.SubElement(video, "track")
    ET.SubElement(v1, "enabled").text = "TRUE"
    ET.SubElement(v1, "locked").text = "FALSE"
    linked_v1 = 0
    outro_start_f = total_frames
    defined_file_ids: dict[str, str] = {}

    def _attach_video_file(clip: ET.Element, fid: str, fpath: Path, dur_f: int) -> None:
        key = str(fpath.resolve())
        if key in defined_file_ids:
            ET.SubElement(clip, "file", id=defined_file_ids[key])
            return
        defined_file_ids[key] = fid
        fel = ET.SubElement(clip, "file", id=fid)
        ET.SubElement(fel, "name").text = fpath.name
        ET.SubElement(fel, "pathurl").text = _path_to_premiere_url(fpath)
        _add_rate(fel, fps)
        ET.SubElement(fel, "duration").text = str(dur_f)
        fm = ET.SubElement(fel, "media")
        fv = ET.SubElement(fm, "video")
        fvsc = ET.SubElement(fv, "samplecharacteristics")
        _add_rate(fvsc, fps)
        ET.SubElement(fvsc, "width").text = str(width)
        ET.SubElement(fvsc, "height").text = str(height)
        ET.SubElement(fvsc, "anamorphic").text = "FALSE"
        ET.SubElement(fvsc, "pixelaspectratio").text = "square"
        ET.SubElement(fvsc, "fielddominance").text = "none"

    prev_v1_end = 0
    for idx, sc in enumerate(scene_props, 1):
        start_f = max(prev_v1_end, int(round(float(sc["start_sec"]) * fps)))
        end_f = max(start_f + 1, int(round(float(sc["end_sec"]) * fps)))
        prev_v1_end = end_f
        dur_f = end_f - start_f
        if sc.get("role") == "outro":
            outro_start_f = min(outro_start_f, start_f)

        copied = _copy_asset(sc.get("media_file"))
        if copied is not None:
            linked_v1 += 1
            clip = ET.SubElement(v1, "clipitem", id=f"clip-v1-{idx}")
            ET.SubElement(clip, "name").text = f"S{sc['scene_id']}_{copied.name}"
            ET.SubElement(clip, "enabled").text = "TRUE"
            ET.SubElement(clip, "duration").text = str(dur_f)
            _add_rate(clip, fps)
            ET.SubElement(clip, "start").text = str(start_f)
            ET.SubElement(clip, "end").text = str(end_f)
            ET.SubElement(clip, "in").text = "0"
            ET.SubElement(clip, "out").text = str(dur_f)
            _attach_video_file(clip, f"file-v1-{idx}", copied, dur_f)
        else:
            gen = ET.SubElement(v1, "generatoritem", id=f"gen-v1-{idx}")
            ET.SubElement(gen, "name").text = f"SCENE_{sc['scene_id']}_{str(sc.get('role', 'OUTRO')).upper()}"
            ET.SubElement(gen, "enabled").text = "TRUE"
            ET.SubElement(gen, "duration").text = str(dur_f)
            _add_rate(gen, fps)
            ET.SubElement(gen, "start").text = str(start_f)
            ET.SubElement(gen, "end").text = str(end_f)
            ET.SubElement(gen, "in").text = "0"
            ET.SubElement(gen, "out").text = str(dur_f)
            eff = ET.SubElement(gen, "effect")
            ET.SubElement(eff, "name").text = "Slug"
            ET.SubElement(eff, "effectid").text = "Slug"
            ET.SubElement(eff, "effectcategory").text = "Video"
            ET.SubElement(eff, "effecttype").text = "generator"
            ET.SubElement(eff, "mediatype").text = "video"

    # Track V2: Transparent Brand Logo Overlay (with complete <media><video> samplecharacteristics!)
    v2 = ET.SubElement(video, "track")
    ET.SubElement(v2, "enabled").text = "TRUE"
    ET.SubElement(v2, "locked").text = "FALSE"
    logo_file = _copy_asset(logo_white_rel, "brand_logo_white.png")
    if logo_file is not None and outro_start_f > 0:
        lclip = ET.SubElement(v2, "clipitem", id="clip-v2-logo")
        ET.SubElement(lclip, "name").text = logo_file.name
        ET.SubElement(lclip, "enabled").text = "TRUE"
        ET.SubElement(lclip, "duration").text = str(outro_start_f)
        _add_rate(lclip, fps)
        ET.SubElement(lclip, "start").text = "0"
        ET.SubElement(lclip, "end").text = str(outro_start_f)
        ET.SubElement(lclip, "in").text = "0"
        ET.SubElement(lclip, "out").text = str(outro_start_f)
        _attach_video_file(lclip, "file-v2-logo", logo_file, outro_start_f)

    # Audio Tracks: A1 (Voiceover), A2 (BGM), A3 (Non-Overlapping Transition SFX with canonical <file id/> refs)
    audio = ET.SubElement(media, "audio")
    ET.SubElement(audio, "numOutputChannels").text = "2"
    af = ET.SubElement(audio, "format")
    asc = ET.SubElement(af, "samplecharacteristics")
    ET.SubElement(asc, "depth").text = "16"
    ET.SubElement(asc, "samplerate").text = "48000"

    def _add_audio_clip(track: ET.Element, cid: str, fid: str, path: Path, start_f: int, end_f: int) -> None:
        dur_f = max(1, end_f - start_f)
        ac = ET.SubElement(track, "clipitem", id=cid)
        ET.SubElement(ac, "name").text = path.name
        ET.SubElement(ac, "enabled").text = "TRUE"
        ET.SubElement(ac, "duration").text = str(dur_f)
        _add_rate(ac, fps)
        ET.SubElement(ac, "start").text = str(start_f)
        ET.SubElement(ac, "end").text = str(end_f)
        ET.SubElement(ac, "in").text = "0"
        ET.SubElement(ac, "out").text = str(dur_f)

        key = f"audio::{path.resolve()}"
        if key in defined_file_ids:
            ET.SubElement(ac, "file", id=defined_file_ids[key])
        else:
            defined_file_ids[key] = fid
            f_el = ET.SubElement(ac, "file", id=fid)
            ET.SubElement(f_el, "name").text = path.name
            ET.SubElement(f_el, "pathurl").text = _path_to_premiere_url(path)
            _add_rate(f_el, fps)
            ET.SubElement(f_el, "duration").text = str(dur_f)
            fm = ET.SubElement(f_el, "media")
            fa = ET.SubElement(fm, "audio")
            fasc = ET.SubElement(fa, "samplecharacteristics")
            ET.SubElement(fasc, "depth").text = "16"
            ET.SubElement(fasc, "samplerate").text = "48000"
            ET.SubElement(fa, "channelcount").text = "2"

        st_el = ET.SubElement(ac, "sourcetrack")
        ET.SubElement(st_el, "mediatype").text = "audio"
        ET.SubElement(st_el, "trackindex").text = "1"

    a1 = ET.SubElement(audio, "track")
    ET.SubElement(a1, "enabled").text = "TRUE"
    ET.SubElement(a1, "locked").text = "FALSE"
    vo_file = _copy_asset(voiceover_rel, "voiceover_mastered.mp3")
    if vo_file:
        _add_audio_clip(a1, "clip-a1-vo", "file-a1-vo", vo_file, 0, total_frames)

    a2 = ET.SubElement(audio, "track")
    ET.SubElement(a2, "enabled").text = "TRUE"
    ET.SubElement(a2, "locked").text = "FALSE"
    bgm_file = _copy_asset(bgm_rel, "bgm_mastered.mp3")
    if bgm_file:
        _add_audio_clip(a2, "clip-a2-bgm", "file-a2-bgm", bgm_file, 0, total_frames)

    a3 = ET.SubElement(audio, "track")
    ET.SubElement(a3, "enabled").text = "TRUE"
    ET.SubElement(a3, "locked").text = "FALSE"
    sfx_file = _copy_asset(sfx_rel, "sfx_transition_mastered.mp3")
    if sfx_file:
        prev_sfx_end = 0
        for idx, sc in enumerate(scene_props[1:], 1):
            cut_f = max(prev_sfx_end, int(round(float(sc["start_sec"]) * fps)) - 4)
            end_f = min(total_frames, cut_f + 24)
            if cut_f < total_frames - 30 and end_f > cut_f:
                _add_audio_clip(a3, f"clip-a3-sfx-{idx}", "file-a3-sfx", sfx_file, cut_f, end_f)
                prev_sfx_end = end_f

    rough_bytes = ET.tostring(xmeml, encoding="utf-8")
    dom = minidom.parseString(rough_bytes)
    pretty = dom.toprettyxml(indent="  ", encoding="utf-8").decode("utf-8")
    lines = pretty.splitlines()
    if lines and lines[0].startswith("<?xml"):
        lines.insert(1, "<!DOCTYPE xmeml>")
    output_xml_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    return {
        "total_frames": total_frames,
        "linked_v1": linked_v1,
        "has_logo_v2": bool(logo_file),
        "has_vo_a1": bool(vo_file),
        "has_bgm_a2": bool(bgm_file),
        "has_sfx_a3": bool(sfx_file),
    }
