"""Deterministic QA validators for LLM storyboard outputs.

Catches silently dropped words, altered letters, excessive diacritics (over-vocalization
that breaks Egyptian Arabic naturalness), and stray TTS tags BEFORE any audio is generated.
"""

from __future__ import annotations

import difflib
import re
from dataclasses import dataclass, field
from typing import Any

ARABIC_DIACRITICS_RE = re.compile(r"[\u0617-\u061A\u064B-\u0652\u0670]")
ARABIC_LETTERS_RE = re.compile(r"[\u0621-\u064A]")
PUNCT_RE = re.compile(r"[^\w\s\u0600-\u06FF]+", re.UNICODE)
STRAY_TAG_RE = re.compile(r"\[[^\]]+\]|<[^>]+>")


@dataclass
class QAValidationResult:
    passed: bool
    violations: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    stats: dict[str, Any] = field(default_factory=dict)


def _strip_diacritics(text: str) -> str:
    return ARABIC_DIACRITICS_RE.sub("", text)


def _exact_words(text: str) -> list[str]:
    """Extract words preserving exact Arabic letters (only stripping punctuation & diacritics)."""
    cleaned = PUNCT_RE.sub(" ", _strip_diacritics(text))
    return [w for w in re.split(r"\s+", cleaned.strip()) if w]


def _diacritic_density(text: str) -> float:
    letters = len(ARABIC_LETTERS_RE.findall(text))
    if letters == 0:
        return 0.0
    diacritics = len(ARABIC_DIACRITICS_RE.findall(text))
    return diacritics / float(letters)


def _diff_summary(expected: list[str], actual: list[str]) -> str:
    sm = difflib.SequenceMatcher(None, expected, actual)
    diffs: list[str] = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            continue
        if tag == "delete":
            diffs.append(f"كلمات محذوفة: '{' '.join(expected[i1:i2])}'")
        elif tag == "insert":
            diffs.append(f"كلمات مضافة: '{' '.join(actual[j1:j2])}'")
        elif tag == "replace":
            diffs.append(
                f"تبديل: '{' '.join(expected[i1:i2])}' -> '{' '.join(actual[j1:j2])}'"
            )
    return " | ".join(diffs[:6])


def validate_storyboard(
    original_script: str,
    storyboard: dict[str, Any],
    max_diacritic_density: float = 0.14,
) -> QAValidationResult:
    """Strictly validate verbatim integrity, vocalized text fidelity, and diacritic density."""
    violations: list[str] = []
    warnings: list[str] = []

    scenes = storyboard.get("scenes") or []
    if not scenes:
        return QAValidationResult(passed=False, violations=["قائمة المشاهد (scenes) فارغة."])

    orig_words = _exact_words(original_script)
    narr_joined = " ".join(str(s.get("narration_text") or "") for s in scenes)
    voc_joined = " ".join(str(s.get("vocalized_text") or "") for s in scenes)
    cap_joined = " ".join(
        " ".join(str(c) for c in (s.get("caption_chunks") or [])) for s in scenes
    )

    narr_words = _exact_words(narr_joined)
    voc_words = _exact_words(voc_joined)
    cap_words = _exact_words(cap_joined)

    # 1. Exact verbatim match on narration_text
    if orig_words != narr_words:
        violations.append(
            f"عدم تطابق حرفي في narration_text ({_diff_summary(orig_words, narr_words)})."
        )

    # 2. Exact letter match on vocalized_text (after stripping diacritics)
    if orig_words != voc_words:
        violations.append(
            f"تغيير حروف أو حذف كلمات في vocalized_text ({_diff_summary(orig_words, voc_words)})."
        )

    # 3. Exact verbatim match on caption_chunks
    if orig_words != cap_words:
        violations.append(
            f"عدم تطابق حرفي في caption_chunks ({_diff_summary(orig_words, cap_words)})."
        )

    # 4. No stray [tags] or <tags> inside vocalized_text or narration_text
    if STRAY_TAG_RE.search(voc_joined) or STRAY_TAG_RE.search(narr_joined):
        violations.append("وُجدت وسوم [...] أو <...> غير مسموح بها داخل vocalized_text أو narration_text.")

    # 5. Surgical diacritic density check (prevent over-vocalization that breaks Egyptian dialect)
    density = _diacritic_density(voc_joined)
    if density > max_diacritic_density:
        violations.append(
            f"نسبة التشكيل مرتفعة جداً ({density:.1%} > {max_diacritic_density:.0%}) "
            "مما يحوّل اللهجة المصرية لفصحى متكلّفة؛ أزل التشكيل عن الكلمات العامية العادية."
        )

    # 6. Check search_queries completeness
    for sc in scenes:
        sid = sc.get("scene_id")
        sq = sc.get("search_queries") or {}
        if not sq.get("broll_en") or not sq.get("exact_en"):
            warnings.append(f"المشهد {sid} ينقصه broll_en أو exact_en في search_queries.")

    return QAValidationResult(
        passed=(len(violations) == 0),
        violations=violations,
        warnings=warnings,
        stats={
            "original_word_count": len(orig_words),
            "narration_word_count": len(narr_words),
            "vocalized_word_count": len(voc_words),
            "caption_word_count": len(cap_words),
            "diacritic_density": round(density, 4),
            "scene_count": len(scenes),
        },
    )
