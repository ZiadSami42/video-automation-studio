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


BRAND_LAYOUT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": [
        "frame_enabled",
        "frame_color",
        "frame_radius_px",
        "frame_thickness_px",
        "logo_position",
        "logo_width_px",
        "social_bar_position",
        "social_bar_inside_frame",
        "social_bar_height_px",
        "social_bar_bg",
        "social_bar_border_color",
        "social_bar_text_color",
        "social_bar_show_website_stack",
        "caption_vertical_position",
        "caption_style",
        "outro_theme",
        "summary_ar",
    ],
    "properties": {
        "frame_enabled": {"type": "boolean"},
        "frame_color": {"type": "string", "description": "Valid CSS hex or rgba color (e.g. #ffffff or rgba(255,255,255,0.92))."},
        "frame_radius_px": {"type": "integer", "minimum": 0, "maximum": 72},
        "frame_thickness_px": {"type": "integer", "minimum": 2, "maximum": 12},
        "logo_position": {
            "type": "string",
            "enum": ["top-right", "top-left", "top-center", "bottom-right", "bottom-left", "hidden"],
        },
        "logo_width_px": {"type": "integer", "minimum": 160, "maximum": 380},
        "social_bar_position": {"type": "string", "enum": ["bottom", "top", "hidden"]},
        "social_bar_inside_frame": {
            "type": "boolean",
            "description": "True if the outer frame wraps around the social bar; false if social bar sits outside below/above the frame.",
        },
        "social_bar_height_px": {
            "type": "integer",
            "minimum": 74,
            "maximum": 130,
            "description": "Height of social capsule bar in px on 1080x1920 canvas (recommended 96-112 when website is stacked under handle).",
        },
        "social_bar_bg": {"type": "string", "description": "CSS color for bar background (e.g. rgba(10,14,22,0.72) or #111827)."},
        "social_bar_border_color": {"type": "string", "description": "CSS color for bar border (e.g. #ffffff or rgba(255,255,255,0.85))."},
        "social_bar_text_color": {"type": "string", "description": "High-contrast CSS hex text color (#ffffff on dark bg, #0f172a on light bg)."},
        "social_bar_show_website_stack": {
            "type": "boolean",
            "description": "True to stack handle (top) and website (bottom) in the center of the social bar.",
        },
        "caption_vertical_position": {"type": "string", "enum": ["bottom", "lower-third", "center", "top"]},
        "caption_style": {
            "type": "string",
            "enum": ["dark_pill", "accent_pill", "minimal_shadow", "broadcast_bar"],
        },
        "outro_theme": {"type": "string", "enum": ["light", "dark"]},
        "summary_ar": {"type": "string", "description": "1-2 sentence Arabic summary confirming all compiled visual choices."},
    },
}

BRAND_LAYOUT_COMPILER_SYSTEM = """أنت مهندس تصميم واجهات فيديو وبث تلفزيوني (Senior Broadcast Motion UI Architect) تعمل على إطار عمودي 1080×1920 (Reels/Shorts) في Remotion 4.

مهمتك: تحويل الوصف البشري الذي يكتبه المستخدم (بالعربية أو الإنجليزية، سواء كان دقيقاً أو عاماً) إلى مواصفات تصميم JSON احترافية ومتناسقة بصرياً تُثبّت كـ Preset لهذا البراند.

=== القواعد البصرية الإلزامية (Design System Guardrails) ===
1. **قاعدة التباين الصارمة (WCAG AA >= 4.5:1):**
   - ممنوع تماماً أن يتطابق لون النص `social_bar_text_color` مع لون خلفية الشريط `social_bar_bg`!
   - إذا كانت خلفية الشريط داكنة أو نصف شفافة داكنة (`rgba(10,14,22,0.72)` أو `#000000` أو `#1d3557`) ← اجعل `social_bar_text_color = "#ffffff"`.
   - إذا كانت خلفية الشريط فاتحة (`#ffffff` أو `#f6c957`) ← اجعل `social_bar_text_color = "#0f172a"`.
2. **المقاسات الواقعية على شاشة 1080×1920 (لا تصغّر العناصر أبداً):**
   - `logo_width_px`: الحجم المريح بين `240` و`340` بكسل (مثلاً `320` للشعار البارز أعلى اليسار أو اليمين).
   - `social_bar_height_px`: لا يقل عن `84` بكسل لسطر واحد، و`104–114` بكسل عند تفعيل `social_bar_show_website_stack: true` (لإظهار اسم الحساب وفوقه/تحته الموقع الإلكتروني بوضوح).
3. **احتواء الإطار الخارجي (`social_bar_inside_frame`):**
   - إذا وصف المستخدم أن شريط التواصل يقع «داخل» الإطار الأبيض الخارجي في أسفله ← اجعل `social_bar_inside_frame: true` و`frame_radius_px: 52`.
   - إذا أراد الشريط منفصلاً خارج الإطار ← اجعل `social_bar_inside_frame: false`.
4. **عدم اختراع تغييرات لم يطلبها المستخدم:**
   - أي عنصر لم يذكره المستخدم، احتفظ له بقيمة احترافية متزنة ومتناسقة مع باقي الوصف ولون البراند."""


def _parse_rgb_from_css(color: str) -> tuple[int, int, int] | None:
    import re
    s = (color or "").strip()
    m_hex = re.fullmatch(r"#([0-9a-fA-F]{6})", s)
    if m_hex:
        h = m_hex.group(1)
        return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    m_rgb = re.search(r"rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)", s)
    if m_rgb:
        return int(m_rgb.group(1)), int(m_rgb.group(2)), int(m_rgb.group(3))
    return None


def _enforce_layout_contrast_and_bounds(spec: dict[str, Any]) -> dict[str, Any]:
    """Deterministic safety net: prevents invisible text or tiny unreadable bars regardless of LLM output."""
    spec["logo_width_px"] = max(180, min(380, int(spec.get("logo_width_px") or 260)))
    min_bar_h = 100 if spec.get("social_bar_show_website_stack") else 80
    spec["social_bar_height_px"] = max(min_bar_h, min(130, int(spec.get("social_bar_height_px") or 96)))
    spec["frame_radius_px"] = max(0, min(72, int(spec.get("frame_radius_px") or 46)))
    spec["frame_thickness_px"] = max(2, min(12, int(spec.get("frame_thickness_px") or 4)))

    bg_rgb = _parse_rgb_from_css(spec.get("social_bar_bg", ""))
    txt_rgb = _parse_rgb_from_css(spec.get("social_bar_text_color", ""))
    if bg_rgb:
        bg_lum = (bg_rgb[0] * 299 + bg_rgb[1] * 587 + bg_rgb[2] * 114) / 1000.0
        txt_lum = (txt_rgb[0] * 299 + txt_rgb[1] * 587 + txt_rgb[2] * 114) / 1000.0 if txt_rgb else bg_lum
        if abs(bg_lum - txt_lum) < 110:
            spec["social_bar_text_color"] = "#ffffff" if bg_lum < 140 else "#0f172a"
    else:
        spec["social_bar_bg"] = "rgba(10, 14, 22, 0.78)"
        spec["social_bar_text_color"] = "#ffffff"
    return spec


DEFAULT_BRAND_LAYOUT: dict[str, Any] = {
    "frame_enabled": True,
    "frame_color": "rgba(255,255,255,0.88)",
    "frame_radius_px": 46,
    "frame_thickness_px": 5,
    "logo_position": "top-right",
    "logo_width_px": 245,
    "social_bar_position": "bottom",
    "social_bar_inside_frame": False,
    "social_bar_height_px": 84,
    "social_bar_bg": "rgba(12,16,24,0.86)",
    "social_bar_border_color": "rgba(255,255,255,0.28)",
    "social_bar_text_color": "#ffffff",
    "social_bar_show_website_stack": False,
    "caption_vertical_position": "bottom",
    "caption_style": "dark_pill",
    "outro_theme": "light",
    "summary_ar": "التصميم الافتراضي القياسي (إطار أبيض + شعار أعلى اليمين + شريط تواصل سفلي)",
}


def compile_brand_layout_spec(
    client: GeminiClient,
    brand_profile: dict[str, Any],
    description_text: str,
) -> tuple[dict[str, Any], str]:
    """Compile a user's plain-Arabic/English layout description into a contrast-safe Remotion BrandLayoutSpec."""
    prompt = (
        f"البراند: {brand_profile.get('brand_name', '')} | اللون المميز: {brand_profile.get('accent_color', '#f6c957')}\n"
        f"الحساب: {brand_profile.get('handle', '')} | الموقع: {brand_profile.get('website', '')} | الهاتف: {brand_profile.get('phone', '')}\n\n"
        f"وصف المستخدم المطلوب تحويله لتصميم ثابت:\n\"\"\"\n{description_text}\n\"\"\""
    )
    spec, model_used = client.generate_structured_json(
        prompt=prompt,
        system_instruction=BRAND_LAYOUT_COMPILER_SYSTEM,
        schema=BRAND_LAYOUT_SCHEMA,
        model="gemini-3.5-flash-lite",
        temperature=0.1,
    )
    return _enforce_layout_contrast_and_bounds(spec), model_used
