"""OpenRouter TTS client for Fish Audio S3 Pro (and other OpenRouter speech models).

Uses `POST https://openrouter.ai/api/v1/audio/speech` with Python stdlib only.
Official Fish Audio S3 Pro prompting reference:
  - Square-bracket directions `[...]` at sentence/clause starts for emotion/style
    (both predefined tags like `[warm]`, `[calm]`, `[excited]` and free-form
    natural-language directions like `[warm Egyptian storyteller, smiling]`).
  - Paired scoped tags `<emphasis>...</emphasis>`, `<slow>...</slow>`,
    `<fast>...</fast>`, `<soft>...</soft>`, `<whisper>...</whisper>`,
    `<stress>...</stress>`, `<forceful>...</forceful>` for word-level prosody.
  - Never mix conflicting emotions in the same short phrase.
"""

from __future__ import annotations

import base64
import json
import mimetypes
import os
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

OPENROUTER_SPEECH_URL = "https://openrouter.ai/api/v1/audio/speech"


class OpenRouterTTSClient:
    """Zero-dependency OpenRouter Text-to-Speech client."""

    def __init__(
        self,
        api_key: str | None = None,
        model: str = "fish-audio/s3-pro:free",
        max_retries: int = 3,
        base_backoff_sec: float = 3.0,
    ) -> None:
        self.api_key = api_key or os.environ.get("OPENROUTER_API_KEY", "").strip()
        if not self.api_key:
            raise RuntimeError(
                "OPENROUTER_API_KEY is missing. Set it in .env or as an environment variable."
            )
        self.model = model
        self.max_retries = max_retries
        self.base_backoff_sec = base_backoff_sec

    def synthesize_to_file(
        self,
        text: str,
        output_path: Path,
        *,
        model: str | None = None,
        voice: str | None = None,
        instructions: str | None = None,
        speed: float = 1.0,
        response_format: str = "mp3",
        reference_audio_path: Path | None = None,
        reference_transcript: str | None = None,
        timeout: int = 120,
    ) -> dict[str, Any]:
        """Generate speech audio via OpenRouter and write raw bytes to output_path.

        When `reference_audio_path` is provided, passes `input_references` for stateless
        zero-shot voice locking so every generation keeps the exact same speaker identity.
        """
        target_model = model or self.model
        payload: dict[str, Any] = {
            "model": target_model,
            "input": text,
            "response_format": response_format,
            "speed": speed,
        }
        if voice:
            payload["voice"] = voice
        if instructions:
            payload["instructions"] = instructions
        if reference_audio_path is not None:
            mime_type, _ = mimetypes.guess_type(str(reference_audio_path))
            if not mime_type:
                mime_type = "audio/wav" if reference_audio_path.suffix.lower() == ".wav" else "audio/mpeg"
            b64 = base64.b64encode(reference_audio_path.read_bytes()).decode("ascii")
            refs: list[dict[str, Any]] = [
                {
                    "type": "input_audio",
                    "input_audio": {"data": f"data:{mime_type};base64,{b64}"},
                }
            ]
            if reference_transcript:
                refs.append({"type": "text", "text": reference_transcript.strip()})
            payload["input_references"] = refs

        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        last_err: Exception | None = None

        for attempt in range(1, self.max_retries + 1):
            req = urllib.request.Request(
                url=OPENROUTER_SPEECH_URL,
                data=data,
                method="POST",
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                    "HTTP-Referer": "https://github.com/local/video-automation",
                    "X-Title": "Video Automation Pipeline",
                },
            )
            try:
                with urllib.request.urlopen(req, timeout=timeout) as resp:
                    content_type = resp.headers.get("Content-Type", "")
                    raw = resp.read()
                    if not raw or len(raw) < 200:
                        raise RuntimeError(
                            f"Unexpectedly small TTS response ({len(raw)} bytes, {content_type}): {raw[:200]!r}"
                        )
                    output_path.parent.mkdir(parents=True, exist_ok=True)
                    output_path.write_bytes(raw)
                    return {
                        "model": target_model,
                        "output_path": str(output_path),
                        "bytes": len(raw),
                        "content_type": content_type,
                        "speed": speed,
                        "voice": voice,
                    }
            except urllib.error.HTTPError as exc:
                err_body = ""
                try:
                    err_body = exc.read().decode("utf-8", errors="replace")
                except Exception:
                    pass
                last_err = RuntimeError(f"HTTP {exc.code} on {target_model}: {err_body[:500]}")
                if exc.code in (429, 500, 502, 503, 504):
                    wait = self.base_backoff_sec * (2 ** (attempt - 1))
                    print(
                        f"[openrouter-tts] HTTP {exc.code} (attempt {attempt}/{self.max_retries}). "
                        f"Retrying in {wait:.1f}s..."
                    )
                    time.sleep(wait)
                    continue
                raise last_err from exc
            except Exception as exc:
                last_err = exc
                if attempt < self.max_retries:
                    wait = self.base_backoff_sec * (2 ** (attempt - 1))
                    print(
                        f"[openrouter-tts] Error ({exc}) (attempt {attempt}/{self.max_retries}). "
                        f"Retrying in {wait:.1f}s..."
                    )
                    time.sleep(wait)
                    continue
                raise

        raise RuntimeError(f"OpenRouter TTS failed after {self.max_retries} attempts: {last_err}")
