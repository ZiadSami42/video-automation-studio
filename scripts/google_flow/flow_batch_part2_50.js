/**
 * Google Flow Batch Generator — Part 2 (Last 5 per Category) (50 Videos = 900 Credits @ 18/video)
 * Usage:
 *   1. Open Google Flow project page & verify settings: Portrait 9:16 | 720p | 6s.
 *   2. Open DevTools Console (F12 -> Console), paste this entire script, press Enter.
 *   3. Emergency stop anytime:  window.__FLOW_STOP__ = true
 *   4. Reset saved progress:    localStorage.removeItem("flow_batch_part2_done")
 */
(async () => {
  const MAX_IN_FLIGHT = 5;
  const POLL_INTERVAL_MS = 4500;
  const MIN_SUBMIT_GAP_MS = 5500;
  const MAX_SUBMIT_GAP_MS = 8500;
  const STORAGE_KEY = "flow_batch_part2_done";

  const PROMPTS = [
  {
    "id": "omni_006_old_newspaper_archive",
    "title_ar": "أرشيف صحف ومجلات مصرية قديمة",
    "prompt": "Continuous, unbroken slow tilt-down shot across stacked vintage Egyptian newspapers and sepia-toned archival journals bound in twine on wooden shelves, warm directional side lighting highlighting aged paper texture. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Quiet archival room ambience, faint distant street murmur."
  },
  {
    "id": "omni_007_historic_mosque_courtyard",
    "title_ar": "صحن مسجد أثري قديم وأشعة شمس",
    "prompt": "Continuous, unbroken slow gimbal glide through the arched stone colonnade of a historic Egyptian mosque courtyard, geometric sunlight shadows stretching across worn marble tiles, calm pigeons walking in the background. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Peaceful courtyard echo, soft wing flutter of pigeons."
  },
  {
    "id": "omni_008_vintage_railway_station",
    "title_ar": "رصيف محطة قطار مصرية كلاسيكية",
    "prompt": "Continuous, unbroken medium-wide documentary shot of a classic Egyptian regional train station platform in golden hour, weathered cream-painted columns, steel canopy shadows, commuters waiting calmly in the background. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Soft distant train rumble, light station ambience."
  },
  {
    "id": "omni_009_old_fountain_pen_writing",
    "title_ar": "كتابة توثيقية بقلم حبر على دفتر قديم",
    "prompt": "Continuous, unbroken close-up shot of a historian's hand writing neat notes with a classic fountain pen in a leather-bound notebook beside antique eyeglasses and a small cup of Egyptian tea, warm natural desk light. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Crisp gentle scratching of pen nib on paper."
  },
  {
    "id": "omni_010_heritage_wooden_mashrabiya",
    "title_ar": "ضوء الشمس يتسلل من شباك خشبي تراثي",
    "prompt": "Continuous, unbroken static-to-slow-drift close-up of warm golden sunbeams streaming through intricately carved traditional Egyptian wooden lattice shutters into a quiet heritage room, slow drifting dust particles. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Calm indoor stillness, faint distant neighborhood sounds."
  },
  {
    "id": "omni_016_nile_bridge_sunrise",
    "title_ar": "كوبري فوق النيل وقت شروق الشمس",
    "prompt": "Continuous, unbroken wide establishing shot looking across a modern concrete bridge spanning the Nile River at sunrise, morning mist hovering just above the water, early commuter cars crossing smoothly in silhouette. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Distant gentle traffic over bridge, calm river morning breeze."
  },
  {
    "id": "omni_017_egyptian_mosque_minaret_sky",
    "title_ar": "مئذنة مسجد مصري في سماء زرقاء صافية",
    "prompt": "Continuous, unbroken slow upward tilt revealing a graceful traditional Egyptian mosque minaret rising against a clear blue morning sky with soft white clouds and birds circling gently above. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Light wind, distant morning neighborhood ambience."
  },
  {
    "id": "omni_018_qalyubia_town_square",
    "title_ar": "ميدان عام في مدينة مصرية بدلتا النيل",
    "prompt": "Continuous, unbroken wide-angle documentary shot of a lively Egyptian provincial town square in soft afternoon sun, manicured palm trees in the central roundabout, everyday pedestrians and local taxis moving naturally. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Natural provincial city street ambience, light traffic."
  },
  {
    "id": "omni_019_quiet_alleyway_morning_sun",
    "title_ar": "شارع شعبي هادئ في الصباح الباكر",
    "prompt": "Continuous, unbroken slow walk-through shot down a clean traditional Egyptian residential street in early morning light, long warm shadows across pavement, balconies with potted plants, a shopkeeper gently opening shutters in the background. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Quiet morning street sounds, metallic shutter opening softly in distance."
  },
  {
    "id": "omni_020_rural_bridge_canal",
    "title_ar": "كوبري صغير فوق ترعة وسط الأراضي الزراعية",
    "prompt": "Continuous, unbroken medium shot of a small rural Egyptian canal lined with date palms and green banks, calm water reflecting the clear sky, a bicycle crossing a small stone bridge in the mid-ground. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Gentle rustling of palm fronds, peaceful countryside air."
  },
  {
    "id": "omni_026_spice_shop_attar",
    "title_ar": "محل عطارة مصري بتوابل وأعشاب طبيعية",
    "prompt": "Continuous, unbroken slow pan across colorful burlap sacks and glass jars filled with golden turmeric, crimson hibiscus (karkadeh), cumin, and dried herbs inside a warm traditional Egyptian spice shop (attar). Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Quiet shop ambience, faint street life outside."
  },
  {
    "id": "omni_027_local_barber_craftsman",
    "title_ar": "حرفي أو صاحب ورشة مصرية يعمل بتركيز",
    "prompt": "Continuous, unbroken medium documentary shot of a skilled middle-aged Egyptian craftsman in a sunlit local workshop carefully shaping wood with hand tools, fine sawdust catching warm shafts of light. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Rhythmic gentle sound of hand wood-planing, quiet workshop room tone."
  },
  {
    "id": "omni_028_neighborhood_grocery_morning",
    "title_ar": "بقالة ومحل محلي يستقبل الزبائن صباحاً",
    "prompt": "Continuous, unbroken candid medium shot of a friendly Egyptian shop owner arranging neat shelves of everyday goods by the open doorway of a neighborhood store, warm morning sunlight spilling inside. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Soft shelf rustling, friendly distant neighborhood sounds."
  },
  {
    "id": "omni_029_ful_cart_morning_steam",
    "title_ar": "عربية فول مصرية تقليدية في الصباح",
    "prompt": "Continuous, unbroken close-up documentary shot of a gleaming brass traditional Egyptian ful medames pot gently steaming on a clean morning breakfast cart, warm early sunlight illuminating rising steam. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Gentle simmering sound, soft morning street ambience."
  },
  {
    "id": "omni_030_evening_shopping_street",
    "title_ar": "شارع تجاري مصري مضاء مساءً وحركة عائلات",
    "prompt": "Continuous, unbroken smooth gimbal shot along a lively illuminated Egyptian commercial street in the evening, glowing storefronts, warm bokeh lights, families and young people walking naturally along the sidewalk. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Warm evening street chatter, footsteps, gentle urban ambience."
  },
  {
    "id": "omni_036_apartment_keys_handover",
    "title_ar": "تسليم مفاتيح وحدة سكنية جديدة",
    "prompt": "Continuous, unbroken close-up shot of a real estate advisor's hand placing a sleek metallic apartment key set with a leather fob into a smiling client's palm inside a bright sunlit modern apartment, shallow depth of field. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Soft metallic jingle of keys, warm indoor room tone."
  },
  {
    "id": "omni_037_3d_architectural_model",
    "title_ar": "ماكيت معماري لمشروع سكني متكامل",
    "prompt": "Continuous, unbroken slow orbit close-up around a finely detailed illuminated architectural scale model of a modern residential compound inside a clean sales gallery, soft warm spotlights. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Quiet modern gallery ambience."
  },
  {
    "id": "omni_038_balcony_nile_view",
    "title_ar": "إطلالة شرفة شقة حديثة على النيل أو مساحات خضراء",
    "prompt": "Continuous, unbroken slow push-in from a modern glass-railing apartment balcony looking out toward lush green Delta trees and distant city skyline in soft golden afternoon light. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Gentle high-floor breeze, distant peaceful city air."
  },
  {
    "id": "omni_039_construction_crane_sunset",
    "title_ar": "رافعة بناء ومشروع تطوير عمراني وقت الغروب",
    "prompt": "Continuous, unbroken wide cinematic shot of a tall construction tower crane silhouetted cleanly against a warm orange-and-gold sunset sky above rising modern residential buildings. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Soft evening wind, faint distant urban hum."
  },
  {
    "id": "omni_040_real_estate_consultation",
    "title_ar": "جلسة استشارات عقارية في مكتب عصري",
    "prompt": "Continuous, unbroken medium over-the-shoulder shot in a bright contemporary Egyptian real estate office showing a consultant pointing smoothly to a clean architectural floor plan on a large desk monitor with two clients listening attentively. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Quiet office ambience, soft ambient air."
  },
  {
    "id": "omni_046_conference_event_coverage",
    "title_ar": "تغطية مؤتمر وفعالية رسمية بالكاميرات",
    "prompt": "Continuous, unbroken wide-to-medium documentary shot from the side aisle of a polished modern conference hall with stage lighting, an attentive audience, and a photographer smoothly framing a shot in the foreground. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Soft conference hall ambience, subtle camera shutter click."
  },
  {
    "id": "omni_047_small_business_owner_tablet",
    "title_ar": "صاحب مشروع محلي يدير طلباته بثقة",
    "prompt": "Continuous, unbroken medium shot of an Egyptian boutique or café owner smiling warmly behind a clean wooden counter while checking orders on a tablet, sunlit modern local shop interior. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Gentle shop interior ambience, faint street outside."
  },
  {
    "id": "omni_048_social_media_analytics_laptop",
    "title_ar": "متابعة نتائج حملات إعلانية على لابتوب",
    "prompt": "Continuous, unbroken close-up slow push-in on a sleek laptop sitting on a clean office desk displaying abstract upward growth charts and clean analytics graphs beside a coffee mug, natural morning light. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Quiet office room tone, soft keyboard tap."
  },
  {
    "id": "omni_049_photography_studio_product",
    "title_ar": "تصوير منتجات احترافي بإضاءة استوديو",
    "prompt": "Continuous, unbroken medium shot of a commercial photographer adjusting a clean product setup on a seamless studio tabletop with soft diffusers and warm rim lighting. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Quiet studio air, crisp single camera shutter click."
  },
  {
    "id": "omni_050_handshake_business_partnership",
    "title_ar": "مصافحة شراكة عمل مهنية في مكتب مشرق",
    "prompt": "Continuous, unbroken medium close-up of two Egyptian business professionals in smart casual attire exchanging a confident, warm handshake across a sunlit modern office table. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Clean quiet modern office ambience."
  },
  {
    "id": "omni_056_textile_weaving_looms",
    "title_ar": "ماكينات نسيج داخل مصنع غزل ونسيج محلي",
    "prompt": "Continuous, unbroken medium tracking shot inside a clean, well-lit Egyptian textile factory showing precision mechanical looms weaving neat cotton threads at steady speed. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Rhythmic steady hum of textile weaving machinery."
  },
  {
    "id": "omni_057_food_packaging_line",
    "title_ar": "خط إنتاج وتعبئة غذائية نظيف وحديث",
    "prompt": "Continuous, unbroken smooth lateral tracking shot along a clean modern food processing conveyor belt with sealed jars moving smoothly in crisp industrial lighting. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Clean mechanical conveyor hum."
  },
  {
    "id": "omni_058_pottery_clay_workshop",
    "title_ar": "ورشة فخار وخزف يدوي مصري",
    "prompt": "Continuous, unbroken close-up shot of an artisan's clay-covered hands smoothly shaping a symmetrical terracotta pot on a spinning potter's wheel in warm natural side-window light. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Soft rhythmic hum of potter's wheel, gentle wet clay sound."
  },
  {
    "id": "omni_059_wheat_field_breeze",
    "title_ar": "سنابل القمح الذهبية تتمايل مع الهواء",
    "prompt": "Continuous, unbroken low-angle slow push-in through golden ripe Egyptian wheat stalks swaying gently in a warm spring breeze under a soft blue sky. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Gentle rustling waves of golden wheat in the wind."
  },
  {
    "id": "omni_060_cargo_truck_agricultural_road",
    "title_ar": "نقل المحاصيل على طريق زراعي عند الفجر",
    "prompt": "Continuous, unbroken wide telephoto shot of a rural Delta agricultural highway at sunrise with delivery trucks carrying covered produce crates moving smoothly along the tree-lined road. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Distant steady highway hum, crisp morning wind."
  },
  {
    "id": "omni_066_youth_football_pitch_sunset",
    "title_ar": "ملعب كرة قدم بمركز شباب وقت الغروب",
    "prompt": "Continuous, unbroken low-angle tracking shot across a green community youth-center turf football pitch at sunset, young players passing a football cleanly with golden stadium floodlights warming up. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Crisp kick of football on turf, light energetic outdoor air."
  },
  {
    "id": "omni_067_coding_tech_hub_youth",
    "title_ar": "شباب يعملون على البرمجة والتكنولوجيا في مساحة عمل",
    "prompt": "Continuous, unbroken smooth lateral shot inside a modern sunlit coworking space showing young Egyptian developers collaborating calmly over laptops and notebooks. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Quiet modern workspace ambience, soft keyboard typing."
  },
  {
    "id": "omni_068_books_stacked_graduation_desk",
    "title_ar": "كتب دراسية منظمة على مكتب مضيء",
    "prompt": "Continuous, unbroken slow close-up pan across neatly stacked Arabic and English textbooks, highlighters, and an open notebook on a wooden desk illuminated by warm morning window light. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Calm quiet study room tone."
  },
  {
    "id": "omni_069_track_runner_morning_stadium",
    "title_ar": "شاب يتدرب على الجري في ملعب رياضي صباحاً",
    "prompt": "Continuous, unbroken smooth side-tracking shot of an athletic young Egyptian runner jogging steadily along a red athletic track in crisp early morning sunlight, light mist in the background. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Rhythmic steady footsteps on track, fresh morning air."
  },
  {
    "id": "omni_070_robotics_engineering_students",
    "title_ar": "طلاب هندسة يعملون على مشروع تخرج تقني",
    "prompt": "Continuous, unbroken medium close-up of university engineering students carefully assembling a neat small electronic prototype circuit on a clean workbench in bright studio light. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Quiet workshop room tone, subtle tool clicks."
  },
  {
    "id": "omni_076_solar_panels_clean_energy",
    "title_ar": "ألواح طاقة شمسية نظيفة تحت سماء صافية",
    "prompt": "Continuous, unbroken slow glide over gleaming rows of dark-blue solar panels angled toward bright morning Egyptian sunlight, crisp sky reflections across the glass. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Light clean open-air breeze."
  },
  {
    "id": "omni_077_water_treatment_clean_flow",
    "title_ar": "محطة مياه نظيفة وتدفق مياه صافية",
    "prompt": "Continuous, unbroken medium shot of clear filtered water flowing smoothly over a clean concrete weir at a modern municipal water purification facility in bright daylight. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Clean steady rushing water sound."
  },
  {
    "id": "omni_078_electrical_technician_grid",
    "title_ar": "فني صيانة كهرباء يراجع لوحة توزيع حديثة",
    "prompt": "Continuous, unbroken medium shot of a uniformed utility technician wearing safety gloves inspecting a clean modern electrical control panel with a digital multimeter. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Subtle clean electrical room hum."
  },
  {
    "id": "omni_079_ambulance_parked_ready",
    "title_ar": "سيارة إسعاف حديثة في وضع استعداد",
    "prompt": "Continuous, unbroken slow push-in on a clean modern white emergency ambulance parked outside a sunlit hospital entrance, crisp reflections, calm readiness. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Quiet outdoor hospital forecourt ambience."
  },
  {
    "id": "omni_080_public_park_families_benches",
    "title_ar": "حديقة عامة نظيفة ومشجرة للعائلات",
    "prompt": "Continuous, unbroken gentle tracking shot through a lush, well-kept Egyptian public park with shaded pathways, green lawns, wooden benches, and families relaxing peacefully in afternoon light. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Gentle park breeze, birds chirping, soft distant laughter."
  },
  {
    "id": "omni_086_eid_sweets_kahk_bakery",
    "title_ar": "كحك العيد والمخبوزات المصرية التقليدية",
    "prompt": "Continuous, unbroken macro slider shot over neatly arranged powdered-sugar Egyptian Eid kahk cookies on a decorative brass tray in warm morning sunlight. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Quiet warm home ambience."
  },
  {
    "id": "omni_087_community_volunteer_boxes",
    "title_ar": "شباب متطوعون يجهزون كراتين خير ومبادرات مجتمعية",
    "prompt": "Continuous, unbroken candid medium shot of smiling young Egyptian volunteers wearing neat casual clothes packing clean cardboard charity food boxes together in a sunlit community hall. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Soft cardboard rustling, warm collaborative ambience."
  },
  {
    "id": "omni_088_elderly_egyptian_smiling_portrait",
    "title_ar": "ابتسامة إنسانية دافئة لرجل مصري كبير السن",
    "prompt": "Continuous, unbroken respectful medium close-up documentary portrait of a kind elderly Egyptian man in clean traditional attire sitting on a sunlit shaded porch, smiling gently toward the side with warm crinkled eyes. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Peaceful neighborhood afternoon air, soft breeze."
  },
  {
    "id": "omni_089_cultural_book_fair_browsing",
    "title_ar": "معرض كتب وثقافة وزوار يتصفحون الكتب",
    "prompt": "Continuous, unbroken smooth tracking shot along bright aisles of an Egyptian cultural book fair with neatly displayed Arabic books and readers browsing calmly. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Soft indoor exhibition murmur, gentle page rustle."
  },
  {
    "id": "omni_090_mosque_lights_dusk_crescent",
    "title_ar": "أنوار مسجد مصري مضاءة وقت المغرب",
    "prompt": "Continuous, unbroken wide serene shot of an illuminated Egyptian mosque dome and minaret glowing warmly against a deep indigo twilight sky with a delicate crescent moon above. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Peaceful dusk evening breeze."
  },
  {
    "id": "omni_096_clouds_moving_over_city",
    "title_ar": "سحب بيضاء تتحرك بسلاسة فوق أفق المدينة",
    "prompt": "Continuous, unbroken gentle timelapse-feel wide shot of soft white cumulus clouds drifting smoothly across a bright blue sky above low-rise Egyptian Delta rooftops and palm silhouettes. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Light clean airy breeze."
  },
  {
    "id": "omni_097_warm_coffee_steam_morning",
    "title_ar": "بخار فنجان قهوة مصرية في ضوء الصباح",
    "prompt": "Continuous, unbroken close-up shot of delicate curls of steam rising slowly from a small traditional ceramic cup of Egyptian Turkish coffee resting on a sunlit wooden balcony table. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Peaceful morning balcony stillness, distant bird chirp."
  },
  {
    "id": "omni_098_vintage_film_grain_light_leak",
    "title_ar": "إضاءة وثائقية دافئة على جدار حجري تراثي",
    "prompt": "Continuous, unbroken poetic slow pan across a sunlit weathered limestone heritage wall as soft leafy tree shadows dance gently across the textured stone surface. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Quiet warm afternoon breeze."
  },
  {
    "id": "omni_099_night_highway_light_trails",
    "title_ar": "أضواء سيارات انسيابية على طريق مصري ليلاً",
    "prompt": "Continuous, unbroken elevated smooth shot of warm headlights and ruby taillights flowing smoothly along a modern Egyptian highway at night under golden streetlamps. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Smooth steady distant night traffic hum."
  },
  {
    "id": "omni_100_sunset_palm_silhouettes_nile",
    "title_ar": "ظلال النخيل على ضفة النيل عند الغروب",
    "prompt": "Continuous, unbroken serene wide shot of tall date-palm silhouettes swaying gently along the Nile riverbank against a rich amber, coral, and deep-blue sunset sky. Shot on 35mm documentary cinema camera, natural authentic Egyptian color grading, realistic lived-in micro-details, vertical 9:16 framing. No scene cuts. No dialogue. No overlaid text. No background music. No watermarks. Sound design: Peaceful evening breeze through palm fronds, gentle water."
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
    `%c[FlowBatch] Starting Part 2 (Last 5 per Category) (${PROMPTS.length} total, ${doneSet.size} already done, MAX_IN_FLIGHT=${MAX_IN_FLIGHT})`,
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
    `%c[FlowBatch] Finished Part 2 (Last 5 per Category)! Submitted this run: ${submittedThisRun} | Total saved done: ${doneSet.size}/${PROMPTS.length}`,
    "color:#facc15;font-weight:bold;font-size:13px"
  );
})();
