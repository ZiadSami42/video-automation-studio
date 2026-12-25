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
    """Convert a local filesystem path to Premiere's file://localhost/ URL format."""
    resolved = path.resolve()
    posix = resolved.as_posix()
    if not posix.startswith("/"):
        posix = "/" + posix
    return "file://localhost" + urllib.parse.quote(posix, safe="/:")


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
