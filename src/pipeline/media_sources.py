"""Zero-dependency multi-source real-media image search & downloader.

Supported real-media sources (no copyright rejection filters — user owns final review):
  1. Wikimedia Commons API (free, no key — great for historical figures & Egypt places)
  2. Openverse API (free, no key — aggregates Flickr, Wikimedia, museums)
  3. Pixabay API (PIXABAY_API_KEY — high-res daily-life photography)
  4. Unsplash API (UNSPLASH_ACCESS_KEY — editorial high-res photography)
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

USER_AGENT = "VideoAutomationPipeline/1.0 (https://github.com/local/video-automation; contact@local)"
ALLOWED_PHOTO_EXTS = (".jpg", ".jpeg", ".png", ".webp")


@dataclass
class MediaCandidate:
    source: str
    query: str
    title: str
    image_url: str
    thumb_url: str
    width: int
    height: int
    page_url: str = ""
    author: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _http_get_json(url: str, headers: dict[str, str] | None = None, timeout: int = 20) -> Any:
    hdrs = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    if headers:
        hdrs.update(headers)
    req = urllib.request.Request(url, headers=hdrs, method="GET")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def download_bytes(url: str, timeout: int = 25) -> tuple[bytes, str]:
    """Download raw bytes and mime type from an image URL."""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT}, method="GET")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        ctype = (resp.headers.get("Content-Type") or "image/jpeg").split(";")[0].strip().lower()
        return resp.read(), ctype


def download_to_file(url: str, output_path: Path, timeout: int = 30) -> Path:
    raw, _ = download_bytes(url, timeout=timeout)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(raw)
    return output_path


def search_wikimedia(query: str, limit: int = 5, min_width: int = 600) -> list[MediaCandidate]:
    """Search Wikimedia Commons File namespace for real photographs."""
    if not query.strip():
        return []
    params = urllib.parse.urlencode(
        {
            "action": "query",
            "format": "json",
            "generator": "search",
            "gsrsearch": query,
            "gsrnamespace": "6",
            "gsrlimit": str(max(limit * 3, 12)),
            "prop": "imageinfo",
            "iiprop": "url|size|mime|extmetadata",
            "iiurlwidth": "640",
        }
    )
    url = f"https://commons.wikimedia.org/w/api.php?{params}"
    try:
        data = _http_get_json(url)
    except Exception as exc:
        print(f"    [wikimedia] search error for '{query}': {exc}")
        return []

    pages = (data.get("query") or {}).get("pages") or {}
    results: list[MediaCandidate] = []
    for page in sorted(pages.values(), key=lambda p: p.get("index", 999)):
        infos = page.get("imageinfo") or []
        if not infos:
            continue
        info = infos[0]
        mime = str(info.get("mime") or "").lower()
        if mime not in ("image/jpeg", "image/png", "image/webp"):
            continue
        w = int(info.get("width") or 0)
        h = int(info.get("height") or 0)
        if w < min_width or h < 300:
            continue
        img_url = str(info.get("url") or "")
        thumb_url = str(info.get("thumburl") or img_url)
        title = str(page.get("title") or "").replace("File:", "")
        if not img_url:
            continue
        results.append(
            MediaCandidate(
                source="wikimedia",
                query=query,
                title=title,
                image_url=img_url,
                thumb_url=thumb_url,
                width=w,
                height=h,
                page_url=str(info.get("descriptionurl") or ""),
            )
        )
        if len(results) >= limit:
            break
    return results


def search_openverse(query: str, limit: int = 5, min_width: int = 600) -> list[MediaCandidate]:
    """Search Openverse public image aggregator (Flickr + Wikimedia + museums)."""
    if not query.strip():
        return []
    params = urllib.parse.urlencode({"q": query, "page_size": str(max(limit * 2, 10))})
    url = f"https://api.openverse.org/v1/images/?{params}"
    try:
        data = _http_get_json(url)
    except Exception as exc:
        print(f"    [openverse] search error for '{query}': {exc}")
        return []

    results: list[MediaCandidate] = []
    for item in data.get("results") or []:
        w = int(item.get("width") or 0)
        h = int(item.get("height") or 0)
        img_url = str(item.get("url") or "")
        thumb_url = str(item.get("thumbnail") or img_url)
        if not img_url:
            continue
        if w and w < min_width:
            continue
        results.append(
            MediaCandidate(
                source=f"openverse:{item.get('source', 'web')}",
                query=query,
                title=str(item.get("title") or query),
                image_url=img_url,
                thumb_url=thumb_url,
                width=w,
                height=h,
                page_url=str(item.get("foreign_landing_url") or ""),
                author=str(item.get("creator") or ""),
            )
        )
        if len(results) >= limit:
            break
    return results


def search_pixabay(query: str, limit: int = 5, min_width: int = 600) -> list[MediaCandidate]:
    """Search Pixabay API using PIXABAY_API_KEY."""
    api_key = os.environ.get("PIXABAY_API_KEY", "").strip()
    if not api_key or not query.strip():
        return []
    params = urllib.parse.urlencode(
        {
            "key": api_key,
            "q": query,
            "image_type": "photo",
            "per_page": str(max(limit * 2, 10)),
            "safesearch": "true",
        }
    )
    url = f"https://pixabay.com/api/?{params}"
    try:
        data = _http_get_json(url)
    except Exception as exc:
        print(f"    [pixabay] search error for '{query}': {exc}")
        return []

    results: list[MediaCandidate] = []
    for hit in data.get("hits") or []:
        w = int(hit.get("imageWidth") or 0)
        h = int(hit.get("imageHeight") or 0)
        if w and w < min_width:
            continue
        img_url = str(hit.get("largeImageURL") or hit.get("webformatURL") or "")
        thumb_url = str(hit.get("webformatURL") or hit.get("previewURL") or img_url)
        if not img_url:
            continue
        results.append(
            MediaCandidate(
                source="pixabay",
                query=query,
                title=str(hit.get("tags") or query),
                image_url=img_url,
                thumb_url=thumb_url,
                width=w,
                height=h,
                page_url=str(hit.get("pageURL") or ""),
                author=str(hit.get("user") or ""),
            )
        )
        if len(results) >= limit:
            break
    return results


def search_unsplash(query: str, limit: int = 5, min_width: int = 600) -> list[MediaCandidate]:
    """Search Unsplash API using UNSPLASH_ACCESS_KEY."""
    access_key = os.environ.get("UNSPLASH_ACCESS_KEY", "").strip()
    if not access_key or not query.strip():
        return []
    params = urllib.parse.urlencode({"query": query, "per_page": str(max(limit * 2, 10))})
    url = f"https://api.unsplash.com/search/photos?{params}"
    try:
        data = _http_get_json(url, headers={"Authorization": f"Client-ID {access_key}"})
    except Exception as exc:
        print(f"    [unsplash] search error for '{query}': {exc}")
        return []

    results: list[MediaCandidate] = []
    for item in data.get("results") or []:
        w = int(item.get("width") or 0)
        h = int(item.get("height") or 0)
        if w and w < min_width:
            continue
        urls = item.get("urls") or {}
        img_url = str(urls.get("regular") or urls.get("full") or "")
        thumb_url = str(urls.get("small") or urls.get("thumb") or img_url)
        if not img_url:
            continue
        desc = item.get("alt_description") or item.get("description") or query
        results.append(
            MediaCandidate(
                source="unsplash",
                query=query,
                title=str(desc)[:120],
                image_url=img_url,
                thumb_url=thumb_url,
                width=w,
                height=h,
                page_url=str((item.get("links") or {}).get("html") or ""),
                author=str((item.get("user") or {}).get("name") or ""),
            )
        )
        if len(results) >= limit:
            break
    return results


def deduplicate_candidates(candidates: list[MediaCandidate], used_urls: set[str] | None = None) -> list[MediaCandidate]:
    seen = set(used_urls or set())
    unique: list[MediaCandidate] = []
    for c in candidates:
        if c.image_url not in seen:
            seen.add(c.image_url)
            unique.append(c)
    return unique
