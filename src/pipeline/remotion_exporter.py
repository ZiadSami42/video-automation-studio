#!/usr/bin/env python3
"""Bundle a pipeline run (storyboard + synced captions + C1 voiceover + assets + audio library)
into `remotion-studio/public/` and `remotion-studio/src/video_props.json` for instant rendering.
"""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT_DIR / "src"))

from pipeline.gemini_client import WordTiming
from pipeline.timing_and_srt import align_scenes_to_word_timings, compute_estimated_timings


def export_run_to_remotion(
    project: str,
    bgm_id: str = "daily_life_warm",
    sfx_id: str = "whoosh_soft",
) -> Path:
    run_dir = ROOT_DIR / "runs" / project
    studio_dir = ROOT_DIR / "remotion-studio"
    public_dir = studio_dir / "public"
    public_dir.mkdir(parents=True, exist_ok=True)

    storyboard = json.loads((run_dir / "03_storyboard.json").read_text(encoding="utf-8"))
    scenes = storyboard.get("scenes") or []

    # Reconstruct exact synced timings from 04_word_timings.json
    wt_path = run_dir / "04_word_timings.json"
    if wt_path.exists():
        raw_wt = json.loads(wt_path.read_text(encoding="utf-8"))
        timings = align_scenes_to_word_timings(scenes, [WordTiming(**w) for w in raw_wt])
    else:
        timings = compute_estimated_timings(scenes)

    timing_by_id = {t.scene_id: t for t in timings}
    total_sec = round(timings[-1].end_sec + 0.8, 3) if timings else 30.0

    # Copy voiceover
    vo_src = run_dir / "voiceover" / "voiceover.mp3"
    if not vo_src.exists():
        raise FileNotFoundError(f"Voiceover missing: {vo_src}")
    vo_rel = f"{project}/voiceover.mp3"
    (public_dir / project).mkdir(parents=True, exist_ok=True)
    shutil.copy2(vo_src, public_dir / vo_rel)

    # Copy BGM + SFX from curated audio library
    catalog_path = ROOT_DIR / "assets_library" / "audio" / "catalog.json"
    catalog = json.loads(catalog_path.read_text(encoding="utf-8")) if catalog_path.exists() else {}

    bgm_rel = None
    bgm_vol_vo = 0.13
    bgm_vol_outro = 0.38
    bgm_entry = (catalog.get("bgm") or {}).get(bgm_id)
    if bgm_entry:
        bgm_src = ROOT_DIR / "assets_library" / "audio" / bgm_entry["file"]
        if bgm_src.exists():
            bgm_rel = f"{project}/bgm.mp3"
            shutil.copy2(bgm_src, public_dir / bgm_rel)
            bgm_vol_vo = float(bgm_entry.get("recommended_volume_under_vo", 0.13))
            bgm_vol_outro = float(bgm_entry.get("recommended_volume_outro", 0.38))

    sfx_rel = None
    sfx_vol = 0.22
    sfx_entry = (catalog.get("sfx") or {}).get(sfx_id) or (catalog.get("sfx") or {}).get("camera_shutter")
    if sfx_entry:
        sfx_src = ROOT_DIR / "assets_library" / "audio" / sfx_entry["file"]
        if sfx_src.exists():
            sfx_rel = f"{project}/sfx_transition.mp3"
            shutil.copy2(sfx_src, public_dir / sfx_rel)
            sfx_vol = float(sfx_entry.get("recommended_volume", 0.22))

    # Copy scene assets
    scene_props: list[dict[str, Any]] = []
    all_cues: list[dict[str, Any]] = []

    for sc in scenes:
        sid = int(sc["scene_id"])
        st = timing_by_id[sid]
        img_rel = None
        for ext in (".jpg", ".jpeg", ".png", ".webp"):
            cand = run_dir / "assets" / f"scene_{sid:02d}{ext}"
            if cand.exists():
                img_rel = f"{project}/scene_{sid:02d}{ext}"
                shutil.copy2(cand, public_dir / img_rel)
                break

        end_sec = total_sec if sc.get("role") == "outro" else st.end_sec
        scene_props.append(
            {
                "scene_id": sid,
                "role": sc.get("role", "body"),
                "start_sec": st.start_sec,
                "end_sec": end_sec,
                "narration_text": sc.get("narration_text", ""),
                "camera_motion": sc.get("camera_motion", "ken_burns_zoom_in"),
                "image_file": img_rel,
            }
        )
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

    props = {
        "title": storyboard.get("title", "سوق الجمعة في مصر"),
        "subtitle": storyboard.get("subtitle") or "القليوبية الآن",
        "brand_name": "القليوبية الآن",
        "brand_slogan": "بنحكي الحكاية من قلب المكان",
        "social_handle": "QALUBIAALAAN",
        "website": "www.qalubiagate.com",
        "fps": 30,
        "total_duration_sec": total_sec,
        "voiceover_file": vo_rel,
        "bgm_file": bgm_rel,
        "bgm_volume_under_vo": bgm_vol_vo,
        "bgm_volume_outro": bgm_vol_outro,
        "sfx_transition_file": sfx_rel,
        "sfx_volume": sfx_vol,
        "scenes": scene_props,
        "captions": all_cues,
    }

    props_path = studio_dir / "src" / "video_props.json"
    props_path.write_text(json.dumps(props, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Exported Remotion props ({len(scene_props)} scenes, {len(all_cues)} cues, {total_sec}s) -> {props_path}")
    return props_path


if __name__ == "__main__":
    proj = sys.argv[1] if len(sys.argv) > 1 else "friday_market_active"
    export_run_to_remotion(proj)
