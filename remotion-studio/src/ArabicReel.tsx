import React from "react";
import {
  AbsoluteFill,
  Audio,
  Img,
  Loop,
  OffthreadVideo,
  Sequence,
  interpolate,
  spring,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import { loadFont as loadCairo } from "@remotion/google-fonts/Cairo";
import { loadFont as loadTajawal } from "@remotion/google-fonts/Tajawal";
import { ArabicReelProps, BrandAssetsProp, SceneProp } from "./types";

const { fontFamily: cairoFont } = loadCairo("normal", {
  weights: ["700", "800"],
  subsets: ["arabic", "latin"],
});
const { fontFamily: tajawalFont } = loadTajawal("normal", {
  weights: ["500", "700"],
  subsets: ["arabic", "latin"],
});

const GRADE_FILTERS: Record<string, string> = {
  warm_golden: "contrast(1.04) saturate(1.08) sepia(0.08)",
  neutral_news: "contrast(1.05) saturate(1.0)",
  cool_corporate: "contrast(1.06) saturate(0.95) hue-rotate(-4deg)",
  vintage_sepia: "contrast(1.08) sepia(0.32) saturate(0.85)",
};

const SceneVisual: React.FC<{
  scene: SceneProp;
  durationInFrames: number;
  useFilmBurn: boolean;
  accentColor: string;
  colorGrade: string;
}> = ({ scene, durationInFrames, useFilmBurn, accentColor, colorGrade }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const transition = scene.transition || (useFilmBurn ? "film_burn" : "crossfade");
  const layout = scene.layout || "full_bleed_cinematic";

  const fadeIn = interpolate(frame, [0, 7], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const slideX =
    transition === "slide_rtl"
      ? interpolate(frame, [0, 10], [-90, 0], { extrapolateRight: "clamp" })
      : 0;
  const punchScale =
    transition === "zoom_punch"
      ? interpolate(frame, [0, 8], [1.14, 1.0], { extrapolateRight: "clamp" })
      : 1.0;
  const flashOpacity = interpolate(frame, [0, 4, 11], [0.48, 0.22, 0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const cardSpring = spring({ frame, fps, config: { damping: 14, stiffness: 130 } });
  const gradeFilter = GRADE_FILTERS[colorGrade] || GRADE_FILTERS.warm_golden;

  // Subtle Ken Burns motion (stronger for photos, ultra-subtle for videos)
  let scale = scene.media_type === "video" ? 1.02 : 1.08;
  let tx = 0;
  if (scene.media_type === "photo") {
    if (scene.camera_motion === "ken_burns_zoom_in") {
      scale = interpolate(frame, [0, durationInFrames], [1.04, 1.15], {
        extrapolateRight: "clamp",
      });
    } else if (scene.camera_motion === "ken_burns_pan_right") {
      scale = 1.13;
      tx = interpolate(frame, [0, durationInFrames], [-26, 26], {
        extrapolateRight: "clamp",
      });
    } else if (scene.camera_motion === "ken_burns_pan_left") {
      scale = 1.13;
      tx = interpolate(frame, [0, durationInFrames], [26, -26], {
        extrapolateRight: "clamp",
      });
    }
  } else if (scene.media_type === "video") {
    scale = interpolate(frame, [0, durationInFrames], [1.0, 1.04], {
      extrapolateRight: "clamp",
    });
  }

  if (!scene.media_file) {
    return (
      <AbsoluteFill
        style={{
          background: "linear-gradient(160deg, #1b2432 0%, #0d1117 100%)",
        }}
      />
    );
  }

  const src = staticFile(scene.media_file);

  return (
    <AbsoluteFill
      style={{
        opacity: fadeIn,
        overflow: "hidden",
        backgroundColor: "#0c0f14",
        transform: `translateX(${slideX}px) scale(${punchScale})`,
      }}
    >
      {scene.media_type === "video" ? (
        scene.loop_video && scene.clip_duration_sec ? (
          <Loop durationInFrames={Math.max(30, Math.floor((scene.clip_duration_sec / (scene.playback_rate || 1)) * fps))}>
            <OffthreadVideo
              src={src}
              muted
              playbackRate={scene.playback_rate || 1}
              style={{
                position: "absolute",
                width: "100%",
                height: "100%",
                objectFit: "cover",
                filter: gradeFilter,
                transform: `scale(${scale})`,
              }}
            />
          </Loop>
        ) : (
          <OffthreadVideo
            src={src}
            muted
            playbackRate={scene.playback_rate || 1}
            style={{
              position: "absolute",
              width: "100%",
              height: "100%",
              objectFit: "cover",
              filter: gradeFilter,
              transform: `scale(${scale})`,
            }}
          />
        )
      ) : (
        <>
          <Img
            src={src}
            style={{
              position: "absolute",
              width: "100%",
              height: "100%",
              objectFit: "cover",
              filter: "blur(30px) brightness(0.45)",
              transform: "scale(1.2)",
            }}
          />
          <Img
            src={src}
            style={{
              position: "absolute",
              width: "100%",
              height: "100%",
              objectFit: "cover",
              filter: gradeFilter,
              transform: `scale(${scale}) translateX(${tx}px)`,
            }}
          />
        </>
      )}

      {/* Editorial scrim for top logo, captions & bottom social bar legibility */}
      <AbsoluteFill
        style={{
          background:
            "linear-gradient(180deg, rgba(0,0,0,0.42) 0%, rgba(0,0,0,0.06) 28%, rgba(0,0,0,0.34) 68%, rgba(0,0,0,0.86) 100%)",
        }}
      />

      {/* Dynamic Creative Agent Scene Overlays (Stat / Quote / News Lower-Third / Commercial CTA) */}
      {scene.callout_headline &&
        (layout === "kinetic_stat_card" ||
          layout === "quote_spotlight" ||
          layout === "cta_offer_card") && (
          <AbsoluteFill
            style={{
              justifyContent: "center",
              alignItems: "center",
              padding: "0 86px",
              direction: "rtl",
              transform: `scale(${cardSpring})`,
            }}
          >
            <div
              style={{
                backgroundColor: "rgba(12, 16, 24, 0.84)",
                borderRight: `10px solid ${accentColor}`,
                borderRadius: 26,
                padding: "30px 44px",
                textAlign: "center",
                boxShadow: "0 20px 60px rgba(0,0,0,0.55)",
                maxWidth: "90%",
              }}
            >
              <div
                style={{
                  fontSize: layout === "kinetic_stat_card" ? 76 : 56,
                  fontWeight: 800,
                  color: accentColor,
                  lineHeight: 1.2,
                  fontFamily: cairoFont,
                }}
              >
                {scene.callout_headline}
              </div>
              {scene.callout_subtext && (
                <div
                  style={{
                    marginTop: 12,
                    fontSize: 34,
                    fontWeight: 700,
                    color: "#ffffff",
                    fontFamily: tajawalFont,
                  }}
                >
                  {scene.callout_subtext}
                </div>
              )}
            </div>
          </AbsoluteFill>
        )}

      {scene.callout_headline && layout === "lower_third_news" && (
        <div
          style={{
            position: "absolute",
            top: 230,
            right: 76,
            left: 76,
            direction: "rtl",
            transform: `translateY(${interpolate(cardSpring, [0, 1], [-24, 0])}px)`,
          }}
        >
          <div
            style={{
              display: "inline-block",
              backgroundColor: "rgba(15, 23, 42, 0.88)",
              borderRight: `8px solid ${accentColor}`,
              borderRadius: 14,
              padding: "14px 28px",
              color: "#ffffff",
              fontSize: 34,
              fontWeight: 800,
              fontFamily: cairoFont,
            }}
          >
            {scene.callout_headline}
          </div>
        </div>
      )}

      {/* Subtle warm light-leak flash for documentary / storytelling transitions */}
      {transition === "film_burn" && scene.scene_id > 1 && (
        <AbsoluteFill
          style={{
            opacity: flashOpacity,
            background:
              "radial-gradient(circle at 30% 40%, rgba(255,190,90,0.9), rgba(235,100,40,0.4) 55%, transparent 80%)",
            mixBlendMode: "screen",
          }}
        />
      )}
    </AbsoluteFill>
  );
};

const BrandOutro: React.FC<{
  slogan: string;
  website: string;
  phone: string;
  accentColor: string;
  brandAssets: BrandAssetsProp;
  outroTheme?: "light" | "dark";
}> = ({ slogan, website, phone, accentColor, brandAssets, outroTheme = "light" }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const isDark = outroTheme === "dark";

  const logoScale = spring({ frame, fps, config: { damping: 14, stiffness: 120 } });
  const sloganOpacity = interpolate(frame, [8, 22], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const sloganY = interpolate(frame, [8, 22], [22, 0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  return (
    <AbsoluteFill
      style={{
        background: isDark
          ? "linear-gradient(180deg, #0b1120 0%, #151f32 100%)"
          : "linear-gradient(180deg, #ffffff 0%, #f1f5f9 100%)",
        justifyContent: "center",
        alignItems: "center",
        direction: "rtl",
        fontFamily: cairoFont,
      }}
    >
      <div style={{ transform: `scale(${logoScale})`, width: 620, display: "flex", justifyContent: "center" }}>
        <Img
          src={staticFile(isDark ? brandAssets.logo_white : brandAssets.logo_dark)}
          style={{ width: "100%", height: "auto", objectFit: "contain" }}
        />
      </div>

      <div
        style={{
          marginTop: 34,
          opacity: sloganOpacity,
          transform: `translateY(${sloganY}px)`,
          fontSize: 44,
          fontWeight: 700,
          color: isDark ? "#f8fafc" : "#1d3557",
          textAlign: "center",
          padding: "0 64px",
          fontFamily: tajawalFont,
        }}
      >
        {slogan}
      </div>

      <div
        style={{
          marginTop: 28,
          opacity: sloganOpacity,
          display: "flex",
          alignItems: "center",
          gap: 14,
          backgroundColor: isDark ? accentColor : "#1d3557",
          color: isDark ? "#0c0f14" : "#ffffff",
          padding: "10px 32px",
          borderRadius: 999,
          fontSize: 32,
          fontWeight: 700,
          direction: "ltr",
        }}
      >
        <Img
          src={staticFile(brandAssets.icon_phone)}
          style={{ width: 30, height: 30, filter: isDark ? "brightness(0)" : "brightness(0) invert(1)" }}
        />
        <span>{phone}</span>
      </div>

      <div
        style={{
          position: "absolute",
          bottom: 84,
          fontSize: 28,
          fontWeight: 700,
          color: isDark ? "#cbd5e1" : "#457b9d",
          direction: "ltr",
          fontFamily: tajawalFont,
        }}
      >
        {website}
      </div>
    </AbsoluteFill>
  );
};

export const ArabicReel: React.FC<ArabicReelProps> = (props) => {
  const frame = useCurrentFrame();
  const { fps, durationInFrames } = useVideoConfig();
  const currentSec = frame / fps;

  const outroScene = props.scenes.find((s) => s.role === "outro");
  const outroStartFrame = outroScene ? Math.round(outroScene.start_sec * fps) : durationInFrames;
  const isOutro = frame >= outroStartFrame;

  const activeCue = props.captions.find(
    (c) => currentSec >= c.start_sec && currentSec <= c.end_sec + 0.08
  );

  // Hook card animation (first 2.5s)
  const hookScale = spring({ frame, fps, config: { damping: 14, stiffness: 130 } });
  const hookExit = interpolate(frame, [Math.round(2.0 * fps), Math.round(2.5 * fps)], [1, 0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  // 4-Stage Broadcast BGM Volume Envelope + Fast Crisp Quadratic Ending Fade-Out (last 0.9s)
  const bgmVolume = (f: number) => {
    const fadeOutFrames = Math.round(0.9 * fps); // Fast crisp 0.9s fade-out at the end
    const fadeStart = Math.max(0, durationInFrames - fadeOutFrames);
    const hookEnd = Math.round(2.4 * fps);

    let level = props.bgm_volume_body;
    if (f < hookEnd) {
      level = interpolate(f, [0, 8, hookEnd], [0.02, props.bgm_volume_hook, props.bgm_volume_body], {
        extrapolateLeft: "clamp",
        extrapolateRight: "clamp",
      });
    } else if (f >= outroStartFrame - 8) {
      level = interpolate(
        f,
        [outroStartFrame - 8, outroStartFrame + 12],
        [props.bgm_volume_body, props.bgm_volume_outro],
        { extrapolateLeft: "clamp", extrapolateRight: "clamp" }
      );
    }

    if (f >= fadeStart) {
      const t = (f - fadeStart) / Math.max(1, fadeOutFrames);
      const fastDecay = Math.max(0, 1 - t) * Math.max(0, 1 - t); // Smooth fast quadratic fade
      return level * fastDecay;
    }
    return level;
  };

  return (
    <AbsoluteFill style={{ backgroundColor: "#0c0f14", fontFamily: cairoFont }}>
      {/* 1. HYBRID VIDEO + PHOTO SCENES */}
      {props.scenes.map((scene) => {
        const from = Math.round(scene.start_sec * fps);
        const dur = Math.max(1, Math.round((scene.end_sec - scene.start_sec) * fps));
        return (
          <Sequence key={scene.scene_id} from={from} durationInFrames={dur}>
            {scene.role === "outro" ? (
              <BrandOutro
                slogan={props.brand_slogan}
                website={props.website}
                phone={props.phone}
                accentColor={props.accent_color}
                brandAssets={props.brand_assets}
                outroTheme={props.brand_layout?.outro_theme || "light"}
              />
            ) : (
              <SceneVisual
                scene={scene}
                durationInFrames={dur}
                useFilmBurn={props.use_film_burn}
                accentColor={props.accent_color}
                colorGrade={props.color_grade || "warm_golden"}
              />
            )}
          </Sequence>
        );
      })}

      {/* 2. HOOK TITLE CARD */}
      {!isOutro && hookExit > 0.01 && (
        <AbsoluteFill
          style={{
            justifyContent: "center",
            alignItems: "center",
            padding: "0 76px",
            opacity: hookExit,
            transform: `scale(${hookScale})`,
            direction: "rtl",
            pointerEvents: "none",
          }}
        >
          <div
            style={{
              backgroundColor: "rgba(12, 16, 24, 0.78)",
              border: `3px solid ${props.accent_color}`,
              borderRadius: 28,
              padding: "26px 42px",
              textAlign: "center",
              boxShadow: "0 18px 50px rgba(0,0,0,0.48)",
            }}
          >
            <div
              style={{
                display: "inline-block",
                backgroundColor: props.accent_color,
                color: "#0c0f14",
                fontSize: 24,
                fontWeight: 800,
                padding: "4px 18px",
                borderRadius: 999,
                marginBottom: 12,
                fontFamily: tajawalFont,
              }}
            >
              {props.pillar_badge_ar}
            </div>
            <div
              style={{
                fontSize: 70,
                fontWeight: 800,
                color: "#ffffff",
                lineHeight: 1.25,
                textShadow: "0 4px 16px rgba(0,0,0,0.75)",
              }}
            >
              {props.title}
            </div>
            {props.subtitle && (
              <div
                style={{
                  marginTop: 8,
                  fontSize: 38,
                  fontWeight: 700,
                  color: props.accent_color,
                  fontFamily: tajawalFont,
                }}
              >
                {props.subtitle}
              </div>
            )}
          </div>
        </AbsoluteFill>
      )}

      {/* 3. FIXED BRAND LAYER (Driven permanently by brand_layout preset per organization!) */}
      {!isOutro && (() => {
        const bl = props.brand_layout || {};
        const frameEnabled = bl.frame_enabled !== false;
        const frameColor = bl.frame_color || "rgba(255,255,255,0.88)";
        const frameRadius = bl.frame_radius_px ?? 46;
        const frameThick = bl.frame_thickness_px ?? 5;
        const logoPos = bl.logo_position || "top-right";
        const logoWidth = bl.logo_width_px ?? 245;
        const socialPos = bl.social_bar_position || "bottom";
        const socialInside = bl.social_bar_inside_frame === true;
        const socialHeight = Math.max(76, Math.min(130, bl.social_bar_height_px ?? 84));
        const socialBg = bl.social_bar_bg || "rgba(12, 16, 24, 0.86)";
        const socialBorder = bl.social_bar_border_color || "rgba(255,255,255,0.28)";
        const socialText = bl.social_bar_text_color || "#ffffff";
        const showWebsiteStack = bl.social_bar_show_website_stack === true;
        const iconSize = socialHeight >= 96 ? 38 : 28;

        const logoStyle: React.CSSProperties = {
          position: "absolute",
          width: logoWidth,
          filter: "drop-shadow(0 6px 16px rgba(0,0,0,0.75))",
        };
        if (logoPos === "top-right") { logoStyle.top = 74; logoStyle.right = 70; }
        else if (logoPos === "top-left") { logoStyle.top = 74; logoStyle.left = 70; }
        else if (logoPos === "top-center") { logoStyle.top = 74; logoStyle.left = "50%"; logoStyle.transform = "translateX(-50%)"; }
        else if (logoPos === "bottom-right") { logoStyle.bottom = socialHeight + 92; logoStyle.right = 70; }
        else if (logoPos === "bottom-left") { logoStyle.bottom = socialHeight + 92; logoStyle.left = 70; }

        const frameTop = !socialInside && socialPos === "top" ? socialHeight + 66 : 42;
        const frameBottom = !socialInside && socialPos === "bottom" ? socialHeight + 68 : 42;
        const barInsetX = socialInside ? 66 : 52;
        const barEdgeOffset = socialInside ? 64 : 46;

        return (
          <AbsoluteFill style={{ pointerEvents: "none" }}>
            {frameEnabled && (
              <div
                style={{
                  position: "absolute",
                  top: frameTop,
                  left: 42,
                  right: 42,
                  bottom: frameBottom,
                  borderRadius: frameRadius,
                  border: `${frameThick}px solid ${frameColor}`,
                }}
              />
            )}

            {logoPos !== "hidden" && (
              <div style={logoStyle}>
                <Img
                  src={staticFile(props.brand_assets.logo_white)}
                  style={{ width: "100%", height: "auto", objectFit: "contain" }}
                />
              </div>
            )}

            {socialPos !== "hidden" && (
              <div
                style={{
                  position: "absolute",
                  ...(socialPos === "top" ? { top: barEdgeOffset } : { bottom: barEdgeOffset }),
                  left: barInsetX,
                  right: barInsetX,
                  height: socialHeight,
                  backgroundColor: socialBg,
                  borderRadius: 999,
                  border: `${socialInside ? 3 : 2}px solid ${socialBorder}`,
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "center",
                  padding: "0 28px",
                  color: socialText,
                  fontSize: socialHeight >= 96 ? 27 : 23,
                  fontWeight: 700,
                  direction: "ltr",
                  fontFamily: tajawalFont,
                  boxSizing: "border-box",
                }}
              >
                {showWebsiteStack ? (
                  <>
                    <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
                      <Img src={staticFile(props.brand_assets.icon_facebook)} style={{ width: iconSize, height: iconSize }} />
                      <Img src={staticFile(props.brand_assets.icon_youtube)} style={{ width: iconSize, height: iconSize }} />
                      <Img src={staticFile(props.brand_assets.icon_twitter)} style={{ width: iconSize - 2, height: iconSize - 2 }} />
                      <Img src={staticFile(props.brand_assets.icon_instagram)} style={{ width: iconSize, height: iconSize }} />
                    </div>
                    <div
                      style={{
                        display: "flex",
                        flexDirection: "column",
                        alignItems: "center",
                        justifyContent: "center",
                        lineHeight: 1.15,
                        color: socialText,
                      }}
                    >
                      <span style={{ fontSize: 28, fontWeight: 800, letterSpacing: 0.7 }}>{props.social_handle}</span>
                      {props.website && (
                        <span style={{ fontSize: 20, fontWeight: 700, opacity: 0.94 }}>{props.website}</span>
                      )}
                    </div>
                    <div style={{ display: "flex", alignItems: "center", gap: 10, color: socialText }}>
                      <Img
                        src={staticFile(props.brand_assets.icon_phone)}
                        style={{ width: iconSize - 4, height: iconSize - 4, filter: "brightness(0) invert(1)" }}
                      />
                      <span style={{ fontSize: 28, fontWeight: 800 }}>{props.phone}</span>
                    </div>
                  </>
                ) : (
                  <>
                    <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                      <Img src={staticFile(props.brand_assets.icon_facebook)} style={{ width: iconSize, height: iconSize }} />
                      <Img src={staticFile(props.brand_assets.icon_youtube)} style={{ width: iconSize, height: iconSize }} />
                      <Img src={staticFile(props.brand_assets.icon_twitter)} style={{ width: iconSize - 2, height: iconSize - 2 }} />
                      <Img src={staticFile(props.brand_assets.icon_instagram)} style={{ width: iconSize, height: iconSize }} />
                      <span style={{ marginLeft: 6, letterSpacing: 0.6, color: socialText }}>{props.social_handle}</span>
                    </div>
                    <div style={{ display: "flex", alignItems: "center", gap: 8, color: socialText }}>
                      <Img
                        src={staticFile(props.brand_assets.icon_phone)}
                        style={{ width: iconSize - 2, height: iconSize - 2, filter: "brightness(0) invert(1)" }}
                      />
                      <span>{props.phone}</span>
                    </div>
                  </>
                )}
              </div>
            )}
          </AbsoluteFill>
        );
      })()}

      {/* 4. HIGH-CONTRAST SYNCED ARABIC RTL CAPTIONS (Respects brand_layout position & style) */}
      {!isOutro && activeCue && (() => {
        const bl = props.brand_layout || {};
        const vPos = bl.caption_vertical_position || "bottom";
        const cStyle = bl.caption_style || "dark_pill";
        const posStyle: React.CSSProperties =
          vPos === "top" ? { top: 240 } :
          vPos === "center" ? { top: "48%" } :
          vPos === "lower-third" ? { bottom: 380 } :
          { bottom: 240 };

        const boxStyle: React.CSSProperties =
          cStyle === "minimal_shadow"
            ? { padding: "10px 24px", maxWidth: "92%" }
            : cStyle === "accent_pill"
            ? { backgroundColor: props.accent_color, borderRadius: 22, padding: "14px 34px", maxWidth: "92%", boxShadow: "0 12px 32px rgba(0,0,0,0.45)" }
            : cStyle === "broadcast_bar"
            ? { backgroundColor: "rgba(15,23,42,0.92)", borderRight: `10px solid ${props.accent_color}`, borderRadius: 12, padding: "14px 34px", maxWidth: "92%" }
            : { backgroundColor: "rgba(10, 14, 22, 0.82)", border: `3px solid ${props.accent_color}`, borderRadius: 22, padding: "14px 34px", boxShadow: "0 12px 32px rgba(0,0,0,0.55)", maxWidth: "92%" };

        return (
          <div
            style={{
              position: "absolute",
              ...posStyle,
              left: 76,
              right: 76,
              display: "flex",
              justifyContent: "center",
              direction: "rtl",
              unicodeBidi: "plaintext",
              pointerEvents: "none",
            }}
          >
            <div style={boxStyle}>
              <div
                style={{
                  fontSize: 54,
                  fontWeight: 800,
                  color: cStyle === "accent_pill" ? "#0c0f14" : "#ffffff",
                  textAlign: "center",
                  lineHeight: 1.3,
                  textShadow: cStyle === "accent_pill" ? "none" : "0 3px 10px rgba(0,0,0,0.85)",
                }}
              >
                {activeCue.text}
              </div>
            </div>
          </div>
        );
      })()}

      {/* 5. 4-STEM BROADCAST AUDIO ENGINE */}
      {/* Stem 1: Mastered Voiceover (-14 LUFS) with clean 10-frame end safety */}
      <Audio
        src={staticFile(props.voiceover_file)}
        volume={(f) =>
          f >= durationInFrames - 10
            ? interpolate(f, [durationInFrames - 10, durationInFrames], [1.0, 0], {
                extrapolateLeft: "clamp",
                extrapolateRight: "clamp",
              })
            : 1.0
        }
      />

      {/* Stem 2: Mastered BGM (-16 LUFS) with 4-stage dynamic ducking + fast ending fade-out */}
      {props.bgm_file && <Audio src={staticFile(props.bgm_file)} volume={bgmVolume} loop />}

      {/* Stem 3: Mastered Per-Scene Video Natural Ambient Audio (-26 LUFS) with 0.3s fade-in/fade-out */}
      {props.scenes
        .filter((s) => s.role !== "outro" && s.ambient_audio_file)
        .map((s) => {
          const from = Math.round(s.start_sec * fps);
          const dur = Math.max(1, Math.round((s.end_sec - s.start_sec) * fps));
          const fadeF = Math.min(9, Math.floor(dur / 3)); // 0.3s smooth edge crossfade
          return (
            <Sequence key={`amb-${s.scene_id}`} from={from} durationInFrames={dur}>
              <Audio
                src={staticFile(s.ambient_audio_file!)}
                volume={(localF) => {
                  const inGain = interpolate(localF, [0, fadeF], [0, 1], {
                    extrapolateLeft: "clamp",
                    extrapolateRight: "clamp",
                  });
                  const outGain = interpolate(localF, [dur - fadeF, dur], [1, 0], {
                    extrapolateLeft: "clamp",
                    extrapolateRight: "clamp",
                  });
                  return s.ambient_volume * Math.min(inGain, outGain);
                }}
              />
            </Sequence>
          );
        })}

      {/* Stem 4: Mastered Transition SFX (-18 LUFS), muted before final fade-out */}
      {props.sfx_transition_file &&
        props.scenes
          .filter((s) => s.scene_id > 1 && Math.round(s.start_sec * fps) < durationInFrames - 30)
          .map((s) => {
            const cutFrame = Math.max(0, Math.round(s.start_sec * fps) - 4);
            return (
              <Sequence key={`sfx-${s.scene_id}`} from={cutFrame} durationInFrames={36}>
                <Audio src={staticFile(props.sfx_transition_file!)} volume={props.sfx_volume} />
              </Sequence>
            );
          })}
    </AbsoluteFill>
  );
};
