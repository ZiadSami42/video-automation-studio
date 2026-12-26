"""Multi-Brand Workspace Manager, Automatic Audio Format Converter, and Transparent Logo Processor.

Enables the platform to serve ANY organization/brand (news, real estate, agency, e-commerce, etc.)
with isolated brand kits, voice libraries, media libraries, and auto-generated onboarding prompts.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import struct
import subprocess
import sys
import zlib
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
BRANDS_DIR = ROOT_DIR / "brands"


def _ffmpeg_bin() -> str | None:
    """Resolve a native FFmpeg executable for the current OS (Windows/macOS/Linux)."""
    nm = ROOT_DIR / "remotion-studio" / "node_modules" / "@remotion"
    candidates: list[Path] = []
    if os.name == "nt":
        candidates.append(nm / "compositor-win32-x64-msvc" / "ffmpeg.exe")
    elif sys.platform == "darwin":
        candidates.append(nm / "compositor-darwin-arm64" / "ffmpeg")
        candidates.append(nm / "compositor-darwin-x64" / "ffmpeg")
    else:
        candidates.append(nm / "compositor-linux-x64-gnu" / "ffmpeg")
        candidates.append(nm / "compositor-linux-arm64-gnu" / "ffmpeg")

    for c in candidates:
        if c.exists() and c.is_file():
            return str(c)
    return shutil.which("ffmpeg")


def slugify_brand_id(name: str) -> str:
    clean = re.sub(r"[^a-zA-Z0-9_-]+", "_", name.strip().lower()).strip("_")
    return clean or "custom_brand"


def convert_audio_to_mp3(src_path: Path, dest_mp3_path: Path) -> dict[str, Any]:
    """Convert any audio format (.m4a, .wav, .ogg, .flac, .aac, .mp3) into 48kHz normalized MP3.

    Returns a user-facing conversion status dict for GUI toast notifications.
    """
    orig_ext = src_path.suffix.lower().lstrip(".") or "audio"
    dest_mp3_path.parent.mkdir(parents=True, exist_ok=True)
    was_converted = orig_ext != "mp3"

    ffmpeg = _ffmpeg_bin()
    if not ffmpeg:
        if not was_converted:
            shutil.copy2(src_path, dest_mp3_path)
            return {
                "converted": False,
                "original_format": "MP3",
                "output_file": dest_mp3_path.name,
                "notice_ar": (
                    "تم حفظ ملف MP3 بنجاح (ملاحظة: FFmpeg غير مثبت على ويندوز حالياً؛ "
                    "لتحويل M4A/WAV وتوحيد الصوت تلقائياً شغّل `npm install` داخل remotion-studio أو ثبّت ffmpeg)."
                ),
            }
        raise RuntimeError(
            f"لا يمكن تحويل صيغة {orig_ext.upper()} إلى MP3 لأن FFmpeg الخاص بويندوز غير موجود. "
            "شغّل `npm install` داخل مجلد remotion-studio (لتحميل ffmpeg.exe تلقائياً) أو ثبّت FFmpeg على ويندوز."
        )

    cmd = [
        ffmpeg,
        "-v", "error",
        "-y",
        "-i", str(src_path),
        "-vn",
        "-af", "aresample=48000,loudnorm=I=-14:TP=-1.5:LRA=7",
        "-ac", "2",
        "-ar", "48000",
        "-c:a", "libmp3lame",
        "-b:a", "192k",
        str(dest_mp3_path),
    ]
    subprocess.check_call(cmd)
    notice = (
        f"تم تحويل ملف الصوت تلقائياً من صيغة {orig_ext.upper()} إلى MP3 (48kHz / -14 LUFS) وحفظه بنجاح."
        if was_converted
        else "تمت معالجة وتوحيد شدة ملف MP3 (48kHz / -14 LUFS) وحفظه بنجاح."
    )
    return {
        "converted": was_converted,
        "original_format": orig_ext.upper(),
        "output_file": dest_mp3_path.name,
        "notice_ar": notice,
    }


def convert_logo_to_transparent_pngs(src_logo: Path, out_dir: Path) -> dict[str, str]:
    """Convert a high-contrast logo (white-on-black or dark-on-white) to crisp RGBA transparent PNGs."""
    out_dir.mkdir(parents=True, exist_ok=True)
    ffmpeg = _ffmpeg_bin()
    if not ffmpeg:
        raise RuntimeError(
            "FFmpeg الخاص بويندوز غير موجود لتحويل الشعار. شغّل `npm install` داخل remotion-studio أو ثبّت FFmpeg."
        )
    tmp_png = out_dir / "_tmp_logo_rgb.png"
    subprocess.check_call([ffmpeg, "-v", "error", "-y", "-i", str(src_logo), "-pix_fmt", "rgb24", str(tmp_png)])

    data = tmp_png.read_bytes()
    pos = 8
    idat = bytearray()
    w = h = 0
    while pos < len(data):
        ln, ctype = struct.unpack(">I4s", data[pos : pos + 8])
        chunk = data[pos + 8 : pos + 8 + ln]
        pos += 12 + ln
        if ctype == b"IHDR":
            w, h, _, _ = struct.unpack(">IIBB", chunk[:10])
        elif ctype == b"IDAT":
            idat.extend(chunk)
    raw = zlib.decompress(bytes(idat))
    stride = w * 3
    rows: list[bytearray] = []
    prev = bytearray(stride)
    idx = 0
    for _ in range(h):
        flt = raw[idx]
        idx += 1
        row = bytearray(raw[idx : idx + stride])
        idx += stride
        if flt == 1:
            for i in range(3, stride):
                row[i] = (row[i] + row[i - 3]) & 255
        elif flt == 2:
            for i in range(stride):
                row[i] = (row[i] + prev[i]) & 255
        elif flt == 3:
            for i in range(stride):
                a = row[i - 3] if i >= 3 else 0
                row[i] = (row[i] + ((a + prev[i]) >> 1)) & 255
        elif flt == 4:
            for i in range(stride):
                a = row[i - 3] if i >= 3 else 0
                b = prev[i]
                c = prev[i - 3] if i >= 3 else 0
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                row[i] = (row[i] + pr) & 255
        rows.append(row)
        prev = row

    # Detect whether corners are dark (white-on-black logo) or bright (dark-on-white logo)
    corner_lums = []
    for cy in (0, h - 1):
        for cx in (0, w - 1):
            r, g, b = rows[cy][3 * cx], rows[cy][3 * cx + 1], rows[cy][3 * cx + 2]
            corner_lums.append((r * 299 + g * 587 + b * 114) // 1000)
    dark_bg = (sum(corner_lums) / 4.0) < 128

    def _chunk(ct: bytes, payload: bytes) -> bytes:
        return struct.pack(">I", len(payload)) + ct + payload + struct.pack(">I", zlib.crc32(ct + payload) & 0xFFFFFFFF)

    def _save(out_path: Path, tr: int, tg: int, tb: int) -> None:
        buf = bytearray()
        for row in rows:
            buf.append(0)
            for x in range(w):
                r, g, b = row[3 * x], row[3 * x + 1], row[3 * x + 2]
                lum = (r * 299 + g * 587 + b * 114) // 1000
                eff = lum if dark_bg else (255 - lum)
                a = 0 if eff <= 24 else min(255, (eff - 24) * 255 // 210)
                buf.extend((tr, tg, tb, a))
        ihdr = struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)
        png = b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", zlib.compress(bytes(buf), 6)) + _chunk(b"IEND", b"")
        out_path.write_bytes(png)

    white_out = out_dir / "logo_white_transparent.png"
    dark_out = out_dir / "logo_dark_transparent.png"
    _save(white_out, 255, 255, 255)
    _save(dark_out, 29, 53, 87)
    tmp_png.unlink(missing_ok=True)
    return {
        "logo_white_transparent": str(white_out),
        "logo_dark_transparent": str(dark_out),
    }


def ensure_default_brand_migrated() -> Path:
    """Ensure Qalyubia Alaan exists as a first-class multi-brand profile under brands/qalyubia_alaan/."""
    BRANDS_DIR.mkdir(parents=True, exist_ok=True)
    bdir = BRANDS_DIR / "qalyubia_alaan"
    if not (bdir / "brand_profile.json").exists():
        bdir.mkdir(parents=True, exist_ok=True)
        for sub in ("brand", "voices", "media/photos", "media/videos"):
            (bdir / sub).mkdir(parents=True, exist_ok=True)
        legacy_profile = ROOT_DIR / "assets_library" / "brand" / "brand_profile.json"
        if legacy_profile.exists():
            profile = json.loads(legacy_profile.read_text(encoding="utf-8"))
            profile["brand_id"] = "qalyubia_alaan"
            profile["industry"] = "Local Regional Media, Heritage Documentary & Commercial Directory"
            (bdir / "brand_profile.json").write_text(
                json.dumps(profile, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
    return bdir


def get_brand_stats(brand_id: str) -> dict[str, Any]:
    """Return photo/video counts, logo status, and saved onboarding pack for a brand."""
    bdir = BRANDS_DIR / brand_id
    photos_dir = bdir / "media" / "photos"
    videos_dir = bdir / "media" / "videos"
    brand_dir = bdir / "brand"

    # For qalyubia_alaan, also include shared assets_library/media counts if brand media dir is empty
    photos = list(photos_dir.rglob("*.[jp][pn]g")) if photos_dir.exists() else []
    videos = list(videos_dir.rglob("*.mp4")) if videos_dir.exists() else []
    if brand_id == "qalyubia_alaan" and not photos and not videos:
        shared_p = ROOT_DIR / "assets_library" / "media" / "photos"
        shared_v = ROOT_DIR / "assets_library" / "media" / "videos"
        photos = list(shared_p.rglob("*.jpg")) if shared_p.exists() else []
        videos = list(shared_v.rglob("*.mp4")) if shared_v.exists() else []

    idx_path = ROOT_DIR / "assets_library" / "media" / "media_index.json"
    indexed_count = 0
    if idx_path.exists():
        try:
            indexed_count = int(json.loads(idx_path.read_text(encoding="utf-8")).get("total_items", 0))
        except Exception:
            pass

    logo_white = (brand_dir / "logo_white_transparent.png").exists() or (
        brand_id == "qalyubia_alaan" and (ROOT_DIR / "assets_library" / "brand" / "logo_white_transparent.png").exists()
    )
    logo_dark = (brand_dir / "logo_dark_transparent.png").exists() or (
        brand_id == "qalyubia_alaan" and (ROOT_DIR / "assets_library" / "brand" / "logo_dark_transparent.png").exists()
    )
    pack_path = bdir / "onboarding_pack.json"
    onboarding_pack = None
    if pack_path.exists():
        try:
            onboarding_pack = json.loads(pack_path.read_text(encoding="utf-8"))
        except Exception:
            pass

    return {
        "photos_count": len(photos),
        "videos_count": len(videos),
        "indexed_count": indexed_count,
        "has_logo_white": logo_white,
        "has_logo_dark": logo_dark,
        "onboarding_pack": onboarding_pack,
        "photos_sample": [p.relative_to(ROOT_DIR).as_posix() for p in sorted(photos)[:24]],
        "videos_sample": [v.relative_to(ROOT_DIR).as_posix() for v in sorted(videos)[:24]],
    }


def ensure_brand_layout_presets(data: dict[str, Any]) -> dict[str, Any]:
    """Guarantee every brand profile always exposes `layout_presets['default']` and `active_layout_id`."""
    from .creative_agent import DEFAULT_BRAND_LAYOUT

    presets = data.get("layout_presets")
    if not isinstance(presets, dict):
        presets = {}
    if "default" not in presets:
        presets["default"] = {
            "id": "default",
            "name": "التصميم الافتراضي (Default)",
            "description": "الإطار الأبيض القياسي + الشعار أعلى اليمين + شريط التواصل السفلي",
            "spec": dict(DEFAULT_BRAND_LAYOUT),
        }
    data["layout_presets"] = presets
    if not data.get("active_layout_id") or data["active_layout_id"] not in presets:
        data["active_layout_id"] = "default"
    return data


def list_brands() -> list[dict[str, Any]]:
    ensure_default_brand_migrated()
    out: list[dict[str, Any]] = []
    for d in sorted(BRANDS_DIR.iterdir()):
        pf = d / "brand_profile.json"
        if d.is_dir() and pf.exists():
            data = json.loads(pf.read_text(encoding="utf-8"))
            data["brand_id"] = d.name
            ensure_brand_layout_presets(data)
            data["stats"] = get_brand_stats(d.name)
            out.append(data)
    return out


def list_voices() -> list[dict[str, str]]:
    """List all available locked reference voices from voices/ and brands/*/voices/."""
    voices: list[dict[str, str]] = []
    search_dirs = [ROOT_DIR / "voices"]
    if BRANDS_DIR.exists():
        for d in BRANDS_DIR.iterdir():
            if (d / "voices").is_dir():
                search_dirs.append(d / "voices")
    seen: set[str] = set()
    for vdir in search_dirs:
        if not vdir.exists():
            continue
        for f in sorted(vdir.glob("*.mp3")):
            key = str(f.resolve())
            if key in seen:
                continue
            seen.add(key)
            voices.append(
                {
                    "id": f.stem,
                    "label": f.stem.replace("_", " ").title(),
                    "path": str(f),
                    "has_transcript": str(f.with_suffix(".txt").exists()),
                }
            )
    return voices


def create_or_update_brand(payload: dict[str, Any]) -> dict[str, Any]:
    """Create a brand folder + profile JSON for any organization."""
    BRANDS_DIR.mkdir(parents=True, exist_ok=True)
    brand_id = slugify_brand_id(payload.get("brand_id") or payload.get("brand_name") or "new_brand")
    bdir = BRANDS_DIR / brand_id
    for sub in ("brand", "voices", "media/photos", "media/videos"):
        (bdir / sub).mkdir(parents=True, exist_ok=True)

    pf_path = bdir / "brand_profile.json"
    existing_data: dict[str, Any] = {}
    if pf_path.exists():
        try:
            existing_data = json.loads(pf_path.read_text(encoding="utf-8"))
        except Exception:
            pass

    existing_presets = existing_data.get("layout_presets") or {}
    if "default" not in existing_presets:
        existing_presets["default"] = {
            "id": "default",
            "name": "التصميم الافتراضي (Default)",
            "description": "الإطار الأبيض القياسي + الشعار أعلى اليمين + شريط التواصل السفلي",
            "spec": {},
        }

    profile = {
        "brand_id": brand_id,
        "brand_name": payload.get("brand_name", brand_id),
        "industry": payload.get("industry", "General Organization"),
        "handle": payload.get("handle", brand_id.upper()),
        "website": payload.get("website", ""),
        "phone": payload.get("phone", ""),
        "accent_color": payload.get("accent_color", "#f6c957"),
        "fonts": {
            "primary_display": payload.get("primary_font", "Cairo"),
            "secondary_body": payload.get("secondary_font", "Tajawal"),
        },
        "brand_positioning": {
            "tagline_primary": payload.get("tagline", ""),
            "target_audience": payload.get("target_audience", ""),
            "tone_of_voice": payload.get("tone_of_voice", "Warm, authoritative, clear"),
        },
        "active_layout_id": payload.get("active_layout_id") or existing_data.get("active_layout_id") or "default",
        "layout_presets": payload.get("layout_presets") if "layout_presets" in payload else existing_presets,
        "layout_spec": payload.get("layout_spec") if "layout_spec" in payload else (existing_data.get("layout_spec") or {}),
    }
    pf_path.write_text(
        json.dumps(profile, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return profile
