# Multi-Brand AI Video Automation Studio — التوثيق التقني والهندسي الشامل

منصة سطح مكتب محلية (Windows / Linux / macOS) مفتوحة ومعدّة للعمل بنموذج **BYOK (Bring Your Own Keys)** بدون أي تكاليف خوادم على المطوّر، لتحويل **نص السكريبت فقط** إلى فيديو قصير متكامل (`1080×1920 @ 30fps`) + مشروع **Adobe Premiere Pro 2025 XML** قابل للتعديل اليدوي، مع دعم كامل لتعدد العلامات التجارية والمؤسسات (**Multi-Brand**).

---

## 1. المعمارية العامة للـ Pipeline (End-to-End Architecture)

```mermaid
flowchart TD
    UI["Windows Desktop GUI (gui/server.py + index.html) / CLI"] --> IN["Input: script_text + Brand Profile + Voice"]
    IN --> S1["Stage 1: Strict Compiler LLM (gemini-3.5-flash-lite + Auto-Repair QA Guard)"]
    S1 --> S2["Stage 2: Voiceover TTS (fish-audio/s3-pro:free + Locked input_references) OR Manual Skip"]
    S2 --> S3["Stage 3: Word-Level Alignment (gemini-transcribe-1 -> 04_captions_synced.srt)"]
    S3 --> S4["Stage 4: Editorial Router (gemini-decision-2) + Creative Director Agent (gemini-helium)"]
    S4 --> S5["Stage 5: Hybrid Media Retrieval (gemini-embedding-2 Local Index + Real-Media Waterfall)"]
    S5 --> S6["Stage 6: 4-Stem Broadcast Audio Mastering (FFmpeg EBU R128 loudnorm)"]
    S6 --> S7A["Stage 7A: Remotion 4 Render (final_video.mp4 + <3MB preview_qa.mp4)"]
    S6 --> S7B["Stage 7B: Premiere Pro 2025 FCP7 XML (05_rough_cut_premiere.xml)"]
```

---

## 2. هيكل المشروع ووظيفة كل ملف

```text
video-automation/
├── launch_windows.bat               # مشغّل سطح المكتب على ويندوز (Chrome/Edge --app)
├── run_pipeline.py                  # نقطة تشغيل الـ CLI (Stages 1–3 + Premiere XML)
├── gui/
│   ├── server.py                    # خادم محلي Zero-Dependency (HTTP + REST APIs)
│   └── index.html                   # الواجهة الرسومية العربية (Video Studio / Brand Onboarding / BYOK)
├── src/pipeline/
│   ├── env_loader.py                # قراءة .env بدون مكتبات خارجية
│   ├── gemini_client.py             # عميل Gemini (تدوير مفتاحين + 3x Backoff + Nemotron VL Fallback)
│   ├── prompts.py                   # هندسة البرومبت الصارم (Compiler Prompt + Repair Prompt)
│   ├── schemas.py                   # مخطط JSON Schema الصارم للتقطيع والتدقيق
│   ├── qa_validators.py             # حارس التحقق الحتمي (Verbatim Diff + Diacritic Density)
│   ├── tts_openrouter.py            # عميل OpenRouter TTS (Fish Audio S3 Pro + input_references)
│   ├── timing_and_srt.py            # محاذاة الكلمات العربية + توليد ملفات SRT
│   ├── premiere_xml.py              # مولّد Premiere Pro 2025 FCP7 XML (xmeml v4)
│   ├── media_sources.py             # محرك البحث متعدد المصادر (Wikimedia/Openverse/Pixabay/Unsplash)
│   ├── visual_judge.py              # التحكيم البصري بالصور عبر Gemini Vision + Nemotron VL
│   ├── photo_library_builder.py     # مجمّع الصور المفلترة بـ gemini-decision-2 (منع الوجوه الأجنبية)
│   ├── organize_videos.py           # فرز وإزالة التكرار لفيديوهات Google Flow / Omni 1.2 Flash
│   ├── media_index.py               # الفهرس الدلالي متعدد الوسائط بـ gemini-embedding-2 (768-dim)
│   ├── audio_library.py             # بناء مكتبة BGM/SFX من Freesound API
│   ├── audio_mastering.py           # هندسة الصوت الاحترافية EBU R128 (4 مسارات)
│   ├── creative_agent.py            # المخرج الإبداعي (Remotion Choreography + Brand Onboarding Pack)
│   ├── brand_director.py            # المنسّق الشامل (Decision 2 -> Creative Agent -> Embedding -> Audio -> Remotion)
│   └── brand_manager.py             # إدارة تعدد البراندات + تحويل الصوتيات (M4A->MP3) + شفافية الشعار
├── remotion-studio/                 # محرك الرندر Remotion 4 (6 Layouts ديناميكية + Cairo/Tajawal + 4-Stem Audio)
├── brands/                          # مجلدات معزولة لكل مؤسسة/براند (brand_profile.json + media + voices)
├── assets_library/                  # المكتبة المشتركة (brand/ + audio/ + media/ + omni_prompts/)
├── scripts/google_flow/             # سكربتا Console JS لتوليد 50+50 فيديو على Google Flow (MAX_IN_FLIGHT=5)
├── config/                          # pipeline_config.json + pronunciation_glossary.json
├── voices/                          # الأصوات المرجعية المثبّتة (golden_egyptian_male.mp3 + .txt)
├── runs/                            # مخرجات كل مشروع (Idempotent state.json)
└── docs/                            # التحليل الاستراتيجي والملفات المرجعية
```

---

## 3. التفصيل الهندسي لكل مرحلة ومعالجة

### المرحلة 1: التقطيع الصارم وهندسة البرومبت (`prompts.py` + `qa_validators.py`)
- **النموذج:** `gemini-3.5-flash-lite` (درجة حرارة `0.1` لضمان الحتمية).
- **هندسة البرومبت (4 قواعد صارمة):**
  1. **100% Verbatim Invariant:** مجموع `narration_text` و`caption_chunks` يجب أن يطابق السكريبت الأصلي كلمةً بكلمة وحرفاً بحرف (صفر حذف، صفر إضافة، صفر تبديل).
  2. **التشكيل الجراحي (C1 Standard):** يُمنع التشكيل الفصيح الكثيف وحركات الإعراب على العامية المصرية (لأن تجارب العزل أثبتت أن التشكيل الزائد يفسد اللهجة المصرية في Fish Audio S3 Pro). يُشكَّل فقط أسماء الأعلام بالقاموس (`pronunciation_glossary.json`) والكلمات القابلة للّبس مثل `القُريّب` و`البَيّاعين`.
  3. **استعلامات البحث متعددة المستويات:** `exact_ar`, `exact_en`, `broll_en`, `broad_fallback_en`.
  4. **منع الهلوسة:** استخراج كل الكيانات والأرقام والادعاءات في `01_grounding_report.md` (HITL Gate #1).
- **حارس الجودة الحتمي (`qa_validators.py`):**
  - يفحص المخرج بـ `difflib` ويقيس **كثافة التشكيل (`max_diacritic_density <= 14%`)** وخلو النص من أي وسوم غريبة.
  - عند أي مخالفة، يُرسل `build_repair_prompt` تلقائياً (حتى محاولتين) بالـ diff الدقيق لإصلاحه قبل الانتقال للصوت.

### المرحلة 2: التعليق الصوتي المثبّت وتحييد الصيغ (`tts_openrouter.py` + `brand_manager.py`)
- **الحل العلمي لمشكلة العشوائية:** نموذج `fish-audio/s3-pro:free` يختار متحدثاً عشوائياً إذا لم يُمرّر مرجع صوتي. تم حلها بتمرير **`input_references`** (ملف الصوت المرجعي بصيغة base64 + نصه المنطوق) مما أعطى ثباتاً بنسبة `>99.9%` عبر التشغيلات.
- **قابلية التخطي (Manual Mode):** يقبل `--tts skip` للعمل بصوت بشري/خارجي يوضع في `voiceover/`.
- **تحييد الصيغ في الواجهة الرسومية:** أي صوت يُرفع (`M4A`, `WAV`, `OGG`, `FLAC`, `AAC`) يُحوّل تلقائياً بـ FFmpeg إلى `MP3` (`48 kHz` / `-14 LUFS`) مع إشعار فوري للمستخدم في الواجهة.

### المرحلة 3: المزامنة الزمنية على مستوى الكلمة (`timing_and_srt.py`)
- يستدعي **`gemini-transcribe-1`** (`v1beta`, حصة مجانية `600 RPD` بالمفتاحين) مع تمرير `custom_vocabulary` بأسماء الأعلام من السكريبت لاستخراج `word_info` بدقة المللي ثانية وتوليد `04_captions_synced.srt` وربط بداية ونهاية كل مشهد بالثانية الدقيقة.

### المرحلة 4: التوجيه التحريري والمخرج الإبداعي (`brand_director.py` + `creative_agent.py`)
- **التصنيف التحريري (`gemini-decision-2` — `20,000 RPD`):** يصنف السكريبت باحتمالات معايرة (`choice` / `noul`) إلى إحدى ركائز البراند ويحدد مود الموسيقى وصرامة التدقيق.
- **المخرج الإبداعي (`gemini-helium` مع Fallback إلى `flash-lite` / `nemotron-3.5-super-vl:free`):** يصمم لكل مشهد على حدة:
  - **قالب Remotion المناسب (`layout`):** `full_bleed_cinematic` | `kinetic_stat_card` | `quote_spotlight` | `lower_third_news` | `cta_offer_card` | `brand_outro`.
  - **الانتقال (`transition`):** `film_burn` | `crossfade` | `zoom_punch` | `slide_rtl`.
  - **التدرج اللوني (`color_grade`):** `warm_golden` | `neutral_news` | `cool_corporate` | `vintage_sepia`.
  - **البطاقات البارزة (`callout_headline` / `callout_subtext`)** للأرقام والعناوين وأرقام التواصل.

### المرحلة 5: المكتبة الهجينة والاسترجاع الدلالي (`media_index.py` + `photo_library_builder.py`)
- **فلترة الصور (`gemini-decision-2`):** رفض تلقائي لأي صورة تحتوي على وجوه أجنبية (`p_foreign_faces > 0.25`) أو معالم غير مصرية (`p_foreign_elements > 0.30`) أو علامات مائية (`p_watermark > 0.25`).
- **الفهرسة الدلالية (`gemini-embedding-2` — `2,000 RPD`):** متجهات `768-dim` موحدة للصور والفيديوهات داخل `media_index.json` مع **قاعدة الإيقاع البصري** (تناوب تلقائي بين فيديوهات B-Roll المتحركة والصور الثابتة بـ Ken Burns).

### المرحلة 6: هندسة الصوتيات ذات الـ 4 مسارات (`audio_mastering.py` + `ArabicReel.tsx`)
تتم معالجة كل مسار صوتي بـ **EBU R128 `loudnorm` (`48 kHz` Stereo)** قبل الرندر لضمان ثبات الشدة بين المصادر المختلفة:
1. **Voiceover:** `-14 LUFS` (`TP -1.5 dB`) — في المقدمة (`volume = 1.0`).
2. **BGM:** `-16 LUFS` (`TP -2.0 dB`) — غلاف ديناميكي من 4 مراحل: دخول Hook (`0.17`) ← خفض تحت الصوت (`0.11`) ← تصاعد Outro (`0.32`) ← **تلاشٍ سريع (Quadratic Fade-Out) في آخر `0.9s`**.
3. **Video Ambient Audio:** يُستخلص تلقائياً من فيديوهات B-Roll ويُوحّد عند `-26 LUFS` مع **`0.30s` Fade-In/Out** عند كل قطعة ويُكتم قبل الـ Outro.
4. **SFX:** `-18 LUFS` — يعمل عند القطعات (`0.19`) ويُكتم قبل التلاشي النهائي.

### المرحلة 7: مقاومة الأعطال وتوزيع الحصص (`gemini_client.py`)
- **تدوير مستمر (Round-Robin)** بين `GEMINI_API_KEY` و`GEMINI_API_KEY_2` (+ أي مفاتيح إضافية).
- **3 محاولات بـ Exponential Backoff لكل مفتاح** قبل التبديل للمفتاح التالي ثم النموذج البديل ثم **OpenRouter `nvidia/nemotron-3.5-super-vl:free`**.
- **Idempotency (`state.json`):** لا يُعاد استدعاء LLM أو Transcribe عند إعادة التشغيل إذا لم يتغير المدخل.

---

## 4. تعليمات التشغيل الكاملة (Windows & Linux)

### المتطلبات الأساسية (للنظامين)
- **Python 3.10+**
- **Node.js 20+** و**npm** (لتشغيل محرك الرندر Remotion 4)
- انسخ ملف `.env.example` إلى `.env` وأضف مفاتيحك الخاصة (أو أدخلها مباشرةً من تبويب **مفاتيح API** داخل الواجهة الرسومية).

---

### أ) التشغيل على Windows (الواجهة الرسومية أو سطر الأوامر)
1. **التجهيز لمرة واحدة (لتحميل Remotion + `ffmpeg.exe` الخاص بويندوز):**
   ```cmd
   cd remotion-studio
   npm install
   cd ..
   ```
   *(ملاحظة: تنفيذ `npm install` على ويندوز يثبّت `@remotion/compositor-win32-x64-msvc` الذي يتضمن `ffmpeg.exe` الأصلي لويندوز — وبالتالي يعمل تحويل `M4A/WAV -> MP3` وتوحيد الصوت `EBU R128` ورندر Remotion تلقائياً بدون تثبيت أي برامج إضافية على النظام).*
2. **تشغيل الواجهة الرسومية (كتطبيق سطح مكتب):**
   - انقر مرتين على **`launch_windows.bat`** (سيفتح خادم الاستوديو المحلي وتظهر النافذة مباشرةً عبر Edge/Chrome في وضع تطبيق مستقل `http://127.0.0.1:8765`).
   - أو من `Command Prompt / PowerShell`:
     ```cmd
     python gui\server.py
     ```
     ثم افتح المتصفح على `http://127.0.0.1:8765`.

---

### ب) التشغيل على Linux (الواجهة الرسومية أو سطر الأوامر)
1. **التجهيز لمرة واحدة:**
   ```bash
   cd remotion-studio
   npm install
   cd ..
   ```
   *(على خوادم Linux بدون واجهة، إذا احتاج Chromium الخاص بـ Remotion مكتبات مشتركة مثل `libnspr4.so` وكانت محفوظة محلياً داخل `remotion-studio/.libs/usr/lib/x86_64-linux-gnu`، يُمرّر `LD_LIBRARY_PATH` تلقائياً بواسطة `gui/server.py`).*
2. **تشغيل الواجهة الرسومية:**
   ```bash
   python3 gui/server.py
   ```
   ثم افتح `http://127.0.0.1:8765` في المتصفح.

---

### ج) التشغيل عبر سطر الأوامر (CLI — Windows & Linux)
```bash
# 1. التقطيع + الصوت المثبّت + المزامنة + Premiere XML
python3 run_pipeline.py --script samples/friday_market_script.txt --project my_video --tts fish-s3-free

# 2. المخرج الإبداعي (Decision 2 + Creative Agent + Embedding 2 + هندسة الصوت 4-Stem)
python3 src/pipeline/brand_director.py my_video

# 3. رندر الفيديو النهائي 1080x1920 (على Windows استخدم npx.cmd إن لزم)
cd remotion-studio
npx remotion render src/index.ts ArabicReel ../runs/my_video/final_video.mp4 --codec=h264 --crf=22
```

### د) سياسة تثبيت الحزم (Environment Hygiene)
يعمل المشروع بالكامل على **Python 3.10+ stdlib** و**Node.js (داخل `remotion-studio/node_modules`)** دون أي تثبيتات على مستوى النظام. عند إضافة حزم Python مستقبلاً (مثل `pydantic-ai` أو `langgraph`) يُستخدم حصرياً `uv venv` و`uv pip install`.
