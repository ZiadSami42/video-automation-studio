#!/usr/bin/env python3
"""Curate 100 clean, real photographs across the 10 Qalyubia Alaan topics (10 per topic).

Uses `gemini-decision-2` (POST /v1beta/decisions — 200 RPM / 20,000 RPD across 2 keys)
to STRICTLY exclude:
  - Foreign (Western / East Asian / South Asian) faces
  - Foreign architecture, Asian temples, non-Egyptian signage, snow
  - Watermarks, stock logos, heavy overlaid text
  - Blurry or irrelevant images

Resumable / idempotent: saves progress to `assets_library/media/photos/photos_catalog.json`
after every category and generates `PHOTOS_LIBRARY_GALLERY.html`.
"""

from __future__ import annotations

import base64
import html
import json
import sys
import time
from pathlib import Path
from typing import Any

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT_DIR / "src"))

from pipeline.env_loader import load_dotenv
from pipeline.gemini_client import GeminiClient, V1BETA_BASE
from pipeline.media_sources import (
    MediaCandidate,
    deduplicate_candidates,
    download_bytes,
    download_to_file,
    search_openverse,
    search_pixabay,
    search_unsplash,
    search_wikimedia,
)

TARGET_PER_CATEGORY = 10

TOPICS: list[dict[str, Any]] = [
    {
        "id": "01_heritage_archives",
        "title_ar": "التوثيق التاريخي والأرشيف والتراث",
        "queries": [
            ("wikimedia", "Egypt vintage historical archive"),
            ("wikimedia", "Cairo historic architecture facade"),
            ("openverse", "old map egypt nile antique"),
            ("pixabay", "antique books archive vintage paper"),
            ("unsplash", "vintage film projector cinema reel"),
            ("wikimedia", "historic mosque courtyard Egypt"),
        ],
    },
    {
        "id": "02_qalyubia_landmarks",
        "title_ar": "مدن ومعالم القليوبية والنيل",
        "queries": [
            ("wikimedia", "Qalyubia Egypt"),
            ("wikimedia", "Benha Egypt Nile"),
            ("wikimedia", "El Qanater El Khayreya barrage Egypt"),
            ("wikimedia", "Nile river Egypt felucca sunset"),
            ("openverse", "Nile Delta Egypt village palm trees"),
            ("unsplash", "Nile river Egypt sunset boats"),
            ("wikimedia", "Nile river Cairo bridge Egypt"),
            ("wikimedia", "Mosque minaret Cairo Egypt"),
            ("pixabay", "Egypt Nile river boats palm"),
            ("openverse", "Egypt Nile river sunset palm trees"),
            ("wikimedia", "Egypt countryside Nile Delta"),
        ],
    },
    {
        "id": "03_daily_life_markets",
        "title_ar": "الشارع المصري والأسواق والحياة اليومية",
        "queries": [
            ("wikimedia", "Egypt vegetable market street"),
            ("openverse", "Cairo street market vegetables"),
            ("pixabay", "fresh mint herbs green market"),
            ("unsplash", "fresh vegetables market crates spices"),
            ("pixabay", "arabian tea glass mint cup"),
            ("openverse", "egyptian spices market souk"),
            ("pixabay", "fresh tomatoes peppers vegetables basket"),
            ("unsplash", "spices bowls colorful market close up"),
            ("pixabay", "flatbread pita bread bakery fresh"),
            ("unsplash", "oranges pomegranates fruit market"),
        ],
    },
    {
        "id": "04_real_estate_construction",
        "title_ar": "العقارات والإنشاءات والتصميم المعماري",
        "queries": [
            ("unsplash", "modern apartment building architecture exterior"),
            ("pixabay", "architectural blueprints floor plan desk"),
            ("unsplash", "modern luxury living room interior sunlight"),
            ("unsplash", "modern kitchen interior marble"),
            ("pixabay", "house keys handover real estate"),
            ("unsplash", "construction crane building sunset"),
        ],
    },
    {
        "id": "05_business_agency_directory",
        "title_ar": "الأعمال والتسويق ودليل القليوبية",
        "queries": [
            ("unsplash", "cinema camera studio lighting tripod"),
            ("unsplash", "video editing monitor studio dark"),
            ("unsplash", "graphic designer tablet stylus desk"),
            ("pixabay", "business analytics charts laptop desk"),
            ("unsplash", "smartphone hands cafe close up"),
            ("pixabay", "conference hall stage lighting"),
            ("pixabay", "camera lens photography gear studio"),
            ("unsplash", "modern office desk laptop notebook"),
        ],
    },
    {
        "id": "06_agriculture_industry",
        "title_ar": "الزراعة وأراضي الدلتا والصناعة",
        "queries": [
            ("wikimedia", "Nile Delta agriculture green fields Egypt"),
            ("openverse", "Egypt farmland palm trees irrigation"),
            ("pixabay", "orange citrus orchard trees fruit"),
            ("unsplash", "golden wheat field sunlight"),
            ("pixabay", "pottery clay hands wheel artisan"),
            ("unsplash", "modern greenhouse agriculture plants"),
            ("pixabay", "green farm field palm trees sunrise"),
        ],
    },
    {
        "id": "07_education_youth",
        "title_ar": "التعليم والجامعة والشباب والرياضة",
        "queries": [
            ("wikimedia", "Egypt university campus building"),
            ("unsplash", "library wooden desks books sunlight"),
            ("pixabay", "science laboratory microscope glassware"),
            ("unsplash", "notebooks textbooks study desk coffee"),
            ("pixabay", "football pitch green grass stadium sunset"),
            ("unsplash", "graduation cap diploma books"),
        ],
    },
    {
        "id": "08_civic_services_infra",
        "title_ar": "الخدمات العامة والطرق والمرافق",
        "queries": [
            ("wikimedia", "Egypt highway road bridge"),
            ("unsplash", "modern hospital corridor clean hallway"),
            ("pixabay", "medical stethoscope doctor desk"),
            ("wikimedia", "Egypt railway train Nile Delta"),
            ("unsplash", "solar panels blue sky sunlight"),
            ("pixabay", "clean water flow treatment plant"),
            ("unsplash", "asphalt highway road sunset empty"),
            ("pixabay", "hospital medical equipment clean room"),
            ("pixabay", "solar energy panels sunny field"),
            ("unsplash", "railway train tracks countryside sunset"),
        ],
    },
    {
        "id": "09_culture_ramadan_community",
        "title_ar": "المجتمع والثقافة ورمضان والمواسم",
        "queries": [
            ("unsplash", "ramadan lantern fanoos warm light"),
            ("pixabay", "ramadan lantern islamic lamp night"),
            ("unsplash", "arabic calligraphy ink reed pen"),
            ("wikimedia", "Islamic mosque lights night Egypt"),
            ("pixabay", "oud oriental musical instrument wood"),
            ("unsplash", "dates ramadan table brass lantern"),
            ("pixabay", "dates fruit wooden bowl islamic"),
        ],
    },
    {
        "id": "10_cinematic_atmospheric",
        "title_ar": "لقطات انتقالية وسينمائية وأجواء طبيعية",
        "queries": [
            ("unsplash", "sunrise golden palm trees silhouette"),
            ("pixabay", "raindrops window glass night bokeh"),
            ("unsplash", "golden river water shimmer sunset"),
            ("pixabay", "night highway car light trails"),
            ("unsplash", "arabic coffee cup steam morning light"),
            ("unsplash", "dramatic sunlight shadows stone wall"),
            ("pixabay", "golden sunset clouds sky dramatic"),
            ("unsplash", "warm sunlight through palm leaves"),
            ("pixabay", "water ripples golden sunset reflection"),
            ("unsplash", "blue hour city lights bokeh abstract"),
        ],
    },
]

SEARCH_FNS = {
    "wikimedia": search_wikimedia,
    "openverse": search_openverse,
    "pixabay": search_pixabay,
    "unsplash": search_unsplash,
}


def judge_photo_with_decision_2(
    client: GeminiClient,
    topic_label: str,
    cand: MediaCandidate,
) -> dict[str, Any]:
    """Run calibrated binary QA checks via gemini-decision-2 (POST /v1beta/decisions)."""
    raw, ctype = download_bytes(cand.thumb_url, timeout=15)
    if not ctype.startswith("image/") or len(raw) < 1200:
        return {"accepted": False, "reason": "invalid_image_bytes"}
    if ctype not in ("image/jpeg", "image/png", "image/webp"):
        ctype = "image/jpeg"

    b64 = base64.b64encode(raw).decode("ascii")
    payload = {
        "model": "gemini-decision-2",
        "input": [
            {
                "type": "text",
                "text": (
                    f"Evaluate this candidate stock/archival photograph for an Egyptian local media "
                    f"brand (Qalyubia Governorate, Egypt). Target topic: {topic_label}."
                ),
            },
            {
                "type": "image",
                "data": b64,
                "mime_type": ctype,
                "resolution": "low",
            },
        ],
        "questions": {
            "has_foreign_faces": {
                "type": "noul",
                "instructions": (
                    "Does this photo clearly show foreign (European, East Asian, South Asian, or Western) "
                    "human faces or people that would look visibly non-Egyptian in a local Egyptian video? "
                    "Answer no if there are no people or only hands/silhouettes/Middle Eastern people."
                ),
            },
            "has_foreign_elements": {
                "type": "noul",
                "instructions": (
                    "Does this photo show distinctly non-Egyptian architecture, East/South Asian temples, "
                    "European/American street signs, non-Arabic shop signs, snow, or foreign flags?"
                ),
            },
            "has_watermark_or_text": {
                "type": "noul",
                "instructions": (
                    "Does this photo contain a visible watermark, stock agency logo, or large overlaid graphic text?"
                ),
            },
            "is_high_quality_relevant": {
                "type": "noul",
                "instructions": (
                    f"Is this a crisp, high-quality, visually appealing photograph relevant to '{topic_label}'?"
                ),
            },
        },
    }

    url = f"{V1BETA_BASE}/decisions"
    # Rotate across GEMINI_API_KEY and GEMINI_API_KEY_2 with 3 retries per key
    last_err = None
    for key_idx in client._ordered_key_indices_for_call():
        api_key = client.api_keys[key_idx]
        for attempt in range(1, 4):
            try:
                resp = client._rest_post(url, payload, api_key=api_key, timeout=45)
                ans = resp.get("answers") or {}
                p_faces = float((ans.get("has_foreign_faces") or {}).get("noul", 0.5))
                p_foreign = float((ans.get("has_foreign_elements") or {}).get("noul", 0.5))
                p_wm = float((ans.get("has_watermark_or_text") or {}).get("noul", 0.5))
                p_rel = float((ans.get("is_high_quality_relevant") or {}).get("noul", 0.0))

                accepted = (
                    p_faces <= 0.25
                    and p_foreign <= 0.30
                    and p_wm <= 0.25
                    and p_rel >= 0.70
                )
                return {
                    "accepted": accepted,
                    "p_foreign_faces": round(p_faces, 3),
                    "p_foreign_elements": round(p_foreign, 3),
                    "p_watermark": round(p_wm, 3),
                    "p_relevant": round(p_rel, 3),
                }
            except Exception as exc:
                last_err = exc
                if attempt < 3:
                    time.sleep(1.5 * (2 ** (attempt - 1)))
    return {"accepted": False, "reason": f"decision_error:{str(last_err)[:80]}"}


def write_gallery_html(catalog: dict[str, list[dict[str, Any]]], out_path: Path) -> None:
    sections = []
    total = sum(len(v) for v in catalog.values())
    for topic in TOPICS:
        tid = topic["id"]
        items = catalog.get(tid) or []
        cards = []
        for it in items:
            sc = it.get("scores") or {}
            cards.append(
                f"<div class='card'>"
                f"<img src='{html.escape(it['rel_path'])}' loading='lazy' />"
                f"<div class='meta'><b>{html.escape(it['filename'])}</b> ({html.escape(it['source'])})<br/>"
                f"rel={sc.get('p_relevant')} | foreign_face={sc.get('p_foreign_faces')} | foreign_env={sc.get('p_foreign_elements')}</div>"
                f"</div>"
            )
        sections.append(
            f"<section><h2>{html.escape(topic['title_ar'])} ({len(items)}/{TARGET_PER_CATEGORY})</h2>"
            f"<div class='grid'>{''.join(cards)}</div></section>"
        )

    doc = f"""<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
<meta charset="utf-8" />
<title>مكتبة الصور المنتقاة ({total} صورة) — القليوبية الآن</title>
<style>
  body {{ font-family: system-ui, sans-serif; background:#0f1115; color:#eee; margin:20px; }}
  h2 {{ color:#f6c957; border-bottom:1px solid #262b36; padding-bottom:6px; }}
  .grid {{ display:grid; grid-template-columns:repeat(auto-fill, minmax(210px, 1fr)); gap:12px; margin-bottom:28px; }}
  .card {{ background:#171a21; border:1px solid #262b36; border-radius:8px; overflow:hidden; }}
  .card img {{ width:100%; height:160px; object-fit:cover; display:block; }}
  .meta {{ padding:8px; font-size:11px; color:#9aa4b2; direction:ltr; text-align:left; }}
</style>
</head>
<body>
  <h1>مكتبة الصور الواقعية المنتقاة — القليوبية الآن ({total} صورة)</h1>
  <p>مفلترة آلياً عبر <code>gemini-decision-2</code> لاستبعاد الوجوه الأجنبية والعناصر غير المصرية والعلامات المائية.</p>
  {''.join(sections)}
</body>
</html>
"""
    out_path.write_text(doc, encoding="utf-8")


def main() -> int:
    load_dotenv(ROOT_DIR / ".env")
    photos_root = ROOT_DIR / "assets_library" / "media" / "photos"
    photos_root.mkdir(parents=True, exist_ok=True)
    catalog_path = photos_root / "photos_catalog.json"

    catalog: dict[str, list[dict[str, Any]]] = (
        json.loads(catalog_path.read_text(encoding="utf-8")) if catalog_path.exists() else {}
    )
    used_urls: set[str] = {
        it["image_url"] for items in catalog.values() for it in items if it.get("image_url")
    }

    client = GeminiClient(max_retries=3, base_backoff_sec=1.5)
    total_saved = sum(len(v) for v in catalog.values())
    print(f"Starting 100-Photo Curated Library Builder (currently saved: {total_saved}/100)...")

    for topic in TOPICS:
        tid = topic["id"]
        title_ar = topic["title_ar"]
        cat_dir = photos_root / tid
        cat_dir.mkdir(parents=True, exist_ok=True)
        saved = catalog.setdefault(tid, [])

        if len(saved) >= TARGET_PER_CATEGORY:
            print(f"  [{tid}] Already complete ({len(saved)}/{TARGET_PER_CATEGORY}). Skipping.")
            continue

        print(f"  [{tid}] {title_ar} — need {TARGET_PER_CATEGORY - len(saved)} more photo(s)...")
        pool: list[MediaCandidate] = []
        for src_name, query in topic["queries"]:
            fn = SEARCH_FNS[src_name]
            hits = fn(query, limit=6, min_width=700)
            pool.extend(deduplicate_candidates(hits, used_urls))

        pool = deduplicate_candidates(pool, used_urls)
        checked = 0
        rejected = 0

        for cand in pool:
            if len(saved) >= TARGET_PER_CATEGORY:
                break
            checked += 1
            try:
                verdict = judge_photo_with_decision_2(client, f"{tid} ({title_ar})", cand)
            except Exception:
                continue

            if not verdict.get("accepted"):
                rejected += 1
                continue

            idx_num = len(saved) + 1
            fname = f"photo_{idx_num:02d}.jpg"
            dest = cat_dir / fname
            try:
                download_to_file(cand.image_url, dest, timeout=25)
            except Exception:
                continue

            used_urls.add(cand.image_url)
            saved.append(
                {
                    "id": f"{tid}_{idx_num:02d}",
                    "category": tid,
                    "title_ar": title_ar,
                    "filename": fname,
                    "rel_path": f"{tid}/{fname}",
                    "source": cand.source,
                    "query": cand.query,
                    "title": cand.title,
                    "image_url": cand.image_url,
                    "width": cand.width,
                    "height": cand.height,
                    "scores": verdict,
                }
            )

        catalog_path.write_text(json.dumps(catalog, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(
            f"      ✓ Saved {len(saved)}/{TARGET_PER_CATEGORY} "
            f"(checked={checked}, rejected_foreign_or_lowq={rejected})"
        )

    write_gallery_html(catalog, photos_root / "PHOTOS_LIBRARY_GALLERY.html")
    grand_total = sum(len(v) for v in catalog.values())
    print(f"\nDONE! Total curated Egyptian-safe photos: {grand_total}/100")
    print(f"Catalog: {catalog_path}")
    print(f"Gallery: {photos_root / 'PHOTOS_LIBRARY_GALLERY.html'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
