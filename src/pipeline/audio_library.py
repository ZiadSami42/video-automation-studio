#!/usr/bin/env python3
"""Freesound API v2 Audio Library Builder (BGM + SFX + Ambience).

Uses FREESOUND_API_KEY from .env (zero external dependencies) to curate a
reusable local audio library in `assets_library/audio/` with `catalog.json`.
"""

from __future__ import annotations

import json
import os
import sys
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT_DIR / "src"))

from pipeline.env_loader import load_dotenv

FREESOUND_SEARCH_URL = "https://freesound.org/apiv2/search/text/"

CURATION_SPECS: list[dict[str, Any]] = [
    # --- BGM (Instrumental background beds) ---
    {
        "id": "historical_piano",
        "category": "bgm",
        "mood": "historical_warm",
        "filename": "bgm/historical_piano.mp3",
        "query": "emotional cinematic piano documentary background",
        "filter": "duration:[30 TO 180]",
        "recommended_volume_under_vo": 0.14,
        "recommended_volume_outro": 0.42,
    },
    {
        "id": "daily_life_warm",
        "category": "bgm",
        "mood": "daily_life_warm",
        "filename": "bgm/daily_life_warm.mp3",
        "query": "warm acoustic guitar oriental oud soft background music",
        "fallback_query": "warm acoustic guitar gentle background loop",
        "filter": "duration:[25 TO 180]",
        "recommended_volume_under_vo": 0.13,
        "recommended_volume_outro": 0.40,
    },
    {
        "id": "inspiring_documentary",
        "category": "bgm",
        "mood": "inspiring",
        "filename": "bgm/inspiring_documentary.mp3",
        "query": "ambient piano strings",
        "filter": "duration:[30 TO 180]",
        "recommended_volume_under_vo": 0.14,
        "recommended_volume_outro": 0.42,
    },
    {
        "id": "calm_news_bed",
        "category": "bgm",
        "mood": "news_calm",
        "filename": "bgm/calm_news_bed.mp3",
        "query": "calm news background music subtle pulse",
        "fallback_query": "calm ambient background loop",
        "filter": "duration:[25 TO 180]",
        "recommended_volume_under_vo": 0.12,
        "recommended_volume_outro": 0.38,
    },
    # --- SFX (Short clean transition & accent sounds) ---
    {
        "id": "whoosh_soft",
        "category": "sfx",
        "role": "transition",
        "filename": "sfx/whoosh_soft.mp3",
        "query": "whoosh transition",
        "filter": "duration:[0.2 TO 2.0]",
        "recommended_volume": 0.22,
    },
    {
        "id": "camera_shutter",
        "category": "sfx",
        "role": "archival_cut",
        "filename": "sfx/camera_shutter.mp3",
        "query": "vintage camera shutter click",
        "filter": "duration:[0.1 TO 1.2]",
        "recommended_volume": 0.25,
    },
    {
        "id": "pop_subtle",
        "category": "sfx",
        "role": "title_accent",
        "filename": "sfx/pop_subtle.mp3",
        "query": "ui pop",
        "filter": "duration:[0.05 TO 1.0]",
        "recommended_volume": 0.24,
    },
    {
        "id": "ambience_market_soft",
        "category": "ambience",
        "role": "street_market",
        "filename": "sfx/ambience_market_soft.mp3",
        "query": "market ambience",
        "filter": "duration:[15 TO 180]",
        "recommended_volume": 0.05,
    },
]


def _freesound_search(api_key: str, query: str, filter_str: str, page_size: int = 6) -> list[dict[str, Any]]:
    params = urllib.parse.urlencode(
        {
            "query": query,
            "filter": filter_str,
            "fields": "id,name,duration,tags,previews,license,username,avg_rating,num_ratings",
            "sort": "rating_desc",
            "page_size": str(page_size),
        }
    )
    url = f"{FREESOUND_SEARCH_URL}?{params}"
    req = urllib.request.Request(
        url,
        headers={
            "Authorization": f"Token {api_key}",
            "User-Agent": "VideoAutomationPipeline/1.0",
        },
        method="GET",
    )
    with urllib.request.urlopen(req, timeout=25) as resp:
        return json.loads(resp.read().decode("utf-8")).get("results") or []


def _download_file(url: str, dest: Path) -> int:
    req = urllib.request.Request(url, headers={"User-Agent": "VideoAutomationPipeline/1.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = resp.read()
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)
    return len(data)


def build_audio_library() -> dict[str, Any]:
    load_dotenv(ROOT_DIR / ".env")
    api_key = os.environ.get("FREESOUND_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("FREESOUND_API_KEY missing in .env")

    lib_dir = ROOT_DIR / "assets_library" / "audio"
    lib_dir.mkdir(parents=True, exist_ok=True)

    catalog: dict[str, Any] = {"bgm": {}, "sfx": {}, "ambience": {}}

    print(f"Building curated local audio library in {lib_dir}...")
    for spec in CURATION_SPECS:
        results = _freesound_search(api_key, spec["query"], spec["filter"])
        if not results and spec.get("fallback_query"):
            results = _freesound_search(api_key, spec["fallback_query"], spec["filter"])

        picked = None
        for r in results:
            previews = r.get("previews") or {}
            hq = previews.get("preview-hq-mp3") or previews.get("preview-lq-mp3")
            if hq:
                picked = (r, hq)
                break

        if not picked:
            print(f"  ✗ {spec['id']}: no Freesound match found.")
            continue

        item, dl_url = picked
        dest = lib_dir / spec["filename"]
        size_bytes = _download_file(dl_url, dest)
        entry = {
            "id": spec["id"],
            "file": spec["filename"],
            "freesound_id": item["id"],
            "name": item["name"],
            "duration_sec": round(float(item.get("duration") or 0), 2),
            "rating": round(float(item.get("avg_rating") or 0), 2),
            "num_ratings": int(item.get("num_ratings") or 0),
            "author": item.get("username", ""),
            "license": item.get("license", ""),
            "bytes": size_bytes,
        }
        for k in ("mood", "role", "recommended_volume", "recommended_volume_under_vo", "recommended_volume_outro"):
            if k in spec:
                entry[k] = spec[k]

        catalog[spec["category"]][spec["id"]] = entry
        print(
            f"  ✓ {spec['filename']} ({entry['duration_sec']}s | ★{entry['rating']} ({entry['num_ratings']}) | "
            f"{size_bytes / 1024:.1f} KB) — {entry['name'][:55]}"
        )

    catalog_path = lib_dir / "catalog.json"
    catalog_path.write_text(json.dumps(catalog, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"\nSaved audio catalog: {catalog_path}")
    return catalog


if __name__ == "__main__":
    build_audio_library()
