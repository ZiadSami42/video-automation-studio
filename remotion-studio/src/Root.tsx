import React from "react";
import { Composition } from "remotion";
import { ArabicReel } from "./ArabicReel";
import { ArabicReelProps } from "./types";
import defaultProps from "./video_props.json";

export const RemotionRoot: React.FC = () => {
  const props = defaultProps as ArabicReelProps;
  const durationInFrames = Math.max(
    30,
    Math.ceil(props.total_duration_sec * props.fps)
  );

  return (
    <>
      <Composition
        id="ArabicReel"
        component={ArabicReel as unknown as React.FC<Record<string, unknown>>}
        durationInFrames={durationInFrames}
        fps={props.fps}
        width={1080}
        height={1920}
        defaultProps={props as unknown as Record<string, unknown>}
      />
      <Composition
        id="ArabicReelTinyQA"
        component={ArabicReel as unknown as React.FC<Record<string, unknown>>}
        durationInFrames={durationInFrames}
        fps={props.fps}
        width={1080}
        height={1920}
        defaultProps={props as unknown as Record<string, unknown>}
      />
    </>
  );
};
