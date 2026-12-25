#!/usr/bin/env python3
"""Local Windows/Cross-Platform Desktop GUI Server (Zero Third-Party Dependencies).

Serves the RTL Arabic Studio UI at http://127.0.0.1:8765 with REST APIs for:
  - Multi-Brand management & onboarding pack generation
  - Voice upload with automatic FFmpeg conversion (M4A/WAV/OGG -> 48kHz MP3) + UI toast
  - Logo upload with automatic transparent PNG conversion
  - Media (Photo/Video) dropzone ingestion into brand folder
  - BYOK API key management (local .env — zero developer cost)
  - End-to-End Video Generation job runner (Storyboard -> TTS -> Transcribe -> Director -> Remotion)
"""

from __future__ import annotations

import base64
import json
import os
import subprocess
import sys
import threading
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
GUI_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT_DIR / "src"))

from pipeline.brand_manager import (
    BRANDS_DIR,
    convert_audio_to_mp3,
    convert_logo_to_transparent_pngs,
    create_or_update_brand,
    ensure_default_brand_migrated,
    list_brands,
    list_voices,
    slugify_brand_id,
)
from pipeline.creative_agent import generate_brand_onboarding_pack
from pipeline.env_loader import load_dotenv
from pipeline.gemini_client import GeminiClient

HOST = "127.0.0.1"
PORT = 8765

ENV_KEYS = [
    "GEMINI_API_KEY",
    "GEMINI_API_KEY_2",
    "OPENROUTER_API_KEY",
    "PIXABAY_API_KEY",
    "UNSPLASH_ACCESS_KEY",
    "FREESOUND_API_KEY",
]

JOBS: dict[str, dict[str, Any]] = {}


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


def _save_env_updates(updates: dict[str, str]) -> None:
    env_file = ROOT_DIR / ".env"
    data = _read_env_dict()
    for k, v in updates.items():
        if k in ENV_KEYS and v.strip():
            data[k] = v.strip()
            os.environ[k] = v.strip()
    lines = [f"{k}={v}" for k, v in data.items()]
    env_file.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _run_video_job(job_id: str, params: dict[str, Any]) -> None:
    job = JOBS[job_id]
    try:
        project = slugify_brand_id(params.get("project_name") or f"video_{int(time.time())}")
        script_text = params["script_text"].strip()
        tts_mode = params.get("tts_mode", "fish-s3-free")
        voice_path = params.get("voice_path") or ""
        duration = int(params.get("duration") or 40)
        render_mp4 = bool(params.get("render_mp4", True))

        job["logs"].append(f"🚀 بدء المشروع: {project}")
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

        proc = subprocess.run(cmd, cwd=str(ROOT_DIR), capture_output=True, text=True)
        job["logs"].extend(proc.stdout.splitlines()[-15:])
        if proc.returncode != 0:
            raise RuntimeError(proc.stderr[-600:] or "Pipeline failed")

        if render_mp4:
            job["logs"].append("🎬 تشغيل Brand Director Agent + هندسة الصوت EBU R128...")
            p2 = subprocess.run(
                [sys.executable, str(ROOT_DIR / "src" / "pipeline" / "brand_director.py"), project],
                cwd=str(ROOT_DIR),
                capture_output=True,
                text=True,
            )
            job["logs"].extend(p2.stdout.splitlines()[-12:])
            if p2.returncode != 0:
                raise RuntimeError(p2.stderr[-600:] or "Director failed")

            job["logs"].append("🎞️ رندر الفيديو النهائي عبر Remotion 4 (1080x1920)...")
            env = os.environ.copy()
            libs = ROOT_DIR / "remotion-studio" / ".libs" / "usr" / "lib" / "x86_64-linux-gnu"
            if libs.exists():
                env["LD_LIBRARY_PATH"] = f"{libs}:{env.get('LD_LIBRARY_PATH', '')}"
            out_mp4 = ROOT_DIR / "runs" / project / "final_video.mp4"
            npx_cmd = "npx.cmd" if os.name == "nt" else "npx"
            p3 = subprocess.run(
                [npx_cmd, "remotion", "render", "src/index.ts", "ArabicReel", str(out_mp4), "--codec=h264", "--crf=22"],
                cwd=str(ROOT_DIR / "remotion-studio"),
                env=env,
                capture_output=True,
                text=True,
            )
            if p3.returncode != 0:
                raise RuntimeError(p3.stderr[-600:] or "Remotion render failed")
            job["output_mp4"] = str(out_mp4)

        job["status"] = "done"
        job["output_dir"] = str(ROOT_DIR / "runs" / project)
        job["logs"].append(f"✅ اكتمل الإنتاج بنجاح داخل: runs/{project}")
    except Exception as exc:
        job["status"] = "error"
        job["error"] = str(exc)
        job["logs"].append(f"❌ خطأ: {exc}")


class StudioHandler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:
        return  # Keep console clean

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

    def do_GET(self) -> None:
        if self.path in ("/", "/index.html"):
            html_bytes = (GUI_DIR / "index.html").read_bytes()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(html_bytes)))
            self.end_headers()
            self.wfile.write(html_bytes)
            return

        if self.path == "/api/state":
            env_map = _read_env_dict()
            self._send_json(
                {
                    "brands": list_brands(),
                    "voices": list_voices(),
                    "keys_status": {k: bool(env_map.get(k)) for k in ENV_KEYS},
                }
            )
            return

        if self.path.startswith("/api/jobs/"):
            jid = self.path.split("/api/jobs/", 1)[1]
            job = JOBS.get(jid)
            if not job:
                self._send_json({"error": "Job not found"}, 404)
                return
            self._send_json(job)
            return

        self._send_json({"error": "Not found"}, 404)

    def do_POST(self) -> None:
        try:
            data = self._read_json()

            if self.path == "/api/keys":
                _save_env_updates(data.get("keys") or {})
                self._send_json({"ok": True, "notice_ar": "تم حفظ مفاتيح API محلياً في ملف .env بنجاح."})
                return

            if self.path == "/api/voices/upload":
                filename = Path(data.get("filename") or "custom_voice.m4a").name
                voice_name = slugify_brand_id(data.get("voice_name") or Path(filename).stem)
                raw = base64.b64decode(data["file_b64"])
                tmp_dir = ROOT_DIR / "voices" / "_tmp"
                tmp_dir.mkdir(parents=True, exist_ok=True)
                tmp_in = tmp_dir / filename
                tmp_in.write_bytes(raw)

                dest_mp3 = ROOT_DIR / "voices" / f"{voice_name}.mp3"
                conv = convert_audio_to_mp3(tmp_in, dest_mp3)
                tmp_in.unlink(missing_ok=True)
                if data.get("transcript"):
                    dest_mp3.with_suffix(".txt").write_text(data["transcript"].strip() + "\n", encoding="utf-8")
                self._send_json({"ok": True, **conv, "voices": list_voices()})
                return

            if self.path == "/api/brands/save":
                profile = create_or_update_brand(data)
                bdir = BRANDS_DIR / profile["brand_id"] / "brand"
                logo_notice = None
                if data.get("logo_b64") and data.get("logo_filename"):
                    tmp_logo = bdir / Path(data["logo_filename"]).name
                    tmp_logo.write_bytes(base64.b64decode(data["logo_b64"]))
                    convert_logo_to_transparent_pngs(tmp_logo, bdir)
                    logo_notice = "تم تحويل الشعار تلقائياً إلى نسختين PNG شفاف (أبيض وداكن)!"
                self._send_json(
                    {
                        "ok": True,
                        "brand": profile,
                        "brands": list_brands(),
                        "notice_ar": logo_notice or f"تم حفظ إعدادات البراند «{profile['brand_name']}» بنجاح.",
                    }
                )
                return

            if self.path == "/api/brands/onboarding-pack":
                load_dotenv(ROOT_DIR / ".env")
                client = GeminiClient()
                pack, model_used = generate_brand_onboarding_pack(client, data.get("brand_profile") or data)
                bid = slugify_brand_id((data.get("brand_profile") or data).get("brand_id") or "custom_brand")
                out_p = BRANDS_DIR / bid / "onboarding_pack.json"
                out_p.parent.mkdir(parents=True, exist_ok=True)
                out_p.write_text(json.dumps(pack, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                self._send_json({"ok": True, "model_used": model_used, "pack": pack})
                return

            if self.path == "/api/brands/upload-media":
                bid = slugify_brand_id(data.get("brand_id") or "qalyubia_alaan")
                media_kind = "videos" if data.get("kind") == "video" else "photos"
                dest_dir = BRANDS_DIR / bid / "media" / media_kind
                dest_dir.mkdir(parents=True, exist_ok=True)
                saved_names = []
                for fobj in data.get("files") or []:
                    fname = Path(fobj["filename"]).name
                    (dest_dir / fname).write_bytes(base64.b64decode(fobj["file_b64"]))
                    saved_names.append(fname)
                self._send_json(
                    {
                        "ok": True,
                        "count": len(saved_names),
                        "notice_ar": f"تم نسخ {len(saved_names)} ملف إلى مكتبة البراند ({media_kind}) بنجاح.",
                    }
                )
                return

            if self.path == "/api/generate":
                if not (data.get("script_text") or "").strip():
                    self._send_json({"error": "نص السكريبت إلزامي."}, 400)
                    return
                jid = f"job_{int(time.time())}"
                JOBS[jid] = {"id": jid, "status": "running", "logs": []}
                threading.Thread(target=_run_video_job, args=(jid, data), daemon=True).start()
                self._send_json({"ok": True, "job_id": jid})
                return

            self._send_json({"error": "Unknown endpoint"}, 404)
        except Exception as exc:
            self._send_json({"error": str(exc)}, 500)


def main() -> None:
    load_dotenv(ROOT_DIR / ".env")
    ensure_default_brand_migrated()
    server = ThreadingHTTPServer((HOST, PORT), StudioHandler)
    print(f"Video Automation Desktop Studio running at http://{HOST}:{PORT}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down Desktop Studio...")


if __name__ == "__main__":
    main()
