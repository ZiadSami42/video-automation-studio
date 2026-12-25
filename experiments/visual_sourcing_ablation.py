#!/usr/bin/env python3
"""Controlled Scientific Ablation for Real-Media Image Sourcing (No-AI-First).

Runs on runs/friday_market_active/03_storyboard.json across 3 isolated branches:
  - Branch 1: Arabic-only query on Wikimedia (baseline)
  - Branch 2: Multi-tier EN/B-Roll queries across Wikimedia + Openverse + Pixabay + Unsplash (Blind Top-1)
  - Branch 3: Same multi-source pool + Gemini Vision Judge (gemini-3.5-flash-lite) + Cross-Scene Deduplication

Downloads Branch 3 winners directly into runs/friday_market_active/assets/scene_XX.jpg
and generates VISUAL_EVALUATION.html + VISUAL_EVALUATION.md for instant visual comparison.
"""

from __future__ import annotations

import html
import json
import sys
import time
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))
sys.path.insert(0, str(ROOT_DIR / "src"))

from pipeline.env_loader import load_dotenv
from pipeline.gemini_client import GeminiClient
from pipeline.media_sources import (
    MediaCandidate,
    deduplicate_candidates,
    download_to_file,
    search_openverse,
    search_pixabay,
    search_unsplash,
    search_wikimedia,
)
from pipeline.visual_judge import rank_candidates_with_gemini_vision


def _gather_multi_source_pool(sq: dict[str, str], used_urls: set[str]) -> list[MediaCandidate]:
    """Fetch balanced candidates from Pixabay, Unsplash, Openverse, and Wikimedia."""
    exact_en = sq.get("exact_en") or ""
    broll_en = sq.get("broll_en") or exact_en
    broad_en = sq.get("broad_fallback_en") or broll_en

    pool: list[MediaCandidate] = []

    # Pull top 2 from each real-media source so Gemini Vision sees a diverse pool
    for fn, q in [
        (search_unsplash, broll_en),
        (search_pixabay, broll_en),
        (search_openverse, exact_en),
        (search_wikimedia, exact_en),
    ]:
        hits = deduplicate_candidates(fn(q, limit=3), used_urls)
        pool.extend(hits[:2])

    # If pool is sparse, broaden queries
    if len(pool) < 4 and broad_en:
        for fn in (search_unsplash, search_pixabay, search_openverse):
            hits = deduplicate_candidates(fn(broad_en, limit=3), used_urls)
            pool.extend(hits[:2])

    return deduplicate_candidates(pool, used_urls)


def main() -> int:
    load_dotenv(ROOT_DIR / ".env")
    run_dir = ROOT_DIR / "runs" / "friday_market_active"
    storyboard = json.loads((run_dir / "03_storyboard.json").read_text(encoding="utf-8"))
    assets_dir = run_dir / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)

    gemini = GeminiClient(default_model="gemini-3.5-flash-lite")

    used_urls_b3: set[str] = set()
    scene_reports: list[dict[str, Any]] = []
    manifest: list[dict[str, Any]] = []

    scenes = storyboard.get("scenes") or []
    print(f"Running 3-branch Visual Sourcing Ablation on {len(scenes)} scenes...")

    for sc in scenes:
        sid = int(sc["scene_id"])
        role = sc.get("role", "body")
        vtype = sc.get("visual_type", "")
        narration = sc.get("narration_text", "")
        desc = sc.get("visual_description", "")
        sq = sc.get("search_queries") or {}

        if role == "outro" or vtype == "brand_outro":
            print(f"  [Scene {sid:02d}] Skipping brand_outro (handled by Brand Kit / Remotion Outro).")
            scene_reports.append(
                {
                    "scene_id": sid,
                    "role": role,
                    "narration": narration,
                    "description": desc,
                    "skipped_outro": True,
                }
            )
            continue

        t0 = time.time()
        print(f"  [Scene {sid:02d}] {narration}")

        # Branch 1: Arabic-only query on Wikimedia
        ar_q = sq.get("exact_ar") or narration
        b1_hits = search_wikimedia(ar_q, limit=3)
        b1_pick = b1_hits[0] if b1_hits else None

        # Branch 2 & 3 Pool: Multi-tier EN/B-Roll across 4 sources
        pool = _gather_multi_source_pool(sq, used_urls_b3)
        b2_pick = pool[0] if pool else None

        # Branch 3: Gemini Vision Judge on top 6 diverse candidates
        verdict = rank_candidates_with_gemini_vision(
            client=gemini,
            scene_narration=narration,
            visual_description=desc,
            candidates=pool,
            max_candidates=6,
        )
        best_idx = int(verdict.get("best_index", -1))
        b3_pick = pool[best_idx] if (0 <= best_idx < len(pool)) else b2_pick

        downloaded_file = None
        if b3_pick is not None:
            used_urls_b3.add(b3_pick.image_url)
            target_path = assets_dir / f"scene_{sid:02d}.jpg"
            try:
                download_to_file(b3_pick.image_url, target_path)
                downloaded_file = target_path.name
            except Exception as exc:
                print(f"      ! Download failed for {b3_pick.image_url}: {exc}")

        elapsed = round(time.time() - t0, 2)
        print(
            f"      B1(AR-Wiki): {'HIT' if b1_pick else 'MISS'} | "
            f"Pool: {len(pool)} | "
            f"B3(Vision Judge -> {b3_pick.source if b3_pick else 'NONE'} | conf={verdict.get('confidence')} | {elapsed}s)"
        )

        scene_reports.append(
            {
                "scene_id": sid,
                "role": role,
                "narration": narration,
                "description": desc,
                "queries": sq,
                "pool_count": len(pool),
                "b1_pick": b1_pick.to_dict() if b1_pick else None,
                "b2_pick": b2_pick.to_dict() if b2_pick else None,
                "b3_pick": b3_pick.to_dict() if b3_pick else None,
                "b3_verdict": verdict,
                "downloaded_file": downloaded_file,
                "elapsed_sec": elapsed,
            }
        )
        if b3_pick and downloaded_file:
            manifest.append(
                {
                    "scene_id": sid,
                    "file": f"assets/{downloaded_file}",
                    "source": b3_pick.source,
                    "image_url": b3_pick.image_url,
                    "page_url": b3_pick.page_url,
                    "width": b3_pick.width,
                    "height": b3_pick.height,
                    "judge_confidence": verdict.get("confidence"),
                    "judge_reason": verdict.get("reason_ar"),
                }
            )

    (assets_dir / "sources_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (run_dir / "visual_ablation_results.json").write_text(
        json.dumps(scene_reports, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    # Write Markdown summary
    md_lines = [
        "# تقرير تجربة جلب الصور الواقعية (Real-Media Ablation — No AI)",
        "",
        "مقارنة 3 فروع على مشاهد **سوق الخضار يوم الجمعة في مصر** (المصادر: `Wikimedia` + `Openverse` + `Pixabay` + `Unsplash` + حكم `Gemini Vision`):",
        "",
        "| المشهد | Branch 1 (عربي فقط / Wikimedia) | حجم الـ Pool (4 مصادر) | Branch 2 (أول نتيجة عمياء) | Branch 3 (حكم Gemini Vision — المعتمد) | الثقة | سبب الاختيار |",
        "| :---: | :---: | :---: | :--- | :--- | :---: | :--- |",
    ]
    for r in scene_reports:
        if r.get("skipped_outro"):
            md_lines.append(f"| Scene {r['scene_id']:02d} | — | — | — | `brand_outro` (قالب الهوية) | — | شريحة ختام ثابتة |")
            continue
        b1_s = f"✅ `{r['b1_pick']['source']}`" if r["b1_pick"] else "❌ 0 نتائج"
        b2_s = f"`{r['b2_pick']['source']}`" if r["b2_pick"] else "❌"
        b3_s = f"**`{r['b3_pick']['source']}`** → `{r['downloaded_file']}`" if r["b3_pick"] else "❌"
        conf = r["b3_verdict"].get("confidence", "")
        reason = str(r["b3_verdict"].get("reason_ar", "")).replace("|", "-")
        md_lines.append(
            f"| Scene {r['scene_id']:02d} | {b1_s} | {r['pool_count']} | {b2_s} | {b3_s} | `{conf}` | {reason} |"
        )
    md_lines.append("")
    (run_dir / "VISUAL_EVALUATION.md").write_text("\n".join(md_lines), encoding="utf-8")

    # Write self-contained Visual HTML side-by-side comparison page
    cards_html: list[str] = []
    for r in scene_reports:
        if r.get("skipped_outro"):
            continue
        sid = r["scene_id"]

        def _render_cell(label: str, pick: dict[str, Any] | None, local_file: str | None = None, extra: str = "") -> str:
            if not pick:
                return f"<div class='cell miss'><h4>{label}</h4><p>لا توجد نتائج (0 hits)</p></div>"
            src_img = f"assets/{local_file}" if local_file else pick["thumb_url"]
            return (
                f"<div class='cell'>"
                f"<h4>{label} <span class='badge'>{html.escape(pick['source'])}</span></h4>"
                f"<a href='{html.escape(pick['image_url'])}' target='_blank'>"
                f"<img src='{html.escape(src_img)}' loading='lazy' /></a>"
                f"<div class='meta'>{pick['width']}×{pick['height']} — {html.escape(pick['title'][:70])}</div>"
                f"{extra}"
                f"</div>"
            )

        verdict = r["b3_verdict"]
        extra_b3 = (
            f"<div class='reason'><strong>حكم Gemini Vision ({html.escape(str(verdict.get('confidence')))}):</strong> "
            f"{html.escape(str(verdict.get('reason_ar', '')))}</div>"
        )
        cards_html.append(
            f"<section class='scene'>"
            f"<h2>Scene {sid:02d}: {html.escape(r['narration'])}</h2>"
            f"<p class='desc'>{html.escape(r['description'])}</p>"
            f"<div class='grid'>"
            f"{_render_cell('Branch 1: عربي فقط (Wikimedia)', r['b1_pick'])}"
            f"{_render_cell('Branch 2: متعدد المصادر (Top-1 أعمى)', r['b2_pick'])}"
            f"{_render_cell('Branch 3: متعدد المصادر + Gemini Vision ✅', r['b3_pick'], r['downloaded_file'], extra_b3)}"
            f"</div></section>"
        )

    html_doc = f"""<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
<meta charset="utf-8" />
<title>مقارنة تجارب جلب الصور — سوق الخضار يوم الجمعة</title>
<style>
  body {{ font-family: system-ui, -apple-system, sans-serif; background: #0f1115; color: #eee; margin: 24px; }}
  h1 {{ margin-bottom: 6px; }}
  .sub {{ color: #9aa4b2; margin-bottom: 24px; }}
  .scene {{ background: #171a21; border: 1px solid #262b36; border-radius: 12px; padding: 18px; margin-bottom: 22px; }}
  .scene h2 {{ margin: 0 0 6px 0; font-size: 18px; color: #f6c957; }}
  .desc {{ margin: 0 0 14px 0; color: #b7c0cd; font-size: 14px; }}
  .grid {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 14px; }}
  .cell {{ background: #101319; border: 1px solid #2a303c; border-radius: 10px; padding: 10px; }}
  .cell.miss {{ display: flex; flex-direction: column; justify-content: center; align-items: center; color: #e06c75; min-height: 200px; }}
  .cell h4 {{ margin: 0 0 8px 0; font-size: 13px; display: flex; justify-content: space-between; align-items: center; }}
  .badge {{ background: #263248; color: #8ab4f8; padding: 2px 7px; border-radius: 6px; font-size: 11px; }}
  .cell img {{ width: 100%; height: 220px; object-fit: cover; border-radius: 6px; display: block; }}
  .meta {{ font-size: 11px; color: #8d97a6; margin-top: 6px; direction: ltr; text-align: left; }}
  .reason {{ margin-top: 8px; padding: 8px; background: #19241d; border-radius: 6px; font-size: 12px; color: #a7f3d0; }}
</style>
</head>
<body>
  <h1>مقارنة شجرة تجارب جلب الصور الواقعية (بدون ذكاء اصطناعي)</h1>
  <p class="sub">المشروع: friday_market_active | المصادر: Wikimedia + Openverse + Pixabay + Unsplash + Gemini Vision Judge</p>
  {''.join(cards_html)}
</body>
</html>
"""
    (run_dir / "VISUAL_EVALUATION.html").write_text(html_doc, encoding="utf-8")
    print(f"\nSaved visual comparison page: {run_dir / 'VISUAL_EVALUATION.html'}")
    print(f"Saved Markdown report:        {run_dir / 'VISUAL_EVALUATION.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
