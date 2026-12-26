#!/usr/bin/env python3
"""Production-Grade Local Desktop Studio Server (Windows / Linux / macOS — Zero Pip Deps).

Implements all P0/P1/P2 UX capabilities:
  - GET  /api/health                 : FFmpeg, Node/npx, Remotion, Required & Optional BYOK keys check
  - GET  /api/state                  : Brands (with media stats & onboarding packs), Voices, Keys, Active Job
  - GET  /api/runs                   : Past Projects History browser
  - GET  /api/file?path=...          : Safe jailed file streaming with HTTP Range support (video/audio/img/download)
  - POST /api/open-folder            : Opens project or brand media folder in Windows Explorer / OS file manager
  - POST /api/upload-raw             : Streaming binary upload (64KB chunks — no Base64 RAM crash!) for video/photo/voice/logo
  - POST /api/brands/save            : Create or update any brand profile
  - POST /api/brands/onboarding-pack : Generate tailored photo queries & 12 Omni 1.2 Flash prompts
  - POST /api/brands/index-media     : Trigger gemini-embedding-2 semantic indexing
  - POST /api/brands/delete-media    : Delete a media file from brand library
  - POST /api/keys & /api/keys/test  : Save, delete, and live-test BYOK API keys
  - POST /api/generate               : Real-time Popen streaming pipeline with real brand_id, bgm_mood, & optional HITL pause
  - POST /api/jobs/<id>/continue-render & /cancel : HITL resume & clean process termination
  - POST /api/shutdown               : Clean server shutdown (prevents zombie Python processes on Windows)
"""

from __future__ import annotations

import json
import mimetypes
import os
import shutil
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
GUI_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT_DIR / "src"))

from pipeline.audio_index import build_or_update_audio_index, list_audio_tracks
from pipeline.brand_manager import (
    BRANDS_DIR,
    _ffmpeg_bin,
    convert_audio_to_mp3,
    convert_logo_to_transparent_pngs,
    create_or_update_brand,
    ensure_default_brand_migrated,
    list_brands,
    list_voices,
    slugify_brand_id,
)
from pipeline.creative_agent import compile_brand_layout_spec, generate_brand_onboarding_pack
from pipeline.env_loader import load_dotenv
from pipeline.gemini_client import GeminiClient

HOST = "127.0.0.1"
PORT = 8765

REQUIRED_KEYS = ["GEMINI_API_KEY", "OPENROUTER_API_KEY"]
OPTIONAL_KEYS = ["GEMINI_API_KEY_2", "PIXABAY_API_KEY", "UNSPLASH_ACCESS_KEY", "FREESOUND_API_KEY"]
ALL_ENV_KEYS = REQUIRED_KEYS + OPTIONAL_KEYS

JOBS: dict[str, dict[str, Any]] = {}
ACTIVE_JOB_LOCK = threading.Lock()
ACTIVE_JOB_ID: str | None = None
ACTIVE_PROCS: dict[str, subprocess.Popen[str]] = {}
SERVER_REF: ThreadingHTTPServer | None = None


def _read_env_dict() -> dict[str, str]:
    env_file = ROOT_DIR / ".env"
    data: dict[str, str] = {}
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            s = line.strip()
            if s and not s.startswith("#") and "=" in s:
                k, v = s.split("=", 1)
                data[k.strip()] = v.strip()
    return data


def _save_env_updates(updates: dict[str, str], delete_keys: list[str] | None = None) -> None:
    env_file = ROOT_DIR / ".env"
    data = _read_env_dict()
    for dk in delete_keys or []:
        data.pop(dk, None)
        os.environ.pop(dk, None)
    for k, v in updates.items():
        if k in ALL_ENV_KEYS and v.strip():
            data[k] = v.strip()
            os.environ[k] = v.strip()
    lines = [f"{k}={v}" for k, v in data.items()]
    env_file.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _check_health() -> dict[str, Any]:
    env_map = _read_env_dict()
    ffmpeg_path = _ffmpeg_bin()
    node_path = shutil.which("node")
    npx_path = shutil.which("npx.cmd" if os.name == "nt" else "npx")
    remotion_bin = ROOT_DIR / "remotion-studio" / "node_modules" / ".bin" / (
        "remotion.cmd" if os.name == "nt" else "remotion"
    )
    req_status = {k: bool(env_map.get(k)) for k in REQUIRED_KEYS}
    opt_status = {k: bool(env_map.get(k)) for k in OPTIONAL_KEYS}
    ready = bool(ffmpeg_path and node_path and remotion_bin.exists() and req_status.get("GEMINI_API_KEY"))
    return {
        "ready": ready,
        "os": os.name,
        "ffmpeg": bool(ffmpeg_path),
        "node": bool(node_path and npx_path),
        "remotion_installed": remotion_bin.exists(),
        "required_keys": req_status,
        "optional_keys": opt_status,
    }


def _safe_resolve_under_root(rel_path: str) -> Path | None:
    try:
        target = (ROOT_DIR / rel_path.lstrip("/\\")).resolve()
        root_res = ROOT_DIR.resolve()
        target.relative_to(root_res)
        if target.name == ".env":
            return None
        return target
    except Exception:
        return None


def _list_past_runs() -> list[dict[str, Any]]:
    runs_dir = ROOT_DIR / "runs"
    if not runs_dir.exists():
        return []
    items: list[dict[str, Any]] = []
    for d in sorted(runs_dir.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
        if not d.is_dir():
            continue
        script_file = d / "00_input_script.txt"
        script_text = script_file.read_text(encoding="utf-8").strip() if script_file.exists() else ""
        mp4 = next((p for p in [d / "final_video_v2.mp4", d / "final_video.mp4"] if p.exists()), None)
        xml = next((p for p in [d / "05_rough_cut_premiere.xml", d / "05_rough_cut_estimated.xml"] if p.exists()), None)
        srt = next((p for p in [d / "04_captions_synced.srt", d / "04_captions_estimated.srt"] if p.exists()), None)
        items.append(
            {
                "project": d.name,
                "modified_ts": int(d.stat().st_mtime),
                "script_text": script_text,
                "script_snippet": (script_text[:110] + "...") if len(script_text) > 110 else script_text,
                "mp4_rel": str(mp4.relative_to(ROOT_DIR)).replace("\\", "/") if mp4 else None,
                "xml_rel": str(xml.relative_to(ROOT_DIR)).replace("\\", "/") if xml else None,
                "srt_rel": str(srt.relative_to(ROOT_DIR)).replace("\\", "/") if srt else None,
            }
        )
    return items[:40]


def _utf8_env(extra: dict[str, str] | None = None) -> dict[str, str]:
    env = os.environ.copy()
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    if extra:
        env.update(extra)
    return env


def _stream_cmd(job: dict[str, Any], cmd: list[str], cwd: Path, env: dict[str, str] | None = None) -> int:
    run_env = _utf8_env(env)
    proc = subprocess.Popen(
        cmd,
        cwd=str(cwd),
        env=run_env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        bufsize=1,
    )
    ACTIVE_PROCS[job["id"]] = proc
    try:
        assert proc.stdout is not None
        for raw_line in proc.stdout:
            if job.get("cancelled"):
                proc.terminate()
                break
            line = raw_line.rstrip()
            if line:
                job["logs"].append(line)
                if len(job["logs"]) > 250:
                    job["logs"] = job["logs"][-250:]
        proc.wait()
        return proc.returncode
    finally:
        ACTIVE_PROCS.pop(job["id"], None)


def _run_remotion_render(job: dict[str, Any], project: str) -> None:
    job["stage"] = 5
    job["stage_label"] = "5/5 — رندر الفيديو النهائي عبر Remotion 4 (1080×1920)"
    job["logs"].append("🎞️ بدء رندر Remotion 4 (1080x1920 @ 30fps)...")
    env = os.environ.copy()
    libs = ROOT_DIR / "remotion-studio" / ".libs" / "usr" / "lib" / "x86_64-linux-gnu"
    if libs.exists():
        env["LD_LIBRARY_PATH"] = f"{libs}:{env.get('LD_LIBRARY_PATH', '')}"
    out_mp4 = ROOT_DIR / "runs" / project / "final_video.mp4"
    npx_cmd = "npx.cmd" if os.name == "nt" else "npx"
    rc = _stream_cmd(
        job,
        [npx_cmd, "remotion", "render", "src/index.ts", "ArabicReel", str(out_mp4), "--codec=h264", "--crf=22"],
        cwd=ROOT_DIR / "remotion-studio",
        env=env,
    )
    if job.get("cancelled"):
        raise RuntimeError("تم إيقاف المهمة بواسطة المستخدم.")
    if rc != 0:
        raise RuntimeError(f"فشل رندر Remotion (exit={rc}). راجع السجل أعلاه.")
    job["mp4_rel"] = str(out_mp4.relative_to(ROOT_DIR)).replace("\\", "/")


def _finalize_job_outputs(job: dict[str, Any], project: str) -> None:
    run_dir = ROOT_DIR / "runs" / project
    xml = next((p for p in [run_dir / "05_rough_cut_premiere.xml", run_dir / "05_rough_cut_estimated.xml"] if p.exists()), None)
    srt = next((p for p in [run_dir / "04_captions_synced.srt", run_dir / "04_captions_estimated.srt"] if p.exists()), None)
    job["project"] = project
    job["xml_rel"] = str(xml.relative_to(ROOT_DIR)).replace("\\", "/") if xml else None
    job["srt_rel"] = str(srt.relative_to(ROOT_DIR)).replace("\\", "/") if srt else None
    job["status"] = "done"
    job["stage_label"] = "اكتمل الإنتاج بنجاح ✅"
    job["logs"].append(f"✅ اكتمل الإنتاج بنجاح داخل: runs/{project}")


def _run_video_job(job_id: str, params: dict[str, Any]) -> None:
    global ACTIVE_JOB_ID
    job = JOBS[job_id]
    try:
        project = slugify_brand_id(params.get("project_name") or f"video_{int(time.time())}")
        brand_id = slugify_brand_id(params.get("brand_id") or "qalyubia_alaan")
        script_text = params["script_text"].strip()
        tts_mode = params.get("tts_mode", "fish-s3-free")
        voice_path = params.get("voice_path") or ""
        duration = int(params.get("duration") or 40)
        bgm_mood = params.get("bgm_mood") or "auto"
        layout_id = params.get("layout_id") or "active"
        export_mode = params.get("export_mode") or "mp4_and_xml"
        hitl_pause = bool(params.get("hitl_pause", False))

        job["project"] = project
        job["brand_id"] = brand_id
        job["stage"] = 1
        job["stage_label"] = "1/5 — تحليل السكريبت والتدقيق والصوت والمزامنة"
        job["logs"].append(f"🚀 بدء المشروع: {project} | البراند: {brand_id}")

        cmd = [
            sys.executable,
            str(ROOT_DIR / "run_pipeline.py"),
            "--text", script_text,
            "--project", project,
            "--duration", str(duration),
            "--tts", tts_mode,
        ]
        if voice_path and tts_mode != "skip":
            cmd.extend(["--tts-ref", voice_path])

        rc = _stream_cmd(job, cmd, cwd=ROOT_DIR)
        if job.get("cancelled"):
            raise RuntimeError("تم إيقاف المهمة بواسطة المستخدم.")
        if rc != 0:
            raise RuntimeError(f"فشلت مرحلة التقطيع/الصوت (exit={rc}).")

        if export_mode == "xml_only":
            _finalize_job_outputs(job, project)
            return

        job["stage"] = 3
        job["stage_label"] = "3/5 — المخرج الإبداعي (Decision 2 + Creative Agent + Embedding 2 + الصوت)"
        job["logs"].append("🎬 تشغيل Brand Director Agent + هندسة الصوت EBU R128...")
        rc2 = _stream_cmd(
            job,
            [
                sys.executable,
                str(ROOT_DIR / "src" / "pipeline" / "brand_director.py"),
                project,
                "--brand", brand_id,
                "--bgm-mood", bgm_mood,
                "--layout", layout_id,
            ],
            cwd=ROOT_DIR,
        )
        if job.get("cancelled"):
            raise RuntimeError("تم إيقاف المهمة بواسطة المستخدم.")
        if rc2 != 0:
            raise RuntimeError(f"فشلت مرحلة المخرج الإبداعي (exit={rc2}).")

        # Load director preview for HITL Gate if requested
        props_path = ROOT_DIR / "remotion-studio" / "src" / "video_props.json"
        if props_path.exists():
            props_data = json.loads(props_path.read_text(encoding="utf-8"))
            job["review_scenes"] = props_data.get("scenes") or []
            job["review_meta"] = {
                "pillar": props_data.get("pillar_badge_ar"),
                "accent_color": props_data.get("accent_color"),
                "color_grade": props_data.get("color_grade"),
                "duration_sec": props_data.get("total_duration_sec"),
            }

        if hitl_pause:
            job["status"] = "awaiting_review"
            job["stage"] = 4
            job["stage_label"] = "4/5 — بانتظار المراجعة البشرية (HITL) قبل رندر Remotion"
            job["logs"].append("⏸️ تم إيقاف المهمة للمراجعة البشرية. راجع المشاهد واضغط «اعتماد وبدء الرندر».")
            return

        _run_remotion_render(job, project)
        _finalize_job_outputs(job, project)
    except Exception as exc:
        job["status"] = "cancelled" if job.get("cancelled") else "error"
        job["error"] = str(exc)
        job["logs"].append(f"❌ {exc}")
    finally:
        with ACTIVE_JOB_LOCK:
            if ACTIVE_JOB_ID == job_id and job.get("status") != "awaiting_review":
                ACTIVE_JOB_ID = None


def _continue_render_thread(job_id: str) -> None:
    global ACTIVE_JOB_ID
    job = JOBS[job_id]
    try:
        _run_remotion_render(job, job["project"])
        _finalize_job_outputs(job, job["project"])
    except Exception as exc:
        job["status"] = "cancelled" if job.get("cancelled") else "error"
        job["error"] = str(exc)
        job["logs"].append(f"❌ {exc}")
    finally:
        with ACTIVE_JOB_LOCK:
            if ACTIVE_JOB_ID == job_id:
                ACTIVE_JOB_ID = None


class StudioHandler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:
        return

    def _send_json(self, obj: Any, status: int = 200) -> None:
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length > 0 else b"{}"
        return json.loads(raw.decode("utf-8"))

    def _serve_jailed_file(self, rel_path: str, as_download: bool = False) -> None:
        target = _safe_resolve_under_root(rel_path)
        if not target or not target.exists() or not target.is_file():
            self._send_json({"error": "File not found"}, 404)
            return

        ctype, _ = mimetypes.guess_type(str(target))
        ctype = ctype or "application/octet-stream"
        size = target.stat().st_size
        range_hdr = self.headers.get("Range")

        if range_hdr and range_hdr.startswith("bytes="):
            start_s, _, end_s = range_hdr.replace("bytes=", "").partition("-")
            start = int(start_s) if start_s else 0
            end = int(end_s) if end_s else size - 1
            end = min(end, size - 1)
            length = max(0, end - start + 1)
            self.send_response(HTTPStatus.PARTIAL_CONTENT)
            self.send_header("Content-Type", ctype)
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.send_header("Content-Length", str(length))
            self.end_headers()
            with target.open("rb") as f:
                f.seek(start)
                remaining = length
                while remaining > 0:
                    chunk = f.read(min(65536, remaining))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    remaining -= len(chunk)
            return

        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", ctype)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(size))
        if as_download:
            self.send_header("Content-Disposition", f'attachment; filename="{target.name}"')
        self.end_headers()
        with target.open("rb") as f:
            shutil.copyfileobj(f, self.wfile, length=65536)

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        qs = urllib.parse.parse_qs(parsed.query)

        if path in ("/", "/index.html"):
            html_bytes = (GUI_DIR / "index.html").read_bytes()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(html_bytes)))
            self.end_headers()
            self.wfile.write(html_bytes)
            return

        if path == "/api/health":
            self._send_json(_check_health())
            return

        if path == "/api/state":
            env_map = _read_env_dict()
            voices = []
            for v in list_voices():
                vp = Path(v["path"]).resolve()
                try:
                    rel = str(vp.relative_to(ROOT_DIR.resolve())).replace("\\", "/")
                except Exception:
                    rel = ""
                voices.append({**v, "rel_path": rel})
            self._send_json(
                {
                    "brands": list_brands(),
                    "voices": voices,
                    "audio_library": list_audio_tracks(),
                    "keys_status": {k: bool(env_map.get(k)) for k in ALL_ENV_KEYS},
                    "active_job_id": ACTIVE_JOB_ID,
                }
            )
            return

        if path == "/api/runs":
            self._send_json({"runs": _list_past_runs()})
            return

        if path == "/api/file":
            rel = (qs.get("path") or [""])[0]
            dl = (qs.get("download") or ["0"])[0] == "1"
            self._serve_jailed_file(rel, as_download=dl)
            return

        if path.startswith("/api/jobs/"):
            jid = path.split("/api/jobs/", 1)[1]
            job = JOBS.get(jid)
            if not job:
                self._send_json({"error": "Job not found"}, 404)
                return
            self._send_json(job)
            return

        self._send_json({"error": "Not found"}, 404)

    def do_POST(self) -> None:
        global ACTIVE_JOB_ID
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path

        try:
            # Streaming binary upload (NO Base64 JSON memory spike!)
            if path == "/api/upload-raw":
                length = int(self.headers.get("Content-Length") or 0)
                kind = (self.headers.get("X-Upload-Kind") or "photo").strip()
                brand_id = slugify_brand_id(self.headers.get("X-Brand-Id") or "qalyubia_alaan")
                filename = Path(urllib.parse.unquote(self.headers.get("X-Filename") or "upload.bin")).name
                voice_name = slugify_brand_id(
                    urllib.parse.unquote(self.headers.get("X-Voice-Name") or Path(filename).stem)
                )
                transcript = urllib.parse.unquote(self.headers.get("X-Voice-Transcript") or "")

                if kind == "voice":
                    tmp_dir = ROOT_DIR / "voices" / "_tmp"
                    tmp_dir.mkdir(parents=True, exist_ok=True)
                    tmp_in = tmp_dir / filename
                    with tmp_in.open("wb") as f:
                        rem = length
                        while rem > 0:
                            chunk = self.rfile.read(min(65536, rem))
                            if not chunk:
                                break
                            f.write(chunk)
                            rem -= len(chunk)
                    dest_mp3 = ROOT_DIR / "voices" / f"{voice_name}.mp3"
                    conv = convert_audio_to_mp3(tmp_in, dest_mp3)
                    tmp_in.unlink(missing_ok=True)
                    if transcript.strip():
                        dest_mp3.with_suffix(".txt").write_text(transcript.strip() + "\n", encoding="utf-8")
                    self._send_json({"ok": True, **conv})
                    return

                if kind == "logo":
                    bdir = BRANDS_DIR / brand_id / "brand"
                    bdir.mkdir(parents=True, exist_ok=True)
                    tmp_logo = bdir / filename
                    with tmp_logo.open("wb") as f:
                        rem = length
                        while rem > 0:
                            chunk = self.rfile.read(min(65536, rem))
                            if not chunk:
                                break
                            f.write(chunk)
                            rem -= len(chunk)
                    convert_logo_to_transparent_pngs(tmp_logo, bdir)
                    self._send_json(
                        {"ok": True, "notice_ar": f"تم تحويل شعار البراند ({brand_id}) إلى PNG شفاف (أبيض وداكن) بنجاح!"}
                    )
                    return

                if kind in ("bgm", "sfx"):
                    scope_dir = (
                        ROOT_DIR / "assets_library" / "audio" / kind
                        if brand_id == "shared"
                        else BRANDS_DIR / brand_id / "audio" / kind
                    )
                    scope_dir.mkdir(parents=True, exist_ok=True)
                    tmp_in = scope_dir / f"_tmp_{filename}"
                    with tmp_in.open("wb") as f:
                        rem = length
                        while rem > 0:
                            chunk = self.rfile.read(min(65536, rem))
                            if not chunk:
                                break
                            f.write(chunk)
                            rem -= len(chunk)
                    dest_mp3 = scope_dir / f"{slugify_brand_id(Path(filename).stem)}.mp3"
                    conv = convert_audio_to_mp3(tmp_in, dest_mp3)
                    tmp_in.unlink(missing_ok=True)
                    self._send_json(
                        {
                            "ok": True,
                            "filename": dest_mp3.name,
                            "notice_ar": f"تم رفع وتحويل {dest_mp3.name} ({kind.upper()}) وتوحيد شدته بنجاح.",
                        }
                    )
                    return

                media_sub = "videos" if kind == "video" else "photos"
                dest_dir = BRANDS_DIR / brand_id / "media" / media_sub
                dest_dir.mkdir(parents=True, exist_ok=True)
                dest_file = dest_dir / filename
                with dest_file.open("wb") as f:
                    rem = length
                    while rem > 0:
                        chunk = self.rfile.read(min(65536, rem))
                        if not chunk:
                            break
                        f.write(chunk)
                        rem -= len(chunk)
                self._send_json(
                    {
                        "ok": True,
                        "filename": filename,
                        "notice_ar": f"تم حفظ {filename} داخل مكتبة براند «{brand_id}» ({media_sub}).",
                    }
                )
                return

            data = self._read_json()

            if path == "/api/shutdown":
                self._send_json({"ok": True, "notice_ar": "جاري إغلاق الخادم المحلي بأمان..."})
                threading.Thread(target=lambda: (time.sleep(0.4), SERVER_REF and SERVER_REF.shutdown()), daemon=True).start()
                return

            if path == "/api/open-folder":
                target = _safe_resolve_under_root(data.get("rel_path") or "runs")
                if not target or not target.exists():
                    self._send_json({"error": "المجلد غير موجود."}, 404)
                    return
                if os.name == "nt":
                    os.startfile(str(target))  # type: ignore[attr-defined]
                elif sys.platform == "darwin":
                    subprocess.Popen(["open", str(target)])
                else:
                    subprocess.Popen(["xdg-open", str(target)])
                self._send_json({"ok": True, "notice_ar": f"تم فتح المجلد: {target.name}"})
                return

            if path == "/api/keys":
                _save_env_updates(data.get("keys") or {}, delete_keys=data.get("delete_keys") or [])
                self._send_json({"ok": True, "notice_ar": "تم تحديث مفاتيح API محلياً في ملف .env بنجاح."})
                return

            if path == "/api/keys/test":
                load_dotenv(ROOT_DIR / ".env")
                env_map = _read_env_dict()
                results: dict[str, str] = {}
                for k in ("GEMINI_API_KEY", "GEMINI_API_KEY_2"):
                    if not env_map.get(k):
                        results[k] = "غير مضاف"
                        continue
                    try:
                        req = urllib.request.Request(
                            "https://generativelanguage.googleapis.com/v1beta/models?pageSize=1",
                            headers={"x-goog-api-key": env_map[k]},
                        )
                        with urllib.request.urlopen(req, timeout=10) as r:
                            results[k] = "✅ يعمل بنجاح" if r.status == 200 else f"⚠️ HTTP {r.status}"
                    except Exception as exc:
                        results[k] = f"❌ خطأ: {str(exc)[:60]}"
                if env_map.get("OPENROUTER_API_KEY"):
                    try:
                        req = urllib.request.Request(
                            "https://openrouter.ai/api/v1/auth/key",
                            headers={"Authorization": f"Bearer {env_map['OPENROUTER_API_KEY']}"},
                        )
                        with urllib.request.urlopen(req, timeout=10) as r:
                            results["OPENROUTER_API_KEY"] = "✅ يعمل بنجاح" if r.status == 200 else f"⚠️ HTTP {r.status}"
                    except Exception as exc:
                        results["OPENROUTER_API_KEY"] = f"❌ خطأ: {str(exc)[:60]}"
                else:
                    results["OPENROUTER_API_KEY"] = "غير مضاف"
                self._send_json({"ok": True, "results": results})
                return

            if path == "/api/brands/save":
                profile = create_or_update_brand(data)
                self._send_json(
                    {
                        "ok": True,
                        "brand": profile,
                        "brands": list_brands(),
                        "notice_ar": f"تم حفظ إعدادات البراند «{profile['brand_name']}» ({profile['brand_id']}) بنجاح.",
                    }
                )
                return

            if path == "/api/brands/delete-media":
                target = _safe_resolve_under_root(data.get("rel_path") or "")
                if not target or not target.exists():
                    self._send_json({"error": "الملف غير موجود."}, 404)
                    return
                target.unlink()
                self._send_json({"ok": True, "notice_ar": f"تم حذف الملف: {target.name}"})
                return

            if path == "/api/brands/index-media":
                proc = subprocess.run(
                    [sys.executable, str(ROOT_DIR / "src" / "pipeline" / "media_index.py")],
                    cwd=str(ROOT_DIR),
                    env=_utf8_env(),
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                )
                if proc.returncode != 0:
                    raise RuntimeError(proc.stderr[-400:] or "Indexing failed")
                last_line = (proc.stdout.strip().splitlines() or ["تمت الفهرسة."])[-1]
                self._send_json({"ok": True, "notice_ar": last_line})
                return

            if path == "/api/audio/index":
                proc = subprocess.run(
                    [sys.executable, str(ROOT_DIR / "src" / "pipeline" / "audio_index.py")],
                    cwd=str(ROOT_DIR),
                    env=_utf8_env(),
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                )
                if proc.returncode != 0:
                    raise RuntimeError(proc.stderr[-400:] or "Audio indexing failed")
                last_line = (proc.stdout.strip().splitlines() or ["تمت فهرسة الصوتيات."])[-1]
                self._send_json({"ok": True, "notice_ar": last_line})
                return

            if path == "/api/brands/compile-layout":
                load_dotenv(ROOT_DIR / ".env")
                bid = slugify_brand_id(data.get("brand_id") or "qalyubia_alaan")
                desc = (data.get("description") or "").strip()
                preset_name = (data.get("preset_name") or "").strip() or f"تصميم مخصص {int(time.time()) % 1000}"
                if not desc:
                    self._send_json({"error": "اكتب وصف تصميم الإطار وأماكن العناصر أولاً."}, 400)
                    return
                pf_path = BRANDS_DIR / bid / "brand_profile.json"
                if not pf_path.exists():
                    self._send_json({"error": "احفظ بيانات البراند أولاً قبل تثبيت الإطار."}, 400)
                    return
                profile = json.loads(pf_path.read_text(encoding="utf-8"))
                client = GeminiClient()
                spec, model_used = compile_brand_layout_spec(client, profile, desc)
                presets = profile.get("layout_presets") or {}
                if "default" not in presets:
                    from pipeline.creative_agent import DEFAULT_BRAND_LAYOUT
                    presets["default"] = {
                        "name": "التصميم الافتراضي (Default)",
                        "description": "",
                        "spec": dict(DEFAULT_BRAND_LAYOUT),
                    }
                base_pid = slugify_brand_id(preset_name)
                if base_pid in ("default", "brand"):
                    base_pid = f"custom_{int(time.time()) % 10000}"
                pid = base_pid
                if pid in presets and presets[pid].get("name") != preset_name:
                    pid = f"{base_pid}_{int(time.time()) % 1000}"
                presets[pid] = {
                    "name": preset_name,
                    "description": desc,
                    "spec": spec,
                }
                profile["layout_presets"] = presets
                profile["active_layout_id"] = pid
                profile["layout_spec"] = spec
                profile["layout_description"] = desc
                pf_path.write_text(json.dumps(profile, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                self._send_json(
                    {
                        "ok": True,
                        "model_used": model_used,
                        "preset_id": pid,
                        "layout_spec": spec,
                        "layout_presets": presets,
                        "notice_ar": f"تم حفظ التصميم الجديد «{preset_name}» مع الاحتفاظ بالتصميم الافتراضي: {spec.get('summary_ar', '')}",
                    }
                )
                return

            if path == "/api/brands/select-layout":
                bid = slugify_brand_id(data.get("brand_id") or "qalyubia_alaan")
                lid = (data.get("layout_id") or "default").strip()
                pf_path = BRANDS_DIR / bid / "brand_profile.json"
                if not pf_path.exists():
                    self._send_json({"error": "البراند غير موجود."}, 404)
                    return
                profile = json.loads(pf_path.read_text(encoding="utf-8"))
                presets = profile.get("layout_presets") or {}
                if lid not in presets:
                    self._send_json({"error": "التصميم المختار غير موجود."}, 404)
                    return
                profile["active_layout_id"] = lid
                profile["layout_spec"] = presets[lid].get("spec") or {}
                profile["layout_description"] = presets[lid].get("description") or ""
                pf_path.write_text(json.dumps(profile, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                self._send_json(
                    {
                        "ok": True,
                        "active_layout_id": lid,
                        "notice_ar": f"تم تفعيل التصميم «{presets[lid].get('name', lid)}» كتصميم نشط للبراند.",
                    }
                )
                return

            if path == "/api/brands/delete-layout":
                bid = slugify_brand_id(data.get("brand_id") or "qalyubia_alaan")
                lid = (data.get("layout_id") or "").strip()
                if lid == "default":
                    self._send_json({"error": "لا يمكن حذف التصميم الافتراضي (Default)."}, 400)
                    return
                pf_path = BRANDS_DIR / bid / "brand_profile.json"
                if not pf_path.exists():
                    self._send_json({"error": "البراند غير موجود."}, 404)
                    return
                profile = json.loads(pf_path.read_text(encoding="utf-8"))
                presets = profile.get("layout_presets") or {}
                if lid not in presets:
                    self._send_json({"error": "التصميم غير موجود."}, 404)
                    return
                removed = presets.pop(lid)
                profile["layout_presets"] = presets
                if profile.get("active_layout_id") == lid:
                    profile["active_layout_id"] = "default"
                    profile["layout_spec"] = (presets.get("default") or {}).get("spec") or {}
                    profile["layout_description"] = ""
                pf_path.write_text(json.dumps(profile, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                self._send_json(
                    {
                        "ok": True,
                        "notice_ar": f"تم حذف التصميم «{removed.get('name', lid)}» بنجاح.",
                    }
                )
                return

            if path == "/api/brands/onboarding-pack":
                load_dotenv(ROOT_DIR / ".env")
                client = GeminiClient()
                bp = data.get("brand_profile") or data
                pack, model_used = generate_brand_onboarding_pack(client, bp)
                bid = slugify_brand_id(bp.get("brand_id") or "custom_brand")
                out_p = BRANDS_DIR / bid / "onboarding_pack.json"
                out_p.parent.mkdir(parents=True, exist_ok=True)
                out_p.write_text(json.dumps(pack, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                self._send_json({"ok": True, "model_used": model_used, "pack": pack})
                return

            if path == "/api/generate":
                if not (data.get("script_text") or "").strip():
                    self._send_json({"error": "نص السكريبت إلزامي."}, 400)
                    return
                with ACTIVE_JOB_LOCK:
                    if ACTIVE_JOB_ID is not None:
                        self._send_json(
                            {"error": "توجد مهمة قيد التشغيل حالياً؛ انتظر انتهاءها أو أوقفها أولاً."},
                            409,
                        )
                        return
                    jid = f"job_{int(time.time())}"
                    ACTIVE_JOB_ID = jid
                    JOBS[jid] = {
                        "id": jid,
                        "status": "running",
                        "stage": 1,
                        "stage_label": "جاري البدء...",
                        "started_at": int(time.time()),
                        "cancelled": False,
                        "logs": [],
                    }
                threading.Thread(target=_run_video_job, args=(jid, data), daemon=True).start()
                self._send_json({"ok": True, "job_id": jid})
                return

            if path.startswith("/api/jobs/") and path.endswith("/continue-render"):
                jid = path.split("/api/jobs/", 1)[1].rsplit("/continue-render", 1)[0]
                job = JOBS.get(jid)
                if not job or job.get("status") != "awaiting_review":
                    self._send_json({"error": "المهمة ليست في وضع المراجعة."}, 400)
                    return
                job["status"] = "running"
                threading.Thread(target=_continue_render_thread, args=(jid,), daemon=True).start()
                self._send_json({"ok": True})
                return

            if path.startswith("/api/jobs/") and path.endswith("/cancel"):
                jid = path.split("/api/jobs/", 1)[1].rsplit("/cancel", 1)[0]
                job = JOBS.get(jid)
                if not job:
                    self._send_json({"error": "Job not found"}, 404)
                    return
                job["cancelled"] = True
                proc = ACTIVE_PROCS.get(jid)
                if proc:
                    proc.terminate()
                if job.get("status") == "awaiting_review":
                    job["status"] = "cancelled"
                    with ACTIVE_JOB_LOCK:
                        if ACTIVE_JOB_ID == jid:
                            ACTIVE_JOB_ID = None
                self._send_json({"ok": True, "notice_ar": "تم إرسال أمر إيقاف المهمة."})
                return

            self._send_json({"error": "Unknown endpoint"}, 404)
        except Exception as exc:
            self._send_json({"error": str(exc)}, 500)


def main() -> None:
    global SERVER_REF
    load_dotenv(ROOT_DIR / ".env")
    ensure_default_brand_migrated()
    SERVER_REF = ThreadingHTTPServer((HOST, PORT), StudioHandler)
    print(f"Video Automation Desktop Studio running at http://{HOST}:{PORT}")
    try:
        SERVER_REF.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down Desktop Studio...")


if __name__ == "__main__":
    main()
