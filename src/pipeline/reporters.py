"""Human-readable Markdown & Voiceover Script report generators (HITL artifacts)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .timing_and_srt import SceneTiming, apply_pronunciation_glossary, format_srt_timestamp


def write_grounding_report(
    storyboard: dict[str, Any],
    target_duration_sec: int,
    model_used: str,
    output_path: Path,
) -> None:
    """Write 01_grounding_report.md (HITL Gate #1: fact-check & duration check)."""
    lines: list[str] = [
        f"# تقرير التحقق والمراجعة (Grounding & HITL Gate #1)",
        "",
        f"- **العنوان المقترح:** {storyboard.get('title', '')}",
        f"- **العنوان الفرعي:** {storyboard.get('subtitle', '')}",
        f"- **النموذج المستخدم:** `{model_used}`",
        f"- **المدة المستهدفة:** {target_duration_sec} ثانية | **المدة المقدّرة:** {storyboard.get('estimated_total_duration_sec', 0):.1f} ثانية",
        "",
    ]

    warning = storyboard.get("duration_warning")
    if warning:
        lines.extend([f"> ⚠️ **تنبيه مدة السكريبت:** {warning}", ""])

    lines.extend(
        [
            "## 1. فحص الكيانات والحقائق التاريخية (قبل التسجيل والبحث عن الصور)",
            "",
            "| الحالة | الكيان / المعلومة | التصنيف | مستوى المخاطرة | ملاحظة المراجعة |",
            "| :---: | :--- | :---: | :---: | :--- |",
        ]
    )
    for item in storyboard.get("grounding_checks") or []:
        risk = item.get("risk_level", "low")
        risk_badge = {"high": "🔴 عالٍ", "medium": "🟡 متوسط", "low": "🟢 منخفض"}.get(risk, risk)
        lines.append(
            f"| [ ] | {item.get('entity_or_claim', '')} | `{item.get('category', '')}` | "
            f"{risk_badge} | {item.get('verification_note', '')} |"
        )

    lines.extend(["", "## 2. ملاحظات النطق والتشكيل المقترحة", ""])
    notes = storyboard.get("pronunciation_notes") or []
    if notes:
        lines.append("| الكلمة الأصلية | التشكيل المقترح | ملاحظة |")
        lines.append("| :--- | :--- | :--- |")
        for n in notes:
            lines.append(
                f"| {n.get('original', '')} | **{n.get('vocalized', '')}** | {n.get('note', '')} |"
            )
    else:
        lines.append("_لا توجد ملاحظات نطق إضافية._")

    lines.append("")
    output_path.write_text("\n".join(lines), encoding="utf-8")


def write_voiceover_script(
    storyboard: dict[str, Any],
    glossary: dict[str, str],
    output_path: Path,
) -> None:
    """Write 02_voiceover_script.txt ready for manual TTS or human recording."""
    lines: list[str] = [
        "# سكريبت التعليق الصوتي الجاهز للتنفيذ اليدوي (Voiceover Ready)",
        "# انسخ النص أدناه مباشرة إلى أداة الصوت اليدوية أو أرسله للمعلّق الصوتي.",
        "# بعد تجهيز ملف الصوت، ضعه باسم voiceover.mp3 أو voiceover.wav داخل مجلد voiceover/",
        "# ثم أعد تشغيل السكربت لمزامنة الـ SRT والـ Premiere XML تلقائياً.",
        "=" * 70,
        "",
    ]
    full_vocalized_parts: list[str] = []
    for sc in storyboard.get("scenes") or []:
        raw_v = sc.get("vocalized_text") or sc.get("narration_text") or ""
        vocalized = apply_pronunciation_glossary(raw_v, glossary).strip()
        full_vocalized_parts.append(vocalized)

    lines.append("\n".join(full_vocalized_parts))
    lines.extend(["", "=" * 70, "# تقسيم المشاهد (للمرجع أثناء الإلقاء):", ""])
    for sc in storyboard.get("scenes") or []:
        sid = int(sc["scene_id"])
        role = sc.get("role", "body")
        raw_v = sc.get("vocalized_text") or sc.get("narration_text") or ""
        vocalized = apply_pronunciation_glossary(raw_v, glossary).strip()
        lines.append(f"[Scene {sid:02d} | {role}] {vocalized}")

    lines.append("")
    output_path.write_text("\n".join(lines), encoding="utf-8")


def write_storyboard_markdown(
    storyboard: dict[str, Any],
    scene_timings: list[SceneTiming],
    timing_mode: str,
    output_path: Path,
) -> None:
    """Write 03_storyboard.md with scene timings, search queries, and asset filenames."""
    timing_by_id = {st.scene_id: st for st in scene_timings}
    lines: list[str] = [
        f"# خطة المشاهد والأصول البصرية (Storyboard)",
        "",
        f"- **العنوان:** {storyboard.get('title', '')}",
        f"- **حالة التوقيت:** `{timing_mode}`",
        f"- **تسمية الملفات المطلوبة في مجلد `assets/`:** ضع صورة أو فيديو كل مشهد باسم `scene_01.jpg`، `scene_02.jpg` ... إلخ، ثم أعد تشغيل السكربت لربطها تلقائياً في Premiere XML.",
        "",
    ]

    for sc in storyboard.get("scenes") or []:
        sid = int(sc["scene_id"])
        st = timing_by_id.get(sid)
        time_range = (
            f"{format_srt_timestamp(st.start_sec)} -> {format_srt_timestamp(st.end_sec)} ({st.duration_sec:.2f}s)"
            if st
            else "N/A"
        )
        lines.extend(
            [
                f"## Scene {sid:02d} — `{sc.get('role', 'body')}` | `{time_range}`",
                f"- **اسم الملف المتوقع:** `assets/scene_{sid:02d}.jpg` (أو `.png` / `.mp4`)",
                f"- **النص السردي:** {sc.get('narration_text', '')}",
                f"- **ترجمة الشاشة (Captions):** {' / '.join(sc.get('caption_chunks') or [])}",
                f"- **نوع اللقطة:** `{sc.get('visual_type', '')}` | **حركة الكاميرا:** `{sc.get('camera_motion', '')}`",
                f"- **الوصف البصري:** {sc.get('visual_description', '')}",
            ]
        )
        sq = sc.get("search_queries") or {}
        if sq:
            lines.append(
                f"- **استعلامات البحث متعددة المستويات:** "
                f"AR: `{sq.get('exact_ar', '')}` | EN: `{sq.get('exact_en', '')}` | "
                f"B-Roll: `{sq.get('broll_en', '')}` | Broad: `{sq.get('broad_fallback_en', '')}`"
            )
        else:
            queries = sc.get("archival_search_queries") or []
            if queries:
                lines.append(f"- **كلمات البحث الأرشيفي:** " + " | ".join(f"`{q}`" for q in queries))
        ai_prompt = sc.get("ai_image_prompt")
        if ai_prompt:
            lines.append(f"- **AI Image Prompt (رمزي فقط):** `{ai_prompt}`")
        lines.append(f"- **البديل عند نقص الصورة (Fallback):** {sc.get('fallback_visual', '')}")
        lines.append("")

    output_path.write_text("\n".join(lines), encoding="utf-8")
