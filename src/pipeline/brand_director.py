#!/usr/bin/env python3
"""Qalyubia Alaan Brand Director Agent (Decision 2 Router + Embedding 2 Retriever + 4-Stem Mastering).

Orchestrates any incoming script for "القليوبية الآن" without hardcoding to a single topic:
  1. Editorial Router via `gemini-decision-2` (20,000 RPD across 2 keys):
     Classifies the script into one of the 5 official brand pillars, picks the matching
     BGM mood, color accent, transition style, and fact-check strictness.
  2. Hybrid Semantic Media Retrieval via `gemini-embedding-2` (media_index.json):
     Alternates smoothly between realistic Google Flow videos and curated Egyptian-safe
     photos (Visual Rhythm Rule: never more than 2 static photos in a row).
  3. 4-Stem EBU R128 Audio Mastering (`audio_mastering.py`):
     Normalizes Voiceover (-14 LUFS), BGM (-16 LUFS), SFX (-18 LUFS), and each video
     clip's natural ambient audio (-26 LUFS) into `remotion-studio/public/<project>/`.
  4. Exports `remotion-studio/src/video_props.json` + updates Premiere XML with linked clips!
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT_DIR / "src"))

from pipeline.audio_index import search_audio_library
from pipeline.audio_mastering import _ffmpeg_bin, extract_and_master_video_ambient, master_audio_stem
from pipeline.creative_agent import choreograph_scenes_with_agent
from pipeline.env_loader import load_dotenv
from pipeline.gemini_client import GeminiClient, V1BETA_BASE, WordTiming
from pipeline.media_index import search_media_library
from pipeline.premiere_xml import generate_full_premiere_xml_from_director
from pipeline.timing_and_srt import align_scenes_to_word_timings, compute_estimated_timings


def _probe_video_duration_sec(video_path: Path, default: float = 6.0) -> float:
    """Read exact MP4 duration via bundled ffmpeg stderr (no ffprobe required)."""
    ffmpeg = _ffmpeg_bin()
    if not ffmpeg or not video_path.exists():
        return default
    try:
        proc = subprocess.run(
            [ffmpeg, "-i", str(video_path)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            errors="replace",
            timeout=10,
        )
        m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", proc.stderr)
        if m:
            return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
    except Exception:
        pass
    return default


def _is_valid_accent_color(hex_str: str | None) -> bool:
    """Reject empty, invalid, or white/near-white accent colors (luminance > 235)."""
    if not hex_str or not isinstance(hex_str, str):
        return False
    s = hex_str.strip()
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", s):
        return False
    r, g, b = int(s[1:3], 16), int(s[3:5], 16), int(s[5:7], 16)
    lum = (r * 299 + g * 587 + b * 114) / 1000.0
    return lum <= 235.0

PILLAR_STYLES: dict[str, dict[str, Any]] = {
    "heritage_documentary": {
        "badge_ar": "توثيق وتراث",
        "accent_color": "#f6c957",
        "bgm_id": "historical_piano",
        "sfx_id": "camera_shutter",
        "use_film_burn": True,
        "category_boost": "01_heritage_archives",
    },
    "street_and_people": {
        "badge_ar": "من قلب الشارع",
        "accent_color": "#f6c957",
        "bgm_id": "daily_life_warm",
        "sfx_id": "camera_shutter",
        "use_film_burn": True,
        "category_boost": "03_daily_life_markets",
    },
    "local_news_civic": {
        "badge_ar": "أخبار القليوبية",
        "accent_color": "#ef4444",
        "bgm_id": "calm_news_bed",
        "sfx_id": "pop_subtle",
        "use_film_burn": False,
        "category_boost": "08_civic_services_infra",
    },
    "commercial_and_directory": {
        "badge_ar": "دليل القليوبية",
        "accent_color": "#38bdf8",
        "bgm_id": "inspiring_documentary",
        "sfx_id": "pop_subtle",
        "use_film_burn": False,
        "category_boost": "05_business_agency_directory",
    },
    "brand_manifesto": {
        "badge_ar": "القليوبية الآن",
        "accent_color": "#f6c957",
        "bgm_id": "inspiring_documentary",
        "sfx_id": "camera_shutter",
        "use_film_burn": True,
        "category_boost": "02_qalyubia_landmarks",
    },
}


def route_script_with_decision_2(client: GeminiClient, script_text: str) -> dict[str, Any]:
    """Classify any Qalyubia Alaan script into its editorial pillar via gemini-decision-2."""
    payload = {
        "model": "gemini-decision-2",
        "input": f"Arabic short-form video script for Qalyubia Alaan local media:\n\n{script_text}",
        "questions": {
            "pillar": {
                "type": "choice",
                "instructions": "Select the single best editorial pillar for this script.",
                "criteria": {
                    "heritage_documentary": "Historical figures, village origins, old factories, cinema heritage, or archival storytelling.",
                    "street_and_people": "Everyday Egyptian street life, Friday markets, local vendors, community warmth, or human stories.",
                    "local_news_civic": "Governorate news, utilities, roads, hospitals, official announcements, or civic services.",
                    "commercial_and_directory": "Advertisements for local businesses, real estate (e.g. Benha apartments), marketing agency (DAXO), or business directory.",
                    "brand_manifesto": "About Qalyubia Alaan itself, its media mission, values, and regional positioning.",
                },
            },
            "needs_strict_fact_check": {
                "type": "noul",
                "instructions": "Does this script mention specific historical figures, dates, phone numbers, or official facts requiring strict human verification?",
            },
        },
    }
    url = f"{V1BETA_BASE}/decisions"
    for key_idx in client._ordered_key_indices_for_call():
        try:
            resp = client._rest_post(url, payload, api_key=client.api_keys[key_idx], timeout=30)
            ans = resp.get("answers") or {}
            pillar_ans = ans.get("pillar") or {}
            pillar_id = pillar_ans.get("choice") or "street_and_people"
            if pillar_id not in PILLAR_STYLES:
                pillar_id = "street_and_people"
            return {
                "pillar_id": pillar_id,
                "pillar_confidence": round(float(pillar_ans.get("confidence", 0.0)), 3),
                "needs_strict_fact_check": round(
                    float((ans.get("needs_strict_fact_check") or {}).get("noul", 0.5)), 3
                ),
            }
        except Exception as exc:
            print(f"  [router] Key {key_idx} error: {exc}")
    return {"pillar_id": "street_and_people", "pillar_confidence": 0.0, "needs_strict_fact_check": 0.5}


def direct_and_export_project(
    project: str,
    brand_id: str = "qalyubia_alaan",
    bgm_mood_override: str = "auto",
    layout_id: str = "active",
) -> Path:
    """Run full Brand Director pipeline: Decision 2 Router -> Creative Agent -> Embedding 2 -> 4-Stem Mastering -> Remotion Props."""
    load_dotenv(ROOT_DIR / ".env")
    run_dir = ROOT_DIR / "runs" / project
    studio_dir = ROOT_DIR / "remotion-studio"
    public_proj = studio_dir / "public" / project
    public_brand = studio_dir / "public" / "brand"
    public_proj.mkdir(parents=True, exist_ok=True)
    public_brand.mkdir(parents=True, exist_ok=True)

    # Resolve selected brand profile & assets (falls back cleanly to shared assets_library/brand for social icons)
    brand_root = ROOT_DIR / "brands" / brand_id
    brand_profile_path = brand_root / "brand_profile.json"
    if not brand_profile_path.exists():
        brand_profile_path = ROOT_DIR / "assets_library" / "brand" / "brand_profile.json"
    brand_profile = json.loads(brand_profile_path.read_text(encoding="utf-8"))

    brand_specific_dir = brand_root / "brand"
    shared_brand_dir = ROOT_DIR / "assets_library" / "brand"
    for fname in (
        "logo_white_transparent.png",
        "logo_dark_transparent.png",
        "facebook.png",
        "instagram.png",
        "twitter.png",
        "youtube.png",
        "ring-phone.png",
    ):
        src_f = (brand_specific_dir / fname) if (brand_specific_dir / fname).exists() else (shared_brand_dir / fname)
        if src_f.exists():
            shutil.copy2(src_f, public_brand / fname)

    script_text = (run_dir / "00_input_script.txt").read_text(encoding="utf-8").strip()
    storyboard = json.loads((run_dir / "03_storyboard.json").read_text(encoding="utf-8"))
    scenes = storyboard.get("scenes") or []

    client = GeminiClient(max_retries=3, base_backoff_sec=1.5)

    # 1. Editorial Routing via gemini-decision-2
    routing = route_script_with_decision_2(client, script_text)
    pillar_id = routing["pillar_id"]
    style = PILLAR_STYLES[pillar_id]
    print(
        f"[Director 1/4] Editorial Pillar: {pillar_id} (conf={routing['pillar_confidence']}) | "
        f"BGM={style['bgm_id']} | SFX={style['sfx_id']}"
    )

    # 1b. Creative Director Agent (gemini-helium) — ALWAYS respect user's brand accent_color & reject white!
    choreo_by_scene: dict[int, dict[str, Any]] = {}
    color_grade = "warm_golden"
    brand_accent = brand_profile.get("accent_color")
    accent_color = brand_accent if _is_valid_accent_color(brand_accent) else style["accent_color"]
    creative_concept = ""
    try:
        choreo, choreo_model = choreograph_scenes_with_agent(
            client=client,
            brand_profile=brand_profile,
            storyboard=storyboard,
            pillar_id=pillar_id,
        )
        color_grade = choreo.get("color_grade") or color_grade
        # Only use Agent's accent color if the brand itself did NOT lock an explicit accent color
        if not _is_valid_accent_color(brand_accent) and _is_valid_accent_color(choreo.get("accent_color")):
            accent_color = choreo["accent_color"]
        creative_concept = choreo.get("creative_concept_ar") or ""
        for sd in choreo.get("scene_directions") or []:
            choreo_by_scene[int(sd["scene_id"])] = sd
        print(f"      [OK] Creative Agent ({choreo_model}): accent={accent_color} | {creative_concept[:80]}")
    except Exception as exc:
        print(f"      ! Creative Agent fallback to pillar defaults: {str(exc)[:90]}")

    # 2. Reconstruct exact synced word timings
    wt_path = run_dir / "04_word_timings.json"
    if wt_path.exists():
        raw_wt = json.loads(wt_path.read_text(encoding="utf-8"))
        timings = align_scenes_to_word_timings(scenes, [WordTiming(**w) for w in raw_wt])
    else:
        timings = compute_estimated_timings(scenes)
    timing_by_id = {t.scene_id: t for t in timings}
    total_sec = round(timings[-1].end_sec + 1.0, 3) if timings else 30.0

    # 3. Master Voiceover (-14 LUFS), BGM (-16 LUFS), SFX (-18 LUFS)
    print("[Director 2/4] Mastering 4-stem broadcast audio (EBU R128 loudnorm)...")
    vo_src = run_dir / "voiceover" / "voiceover.mp3"
    vo_mastered = public_proj / "voiceover_mastered.mp3"
    master_audio_stem(vo_src, vo_mastered, target_lufs=-14.0, true_peak=-1.5, lra=7.0)

    # Dynamic BGM & SFX selection via audio_index.json (gemini-embedding-2) with legacy catalog fallback
    bgm_rel = None
    if bgm_mood_override != "none":
        bgm_query = (
            f"BGM background music mood: {bgm_mood_override if bgm_mood_override != 'auto' else pillar_id} | "
            f"Style: {style['badge_ar']} | Script: {script_text[:220]}"
        )
        bgm_hits = search_audio_library(client, bgm_query, kind="bgm", brand_id=brand_id, top_k=1)
        bgm_src: Path | None = Path(bgm_hits[0]["abs_path"]) if bgm_hits else None
        if not bgm_src or not bgm_src.exists():
            cat_path = ROOT_DIR / "assets_library" / "audio" / "catalog.json"
            if cat_path.exists():
                ac = json.loads(cat_path.read_text(encoding="utf-8"))
                ent = (ac.get("bgm") or {}).get(style["bgm_id"])
                if ent:
                    cand = ROOT_DIR / "assets_library" / "audio" / ent["file"]
                    if cand.exists():
                        bgm_src = cand
        if bgm_src and bgm_src.exists():
            master_audio_stem(bgm_src, public_proj / "bgm_mastered.mp3", target_lufs=-16.0, true_peak=-2.0, lra=9.0)
            bgm_rel = f"{project}/bgm_mastered.mp3"
            print(f"      BGM selected dynamically: {bgm_src.name}")

    sfx_rel = None
    sfx_query = f"Short transition SFX for {pillar_id} ({style['sfx_id']}), crisp subtle cut sound"
    sfx_hits = search_audio_library(client, sfx_query, kind="sfx", brand_id=brand_id, top_k=1)
    sfx_src: Path | None = Path(sfx_hits[0]["abs_path"]) if sfx_hits else None
    if not sfx_src or not sfx_src.exists():
        cat_path = ROOT_DIR / "assets_library" / "audio" / "catalog.json"
        if cat_path.exists():
            ac = json.loads(cat_path.read_text(encoding="utf-8"))
            ent = (ac.get("sfx") or {}).get(style["sfx_id"])
            if ent:
                cand = ROOT_DIR / "assets_library" / "audio" / ent["file"]
                if cand.exists():
                    sfx_src = cand
    if sfx_src and sfx_src.exists():
        master_audio_stem(sfx_src, public_proj / "sfx_mastered.mp3", target_lufs=-18.0, true_peak=-2.0, lra=7.0)
        sfx_rel = f"{project}/sfx_mastered.mp3"
        print(f"      SFX selected dynamically: {sfx_src.name}")

    # 4. Hybrid Semantic Media Retrieval (gemini-embedding-2) with Visual Rhythm Rule
    print("[Director 3/4] Retrieving hybrid Video + Photo B-Roll via gemini-embedding-2...")
    used_ids: set[str] = set()
    scene_props: list[dict[str, Any]] = []
    all_cues: list[dict[str, Any]] = []
    selection_log: list[dict[str, Any]] = []
    consecutive_photos = 0

    for sc in scenes:
        sid = int(sc["scene_id"])
        role = sc.get("role", "body")
        st = timing_by_id[sid]
        for cue in st.cues:
            all_cues.append(
                {
                    "index": cue.index,
                    "scene_id": cue.scene_id,
                    "start_sec": cue.start_sec,
                    "end_sec": cue.end_sec,
                    "text": cue.text,
                }
            )

        if role == "outro":
            scene_props.append(
                {
                    "scene_id": sid,
                    "role": "outro",
                    "start_sec": st.start_sec,
                    "end_sec": total_sec,
                    "narration_text": sc.get("narration_text", ""),
                    "camera_motion": "static",
                    "media_type": "outro",
                    "media_file": None,
                    "ambient_audio_file": None,
                    "ambient_volume": 0.0,
                }
            )
            continue

        sq = sc.get("search_queries") or {}
        query_blob = (
            f"{sc.get('narration_text', '')} | {sc.get('visual_description', '')} | "
            f"{sq.get('exact_en', '')} | {sq.get('broll_en', '')}"
        )

        # Visual Rhythm: Hook & alternating scenes prefer realistic video B-Roll; avoid >1 consecutive photo
        prefer = "video" if (sid == 1 or consecutive_photos >= 1 or sid % 2 == 1) else None
        hits = search_media_library(
            client,
            query_blob,
            top_k=5,
            prefer_type=prefer,
            min_similarity=0.52,
            exclude_ids=used_ids,
            category_boost=style["category_boost"],
        )
        if not hits and prefer is not None:
            hits = search_media_library(
                client,
                query_blob,
                top_k=5,
                prefer_type=None,
                min_similarity=0.48,
                exclude_ids=used_ids,
                category_boost=style["category_boost"],
            )

        media_type = "photo"
        media_rel = None
        ambient_rel = None

        if hits:
            top = hits[0]
            used_ids.add(top["id"])
            src_media = Path(top["abs_path"])
            media_type = top["media_type"]
            ext = src_media.suffix.lower()
            dest_name = f"scene_{sid:02d}{ext}"
            shutil.copy2(src_media, public_proj / dest_name)
            media_rel = f"{project}/{dest_name}"

            if media_type == "video":
                consecutive_photos = 0
                amb_dest = public_proj / f"scene_{sid:02d}_ambient.mp3"
                if extract_and_master_video_ambient(src_media, amb_dest, target_lufs=-26.0):
                    ambient_rel = f"{project}/scene_{sid:02d}_ambient.mp3"
            else:
                consecutive_photos += 1

            print(
                f"      Scene {sid:02d} -> [{media_type.upper()}] {src_media.name} "
                f"(sim={top['similarity']}, ambient={'yes' if ambient_rel else 'no'})"
            )
            selection_log.append({"scene_id": sid, **top, "has_ambient": bool(ambient_rel)})
        else:
            # Fallback to existing run assets if present
            for ext in (".jpg", ".png", ".mp4"):
                cand = run_dir / "assets" / f"scene_{sid:02d}{ext}"
                if cand.exists():
                    shutil.copy2(cand, public_proj / cand.name)
                    media_rel = f"{project}/{cand.name}"
                    media_type = "video" if ext == ".mp4" else "photo"
                    break

        sd = choreo_by_scene.get(sid) or {}
        scene_dur = round(st.end_sec - st.start_sec, 3)

        if media_type == "video" and media_rel:
            clip_dur = _probe_video_duration_sec(public_proj / Path(media_rel).name, default=6.0)

            # 4-Tier Duration Waterfall to eliminate frozen last frames:
            # Tier 1: scene_dur <= clip_dur -> normal 1.0x
            # Tier 2: clip_dur < scene_dur <= clip_dur * 1.35 -> gentle slow-motion (0.74x - 0.99x)
            # Tier 3: scene_dur > clip_dur * 1.35 -> Multi-Clip Sub-Cutting (split into 2 clips!)
            if scene_dur > clip_dur * 1.35 and len(hits) >= 2:
                second = hits[1]
                used_ids.add(second["id"])
                src2 = Path(second["abs_path"])
                ext2 = src2.suffix.lower()
                dest2_name = f"scene_{sid:02d}_b{ext2}"
                shutil.copy2(src2, public_proj / dest2_name)
                media2_rel = f"{project}/{dest2_name}"
                media2_type = second["media_type"]
                amb2_rel = None
                if media2_type == "video":
                    amb2_dest = public_proj / f"scene_{sid:02d}_b_ambient.mp3"
                    if extract_and_master_video_ambient(src2, amb2_dest, target_lufs=-26.0):
                        amb2_rel = f"{project}/scene_{sid:02d}_b_ambient.mp3"

                mid_sec = round(st.start_sec + scene_dur / 2.0, 3)
                half_dur = round(scene_dur / 2.0, 3)
                rate1 = round(min(1.0, max(0.75, clip_dur / max(0.5, half_dur))), 3)
                clip2_dur = _probe_video_duration_sec(public_proj / dest2_name, default=6.0) if media2_type == "video" else half_dur
                rate2 = round(min(1.0, max(0.75, clip2_dur / max(0.5, half_dur))), 3)

                print(f"      [Multi-Clip Split] Scene {sid:02d} ({scene_dur}s > {clip_dur:.1f}s) -> 2 sub-clips ({half_dur}s + {half_dur}s)")
                scene_props.append(
                    {
                        "scene_id": sid,
                        "role": role,
                        "start_sec": st.start_sec,
                        "end_sec": mid_sec,
                        "narration_text": sc.get("narration_text", ""),
                        "camera_motion": sc.get("camera_motion", "ken_burns_zoom_in"),
                        "media_type": media_type,
                        "media_file": media_rel,
                        "ambient_audio_file": ambient_rel,
                        "ambient_volume": 0.24 if ambient_rel else 0.0,
                        "playback_rate": rate1,
                        "loop_video": False,
                        "clip_duration_sec": round(clip_dur, 2),
                        "layout": sd.get("layout", "full_bleed_cinematic"),
                        "transition": sd.get("transition", "film_burn" if style["use_film_burn"] else "crossfade"),
                        "highlight_words": sd.get("highlight_words") or [],
                        "callout_headline": sd.get("callout_headline"),
                        "callout_subtext": sd.get("callout_subtext"),
                    }
                )
                scene_props.append(
                    {
                        "scene_id": sid * 100 + 2,
                        "role": role,
                        "start_sec": mid_sec,
                        "end_sec": st.end_sec,
                        "narration_text": sc.get("narration_text", ""),
                        "camera_motion": "ken_burns_pan_left",
                        "media_type": media2_type,
                        "media_file": media2_rel,
                        "ambient_audio_file": amb2_rel,
                        "ambient_volume": 0.22 if amb2_rel else 0.0,
                        "playback_rate": rate2,
                        "loop_video": bool(media2_type == "video" and half_dur > clip2_dur * 1.35),
                        "clip_duration_sec": round(clip2_dur, 2),
                        "layout": "full_bleed_cinematic",
                        "transition": "crossfade",
                        "highlight_words": [],
                        "callout_headline": None,
                        "callout_subtext": None,
                    }
                )
                continue

            if scene_dur > clip_dur * 1.35:
                playback_rate = 0.85
                loop_video = True
                print(f"      [Loop Fallback] Scene {sid:02d} ({scene_dur}s > {clip_dur:.1f}s) -> smooth loop @ 0.85x")
            elif scene_dur > clip_dur:
                playback_rate = round(max(0.74, clip_dur / scene_dur), 3)
                loop_video = False
                print(f"      [Slow-Mo Fit] Scene {sid:02d} ({scene_dur}s vs {clip_dur:.1f}s) -> playbackRate={playback_rate}")
            else:
                playback_rate = 1.0
                loop_video = False
        else:
            clip_dur = scene_dur
            playback_rate = 1.0
            loop_video = False

        scene_props.append(
            {
                "scene_id": sid,
                "role": role,
                "start_sec": st.start_sec,
                "end_sec": st.end_sec,
                "narration_text": sc.get("narration_text", ""),
                "camera_motion": sc.get("camera_motion", "ken_burns_zoom_in"),
                "media_type": media_type,
                "media_file": media_rel,
                "ambient_audio_file": ambient_rel,
                "ambient_volume": 0.24 if ambient_rel else 0.0,
                "playback_rate": playback_rate,
                "loop_video": loop_video,
                "clip_duration_sec": round(clip_dur, 2),
                "layout": sd.get("layout", "full_bleed_cinematic"),
                "transition": sd.get("transition", "film_burn" if style["use_film_burn"] else "crossfade"),
                "highlight_words": sd.get("highlight_words") or [],
                "callout_headline": sd.get("callout_headline"),
                "callout_subtext": sd.get("callout_subtext"),
            }
        )

    # Resolve selected layout preset (always supports "default" or any named preset!)
    presets = brand_profile.get("layout_presets") or {}
    resolved_layout_id = (
        brand_profile.get("active_layout_id", "default")
        if (not layout_id or layout_id == "active")
        else layout_id
    )
    if resolved_layout_id in presets and isinstance(presets[resolved_layout_id], dict):
        active_layout_spec = presets[resolved_layout_id].get("spec") or {}
    else:
        active_layout_spec = brand_profile.get("layout_spec") or {}

    props = {
        "title": storyboard.get("title", "القليوبية الآن"),
        "subtitle": storyboard.get("subtitle") or "القليوبية الآن",
        "pillar_id": pillar_id,
        "pillar_badge_ar": style["badge_ar"],
        "accent_color": accent_color,
        "color_grade": color_grade,
        "use_film_burn": style["use_film_burn"],
        "brand_name": brand_profile.get("brand_name", "القليوبية الآن"),
        "brand_slogan": (brand_profile.get("brand_positioning") or {}).get(
            "tagline_primary", "بنحكي الحكاية من قلب المكان"
        ),
        "social_handle": brand_profile.get("handle", "QALUBIAALAAN"),
        "website": brand_profile.get("website", "www.qalubiagate.com"),
        "phone": brand_profile.get("phone", "01023300006"),
        "brand_layout": active_layout_spec,
        "brand_assets": {
            "logo_white": "brand/logo_white_transparent.png",
            "logo_dark": "brand/logo_dark_transparent.png",
            "icon_facebook": "brand/facebook.png",
            "icon_instagram": "brand/instagram.png",
            "icon_twitter": "brand/twitter.png",
            "icon_youtube": "brand/youtube.png",
            "icon_phone": "brand/ring-phone.png",
        },
        "fps": 30,
        "total_duration_sec": total_sec,
        "voiceover_file": f"{project}/voiceover_mastered.mp3",
        "bgm_file": bgm_rel,
        "bgm_volume_hook": 0.17,
        "bgm_volume_body": 0.11,
        "bgm_volume_outro": 0.32,
        "sfx_transition_file": sfx_rel,
        "sfx_volume": 0.19,
        "scenes": scene_props,
        "captions": all_cues,
    }

    props_path = studio_dir / "src" / "video_props.json"
    props_path.write_text(json.dumps(props, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (run_dir / "06_director_plan.json").write_text(
        json.dumps({"routing": routing, "layout_id": resolved_layout_id, "selections": selection_log}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    # Regenerate FULL pre-mixed Adobe Premiere Pro 2025 XML (V1+KenBurns+Dissolve, V2 positioned Logo, A1-A4 with ducking)
    xml_out = run_dir / "05_rough_cut_premiere.xml"
    px_stats = generate_full_premiere_xml_from_director(
        project_name=project,
        scene_props=scene_props,
        public_dir=studio_dir / "public",
        premiere_assets_dir=run_dir / "premiere_assets",
        output_xml_path=xml_out,
        voiceover_rel=props["voiceover_file"],
        bgm_rel=bgm_rel,
        sfx_rel=sfx_rel,
        logo_white_rel="brand/logo_white_transparent.png",
        brand_layout=active_layout_spec,
        bgm_volume_hook=props["bgm_volume_hook"],
        bgm_volume_body=props["bgm_volume_body"],
        bgm_volume_outro=props["bgm_volume_outro"],
        sfx_volume=props["sfx_volume"],
        total_duration_sec=total_sec,
        aspect_ratio="9:16",
        fps=30,
    )
    print(
        f"[Director 4/4] Exported Remotion props (layout={resolved_layout_id}) + PRE-MIXED Premiere XML "
        f"(V1={px_stats['linked_v1']} clips, {px_stats['transitions_v1']} dissolves | V2 logo={px_stats['has_logo_v2']} | "
        f"A1 VO={px_stats['has_vo_a1']} | A2 BGM={px_stats['has_bgm_a2']} | A3 SFX={px_stats['has_sfx_a3']} | "
        f"A4 Amb={px_stats['ambient_clips_a4']})"
    )
    return props_path


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="Run Brand Director Agent for a project")
    ap.add_argument("project", nargs="?", default="friday_market_active")
    ap.add_argument("--brand", default="qalyubia_alaan")
    ap.add_argument("--bgm-mood", default="auto")
    ap.add_argument("--layout", default="active")
    ns = ap.parse_args()
    direct_and_export_project(ns.project, brand_id=ns.brand, bgm_mood_override=ns.bgm_mood, layout_id=ns.layout)
