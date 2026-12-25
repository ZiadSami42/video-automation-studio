"""Gemini Vision Visual Judge with dual-key rotation, 3x exponential backoff per key,
and automatic OpenRouter fallback (`nvidia/nemotron-3.5-super-vl:free`).
"""

from __future__ import annotations

import base64
from typing import Any

from .gemini_client import GeminiClient, _extract_json_object, _extract_output_text_from_rest
from .media_sources import MediaCandidate, download_bytes

VISUAL_JUDGE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["best_index", "confidence", "reason_ar", "rejected_indices"],
    "properties": {
        "best_index": {
            "type": "integer",
            "description": "0-based index of the single best candidate image for this scene.",
        },
        "confidence": {
            "type": "string",
            "enum": ["high", "medium", "low"],
        },
        "reason_ar": {
            "type": "string",
            "description": "Concise Arabic explanation of why this candidate won.",
        },
        "rejected_indices": {
            "type": "array",
            "description": "0-based indices of candidates that have watermarks, heavy text, or are completely irrelevant.",
            "items": {"type": "integer"},
        },
    },
}

VISUAL_JUDGE_SYSTEM = """أنت مخرج بصري (Visual Director) تختار أفضل صورة حقيقية لمشهد في فيديو مصري قصير.
معايير الاختيار بالترتيب:
1. التطابق البصري مع وصف المشهد والنص العربي (وأصالة الأجواء المصرية/الشعبية أو التاريخية عند الاقتضاء).
2. نظافة الصورة: استبعد تماماً أي صورة بها علامة مائية (Watermark)، أو شعارات إعلانية، أو نصوص كبيرة فوق الصورة، أو تشويش شديد.
3. لا تستبعد الصورة بسبب كونها أفقية أو عمودية (لأن Remotion سيتولى التأطير والحركة تلقائياً).
أعد JSON مطابقاً للمخطط فقط."""


def rank_candidates_with_gemini_vision(
    client: GeminiClient,
    scene_narration: str,
    visual_description: str,
    candidates: list[MediaCandidate],
    max_candidates: int = 6,
) -> dict[str, Any]:
    """Download up to `max_candidates` thumbnails and pick the best via Gemini Vision (+ OpenRouter Nemotron VL fallback)."""
    if not candidates:
        return {"best_index": -1, "confidence": "low", "reason_ar": "لا توجد صور مرشحة.", "rejected_indices": []}
    if len(candidates) == 1:
        return {"best_index": 0, "confidence": "medium", "reason_ar": "مرشح وحيد متاح.", "rejected_indices": []}

    subset = candidates[:max_candidates]
    header_text = (
        f"نص المشهد: {scene_narration}\n"
        f"الوصف البصري المطلوب: {visual_description}\n"
        f"قيّم الصور المرشحة التالية واختر أفضل صورة:"
    )

    gemini_parts: list[dict[str, Any]] = [{"type": "text", "text": header_text}]
    openrouter_parts: list[dict[str, Any]] = [{"type": "text", "text": header_text}]
    valid_map: list[int] = []

    for idx, cand in enumerate(subset):
        try:
            raw, ctype = download_bytes(cand.thumb_url, timeout=15)
            if not ctype.startswith("image/") or len(raw) < 1000:
                continue
            if ctype not in ("image/jpeg", "image/png", "image/webp"):
                ctype = "image/jpeg"
            b64 = base64.b64encode(raw).decode("ascii")
            label = f"--- Candidate #{len(valid_map)} (source={cand.source}, {cand.width}x{cand.height}, title={cand.title[:80]}) ---"
            gemini_parts.append({"type": "text", "text": label})
            gemini_parts.append({"type": "image", "mime_type": ctype, "data": b64})
            openrouter_parts.append({"type": "text", "text": label})
            openrouter_parts.append({"type": "image_url", "image_url": {"url": f"data:{ctype};base64,{b64}"}})
            valid_map.append(idx)
        except Exception:
            continue

    if not valid_map:
        return {"best_index": 0, "confidence": "low", "reason_ar": "تعذر تحميل المصغرات للتحكيم البصري.", "rejected_indices": []}
    if len(valid_map) == 1:
        return {"best_index": valid_map[0], "confidence": "medium", "reason_ar": "مرشح وحيد قابل للتحميل.", "rejected_indices": []}

    def _remap(verdict: dict[str, Any], judge_model: str) -> dict[str, Any]:
        local_best = int(verdict.get("best_index", 0))
        verdict["best_index"] = valid_map[local_best] if (0 <= local_best < len(valid_map)) else valid_map[0]
        verdict["rejected_indices"] = [
            valid_map[i] for i in (verdict.get("rejected_indices") or []) if 0 <= i < len(valid_map)
        ]
        verdict["judge_model"] = judge_model
        return verdict

    # 1. Try Gemini Vision with dual-key round-robin rotation + 3x exponential backoff per key
    gemini_models = [client.default_model] + [m for m in client.fallback_models if m != client.default_model]
    last_err: Exception | None = None
    for model_name in gemini_models:
        payload = {
            "model": model_name,
            "input": gemini_parts,
            "system_instruction": VISUAL_JUDGE_SYSTEM,
            "response_format": {
                "type": "text",
                "mime_type": "application/json",
                "schema": VISUAL_JUDGE_SCHEMA,
            },
            "generation_config": {"temperature": 0.1},
            "store": False,
        }
        try:
            resp = client.call_interactions_resilient(payload, api_version="v1", timeout=90)
            verdict = _extract_json_object(_extract_output_text_from_rest(resp))
            return _remap(verdict, model_name)
        except Exception as exc:
            last_err = exc
            print(f"      [vision-fallback] {model_name} failed: {str(exc)[:100]}")

    # 2. Fallback to OpenRouter nvidia/nemotron-3.5-super-vl:free
    if client.openrouter_api_key:
        try:
            print(f"      [vision-fallback] Switching to OpenRouter {client.openrouter_fallback_model}...")
            verdict = client.call_openrouter_fallback_json(
                system_instruction=VISUAL_JUDGE_SYSTEM,
                user_content=openrouter_parts,
                schema=VISUAL_JUDGE_SCHEMA,
                temperature=0.1,
                timeout=90,
            )
            return _remap(verdict, f"openrouter:{client.openrouter_fallback_model}")
        except Exception as exc:
            last_err = exc

    return {
        "best_index": valid_map[0],
        "confidence": "low",
        "reason_ar": f"تعذر تشغيل الحكم البصري ({str(last_err)[:80]})؛ تم اختيار المرشح الأول.",
        "rejected_indices": [],
        "judge_model": "fallback_top1",
    }
