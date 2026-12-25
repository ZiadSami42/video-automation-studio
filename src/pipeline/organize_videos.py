#!/usr/bin/env python3
"""Organize downloaded Google Flow videos into the 10 Qalyubia Alaan category folders
and generate `assets_library/media/videos/videos_catalog.json`.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
VIDEOS_DIR = ROOT_DIR / "assets_library" / "media" / "videos"
PROMPTS_JSON = ROOT_DIR / "assets_library" / "omni_prompts" / "100_omni_1_2_flash_broll_prompts.json"

STOPWORDS = {
    "the", "of", "in", "on", "at", "to", "a", "an", "and", "with", "over", "down",
    "into", "from", "shot", "continuous", "unbroken", "slow", "smooth", "medium",
}


def _tokens(text: str) -> set[str]:
    clean = re.sub(r"[^a-z0-9]+", " ", text.lower())
    return {w for w in clean.split() if len(w) >= 3 and w not in STOPWORDS}


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    prompts = json.loads(PROMPTS_JSON.read_text(encoding="utf-8"))
    prompt_tokens = [
        (p, _tokens(p["id"] + " " + p["prompt"]))
        for p in prompts
    ]

    raw_files = sorted(p for p in VIDEOS_DIR.iterdir() if p.is_file() and p.suffix.lower() == ".mp4")
    print(f"Found {len(raw_files)} root MP4 files to organize...")

    seen_hashes: dict[str, str] = {}
    catalog: dict[str, list[dict[str, Any]]] = {}
    duplicates_removed = 0

    for fpath in raw_files:
        fhash = _sha256_file(fpath)
        if fhash in seen_hashes:
            print(f"  [dedup] Removing exact byte duplicate: {fpath.name} (same as {seen_hashes[fhash]})")
            fpath.unlink()
            duplicates_removed += 1
            continue
        seen_hashes[fhash] = fpath.name

        ftoks = _tokens(fpath.stem)
        best_p = None
        best_score = -1.0
        for p, ptoks in prompt_tokens:
            overlap = len(ftoks & ptoks)
            # Boost exact prefix/slug match
            slug_toks = _tokens(p["id"])
            score = overlap + 1.5 * len(ftoks & slug_toks)
            if score > best_score:
                best_score = score
                best_p = p

        assert best_p is not None
        cat = best_p["category"]
        cat_dir = VIDEOS_DIR / cat
        cat_dir.mkdir(parents=True, exist_ok=True)

        dest = cat_dir / fpath.name
        shutil.move(str(fpath), str(dest))

        entries = catalog.setdefault(cat, [])
        entries.append(
            {
                "id": f"{best_p['id']}_{len(entries)+1:02d}",
                "matched_prompt_id": best_p["id"],
                "category": cat,
                "category_ar": best_p["category_ar"],
                "title_ar": best_p["title_ar"],
                "prompt": best_p["prompt"],
                "filename": dest.name,
                "rel_path": f"{cat}/{dest.name}",
                "bytes": dest.stat().st_size,
                "sha256": fhash[:16],
                "media_type": "video",
            }
        )

    catalog_path = VIDEOS_DIR / "videos_catalog.json"
    catalog_path.write_text(json.dumps(catalog, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    total = sum(len(v) for v in catalog.values())
    print(f"\nOrganized {total} unique videos across {len(catalog)} categories (removed {duplicates_removed} exact duplicate):")
    for cat in sorted(catalog.keys()):
        print(f"  {cat}: {len(catalog[cat])} video(s)")
    print(f"Catalog saved: {catalog_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
