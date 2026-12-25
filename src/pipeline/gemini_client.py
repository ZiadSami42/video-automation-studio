"""Resilient Gemini Interactions API client with:
  1. Continuous round-robin rotation across GEMINI_API_KEY, GEMINI_API_KEY_2, ...
  2. 3 retry attempts with exponential backoff PER KEY on transient/rate-limit errors (429/500/502/503/504).
  3. Model fallback chain: gemini-3.5-flash-lite -> gemini-3.1-flash-lite -> gemini-helium.
  4. Final OpenRouter fallback: nvidia/nemotron-3.5-super-vl:free (supports text + images).

Runs with zero external dependencies (Python 3.10+ stdlib).
"""

from __future__ import annotations

import base64
import json
import mimetypes
import os
import re
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

V1_BASE = "https://generativelanguage.googleapis.com/v1"
V1BETA_BASE = "https://generativelanguage.googleapis.com/v1beta"
OPENROUTER_CHAT_URL = "https://openrouter.ai/api/v1/chat/completions"
RETRYABLE_HTTP_CODES = (429, 500, 502, 503, 504)


@dataclass
class WordTiming:
    text: str
    start_sec: float
    end_sec: float


def _parse_offset_seconds(offset: str | None) -> float:
    if not offset:
        return 0.0
    s = str(offset).strip()
    if s.endswith("s"):
        s = s[:-1]
    try:
        return float(s)
    except ValueError:
        return 0.0


def _extract_output_text_from_rest(payload: dict[str, Any]) -> str:
    if isinstance(payload.get("output_text"), str):
        return payload["output_text"]

    texts: list[str] = []
    for step in payload.get("steps") or []:
        if step.get("type") == "model_output":
            step_texts: list[str] = []
            for item in step.get("content") or []:
                if item.get("type") == "text" and isinstance(item.get("text"), str):
                    step_texts.append(item["text"])
            if step_texts:
                texts = step_texts
    if texts:
        return "".join(texts)

    for item in payload.get("outputs") or []:
        if item.get("type") == "text" and isinstance(item.get("text"), str):
            texts.append(item["text"])
    return "".join(texts)


def _extract_word_timings_from_rest(payload: dict[str, Any]) -> list[WordTiming]:
    words: list[WordTiming] = []
    for step in payload.get("steps") or []:
        for content in step.get("content") or []:
            for ann in content.get("annotations") or []:
                if ann.get("type") == "word_info":
                    text = str(ann.get("text") or "").strip()
                    if not text:
                        continue
                    words.append(
                        WordTiming(
                            text=text,
                            start_sec=_parse_offset_seconds(ann.get("start_offset")),
                            end_sec=_parse_offset_seconds(ann.get("end_offset")),
                        )
                    )
    return words


def _extract_json_object(raw_text: str) -> dict[str, Any]:
    """Parse JSON cleanly, stripping markdown code fences if a fallback LLM adds them."""
    text = raw_text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    return json.loads(text)


def discover_gemini_api_keys(explicit_keys: list[str] | None = None) -> list[str]:
    """Collect GEMINI_API_KEY, GEMINI_API_KEY_2, GEMINI_API_KEY_3... in order."""
    if explicit_keys:
        keys = [k.strip() for k in explicit_keys if k and k.strip()]
    else:
        keys = []
        primary = os.environ.get("GEMINI_API_KEY", "").strip()
        if primary:
            keys.append(primary)
        for idx in range(2, 11):
            k = os.environ.get(f"GEMINI_API_KEY_{idx}", "").strip()
            if k and k not in keys:
                keys.append(k)
    return keys


class GeminiClient:
    """Resilient client with round-robin multi-key rotation, 3x backoff per key, and OpenRouter VL fallback."""

    def __init__(
        self,
        api_key: str | None = None,
        api_keys: list[str] | None = None,
        default_model: str = "gemini-3.5-flash-lite",
        fallback_models: list[str] | None = None,
        transcribe_model: str = "gemini-transcribe-1",
        openrouter_fallback_model: str = "nvidia/nemotron-3.5-super-vl:free",
        max_retries: int = 3,
        base_backoff_sec: float = 2.0,
    ) -> None:
        if api_keys:
            self.api_keys = discover_gemini_api_keys(api_keys)
        elif api_key:
            self.api_keys = discover_gemini_api_keys([api_key])
        else:
            self.api_keys = discover_gemini_api_keys()

        self.openrouter_api_key = os.environ.get("OPENROUTER_API_KEY", "").strip()
        if not self.api_keys and not self.openrouter_api_key:
            raise RuntimeError(
                "No GEMINI_API_KEY (or OPENROUTER_API_KEY) found. Set them in .env."
            )

        self._key_cursor = 0
        self.default_model = default_model
        self.fallback_models = fallback_models or ["gemini-3.1-flash-lite", "gemini-helium"]
        self.transcribe_model = transcribe_model
        self.openrouter_fallback_model = openrouter_fallback_model
        self.max_retries = max_retries
        self.base_backoff_sec = base_backoff_sec

    @property
    def api_key(self) -> str:
        return self.api_keys[0] if self.api_keys else ""

    def _ordered_key_indices_for_call(self) -> list[int]:
        """Advance round-robin cursor on every call so requests rotate evenly across all keys."""
        n = len(self.api_keys)
        if n == 0:
            return []
        start = self._key_cursor % n
        self._key_cursor = (self._key_cursor + 1) % n
        return [(start + offset) % n for offset in range(n)]

    def _rest_post(
        self,
        url: str,
        body: dict[str, Any],
        api_key: str,
        timeout: int = 120,
    ) -> dict[str, Any]:
        data = json.dumps(body).encode("utf-8")
        req = urllib.request.Request(
            url=url,
            data=data,
            method="POST",
            headers={
                "Content-Type": "application/json",
                "x-goog-api-key": api_key,
            },
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def call_interactions_resilient(
        self,
        payload: dict[str, Any],
        *,
        api_version: str = "v1",
        timeout: int = 120,
    ) -> dict[str, Any]:
        """Execute a Gemini Interactions API call rotating across all keys with 3x exponential backoff per key."""
        base_url = V1BETA_BASE if api_version == "v1beta" else V1_BASE
        url = f"{base_url}/interactions"
        model_name = payload.get("model", "unknown")

        key_order = self._ordered_key_indices_for_call()
        if not key_order:
            raise RuntimeError("No GEMINI_API_KEY configured.")

        last_err: Exception | None = None

        for key_idx in key_order:
            key_label = f"GEMINI_API_KEY" if key_idx == 0 else f"GEMINI_API_KEY_{key_idx + 1}"
            api_key = self.api_keys[key_idx]

            for attempt in range(1, self.max_retries + 1):
                try:
                    return self._rest_post(url, payload, api_key=api_key, timeout=timeout)
                except urllib.error.HTTPError as exc:
                    err_body = ""
                    try:
                        err_body = exc.read().decode("utf-8", errors="replace")
                    except Exception:
                        pass
                    last_err = RuntimeError(
                        f"HTTP {exc.code} on {model_name} ({key_label}): {err_body[:400]}"
                    )
                    if exc.code in RETRYABLE_HTTP_CODES:
                        if attempt < self.max_retries:
                            wait = self.base_backoff_sec * (2 ** (attempt - 1))
                            print(
                                f"[retry] {model_name} [{key_label}] HTTP {exc.code} "
                                f"(attempt {attempt}/{self.max_retries}). Backoff {wait:.1f}s..."
                            )
                            time.sleep(wait)
                            continue
                        print(
                            f"[key-switch] {model_name} [{key_label}] exhausted {self.max_retries} attempts "
                            f"(HTTP {exc.code}). Trying next key..."
                        )
                        break
                    # Non-retryable (e.g. 400/404): fail immediately for this model
                    raise last_err from exc
                except Exception as exc:
                    last_err = exc
                    if attempt < self.max_retries:
                        wait = self.base_backoff_sec * (2 ** (attempt - 1))
                        print(
                            f"[retry] {model_name} [{key_label}] error: {exc} "
                            f"(attempt {attempt}/{self.max_retries}). Backoff {wait:.1f}s..."
                        )
                        time.sleep(wait)
                        continue
                    print(f"[key-switch] {model_name} [{key_label}] failed after {self.max_retries} attempts.")
                    break

        raise RuntimeError(f"All Gemini keys failed for {model_name}. Last error: {last_err}")

    def call_openrouter_fallback_json(
        self,
        *,
        system_instruction: str,
        user_content: str | list[dict[str, Any]],
        schema: dict[str, Any],
        temperature: float = 0.1,
        timeout: int = 120,
    ) -> dict[str, Any]:
        """Fallback to OpenRouter (nvidia/nemotron-3.5-super-vl:free) for structured text or vision JSON."""
        if not self.openrouter_api_key:
            raise RuntimeError("OPENROUTER_API_KEY not configured for fallback.")

        schema_note = (
            "\n\nReturn ONLY a valid JSON object matching this exact JSON Schema (no markdown fences, no commentary):\n"
            + json.dumps(schema, ensure_ascii=False)
        )
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": system_instruction + schema_note},
            {"role": "user", "content": user_content},
        ]
        payload: dict[str, Any] = {
            "model": self.openrouter_fallback_model,
            "messages": messages,
            "temperature": temperature,
            "response_format": {"type": "json_object"},
        }

        last_err: Exception | None = None
        for attempt in range(1, self.max_retries + 1):
            req = urllib.request.Request(
                url=OPENROUTER_CHAT_URL,
                data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                method="POST",
                headers={
                    "Authorization": f"Bearer {self.openrouter_api_key}",
                    "Content-Type": "application/json",
                    "HTTP-Referer": "https://github.com/local/video-automation",
                    "X-Title": "Video Automation Pipeline",
                },
            )
            try:
                with urllib.request.urlopen(req, timeout=timeout) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                    content = data["choices"][0]["message"]["content"]
                    return _extract_json_object(content)
            except urllib.error.HTTPError as exc:
                err_body = exc.read().decode("utf-8", errors="replace") if exc.fp else ""
                last_err = RuntimeError(
                    f"OpenRouter HTTP {exc.code} on {self.openrouter_fallback_model}: {err_body[:400]}"
                )
                if exc.code in RETRYABLE_HTTP_CODES and attempt < self.max_retries:
                    wait = self.base_backoff_sec * (2 ** (attempt - 1))
                    print(f"[openrouter-retry] HTTP {exc.code} (attempt {attempt}/{self.max_retries}). Backoff {wait:.1f}s...")
                    time.sleep(wait)
                    continue
                break
            except Exception as exc:
                last_err = exc
                if attempt < self.max_retries:
                    wait = self.base_backoff_sec * (2 ** (attempt - 1))
                    time.sleep(wait)
                    continue
                break

        raise RuntimeError(f"OpenRouter fallback failed: {last_err}")

    def generate_structured_json(
        self,
        prompt: str,
        system_instruction: str,
        schema: dict[str, Any],
        model: str | None = None,
        temperature: float = 0.1,
    ) -> tuple[dict[str, Any], str]:
        """Generate structured JSON using Gemini multi-key rotation, falling back to OpenRouter Nemotron VL."""
        candidates = [model or self.default_model]
        for fb in self.fallback_models:
            if fb not in candidates:
                candidates.append(fb)

        last_err: Exception | None = None

        for candidate_model in candidates:
            payload = {
                "model": candidate_model,
                "input": prompt,
                "system_instruction": system_instruction,
                "response_format": {
                    "type": "text",
                    "mime_type": "application/json",
                    "schema": schema,
                },
                "generation_config": {"temperature": temperature},
                "store": False,
            }
            try:
                resp = self.call_interactions_resilient(payload, api_version="v1")
                raw_text = _extract_output_text_from_rest(resp)
                return _extract_json_object(raw_text), candidate_model
            except Exception as exc:
                last_err = exc
                print(f"[model-fallback] Switching away from {candidate_model}: {str(exc)[:140]}")

        # Final fallback: OpenRouter nvidia/nemotron-3.5-super-vl:free
        if self.openrouter_api_key:
            print(f"[openrouter-fallback] Trying {self.openrouter_fallback_model}...")
            parsed = self.call_openrouter_fallback_json(
                system_instruction=system_instruction,
                user_content=prompt,
                schema=schema,
                temperature=temperature,
            )
            return parsed, f"openrouter:{self.openrouter_fallback_model}"

        raise RuntimeError(f"All Gemini & OpenRouter models failed. Last error: {last_err}")

    def transcribe_with_word_timestamps(
        self,
        audio_path: Path,
        language_code: str = "ar-EG",
        custom_vocabulary: list[str] | None = None,
    ) -> tuple[str, list[WordTiming]]:
        """Transcribe voiceover using gemini-transcribe-1 (v1beta) with dual-key rotation + 3x backoff."""
        mime_type, _ = mimetypes.guess_type(str(audio_path))
        if not mime_type:
            ext = audio_path.suffix.lower()
            mime_type = {
                ".wav": "audio/wav",
                ".mp3": "audio/mpeg",
                ".m4a": "audio/mp4",
                ".ogg": "audio/ogg",
                ".flac": "audio/flac",
            }.get(ext, "audio/mpeg")

        audio_b64 = base64.b64encode(audio_path.read_bytes()).decode("ascii")
        transcription_config: dict[str, Any] = {
            "mode": {
                "type": "verbatim",
                "timestamp_granularities": ["word"],
            },
            "language_codes": [language_code],
        }
        if custom_vocabulary:
            transcription_config["custom_vocabulary"] = list(dict.fromkeys(custom_vocabulary))[:1000]

        payload = {
            "model": self.transcribe_model,
            "input": [{"type": "audio", "mime_type": mime_type, "data": audio_b64}],
            "generation_config": {"transcription_config": transcription_config},
            "store": False,
        }
        resp = self.call_interactions_resilient(payload, api_version="v1beta", timeout=180)
        return _extract_output_text_from_rest(resp), _extract_word_timings_from_rest(resp)
