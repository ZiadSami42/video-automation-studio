"""Creative Director & Remotion Choreography Agent.

Unlike static templates, this Agent analyzes each unique script + brand profile and
dynamically choreographs EVERY scene's Remotion layout archetype, transition style,
color grade tint, keyword highlights, and floating callout cards (stats/CTA/quotes).

Also powers the Brand Onboarding Factory: given any new organization's profile,
generates tailored photo search queries and Omni 1.2 Flash B-Roll prompts.
"""

from __future__ import annotations

import json
from typing import Any

from .gemini_client import GeminiClient

CHOREOGRAPHY_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["creative_concept_ar", "color_grade", "accent_color", "scene_directions"],
    "properties": {
        "creative_concept_ar": {
            "type": "string",
            "description": "1-2 sentence Arabic summary of the bespoke visual direction chosen for this script.",
        },
        "color_grade": {
            "type": "string",
            "enum": ["warm_golden", "neutral_news", "cool_corporate", "vintage_sepia"],
        },
        "accent_color": {
            "type": "string",
            "description": "Hex accent color suited to the script mood and brand (e.g. #f6c957, #38bdf8, #ef4444, #10b981).",
        },
        "scene_directions": {
            "type": "array",
            "items": {
                "type": "object",
                "required": [
                    "scene_id",
                    "layout",
                    "transition",
                    "highlight_words",
                    "callout_headline",
                    "callout_subtext",
                ],
                "properties": {
                    "scene_id": {"type": "integer"},
                    "layout": {
                        "type": "string",
                        "enum": [
                            "full_bleed_cinematic",
                            "kinetic_stat_card",
                            "quote_spotlight",
                            "lower_third_news",
                            "cta_offer_card",
                            "brand_outro",
                        ],
                    },
                    "transition": {
                        "type": "string",
                        "enum": ["film_burn", "crossfade", "zoom_punch", "slide_rtl"],
                    },
                    "highlight_words": {
                        "type": "array",
                        "description": "1-2 key Arabic words in this scene's caption to highlight in accent_color.",
                        "items": {"type": "string"},
                    },
                    "callout_headline": {
                        "type": ["string", "null"],
                        "description": "Short bold callout text (e.g. phone number, stat, or news headline) for stat/news/cta/quote layouts; null for full_bleed_cinematic.",
                    },
                    "callout_subtext": {
                        "type": ["string", "null"],
                        "description": "Optional short supporting label under callout_headline; else null.",
                    },
                },
            },
        },
    },
}

ONBOARDING_PACK_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["brand_summary_ar", "photo_search_queries", "omni_video_prompts"],
    "properties": {
        "brand_summary_ar": {"type": "string"},
        "photo_search_queries": {
            "type": "array",
            "description": "12 diverse English/Arabic stock & archival search queries tailored to this organization.",
            "items": {
                "type": "object",
                "required": ["category", "query_en", "query_ar"],
                "properties": {
                    "category": {"type": "string"},
                    "query_en": {"type": "string"},
                    "query_ar": {"type": "string"},
                },
            },
        },
        "omni_video_prompts": {
            "type": "array",
            "description": "12 photorealistic single-unbroken-shot Gemini Omni 1.2 Flash B-Roll prompts tailored to this brand.",
            "items": {
                "type": "object",
                "required": ["category", "title_ar", "prompt"],
                "properties": {
                    "category": {"type": "string"},
                    "title_ar": {"type": "string"},
                    "prompt": {"type": "string"},
                },
            },
        },
    },
}

CREATIVE_DIRECTOR_SYSTEM = """أنت مخرج فني ومصمم Motion Graphics محترف تعمل على محرك Remotion 4.
مهمتك تصميم إخراج بصري مخصص ومبدع لكل سكريبت على حدة حسب طبيعته وهوية البراند—بدلاً من تكرار قالب جامد واحد.
قواعد الإخراج:
1. استخدم `full_bleed_cinematic` للمشاهد البصرية القوية (الشارع، اللقطات التاريخية، الفيديوهات الواقعية).
2. استخدم `kinetic_stat_card` إذا احتوى المشهد على رقم، تاريخ مهم، سعر، أو حقيقة رقمية تستحق إبرازاً حركياً.
3. استخدم `lower_third_news` للأخبار الرسمية والمشاريع والقرارات.
4. استخدم `quote_spotlight` للجمل المحورية القوية أو الهوية والتموضع.
5. استخدم `cta_offer_card` للمشاهد الدعائية أو أرقام التواصل والخدمات (مع وضع رقم الهاتف أو الدعوة للتواصل في `callout_headline`).
6. اجعل المشهد الأخير (`outro`) دائماً `brand_outro`.
7. اختر 1 إلى 2 كلمة عربية محورية في `highlight_words` لإبرازها بلون التمييز داخل الـ Captions دون كسر اتصال الحروف.
8. نوّع الانتقالات (`film_burn`, `crossfade`, `zoom_punch`, `slide_rtl`) بذكاء وذوق سينمائي متزن."""


def choreograph_scenes_with_agent(
    client: GeminiClient,
    brand_profile: dict[str, Any],
    storyboard: dict[str, Any],
    pillar_id: str,
) -> tuple[dict[str, Any], str]:
    """Run the Creative Director Agent to choreograph bespoke Remotion layouts & effects per scene."""
    scenes_brief = [
        {
            "scene_id": s["scene_id"],
            "role": s.get("role"),
            "narration_text": s.get("narration_text"),
            "visual_description": s.get("visual_description"),
        }
        for s in (storyboard.get("scenes") or [])
    ]
    prompt = (
        f"معلومات البراند:\n{json.dumps(brand_profile, ensure_ascii=False)}\n\n"
        f"الركيزة التحريرية المكتشفة: {pillar_id}\n"
        f"العنوان: {storyboard.get('title', '')}\n\n"
        f"المشاهد المطلوب إخراجها بـ Remotion:\n{json.dumps(scenes_brief, ensure_ascii=False)}"
    )
    # Prefer gemini-helium for creative direction (with automatic fallback to flash-lite / nemotron)
    return client.generate_structured_json(
        prompt=prompt,
        system_instruction=CREATIVE_DIRECTOR_SYSTEM,
        schema=CHOREOGRAPHY_SCHEMA,
        model="gemini-helium",
        temperature=0.35,
    )


def generate_brand_onboarding_pack(
    client: GeminiClient,
    brand_profile: dict[str, Any],
) -> tuple[dict[str, Any], str]:
    """Generate tailored stock photo queries + 12 photorealistic Omni 1.2 Flash prompts for ANY brand."""
    system = (
        "أنت خبير تأسيس مكتبات وسائط مرئية للعلامات التجارية. "
        "ولّد قائمة استعلامات بحث صور حقيقية (إنجليزية وعربية) و12 برومبت فيديو واقعي لنموذج Gemini Omni 1.2 Flash "
        "تلتزم بالقواعد الرسمية: لقطة واحدة متصلة (`Continuous, unbroken ... No scene cuts. No dialogue. No overlaid text. No background music.`), "
        "إضاءة وعدسة وثائقية 35mm واقعية تناسب ثقافة وبيئة المؤسسة."
    )
    prompt = f"بيانات المؤسسة/البراند الجديد:\n{json.dumps(brand_profile, ensure_ascii=False, indent=2)}"
    return client.generate_structured_json(
        prompt=prompt,
        system_instruction=system,
        schema=ONBOARDING_PACK_SCHEMA,
        model="gemini-3.5-flash-lite",
        temperature=0.3,
    )
