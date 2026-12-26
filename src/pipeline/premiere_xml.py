"""Premiere Pro 2025 compatible FCP7 XML (xmeml v4) rough-cut timeline generator."""

from __future__ import annotations

import re
import subprocess
import urllib.parse
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any
from xml.dom import minidom

from .audio_mastering import _ffmpeg_bin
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


def _probe_media_dimensions(media_path: Path, default: tuple[int, int] = (1080, 1920)) -> tuple[int, int]:
    """Probe exact pixel (width, height) of an image/video using bundled ffmpeg (zero extra deps)."""
    ffmpeg = _ffmpeg_bin()
    if not ffmpeg or not media_path.exists():
        return default
    try:
        proc = subprocess.run(
            [ffmpeg, "-i", str(media_path)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            errors="replace",
            timeout=8,
        )
        m = re.search(r"Stream\s+#\d+:\d+.*?Video:.*?,\s*(\d{2,5})x(\d{2,5})", proc.stderr)
        if m:
            w, h = int(m.group(1)), int(m.group(2))
            if w > 0 and h > 0:
                return (w, h)
    except Exception:
        pass
    return default


def _add_audio_levels_filter(
    clip: ET.Element,
    level: float,
    keyframes: list[tuple[int, float]] | None = None,
) -> None:
    """Attach a Premiere Pro FCP7 `audiolevels` filter with optional volume keyframes."""
    flt = ET.SubElement(clip, "filter")
    eff = ET.SubElement(flt, "effect")
    ET.SubElement(eff, "name").text = "Audio Levels"
    ET.SubElement(eff, "effectid").text = "audiolevels"
    ET.SubElement(eff, "effectcategory").text = "audiolevels"
    ET.SubElement(eff, "effecttype").text = "audiolevels"
    ET.SubElement(eff, "mediatype").text = "audio"
    param = ET.SubElement(eff, "parameter")
    ET.SubElement(param, "parameterid").text = "level"
    ET.SubElement(param, "name").text = "Level"
    ET.SubElement(param, "valuemin").text = "0"
    ET.SubElement(param, "valuemax").text = "3.98109"
    ET.SubElement(param, "value").text = f"{max(0.0, min(3.98, level)):.4f}"
    if keyframes:
        seen_frames: set[int] = set()
        for when_f, val in sorted(keyframes, key=lambda x: x[0]):
            if when_f in seen_frames:
                continue
            seen_frames.add(when_f)
            kf = ET.SubElement(param, "keyframe")
            ET.SubElement(kf, "when").text = str(max(0, int(when_f)))
            ET.SubElement(kf, "value").text = f"{max(0.0, min(3.98, val)):.4f}"


def _add_basic_motion_filter(
    clip: ET.Element,
    *,
    scale: float = 100.0,
    center: tuple[float, float] = (0.0, 0.0),
    scale_keyframes: list[tuple[int, float]] | None = None,
    center_keyframes: list[tuple[int, float, float]] | None = None,
) -> None:
    """Attach Premiere Pro FCP7 `Basic Motion` (`basic`) filter for Scale, Center, and Ken Burns keyframes."""
    flt = ET.SubElement(clip, "filter")
    eff = ET.SubElement(flt, "effect")
    ET.SubElement(eff, "name").text = "Basic Motion"
    ET.SubElement(eff, "effectid").text = "basic"
    ET.SubElement(eff, "effectcategory").text = "motion"
    ET.SubElement(eff, "effecttype").text = "motion"
    ET.SubElement(eff, "mediatype").text = "video"

    p_scale = ET.SubElement(eff, "parameter")
    ET.SubElement(p_scale, "parameterid").text = "scale"
    ET.SubElement(p_scale, "name").text = "Scale"
    ET.SubElement(p_scale, "valuemin").text = "0"
    ET.SubElement(p_scale, "valuemax").text = "1000"
    ET.SubElement(p_scale, "value").text = f"{scale:.2f}"
    if scale_keyframes:
        for when_f, s_val in scale_keyframes:
            kf = ET.SubElement(p_scale, "keyframe")
            ET.SubElement(kf, "when").text = str(max(0, int(when_f)))
            ET.SubElement(kf, "value").text = f"{s_val:.2f}"

    p_center = ET.SubElement(eff, "parameter")
    ET.SubElement(p_center, "parameterid").text = "center"
    ET.SubElement(p_center, "name").text = "Center"
    val_el = ET.SubElement(p_center, "value")
    ET.SubElement(val_el, "horiz").text = f"{center[0]:.4f}"
    ET.SubElement(val_el, "vert").text = f"{center[1]:.4f}"
    if center_keyframes:
        for when_f, hx, vy in center_keyframes:
            kf = ET.SubElement(p_center, "keyframe")
            ET.SubElement(kf, "when").text = str(max(0, int(when_f)))
            kv = ET.SubElement(kf, "value")
            ET.SubElement(kv, "horiz").text = f"{hx:.4f}"
            ET.SubElement(kv, "vert").text = f"{vy:.4f}"


def _add_cross_dissolve(track: ET.Element, cut_frame: int, fps: int, half_dur: int = 5) -> None:
    """Insert a centered FCP7 Cross Dissolve transition between two consecutive V1 clips."""
    tr = ET.SubElement(track, "transitionitem")
    _add_rate(tr, fps)
    ET.SubElement(tr, "start").text = str(max(0, cut_frame - half_dur))
    ET.SubElement(tr, "end").text = str(cut_frame + half_dur)
    ET.SubElement(tr, "alignment").text = "center"
    eff = ET.SubElement(tr, "effect")
    ET.SubElement(eff, "name").text = "Cross Dissolve"
    ET.SubElement(eff, "effectid").text = "Cross Dissolve"
    ET.SubElement(eff, "effectcategory").text = "Dissolve"
    ET.SubElement(eff, "effecttype").text = "transition"
    ET.SubElement(eff, "mediatype").text = "video"
    ET.SubElement(eff, "wipecode").text = "0"
    ET.SubElement(eff, "wipeaccuracy").text = "1"
    ET.SubElement(eff, "startratio").text = "0"
    ET.SubElement(eff, "endratio").text = "1"
    ET.SubElement(eff, "reverse").text = "FALSE"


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
    brand_layout: dict[str, Any] | None = None,
    bgm_volume_hook: float = 0.17,
    bgm_volume_body: float = 0.11,
    bgm_volume_outro: float = 0.32,
    sfx_volume: float = 0.19,
    total_duration_sec: float = 30.0,
    aspect_ratio: str = "9:16",
    fps: int = 30,
) -> dict[str, Any]:
    """Generate a pre-mixed, pre-positioned Premiere Pro 2025 FCP7 XML project:
      - V1: Selected Video & Photo clips with Scale-to-Fill, Ken Burns keyframes on photos, & Cross Dissolve transitions
      - V2: Transparent Brand Logo auto-positioned & scaled from `brand_layout`
      - A1: Mastered Voiceover (-14 LUFS) @ 1.0 with clean end fade-out
      - A2: Mastered BGM (-16 LUFS) with 4-stage ducking keyframes + fast 0.9s ending fade-out
      - A3: Mastered Transition SFX (-18 LUFS) @ sfx_volume at scene cuts
      - A4: Mastered Per-Scene Video Ambient Audio (-26 LUFS) with smooth fade-in/out keyframes
      - Markers: SRT Caption import guide + scene & callout text card markers
    """
    import shutil

    premiere_assets_dir.mkdir(parents=True, exist_ok=True)
    width, height = ASPECT_DIMENSIONS.get(aspect_ratio, (1080, 1920))
    total_frames = max(1, int(round(total_duration_sec * fps)))
    bl = brand_layout or {}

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

    # Guide marker at frame 0 for SRT Captions + saved style
    m_srt = ET.SubElement(sequence, "marker")
    ET.SubElement(m_srt, "name").text = "IMPORT CAPTIONS (04_captions_synced.srt)"
    ET.SubElement(m_srt, "comment").text = (
        "Drag 04_captions_synced.srt onto the Captions track and apply your saved Arabic Caption Style "
        f"(position={bl.get('caption_vertical_position', 'bottom')}, style={bl.get('caption_style', 'dark_pill')})."
    )
    ET.SubElement(m_srt, "in").text = "0"
    ET.SubElement(m_srt, "out").text = "-1"

    for sc in scene_props:
        sc_start_f = int(round(float(sc["start_sec"]) * fps))
        m = ET.SubElement(sequence, "marker")
        ET.SubElement(m, "name").text = f"Scene {sc['scene_id']} [{sc.get('role', 'body')}]"
        ET.SubElement(m, "comment").text = (
            f"{sc.get('narration_text', '')} | layout={sc.get('layout', '')} | "
            f"media={sc.get('media_type', '')} | motion={sc.get('camera_motion', '')}"
        )
        ET.SubElement(m, "in").text = str(sc_start_f)
        ET.SubElement(m, "out").text = "-1"

        if sc.get("callout_headline"):
            mc = ET.SubElement(sequence, "marker")
            ET.SubElement(mc, "name").text = f"[TEXT CARD: {sc.get('layout', 'callout')}]"
            ET.SubElement(mc, "comment").text = (
                f"Headline: {sc.get('callout_headline')} | Subtext: {sc.get('callout_subtext') or ''}"
            )
            ET.SubElement(mc, "in").text = str(sc_start_f + 3)
            ET.SubElement(mc, "out").text = "-1"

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

    # Track V1: Real Video & Photo clips + Scale-to-Fill + Ken Burns + Cross Dissolves
    v1 = ET.SubElement(video, "track")
    ET.SubElement(v1, "enabled").text = "TRUE"
    ET.SubElement(v1, "locked").text = "FALSE"
    linked_v1 = 0
    transitions_added = 0
    outro_start_f = total_frames
    defined_file_ids: dict[str, str] = {}

    def _attach_video_file(
        clip: ET.Element, fid: str, fpath: Path, dur_f: int, media_w: int, media_h: int
    ) -> None:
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
        ET.SubElement(fvsc, "width").text = str(media_w)
        ET.SubElement(fvsc, "height").text = str(media_h)
        ET.SubElement(fvsc, "anamorphic").text = "FALSE"
        ET.SubElement(fvsc, "pixelaspectratio").text = "square"
        ET.SubElement(fvsc, "fielddominance").text = "none"

    prev_v1_end = 0
    prev_was_real_clip = False
    prev_clip_dur = 0
    for idx, sc in enumerate(scene_props, 1):
        start_f = max(prev_v1_end, int(round(float(sc["start_sec"]) * fps)))
        end_f = max(start_f + 1, int(round(float(sc["end_sec"]) * fps)))
        dur_f = end_f - start_f
        if sc.get("role") == "outro":
            outro_start_f = min(outro_start_f, start_f)

        copied = _copy_asset(sc.get("media_file"))
        if copied is not None:
            # Add gentle 10-frame Cross Dissolve between consecutive real clips when both >= 24 frames
            if prev_was_real_clip and start_f == prev_v1_end and prev_clip_dur >= 24 and dur_f >= 24:
                _add_cross_dissolve(v1, start_f, fps, half_dur=5)
                transitions_added += 1

            linked_v1 += 1
            mw, mh = _probe_media_dimensions(copied, default=(width, height))
            scale_to_fill = max(width / max(1, mw), height / max(1, mh)) * 100.0

            clip = ET.SubElement(v1, "clipitem", id=f"clip-v1-{idx}")
            ET.SubElement(clip, "name").text = f"S{sc['scene_id']}_{copied.name}"
            ET.SubElement(clip, "enabled").text = "TRUE"
            ET.SubElement(clip, "duration").text = str(dur_f)
            _add_rate(clip, fps)
            ET.SubElement(clip, "start").text = str(start_f)
            ET.SubElement(clip, "end").text = str(end_f)
            ET.SubElement(clip, "in").text = "0"
            ET.SubElement(clip, "out").text = str(dur_f)
            _attach_video_file(clip, f"file-v1-{idx}", copied, dur_f, mw, mh)

            # Basic Motion: Scale-to-Fill + Ken Burns keyframes on static photos
            motion = sc.get("camera_motion", "ken_burns_zoom_in")
            if sc.get("media_type") == "photo":
                if motion == "ken_burns_pan_right":
                    _add_basic_motion_filter(
                        clip,
                        scale=scale_to_fill * 1.13,
                        center=(-0.024, 0.0),
                        center_keyframes=[(0, -0.024, 0.0), (dur_f, 0.024, 0.0)],
                    )
                elif motion == "ken_burns_pan_left":
                    _add_basic_motion_filter(
                        clip,
                        scale=scale_to_fill * 1.13,
                        center=(0.024, 0.0),
                        center_keyframes=[(0, 0.024, 0.0), (dur_f, -0.024, 0.0)],
                    )
                else:
                    _add_basic_motion_filter(
                        clip,
                        scale=scale_to_fill * 1.04,
                        scale_keyframes=[(0, scale_to_fill * 1.04), (dur_f, scale_to_fill * 1.15)],
                    )
            elif abs(scale_to_fill - 100.0) > 1.0:
                _add_basic_motion_filter(clip, scale=scale_to_fill)

            prev_was_real_clip = True
            prev_clip_dur = dur_f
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
            prev_was_real_clip = False
            prev_clip_dur = 0

        prev_v1_end = end_f

    # Track V2: Transparent Brand Logo Overlay auto-positioned & scaled from `brand_layout`
    v2 = ET.SubElement(video, "track")
    ET.SubElement(v2, "enabled").text = "TRUE"
    ET.SubElement(v2, "locked").text = "FALSE"
    logo_pos = bl.get("logo_position", "top-right")
    logo_file = _copy_asset(logo_white_rel, "brand_logo_white.png") if logo_pos != "hidden" else None
    if logo_file is not None and outro_start_f > 0:
        lw, lh = _probe_media_dimensions(logo_file, default=(500, 200))
        target_logo_w = float(bl.get("logo_width_px", 245))
        logo_scale = (target_logo_w / max(1, lw)) * 100.0
        target_logo_h = lh * (target_logo_w / max(1, lw))

        # Compute normalized FCP7 Center (-0.5..0.5 relative to sequence center)
        margin_x = 70.0
        margin_top = 74.0
        margin_bottom = float(bl.get("social_bar_height_px", 84)) + 92.0
        if logo_pos == "top-left":
            cx_px, cy_px = margin_x + target_logo_w / 2.0, margin_top + target_logo_h / 2.0
        elif logo_pos == "top-center":
            cx_px, cy_px = width / 2.0, margin_top + target_logo_h / 2.0
        elif logo_pos == "bottom-left":
            cx_px, cy_px = margin_x + target_logo_w / 2.0, height - margin_bottom - target_logo_h / 2.0
        elif logo_pos == "bottom-right":
            cx_px, cy_px = width - margin_x - target_logo_w / 2.0, height - margin_bottom - target_logo_h / 2.0
        else:  # top-right
            cx_px, cy_px = width - margin_x - target_logo_w / 2.0, margin_top + target_logo_h / 2.0

        norm_x = (cx_px - width / 2.0) / width
        norm_y = (cy_px - height / 2.0) / height

        lclip = ET.SubElement(v2, "clipitem", id="clip-v2-logo")
        ET.SubElement(lclip, "name").text = logo_file.name
        ET.SubElement(lclip, "enabled").text = "TRUE"
        ET.SubElement(lclip, "duration").text = str(outro_start_f)
        _add_rate(lclip, fps)
        ET.SubElement(lclip, "start").text = "0"
        ET.SubElement(lclip, "end").text = str(outro_start_f)
        ET.SubElement(lclip, "in").text = "0"
        ET.SubElement(lclip, "out").text = str(outro_start_f)
        _attach_video_file(lclip, "file-v2-logo", logo_file, outro_start_f, lw, lh)
        _add_basic_motion_filter(lclip, scale=logo_scale, center=(norm_x, norm_y))

    # Audio Tracks: A1 (VO), A2 (BGM + Ducking), A3 (SFX), A4 (Per-Scene Video Ambient)
    audio = ET.SubElement(media, "audio")
    ET.SubElement(audio, "numOutputChannels").text = "2"
    af = ET.SubElement(audio, "format")
    asc = ET.SubElement(af, "samplecharacteristics")
    ET.SubElement(asc, "depth").text = "16"
    ET.SubElement(asc, "samplerate").text = "48000"

    def _add_audio_clip(
        track: ET.Element,
        cid: str,
        fid: str,
        path: Path,
        start_f: int,
        end_f: int,
        *,
        level: float = 1.0,
        level_keyframes: list[tuple[int, float]] | None = None,
    ) -> None:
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
        _add_audio_levels_filter(ac, level=level, keyframes=level_keyframes)

    # A1: Voiceover @ 1.0 (0 dB) with clean 10-frame safety fade-out
    a1 = ET.SubElement(audio, "track")
    ET.SubElement(a1, "enabled").text = "TRUE"
    ET.SubElement(a1, "locked").text = "FALSE"
    vo_file = _copy_asset(voiceover_rel, "voiceover_mastered.mp3")
    if vo_file:
        vo_kfs = [(0, 1.0), (max(1, total_frames - 10), 1.0), (total_frames, 0.0)]
        _add_audio_clip(a1, "clip-a1-vo", "file-a1-vo", vo_file, 0, total_frames, level=1.0, level_keyframes=vo_kfs)

    # A2: BGM with 4-stage ducking (Hook -> Body -> Outro lift -> Fast 0.9s fade-out)
    a2 = ET.SubElement(audio, "track")
    ET.SubElement(a2, "enabled").text = "TRUE"
    ET.SubElement(a2, "locked").text = "FALSE"
    bgm_file = _copy_asset(bgm_rel, "bgm_mastered.mp3")
    if bgm_file:
        hook_end_f = min(total_frames, int(round(2.4 * fps)))
        fade_out_f = max(0, total_frames - int(round(0.9 * fps)))
        bgm_kfs: list[tuple[int, float]] = [
            (0, 0.02),
            (min(8, total_frames), bgm_volume_hook),
            (hook_end_f, bgm_volume_body),
        ]
        if outro_start_f < total_frames and outro_start_f > hook_end_f + 12:
            bgm_kfs.append((max(hook_end_f + 1, outro_start_f - 8), bgm_volume_body))
            bgm_kfs.append((min(fade_out_f, outro_start_f + 12), bgm_volume_outro))
            bgm_kfs.append((fade_out_f, bgm_volume_outro))
        else:
            bgm_kfs.append((fade_out_f, bgm_volume_body))
        bgm_kfs.append((total_frames, 0.0))
        _add_audio_clip(
            a2,
            "clip-a2-bgm",
            "file-a2-bgm",
            bgm_file,
            0,
            total_frames,
            level=bgm_volume_body,
            level_keyframes=bgm_kfs,
        )

    # A3: Non-overlapping Transition SFX @ sfx_volume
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
                _add_audio_clip(
                    a3,
                    f"clip-a3-sfx-{idx}",
                    "file-a3-sfx",
                    sfx_file,
                    cut_f,
                    end_f,
                    level=sfx_volume,
                )
                prev_sfx_end = end_f

    # A4: Per-Scene Video Natural Ambient Audio (-26 LUFS) with 0.3s fade-in/fade-out
    a4 = ET.SubElement(audio, "track")
    ET.SubElement(a4, "enabled").text = "TRUE"
    ET.SubElement(a4, "locked").text = "FALSE"
    ambient_count = 0
    prev_amb_end = 0
    for idx, sc in enumerate(scene_props, 1):
        amb_rel = sc.get("ambient_audio_file")
        if sc.get("role") == "outro" or not amb_rel:
            continue
        amb_file = _copy_asset(amb_rel)
        if not amb_file:
            continue
        s_f = max(prev_amb_end, int(round(float(sc["start_sec"]) * fps)))
        e_f = max(s_f + 1, int(round(float(sc["end_sec"]) * fps)))
        d_f = e_f - s_f
        fade_f = min(9, max(1, d_f // 3))
        amb_vol = float(sc.get("ambient_volume") or 0.24)
        amb_kfs = [(0, 0.0), (fade_f, amb_vol), (max(fade_f, d_f - fade_f), amb_vol), (d_f, 0.0)]
        _add_audio_clip(
            a4,
            f"clip-a4-amb-{idx}",
            f"file-a4-amb-{idx}",
            amb_file,
            s_f,
            e_f,
            level=amb_vol,
            level_keyframes=amb_kfs,
        )
        prev_amb_end = e_f
        ambient_count += 1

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
        "transitions_v1": transitions_added,
        "has_logo_v2": bool(logo_file),
        "has_vo_a1": bool(vo_file),
        "has_bgm_a2": bool(bgm_file),
        "has_sfx_a3": bool(sfx_file),
        "ambient_clips_a4": ambient_count,
    }
