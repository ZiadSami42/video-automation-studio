#!/usr/bin/env python3
"""Dynamic BGM & SFX Audio Library Scanner, Auto-Converter, EBU R128 Normalizer,
and `gemini-embedding-2` Semantic Indexer.

- Scans `assets_library/audio/{bgm,sfx}` and `brands/<brand_id>/audio/{bgm,sfx}`.
- Automatically removes deleted files from `audio_index.json`.
- Auto-converts non-MP3 files (WAV/M4A/OGG/FLAC/AAC) to 48kHz normalized MP3.
- Generates semantic metadata (mood, role, tags) + 768-dim `gemini-embedding-2` vectors
  so `brand_director.py` dynamically selects the best BGM & SFX for ANY script.
"""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path
from typing import Any

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT_DIR / "src"))

from pipeline.audio_mastering import master_audio_stem
from pipeline.env_loader import load_dotenv
from pipeline.gemini_client import GeminiClient
from pipeline.media_index import cosine_similarity, embed_text

AUDIO_INDEX_PATH = ROOT_DIR / "assets_library" / "audio" / "audio_index.json"
SUPPORTED_AUDIO_EXTS = {".mp3", ".wav", ".m4a", ".ogg", ".flac", ".aac"}


def _human_tokens(filename: str) -> str:
    stem = Path(filename).stem
    return re.sub(r"[_\-]+", " ", stem).strip()


def _infer_audio_description(kind: str, filename: str, existing_meta: dict[str, Any] | None = None) -> str:
    """Build a rich bilingual semantic description for embedding."""
    clean_name = _human_tokens(filename)
    catalog_name = (existing_meta or {}).get("name") or ""
    mood = (existing_meta or {}).get("mood") or ""
    role = (existing_meta or {}).get("role") or ""

    if kind == "bgm":
        return (
            f"Background Music (BGM) instrumental bed | File: {clean_name} | "
            f"Catalog Title: {catalog_name} | Mood: {mood} | "
            f"Suitable for short-form Arabic documentary, news, street storytelling, or commercial reel."
        )
    return (
        f"Short Sound Effect (SFX) | File: {clean_name} | "
        f"Catalog Title: {catalog_name} | Role: {role} | "
        f"Transition accent, cut sound, shutter, whoosh, or title pop."
    )


def _scan_audio_files() -> list[tuple[str, str, Path]]:
    """Return list of (scope, kind, path) for shared library + all brand audio dirs."""
    found: list[tuple[str, str, Path]] = []
    scan_roots: list[tuple[str, Path]] = [("shared", ROOT_DIR / "assets_library" / "audio")]

    brands_dir = ROOT_DIR / "brands"
    if brands_dir.exists():
        for bdir in sorted(brands_dir.iterdir()):
            if bdir.is_dir() and (bdir / "audio").is_dir():
                scan_roots.append((bdir.name, bdir / "audio"))

    for scope, root in scan_roots:
        for kind in ("bgm", "sfx"):
            kdir = root / kind
            if not kdir.exists():
                continue
            for f in sorted(kdir.iterdir()):
                if not f.is_file() or f.name.startswith("_"):
                    continue
                ext = f.suffix.lower()
                if ext not in SUPPORTED_AUDIO_EXTS:
                    continue
                # Auto-convert non-MP3 to normalized MP3 in place
                if ext != ".mp3":
                    target_mp3 = f.with_suffix(".mp3")
                    target_lufs = -16.0 if kind == "bgm" else -18.0
                    try:
                        master_audio_stem(f, target_mp3, target_lufs=target_lufs, true_peak=-2.0)
                        f.unlink(missing_ok=True)
                        f = target_mp3
                    except Exception as exc:
                        print(f"  [warn] Could not convert {f.name}: {exc}")
                found.append((scope, kind, f))
    return found


def build_or_update_audio_index() -> dict[str, Any]:
    """Scan BGM/SFX folders, prune deleted files, and index new audio files with gemini-embedding-2."""
    load_dotenv(ROOT_DIR / ".env")
    client = GeminiClient(max_retries=3, base_backoff_sec=1.5)

    # Load existing index for caching
    prev_by_id: dict[str, dict[str, Any]] = {}
    if AUDIO_INDEX_PATH.exists():
        try:
            raw = json.loads(AUDIO_INDEX_PATH.read_text(encoding="utf-8"))
            for it in raw.get("items") or []:
                prev_by_id[it["id"]] = it
        except Exception:
            pass

    # Optional legacy catalog metadata enrichment
    legacy_meta: dict[str, dict[str, Any]] = {}
    legacy_cat = ROOT_DIR / "assets_library" / "audio" / "catalog.json"
    if legacy_cat.exists():
        try:
            cat_data = json.loads(legacy_cat.read_text(encoding="utf-8"))
            for section in ("bgm", "sfx"):
                for _, entry in (cat_data.get(section) or {}).items():
                    if entry.get("file"):
                        legacy_meta[Path(entry["file"]).name] = entry
        except Exception:
            pass

    scanned = _scan_audio_files()
    items: list[dict[str, Any]] = []
    newly_indexed = 0
    reused = 0

    print(f"Indexing {len(scanned)} audio tracks (BGM + SFX) with gemini-embedding-2...")
    for scope, kind, fpath in scanned:
        rel_from_root = str(fpath.resolve().relative_to(ROOT_DIR.resolve())).replace("\\", "/")
        item_id = f"{scope}::{kind}::{fpath.stem}"
        mtime = int(fpath.stat().st_mtime)
        size = fpath.stat().st_size

        prev = prev_by_id.get(item_id)
        if prev and prev.get("mtime") == mtime and prev.get("size") == size and prev.get("embedding"):
            items.append(prev)
            reused += 1
            continue

        meta = legacy_meta.get(fpath.name)
        desc = _infer_audio_description(kind, fpath.name, meta)
        vec = embed_text(client, desc, task_type="RETRIEVAL_DOCUMENT")

        items.append(
            {
                "id": item_id,
                "scope": scope,
                "kind": kind,
                "filename": fpath.name,
                "label": _human_tokens(fpath.name),
                "rel_path": rel_from_root,
                "description": desc,
                "mood": (meta or {}).get("mood", ""),
                "role": (meta or {}).get("role", ""),
                "mtime": mtime,
                "size": size,
                "embedding": vec,
            }
        )
        newly_indexed += 1

    out = {
        "model": "gemini-embedding-2",
        "total_items": len(items),
        "bgm_count": sum(1 for x in items if x["kind"] == "bgm"),
        "sfx_count": sum(1 for x in items if x["kind"] == "sfx"),
        "items": items,
    }
    AUDIO_INDEX_PATH.parent.mkdir(parents=True, exist_ok=True)
    AUDIO_INDEX_PATH.write_text(json.dumps(out, ensure_ascii=False) + "\n", encoding="utf-8")
    print(
        f"[OK] Audio index ready: {out['bgm_count']} BGM + {out['sfx_count']} SFX = "
        f"{out['total_items']} total (new={newly_indexed}, cached={reused})"
    )
    return out


def list_audio_tracks(brand_id: str | None = None) -> dict[str, list[dict[str, Any]]]:
    """Return live BGM and SFX track lists (pruning any deleted files on the fly)."""
    scanned = _scan_audio_files()
    bgm_list: list[dict[str, Any]] = []
    sfx_list: list[dict[str, Any]] = []
    for scope, kind, fpath in scanned:
        if brand_id and scope not in ("shared", brand_id):
            continue
        rel = str(fpath.resolve().relative_to(ROOT_DIR.resolve())).replace("\\", "/")
        rec = {
            "id": f"{scope}::{kind}::{fpath.stem}",
            "scope": scope,
            "kind": kind,
            "filename": fpath.name,
            "label": _human_tokens(fpath.name),
            "rel_path": rel,
            "size_kb": round(fpath.stat().st_size / 1024, 1),
        }
        (bgm_list if kind == "bgm" else sfx_list).append(rec)
    return {"bgm": bgm_list, "sfx": sfx_list}


def search_audio_library(
    client: GeminiClient,
    query_text: str,
    *,
    kind: str,
    brand_id: str = "qalyubia_alaan",
    top_k: int = 3,
) -> list[dict[str, Any]]:
    """Semantically retrieve the best matching live BGM or SFX track from audio_index.json."""
    if not AUDIO_INDEX_PATH.exists():
        try:
            build_or_update_audio_index()
        except Exception:
            return []

    data = json.loads(AUDIO_INDEX_PATH.read_text(encoding="utf-8"))
    q_vec = embed_text(client, query_text, task_type="RETRIEVAL_QUERY")

    scored: list[tuple[float, dict[str, Any]]] = []
    for item in data.get("items") or []:
        if item.get("kind") != kind:
            continue
        if item.get("scope") not in ("shared", brand_id):
            continue
        abs_path = ROOT_DIR / item["rel_path"]
        if not abs_path.exists():
            continue
        sim = cosine_similarity(q_vec, item.get("embedding") or [])
        # Slightly prefer brand-specific audio over shared when relevance is close
        boost = 0.05 if item.get("scope") == brand_id else 0.0
        scored.append(
            (
                sim + boost,
                {
                    **{k: v for k, v in item.items() if k != "embedding"},
                    "abs_path": str(abs_path),
                    "similarity": round(sim, 4),
                },
            )
        )
    scored.sort(key=lambda x: x[0], reverse=True)
    return [x[1] for x in scored[:top_k]]


if __name__ == "__main__":
    build_or_update_audio_index()
