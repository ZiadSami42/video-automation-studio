export interface CaptionCueProp {
  index: number;
  scene_id: number;
  start_sec: number;
  end_sec: number;
  text: string;
}

export interface SceneProp {
  scene_id: number;
  role: "hook" | "body" | "location_link" | "outro";
  start_sec: number;
  end_sec: number;
  narration_text: string;
  camera_motion:
    | "ken_burns_zoom_in"
    | "ken_burns_pan_left"
    | "ken_burns_pan_right"
    | "static"
    | "live_cut";
  media_type: "video" | "photo" | "outro";
  media_file: string | null;
  ambient_audio_file: string | null;
  ambient_volume: number;
  playback_rate?: number;
  loop_video?: boolean;
  clip_duration_sec?: number;
  layout?:
    | "full_bleed_cinematic"
    | "kinetic_stat_card"
    | "quote_spotlight"
    | "lower_third_news"
    | "cta_offer_card"
    | "brand_outro";
  transition?: "film_burn" | "crossfade" | "zoom_punch" | "slide_rtl";
  highlight_words?: string[];
  callout_headline?: string | null;
  callout_subtext?: string | null;
}

export interface BrandAssetsProp {
  logo_white: string;
  logo_dark: string;
  icon_facebook: string;
  icon_instagram: string;
  icon_twitter: string;
  icon_youtube: string;
  icon_phone: string;
}

export interface BrandLayoutSpec {
  frame_enabled?: boolean;
  frame_color?: string;
  frame_radius_px?: number;
  frame_thickness_px?: number;
  logo_position?: "top-right" | "top-left" | "top-center" | "bottom-right" | "bottom-left" | "hidden";
  logo_width_px?: number;
  social_bar_position?: "bottom" | "top" | "hidden";
  social_bar_inside_frame?: boolean;
  social_bar_height_px?: number;
  social_bar_bg?: string;
  social_bar_border_color?: string;
  social_bar_text_color?: string;
  social_bar_show_website_stack?: boolean;
  caption_vertical_position?: "bottom" | "lower-third" | "center" | "top";
  caption_style?: "dark_pill" | "accent_pill" | "minimal_shadow" | "broadcast_bar";
  outro_theme?: "light" | "dark";
}

export interface ArabicReelProps {
  title: string;
  subtitle: string;
  pillar_id:
    | "heritage_documentary"
    | "street_and_people"
    | "local_news_civic"
    | "commercial_and_directory"
    | "brand_manifesto";
  pillar_badge_ar: string;
  accent_color: string;
  color_grade?: "warm_golden" | "neutral_news" | "cool_corporate" | "vintage_sepia";
  use_film_burn: boolean;
  brand_name: string;
  brand_slogan: string;
  social_handle: string;
  website: string;
  phone: string;
  brand_layout?: BrandLayoutSpec;
  brand_assets: BrandAssetsProp;
  fps: number;
  total_duration_sec: number;
  voiceover_file: string;
  bgm_file: string | null;
  bgm_volume_hook: number;
  bgm_volume_body: number;
  bgm_volume_outro: number;
  sfx_transition_file: string | null;
  sfx_volume: number;
  scenes: SceneProp[];
  captions: CaptionCueProp[];
}
