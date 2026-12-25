/**
 * Google Flow Batch Generator — Part 1 (First 5 per Category) (50 Videos = 900 Credits @ 18/video)
 * Usage:
 *   1. Open Google Flow project page & verify settings: Portrait 9:16 | 720p | 6s.
 *   2. Open DevTools Console (F12 -> Console), paste this entire script, press Enter.
 *   3. Emergency stop anytime:  window.__FLOW_STOP__ = true
 *   4. Reset saved progress:    localStorage.removeItem("flow_batch_part1_done")
 */
(async () => {
  const MAX_IN_FLIGHT = 5;
  const POLL_INTERVAL_MS = 4500;
  const MIN_SUBMIT_GAP_MS = 5500;
  const MAX_SUBMIT_GAP_MS = 8500;
  const STORAGE_KEY = "flow_batch_part1_done";

  const PROMPTS = [
  {
    "id": "omni_001_old_map_magnifying_glass",
    "title_ar": "خريطة قديمة لمصر والدلتا تحت عدسة مكبرة",
    "prompt": "Continuous, unbroken close-up overhead shot slowly gliding across an aged, yellowed paper map of the Nile Delta laid on a wooden library desk, warm sunlit dust motes floating in the air, a brass magnifying glass resting near the edge, subtle natural paper grain. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Quiet library room tone, faint rustle of aged paper."
  },
  {
    "id": "omni_002_archival_folders_hands",
    "title_ar": "تقليب ملفات ووثائق تاريخية في أرشيف",
    "prompt": "Continuous, unbroken over-the-shoulder documentary shot of careful hands gently opening a vintage cloth-bound archival dossier on a worn oak table, warm afternoon window light illuminating faded Arabic calligraphy documents and black-and-white photo corners. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Soft paper page turn, subtle quiet archive ambience."
  },
  {
    "id": "omni_003_vintage_egyptian_villa",
    "title_ar": "واجهة قصر أو فيلا تاريخية قديمة في القليوبية",
    "prompt": "Continuous, unbroken slow push-in shot of an authentic early-20th-century Egyptian brick-and-limestone heritage villa with tall wooden shutters, weathered ornate balconies, and bougainvillea vines swaying in a light breeze under warm late-afternoon sunlight. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Gentle breeze through leaves, distant birds chirping."
  },
  {
    "id": "omni_004_historic_textile_factory",
    "title_ar": "مبنى مصنع تاريخي عريق (شبرا الخيمة / الدلتا)",
    "prompt": "Continuous, unbroken wide-to-medium tracking shot of an authentic mid-century Egyptian red-brick industrial factory facade with tall sawtooth roof windows and brick smokestack silhouetted against golden morning sky, slight atmospheric haze. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Distant faint city morning hum, soft wind."
  },
  {
    "id": "omni_005_vintage_cinema_projector",
    "title_ar": "جهاز عرض سينمائي كلاسيكي وشريط فيلم 35 مم",
    "prompt": "Continuous, unbroken macro tracking shot of a classic vintage 35mm cinema film projector running smoothly in a dimly lit projection booth, spinning metal reels, a warm flickering beam of light cutting through fine dust particles. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Rhythmic mechanical clicking of a classic film projector."
  },
  {
    "id": "omni_011_benha_nile_corniche_sunset",
    "title_ar": "كورنيش النيل في بنها وقت الغروب",
    "prompt": "Continuous, unbroken smooth handheld tracking shot along a scenic Egyptian Nile River corniche at sunset, gentle ripples reflecting amber and gold sky, palm trees lining the stone walkway, families strolling naturally in the distance. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Gentle Nile water lapping against stone embankment, distant evening breeze."
  },
  {
    "id": "omni_012_qanater_barrages_arches",
    "title_ar": "قناطر القناطر الخيرية والحدائق الخضراء",
    "prompt": "Continuous, unbroken wide cinematic pan across classic historic brick-and-stone Nile barrage arches with calm river water flowing beneath and lush green riverside gardens and towering shade trees on the banks in warm daylight. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Steady calm flow of river water, birds singing in trees."
  },
  {
    "id": "omni_013_nile_felucca_calm_water",
    "title_ar": "مركب شراعي (فلوكة) هادئ في النيل",
    "prompt": "Continuous, unbroken medium telephoto shot of a traditional wooden Egyptian felucca boat drifting slowly across shimmering Nile water during golden hour, soft reeds along the foreground riverbank, warm atmospheric light. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Soft water ripples, gentle sail rustling in the breeze."
  },
  {
    "id": "omni_014_kafr_shukr_village_road",
    "title_ar": "طريق ريفي مشجر في قرى كفر شكر والقليوبية",
    "prompt": "Continuous, unbroken slow forward tracking shot down a peaceful tree-lined Egyptian Nile Delta village road bordered by lush green clover fields and brick rural homes under crisp morning sunlight. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Morning rural breeze, distant birds and faint countryside sounds."
  },
  {
    "id": "omni_015_shubra_urban_evening_traffic",
    "title_ar": "حركة شارع رئيسي حيوي في شبرا الخيمة مساءً",
    "prompt": "Continuous, unbroken slightly elevated documentary shot of a bustling Egyptian urban avenue at dusk, warm streetlamps glowing, steady flow of cars and pedestrians along illuminated shopfronts, authentic lived-in city rhythm. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Natural urban traffic hum, soft city evening ambience."
  },
  {
    "id": "omni_021_friday_vegetable_market_wide",
    "title_ar": "سوق خضار مصري شعبي مزدحم يوم الجمعة",
    "prompt": "Continuous, unbroken eye-level documentary handheld shot moving gently along a vibrant traditional Egyptian open-air vegetable market in warm morning sunlight, wooden crates overflowing with red tomatoes, green peppers, and leafy herbs, local shoppers browsing naturally. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Lively natural Egyptian street market hubbub in background, footsteps."
  },
  {
    "id": "omni_022_fresh_mint_bundles_closeup",
    "title_ar": "حزم النعناع البلدي والخضرة الطازجة في السوق",
    "prompt": "Continuous, unbroken close-up shot of dew-kissed bundles of fresh green Egyptian baladi mint, parsley, and dill neatly arranged on a market stall, a vendor's weathered hands lightly misting them with cool water in golden sunlight. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Soft water spray sound, faint busy market murmur."
  },
  {
    "id": "omni_023_baladi_bread_bakery",
    "title_ar": "فرن عيش بلدي مصري طازج وبخار ساخن",
    "prompt": "Continuous, unbroken medium close-up inside a traditional Egyptian neighborhood bakery as golden puffed baladi flatbreads slide off a wooden paddle onto a woven rack, gentle steam rising in warm amber oven light. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Warm oven crackle, soft rustic bakery sounds."
  },
  {
    "id": "omni_024_traditional_ahwa_tea",
    "title_ar": "صب شاي مصري في كوباية زجاج على قهوة بلدي",
    "prompt": "Continuous, unbroken close-up shot at a traditional Egyptian street cafe (ahwa) showing amber-red hot tea being poured smoothly into a classic clear glass cup with a fresh mint leaf on a small metal tray, sunlit street bokeh behind. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Crisp sound of hot tea pouring into glass, soft clink of spoon."
  },
  {
    "id": "omni_025_street_fruit_stall_oranges",
    "title_ar": "بائع فاكهة وبرتقال بلدي في الشمس",
    "prompt": "Continuous, unbroken medium shot of a sunlit Egyptian fruit stall stacked neatly with bright navel oranges, pomegranates, and bananas under a striped canvas awning, warm dappled shadows shifting gently. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Soft rustle of canvas awning, gentle street ambience."
  },
  {
    "id": "omni_031_modern_benha_apartment_tower",
    "title_ar": "واجهة برج سكني حديث في بنها بضوء النهار",
    "prompt": "Continuous, unbroken slow upward architectural tilt revealing a sleek contemporary Egyptian residential apartment building with clean beige stone cladding, glass balconies, and landscaped entrance under a crisp blue sky. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Calm suburban breeze, faint distant city ambience."
  },
  {
    "id": "omni_032_architectural_blueprints_desk",
    "title_ar": "مخططات هندسية ومعمارية على مكتب استشاري",
    "prompt": "Continuous, unbroken overhead slow dolly shot across crisp architectural floor plans, a brushed metal scale ruler, material swatches of marble and wood, and a sleek pen on a sunlit modern studio desk. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Quiet modern office room tone, faint paper rustle."
  },
  {
    "id": "omni_033_engineers_site_inspection",
    "title_ar": "مهندسون بملابس السلامة يتابعون موقع إنشاءات",
    "prompt": "Continuous, unbroken medium tracking shot of two Egyptian civil engineers wearing white hardhats and high-visibility vests reviewing rolled blueprints while walking calmly beside a clean active concrete building structure in golden morning light. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Light wind, distant subtle construction ambience."
  },
  {
    "id": "omni_034_luxury_living_room_sunlight",
    "title_ar": "تصميم داخلي لشقة سكنية عصرية مشمسة",
    "prompt": "Continuous, unbroken smooth gimbal glide through a bright, newly finished modern Egyptian apartment living room with warm neutral furniture, floor-to-ceiling sheer curtains swaying softly, and porcelain tile reflections. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Peaceful quiet indoor room tone, soft curtain breeze."
  },
  {
    "id": "omni_035_modern_kitchen_interior",
    "title_ar": "مطبخ عصري بتشطيبات راقية وإضاءة دافئة",
    "prompt": "Continuous, unbroken slow lateral slider shot across a contemporary minimalist kitchen with marble countertops, warm under-cabinet LED lighting, and sleek matte cabinetry. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Clean quiet indoor studio ambience."
  },
  {
    "id": "omni_041_smartphone_local_directory",
    "title_ar": "استخدام هاتف ذكي للبحث عن نشاط محلي",
    "prompt": "Continuous, unbroken over-the-shoulder close-up of a person in a bright Egyptian cafe smoothly scrolling a clean business directory interface on a modern smartphone, shallow depth of field, warm natural daylight. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Soft cafe background ambience, subtle screen tap."
  },
  {
    "id": "omni_042_video_production_camera_rig",
    "title_ar": "كاميرا تصوير سينمائي داخل استوديو إنتاج",
    "prompt": "Continuous, unbroken slow slider shot across a professional cinema camera mounted on a tripod with studio softbox lights glowing in the background, subtle lens flare, sleek modern creative agency atmosphere. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Quiet production studio room tone."
  },
  {
    "id": "omni_043_video_editing_timeline_suite",
    "title_ar": "شاشة مونتاج وتعديل ألوان داخل مكتب إبداعي",
    "prompt": "Continuous, unbroken over-the-shoulder close-up of a video editor working smoothly on dual calibrated monitors displaying a clean color-grading and editing workspace in a moody, warmly lit creative studio. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Soft mechanical keyboard clicks, quiet studio ambience."
  },
  {
    "id": "omni_044_graphic_designer_tablet",
    "title_ar": "مصمم هوية بصرية يرسم على جهاز لوحي",
    "prompt": "Continuous, unbroken close-up shot of a designer's hand sketching clean geometric brand logo lines with a stylus on a digital drawing tablet at a neat wooden desk with color palettes beside it. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Subtle stylus glide on screen, calm studio room tone."
  },
  {
    "id": "omni_045_marketing_team_brainstorm",
    "title_ar": "اجتماع فريق تسويق ووضع خطة إعلامية",
    "prompt": "Continuous, unbroken slow tracking shot around a modern conference table where four young Egyptian marketing professionals review printed campaign moodboards, notebooks, and laptops in bright natural window light. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Soft low-volume office ambience, pen on paper."
  },
  {
    "id": "omni_051_nile_delta_green_fields",
    "title_ar": "حقول خضراء ممتدة في دلتا النيل وقت الفجر",
    "prompt": "Continuous, unbroken slow panoramic sweep over vast lush green Egyptian Nile Delta agricultural fields covered in light morning dew, golden sunrise rays breaking over distant date palms. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Crisp morning countryside breeze, birds chirping."
  },
  {
    "id": "omni_052_citrus_orchard_qalyubia",
    "title_ar": "بساتين الموالح والبرتقال في القليوبية",
    "prompt": "Continuous, unbroken slow walk-through shot between rows of sunlit Egyptian citrus trees heavy with bright ripe oranges, dappled green leaves swaying gently in a warm breeze. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Soft rustling citrus leaves, peaceful orchard birds."
  },
  {
    "id": "omni_053_irrigation_canal_golden_hour",
    "title_ar": "مياه الري المتدفقة في قناة زراعية",
    "prompt": "Continuous, unbroken low-angle close-up of clear irrigation water flowing gently along a rural Nile Delta earthen channel bordered by lush green crops in warm golden sunlight. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Soothing steady trickle and flow of irrigation water."
  },
  {
    "id": "omni_054_farmer_harvesting_produce",
    "title_ar": "مزارع مصري يجمع محصولاً طازجاً صباحاً",
    "prompt": "Continuous, unbroken candid medium documentary shot of an Egyptian farmer in traditional cotton galabeya carefully placing freshly picked green vegetables into a woven crate in early morning sunlight. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Soft rustling leaves, peaceful rural morning air."
  },
  {
    "id": "omni_055_modern_greenhouse_agriculture",
    "title_ar": "صوب زراعية حديثة وإنتاج زراعي متطور",
    "prompt": "Continuous, unbroken slow forward glide down the center aisle of a bright, clean modern agricultural greenhouse filled with neatly trellised green tomato and pepper plants in diffused daylight. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Quiet airy greenhouse ambience, faint breeze."
  },
  {
    "id": "omni_061_university_campus_walkway",
    "title_ar": "حرم جامعي مصري وطلاب يسيرون صباحاً",
    "prompt": "Continuous, unbroken wide tracking shot along a sunlit tree-lined Egyptian university campus walkway with modern faculty buildings in the background and university students carrying backpacks walking naturally. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Light pleasant campus breeze, soft distant student chatter."
  },
  {
    "id": "omni_062_students_library_studying",
    "title_ar": "طلاب يذاكرون بتركيز في مكتبة جامعية",
    "prompt": "Continuous, unbroken slow dolly shot inside a quiet, sunlit university library showing young Egyptian students reading textbooks and taking neat notes at long wooden study tables. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Quiet library ambience, soft page turning."
  },
  {
    "id": "omni_063_science_lab_microscope",
    "title_ar": "معمل علوم جامعي وأبحاث علمية",
    "prompt": "Continuous, unbroken close-up shot of a young Egyptian university researcher in a crisp white lab coat adjusting a precision microscope beside clean glass beakers in bright laboratory lighting. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Clean quiet laboratory room tone."
  },
  {
    "id": "omni_064_school_classroom_sunlight",
    "title_ar": "فصل دراسي منظم وطلاب يكتبون",
    "prompt": "Continuous, unbroken medium documentary shot from the side of a bright, tidy Egyptian classroom with natural window light falling across wooden desks as students write attentively in notebooks. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Quiet classroom ambience, subtle pencil and pen writing."
  },
  {
    "id": "omni_065_graduation_caps_celebration",
    "title_ar": "فرحة طلاب متخرجين في حرم جامعي",
    "prompt": "Continuous, unbroken slow-motion-style uplifting medium shot of smiling Egyptian university graduates in dark graduation gowns holding rolled diplomas outdoors in golden afternoon light. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Warm joyful outdoor applause and soft celebratory ambience."
  },
  {
    "id": "omni_071_newly_paved_egyptian_highway",
    "title_ar": "طريق سريع ومحور مروري حديث ممهد",
    "prompt": "Continuous, unbroken wide elevated shot looking down a cleanly paved multi-lane Egyptian highway with crisp white lane markings, modern LED light poles, and smooth flowing traffic under clear blue sky. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Smooth distant highway traffic flow, light breeze."
  },
  {
    "id": "omni_072_modern_hospital_corridor",
    "title_ar": "ممر مستشفى حديث ونظيف وخدمات طبية",
    "prompt": "Continuous, unbroken smooth gimbal glide down a bright, spotless modern hospital corridor with warm indirect lighting, doctors in white coats walking calmly in the background. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Quiet calm hospital hallway ambience."
  },
  {
    "id": "omni_073_medical_stethoscope_clinic",
    "title_ar": "عيادة طبية منظمة وأدوات فحص",
    "prompt": "Continuous, unbroken slow close-up pan across a clean wooden doctor's desk with a sleek stethoscope, medical clipboard, and soft daylight filtering through window blinds. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Quiet clinical room tone."
  },
  {
    "id": "omni_074_civic_service_center_desk",
    "title_ar": "مركز خدمات تكنولوجي حديث للمواطنين",
    "prompt": "Continuous, unbroken medium wide shot inside a bright, organized Egyptian municipal digital service center with clean service counters, calm waiting seating, and natural daylight. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Polite low-volume indoor public office ambience."
  },
  {
    "id": "omni_075_egyptian_passenger_train",
    "title_ar": "قطار ركاب مصري يعبر وسط الحقول الخضراء",
    "prompt": "Continuous, unbroken wide scenic documentary shot of a modern passenger train gliding smoothly along railway tracks flanked by lush green Nile Delta farmland and palm trees in warm afternoon sun. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Steady rhythmic sound of train passing over rails."
  },
  {
    "id": "omni_081_ramadan_lanterns_street_night",
    "title_ar": "فوانيس رمضان تضيء شارعاً مصرياً ليلاً",
    "prompt": "Continuous, unbroken slow upward tracking shot along a warm festive Egyptian street at night decorated with glowing traditional brass-and-colored-glass Ramadan lanterns (fanoos) and warm fairy lights swaying gently. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Warm festive evening street ambience, gentle breeze."
  },
  {
    "id": "omni_082_ramadan_fanoos_closeup",
    "title_ar": "فانوس رمضان نحاسي مضيء بتفاصيل دقيقة",
    "prompt": "Continuous, unbroken close-up orbit around an intricate handcrafted Egyptian brass Ramadan lantern casting warm golden geometric shadows onto a stone wall at twilight. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Quiet peaceful twilight ambience."
  },
  {
    "id": "omni_083_ramadan_iftar_table_prep",
    "title_ar": "تجهيز مائدة إفطار رمضانية دافئة",
    "prompt": "Continuous, unbroken slow overhead glide across a welcoming Egyptian dining table laid with dates, brass pitchers of hibiscus juice, warm bread, and glowing candlelight just before sunset. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Soft clinking of dishes, warm home kitchen ambience."
  },
  {
    "id": "omni_084_calligraphy_artisan_ink",
    "title_ar": "خطاط مصري يكتب خطاً عربياً أصيلاً",
    "prompt": "Continuous, unbroken close-up shot of an Egyptian master calligrapher's hand smoothly drawing an elegant black-ink Arabic brushstroke with a traditional reed qalam onto textured cream paper. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Crisp gentle glide of reed pen across textured paper."
  },
  {
    "id": "omni_085_oud_instrument_closeup",
    "title_ar": "عازف عود شرقي في جلسة ثقافية دافئة",
    "prompt": "Continuous, unbroken medium close-up of a musician's hands gently plucking the strings of a handcrafted wooden oriental oud in warm amber indoor lighting, shallow depth of field. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Warm resonant soft acoustic oud notes, quiet room tone."
  },
  {
    "id": "omni_091_nile_delta_sunrise_aerial",
    "title_ar": "شروق الشمس الذهبي فوق أراضي الدلتا والنيل",
    "prompt": "Continuous, unbroken slow high-altitude aerial-style drift gliding calmly over winding silver Nile River channels and patchwork emerald-green Egyptian Delta farmland bathed in golden sunrise mist. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Soft high-altitude wind, serene dawn atmosphere."
  },
  {
    "id": "omni_092_golden_dust_light_rays",
    "title_ar": "أشعة شمس ذهبية دافئة في صباح مصري هادئ",
    "prompt": "Continuous, unbroken atmospheric shot looking through tall swaying palm fronds as warm golden morning sunbeams break through a crisp sky with subtle natural lens flare. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Gentle palm leaves rustling in morning breeze."
  },
  {
    "id": "omni_093_rain_drops_egyptian_window",
    "title_ar": "قطرات مطر شتوية على نافذة تطل على شارع مصري",
    "prompt": "Continuous, unbroken close-up shot of glistening winter raindrops trickling down a glass windowpane with softly blurred warm city streetlamps glowing in the evening background. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Soothing gentle rain tapping on window glass."
  },
  {
    "id": "omni_094_city_dusk_lights_bokeh",
    "title_ar": "أضواء مدينة مصرية دافئة وقت الغسق",
    "prompt": "Continuous, unbroken slow rack-focus shot transitioning from dreamy golden evening bokeh streetlamps into a crisp view of a calm illuminated Egyptian boulevard at blue hour. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Soft distant evening city ambience."
  },
  {
    "id": "omni_095_nile_water_shimmer_macro",
    "title_ar": "انعكاس ضوء الغروب على أمواج النيل",
    "prompt": "Continuous, unbroken hypnotic close-up looking down at gentle Nile River ripples catching liquid-gold and deep-blue reflections of sunset light. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Calm rhythmic lapping of river water."
  }
];

  window.__FLOW_STOP__ = false;

  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const randGap = () =>
    MIN_SUBMIT_GAP_MS + Math.floor(Math.random() * (MAX_SUBMIT_GAP_MS - MIN_SUBMIT_GAP_MS));

  const getEditor = () =>
    document.querySelector('div.ProseMirror[role="textbox"][aria-label="What do you want to create?"]') ||
    document.querySelector('div.ProseMirror[contenteditable="true"]');

  const getSubmitBtn = () =>
    document.querySelector('button[aria-label="Start generation"]') ||
    document.querySelector("button.generate-icon-button[type='submit']");

  const isBtnEnabled = (btn) =>
    Boolean(
      btn &&
        !btn.disabled &&
        btn.getAttribute("aria-disabled") !== "true" &&
        !btn.classList.contains("mat-mdc-button-disabled")
    );

  const countCompletedVideos = () =>
    document.querySelectorAll('[aria-label="Generated video"]').length;

  const countDomActiveJobs = () => {
    const selectors = [
      '[role="progressbar"]',
      "mat-spinner",
      "mat-progress-spinner",
      "mat-progress-bar",
      '[aria-label*="Generating" i]',
      '[aria-label*="In progress" i]',
      '[class*="generating"]',
      '[class*="pending-tile"]',
    ];
    return document.querySelectorAll(selectors.join(",")).length;
  };

  const setProseMirrorText = async (editor, text) => {
    editor.focus();
    await sleep(120);
    document.execCommand("selectAll", false, null);
    document.execCommand("delete", false, null);
    await sleep(80);
    const ok = document.execCommand("insertText", false, text);
    if (!ok || !editor.textContent.trim()) {
      editor.innerHTML = `<p>${text.replace(/&/g, "&amp;").replace(/</g, "&lt;")}</p>`;
    }
    editor.dispatchEvent(new InputEvent("input", { bubbles: true, inputType: "insertText", data: text }));
    editor.dispatchEvent(new Event("change", { bubbles: true }));
    await sleep(300);
  };

  const loadDoneSet = () => {
    try {
      return new Set(JSON.parse(localStorage.getItem(STORAGE_KEY) || "[]"));
    } catch {
      return new Set();
    }
  };
  const saveDoneSet = (set) => localStorage.setItem(STORAGE_KEY, JSON.stringify([...set]));

  const editorCheck = getEditor();
  if (!editorCheck) {
    console.error("[FlowBatch] Could not find Google Flow prompt box! Make sure you are on the Flow generation page.");
    return;
  }

  const doneSet = loadDoneSet();
  const baselineVideos = countCompletedVideos();
  let submittedThisRun = 0;

  console.log(
    `%c[FlowBatch] Starting Part 1 (First 5 per Category) (${PROMPTS.length} total, ${doneSet.size} already done, MAX_IN_FLIGHT=${MAX_IN_FLIGHT})`,
    "color:#4ade80;font-weight:bold;font-size:13px"
  );
  console.log("[FlowBatch] To stop safely at any time, run: window.__FLOW_STOP__ = true");

  for (let i = 0; i < PROMPTS.length; i++) {
    if (window.__FLOW_STOP__) {
      console.warn("[FlowBatch] Stopped by user via window.__FLOW_STOP__.");
      break;
    }

    const item = PROMPTS[i];
    if (doneSet.has(item.id)) {
      console.log(`[FlowBatch] Skipping already-submitted (${i + 1}/${PROMPTS.length}): ${item.id}`);
      continue;
    }

    // Throttle: NEVER exceed MAX_IN_FLIGHT active generations
    while (!window.__FLOW_STOP__) {
      const completedDelta = Math.max(0, countCompletedVideos() - baselineVideos);
      const deltaInFlight = Math.max(0, submittedThisRun - completedDelta);
      const domInFlight = countDomActiveJobs();
      const effectiveInFlight = Math.max(deltaInFlight, domInFlight);

      if (effectiveInFlight < MAX_IN_FLIGHT) break;
      console.log(
        `[FlowBatch] Throttling: ${effectiveInFlight}/${MAX_IN_FLIGHT} active (dom=${domInFlight}, delta=${deltaInFlight}). Waiting ${POLL_INTERVAL_MS / 1000}s...`
      );
      await sleep(POLL_INTERVAL_MS);
    }
    if (window.__FLOW_STOP__) break;

    const editor = getEditor();
    if (!editor) {
      console.error("[FlowBatch] Editor disappeared. Stopping safely.");
      break;
    }

    await setProseMirrorText(editor, item.prompt);

    // Wait up to 6s for Submit button to become enabled
    let btn = getSubmitBtn();
    let waited = 0;
    while (!isBtnEnabled(btn) && waited < 6000) {
      await sleep(250);
      waited += 250;
      btn = getSubmitBtn();
    }

    if (!isBtnEnabled(btn)) {
      console.warn(`[FlowBatch] Submit button stayed disabled for ${item.id}. Waiting 5s and retrying...`);
      await sleep(5000);
      i -= 1;
      continue;
    }

    btn.click();
    submittedThisRun += 1;
    doneSet.add(item.id);
    saveDoneSet(doneSet);

    console.log(
      `%c[FlowBatch] Submitted ${i + 1}/${PROMPTS.length}: ${item.id} (${item.title_ar})`,
      "color:#60a5fa;font-weight:bold"
    );

    const gap = randGap();
    await sleep(gap);
  }

  console.log(
    `%c[FlowBatch] Finished Part 1 (First 5 per Category)! Submitted this run: ${submittedThisRun} | Total saved done: ${doneSet.size}/${PROMPTS.length}`,
    "color:#facc15;font-weight:bold;font-size:13px"
  );
})();
