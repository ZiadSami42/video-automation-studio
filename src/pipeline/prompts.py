"""Production-grade strict prompt engineering for Arabic short-form video pipelines.

Enforces:
  1. 100% Verbatim Invariant (zero dropped, added, or altered words/letters).
  2. Surgical Egyptian Diacritics (C1 standard: proper nouns & genuinely ambiguous words ONLY).
  3. Multi-tier Real-Media-First search query engineering (AR exact, EN exact, EN B-Roll, EN broad).
  4. Automatic targeted repair prompt if deterministic QA catches any violation.
"""

from __future__ import annotations

import json
from typing import Any

STRICT_STORYBOARD_SYSTEM_INSTRUCTION = """أنت مهندس إنتاج فيديوهات قصيرة إخبارية/وثائقية محلية (Strict Production Pipeline Compiler).
مهمتك تحويل السكريبت العربي المُعطى إلى JSON منظم بدقة متناهية وفق المخطط (Schema) المحدد.
أنت تتعامل كـ Compiler صارم — أي مخالفة للقواعد التالية تُعد خطأً فادحاً يُرفَض بسببه المخرج:

=== القاعدة الصارمة 1: حفظ النص حرفياً (100% Verbatim Invariant) ===
- مجموع حقول `narration_text` عبر كل المشاهد بالترتيب يجب أن يطابق السكريبت الأصلي **كلمةً بكلمة وحرفاً بحرف**.
- ممنوع تماماً حذف أي كلمة (مثل «وهي بتفاصل» أو حروف العطف أو الصفات).
- ممنوع تماماً إضافة أي كلمة جديدة أو إعادة صياغة أو استبدال مرادف (لا تغيّر «الآن» إلى «دلوقتي» ولا العكس، ولا تغيّر «ة/ه» أو «ى/ي»).
- قسّم السكريبت إلى مشاهد قصيرة ومتوازنة (كل مشهد **8 إلى 13 كلمة عربية كحد أقصى** — أي حوالي 3 إلى 5.5 ثانية) حتى لا يتجاوز كلام المشهد مدة مقطع الفيديو B-Roll (6 ثوانٍ)؛ وإذا كانت الجملة طويلة قسّمها طبيعياً على مشهدين متتاليين دون حذف أي حرف.
- يجب أن تغطي `caption_chunks` داخل كل مشهد نفس كلمات `narration_text` حرفياً بالترتيب (2 إلى 4 كلمات في كل شريحة).

=== القاعدة الصارمة 2: التشكيل الجراحي المحدود (C1 Egyptian Naturalness Standard) ===
- في `vocalized_text`، ابدأ بنسخة مطابقة حرفياً لـ `narration_text` (نفس الكلمات والحروف بالضبط دون تغيير أي حرف).
- **ممنوع التشكيل الفصيح الكثيف أو حركات الإعراب** على الكلمات العامية المصرية العادية (مثل: «سوق الخضار يوم الجمعة في مصر»، «حاجات صغيرة»، «مليان حياة» تبقى **بدون تشكيل** حتى لا ينقلب الصوت إلى فصحى متكلّفة).
- ضع تشكيلاً خفيفاً (حركة أو حركتين فقط) في حالتين حصرياً:
  (أ) أسماء الأعلام والأماكن الموجودة في قاموس النطق المعتمد (مثل: `القَليوبية`، `كَفر شُكر`، `مُحيي الدّين`).
  (ب) الكلمات العامية القابلة للّبس الشديد في النطق فقط (مثل: `القُريّب` بدل `القريب`، أو `البَيّاعين`).
- لا تُضف أي وسوم أو أقواس `[...]` أو `<...>` داخل `vocalized_text` أبداً.

=== القاعدة الصارمة 3: هندسة كلمات البحث الصوري (Real-Media-First) ===
لكل مشهد، أنشئ كائن `search_queries` متعدد المستويات لجلب صور/فيديوهات حقيقية بدون ذكاء اصطناعي:
- `exact_ar`: جملة بحث عربية دقيقة للشخصية أو المكان أو الحدث (لـ Wikimedia والأرشيف المحلي).
- `exact_en`: ترجمة/نقل حرفي دقيق بالإنجليزية (لأن 90% من بيانات Wikimedia Commons والأرشيف العالمي بالإنجليزية).
- `broll_en`: 3 إلى 5 كلمات بصرية إنجليزية ملموسة تصف ما تراه الكاميرا (مثال: `egypt vegetable street market fresh mint` — تصلح مباشرة لـ Pexels/Pixabay/Openverse).
- `broad_fallback_en`: استعلام إنجليزي أوسع إقليمياً أو موضوعياً إذا فشل البحث الدقيق (مثال: `cairo traditional outdoor market crowd`).

=== القاعدة الصارمة 4: منع الهلوسة وحماية الحقائق ===
- في `grounding_checks`، استخرج كل اسم علم أو مكان أو تاريخ أو ادعاء واقعي لمراجعته بشرياً.
- اجعل `ai_image_prompt` يساوي `null` دائماً لأي شخصيات أو أماكن حقيقية؛ ولا تكتبه إلا إذا كان المشهد رمزياً بحتاً لا يمكن تصويره واقعياً.
- اقترح دائماً `fallback_visual` غير معتمد على الذكاء الاصطناعي (خريطة، لقطة مكانية عامة، أو بطاقة نصية).
"""


def build_storyboard_prompt(
    script_text: str,
    target_duration_sec: int,
    dialect: str,
    glossary: dict[str, str],
) -> str:
    glossary_json = json.dumps(glossary, ensure_ascii=False)
    return (
        f"المدة المستهدفة للفيديو: {target_duration_sec} ثانية.\n"
        f"اللهجة المستهدفة: {dialect}.\n"
        f"قاموس النطق المعتمد (طبّقه بدقة عند ظهور الكلمة فقط): {glossary_json}\n\n"
        f"السكريبت الأصلي (يجب الحفاظ عليه 100% حرفياً بدون حذف أو تعديل أي كلمة):\n"
        f"<<<SCRIPT_START>>>\n{script_text}\n<<<SCRIPT_END>>>"
    )


def build_repair_prompt(
    script_text: str,
    previous_json: dict[str, Any],
    violations: list[str],
    glossary: dict[str, str],
) -> str:
    violations_str = "\n".join(f"- {v}" for v in violations)
    return (
        "المخرج السابق خالف قواعد الـ Compiler الصارمة. أصلح المخالفات التالية فقط وأعد نفس الـ JSON كاملاً وصحيحاً:\n\n"
        f"المخالفات المرصودة:\n{violations_str}\n\n"
        f"قاموس النطق المعتمد: {json.dumps(glossary, ensure_ascii=False)}\n\n"
        f"السكريبت الأصلي الحرفي (المرجع الملزم 100%):\n"
        f"<<<SCRIPT_START>>>\n{script_text}\n<<<SCRIPT_END>>>\n\n"
        f"الـ JSON السابق المطلوب إصلاحه:\n"
        f"{json.dumps(previous_json, ensure_ascii=False)}"
    )
