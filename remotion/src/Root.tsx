import React from "react";
import { Composition } from "remotion";
import { TikTokVideo } from "./TikTokVideo";
import { TikTokVideoProps } from "./types";

/**
 * Remotion root: registers the TikTokVideo composition.
 *
 * Props are injected at render time via --props (JSON file or inline JSON).
 * See pipeline/remotion_render.py for how the Python pipeline calls this.
 */
export const RemotionRoot: React.FC = () => {
  return (
    <Composition
      id="TikTokVideo"
      component={TikTokVideo}
      durationInFrames={900}   // 30s default; overridden at render time
      fps={30}
      width={1080}
      height={1920}
      defaultProps={
        {
          videoSrc: "https://commondatastorage.googleapis.com/gtv-videos-bucket/sample/BigBuckBunny.mp4",
          audioSrc: "",
          words: [],
          durationSeconds: 30,
          wordsPerLine: 4,
        } as TikTokVideoProps
      }
      calculateMetadata={async ({ props }) => {
        const duration = (props as TikTokVideoProps).durationSeconds ?? 30;
        return {
          durationInFrames: Math.ceil(duration * 30),
          fps: 30,
          width: 1080,
          height: 1920,
        };
      }}
    />
  );
};
