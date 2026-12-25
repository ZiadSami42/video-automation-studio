#!/usr/bin/env python3
"""Multimodal Semantic Media Index powered by `gemini-embedding-2` (2,000 RPD across 2 keys).

Indexes all curated local photos (assets_library/media/photos/) and Google Flow / Omni 1.2 Flash
videos (assets_library/media/videos/) into `assets_library/media/media_index.json` with 768-dim
L2-normalized embeddings for instant semantic retrieval with calibrated cosine similarity thresholds.
"""

from __future__ import annotations

import json
import math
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

EMBED_MODEL = "gemini-embedding-2"
EMBED_DIM = 768
INDEX_PATH = ROOT_DIR / "assets_library" / "media" / "media_index.json"


def _l2_normalize(vec: list[float]) -> list[float]:
    norm = math.sqrt(sum(x * x for x in vec))
    if norm <= 1e-12:
        return vec
    return [round(x / norm, 6) for x in vec]


def cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    return sum(x * y for x, y in zip(a, b))


def embed_text(
    client: GeminiClient,
    text: str,
    task_type: str = "RETRIEVAL_DOCUMENT",
) -> list[float]:
    """Generate a 768-dim L2-normalized embedding via gemini-embedding-2 with dual-key rotation."""
    url = f"{V1BETA_BASE}/models/{EMBED_MODEL}:embedContent"
    payload = {
        "model": f"models/{EMBED_MODEL}",
        "content": {"parts": [{"text": text}]},
        "taskType": task_type,
        "outputDimensionality": EMBED_DIM,
    }
    last_err: Exception | None = None
    for key_idx in client._ordered_key_indices_for_call():
        api_key = client.api_keys[key_idx]
        for attempt in range(1, 4):
            try:
                resp = client._rest_post(url, payload, api_key=api_key, timeout=30)
                values = (resp.get("embedding") or {}).get("values") or []
                if values:
                    return _l2_normalize([float(v) for v in values])
            except Exception as exc:
                last_err = exc
                if attempt < 3:
                    time.sleep(1.5 * (2 ** (attempt - 1)))
    raise RuntimeError(f"gemini-embedding-2 failed: {last_err}")


def build_or_update_media_index() -> dict[str, Any]:
    """Index all photos + videos into media_index.json (resumable / idempotent)."""
    load_dotenv(ROOT_DIR / ".env")
    client = GeminiClient(max_retries=3, base_backoff_sec=1.5)

    existing: dict[str, dict[str, Any]] = {}
    if INDEX_PATH.exists():
        raw = json.loads(INDEX_PATH.read_text(encoding="utf-8"))
        for item in raw.get("items") or []:
            existing[item["id"]] = item

    # Gather all records from videos_catalog.json and photos_catalog.json
    records: list[dict[str, Any]] = []

    v_cat_path = ROOT_DIR / "assets_library" / "media" / "videos" / "videos_catalog.json"
    if v_cat_path.exists():
        v_cat = json.loads(v_cat_path.read_text(encoding="utf-8"))
        for cat, entries in v_cat.items():
            for e in entries:
                abs_path = ROOT_DIR / "assets_library" / "media" / "videos" / e["rel_path"]
                if not abs_path.exists():
                    continue
                embed_doc = (
                    f"Video B-Roll | Category: {cat} ({e.get('category_ar', '')}) | "
                    f"Arabic Title: {e.get('title_ar', '')} | "
                    f"Visual Description: {e.get('prompt', '')}"
                )
                records.append(
                    {
                        "id": f"vid::{e['id']}",
                        "media_type": "video",
                        "category": cat,
                        "title_ar": e.get("title_ar", ""),
                        "rel_path": f"videos/{e['rel_path']}",
                        "embed_doc": embed_doc,
                    }
                )

    p_cat_path = ROOT_DIR / "assets_library" / "media" / "photos" / "photos_catalog.json"
    if p_cat_path.exists():
        p_cat = json.loads(p_cat_path.read_text(encoding="utf-8"))
        for cat, entries in p_cat.items():
            for e in entries:
                abs_path = ROOT_DIR / "assets_library" / "media" / "photos" / e["rel_path"]
                if not abs_path.exists():
                    continue
                embed_doc = (
                    f"Photograph | Category: {cat} ({e.get('title_ar', '')}) | "
                    f"Title: {e.get('title', '')} | Query: {e.get('query', '')}"
                )
                records.append(
                    {
                        "id": f"img::{e['id']}",
                        "media_type": "photo",
                        "category": cat,
                        "title_ar": e.get("title_ar", ""),
                        "rel_path": f"photos/{e['rel_path']}",
                        "embed_doc": embed_doc,
                    }
                )

    indexed_items: list[dict[str, Any]] = []
    newly_embedded = 0
    reused = 0

    print(f"Indexing {len(records)} local media assets (videos + photos) with {EMBED_MODEL}...")
    for i, rec in enumerate(records, 1):
        prev = existing.get(rec["id"])
        if prev and prev.get("embed_doc") == rec["embed_doc"] and prev.get("embedding"):
            indexed_items.append(prev)
            reused += 1
            continue

        vec = embed_text(client, rec["embed_doc"], task_type="RETRIEVAL_DOCUMENT")
        rec["embedding"] = vec
        indexed_items.append(rec)
        newly_embedded += 1
        if newly_embedded % 20 == 0:
            print(f"  ... embedded {newly_embedded} new assets ({i}/{len(records)})")

    out = {
        "model": EMBED_MODEL,
        "dimensions": EMBED_DIM,
        "total_items": len(indexed_items),
        "video_count": sum(1 for x in indexed_items if x["media_type"] == "video"),
        "photo_count": sum(1 for x in indexed_items if x["media_type"] == "photo"),
        "items": indexed_items,
    }
    INDEX_PATH.parent.mkdir(parents=True, exist_ok=True)
    INDEX_PATH.write_text(json.dumps(out, ensure_ascii=False) + "\n", encoding="utf-8")
    print(
        f"✓ Media index ready: {out['video_count']} videos + {out['photo_count']} photos = "
        f"{out['total_items']} total (new={newly_embedded}, cached={reused}) -> {INDEX_PATH}"
    )
    return out


def search_media_library(
    client: GeminiClient,
    query_text: str,
    *,
    top_k: int = 5,
    prefer_type: str | None = None,
    min_similarity: float = 0.55,
    exclude_ids: set[str] | None = None,
    category_boost: str | None = None,
) -> list[dict[str, Any]]:
    """Semantic search over the local photo+video library using cosine similarity."""
    if not INDEX_PATH.exists():
        return []
    index_data = json.loads(INDEX_PATH.read_text(encoding="utf-8"))
    q_vec = embed_text(client, query_text, task_type="RETRIEVAL_QUERY")
    excluded = exclude_ids or set()

    scored: list[tuple[float, dict[str, Any]]] = []
    for item in index_data.get("items") or []:
        if item["id"] in excluded:
            continue
        if prefer_type and item["media_type"] != prefer_type:
            continue
        sim = cosine_similarity(q_vec, item["embedding"])
        effective = sim + (0.04 if (category_boost and item["category"] == category_boost) else 0.0)
        if sim >= min_similarity:
            scored.append(
                (
                    effective,
                    {
                        "id": item["id"],
                        "media_type": item["media_type"],
                        "category": item["category"],
                        "title_ar": item["title_ar"],
                        "rel_path": item["rel_path"],
                        "abs_path": str(ROOT_DIR / "assets_library" / "media" / item["rel_path"]),
                        "similarity": round(sim, 4),
                    },
                )
            )
    scored.sort(key=lambda x: x[0], reverse=True)
    return [x[1] for x in scored[:top_k]]


if __name__ == "__main__":
    build_or_update_media_index()
