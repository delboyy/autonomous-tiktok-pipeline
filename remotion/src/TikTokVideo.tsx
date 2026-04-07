import React from "react";
import {
  AbsoluteFill,
  Audio,
  Video,
  staticFile,
  useVideoConfig,
} from "remotion";
import { TikTokVideoProps } from "./types";
import { CaptionLine } from "./CaptionLine";

function resolveAsset(src: string): string {
  // If it's already a full URL, pass through as-is
  if (src.startsWith("http://") || src.startsWith("https://")) return src;
  // Otherwise treat as a path relative to public dir
  return staticFile(src);
}

/**
 * Main TikTok composition:
 *  - Full-screen background video (9:16)
 *  - Voiceover audio track
 *  - Animated word-by-word captions at the bottom
 */
export const TikTokVideo: React.FC<TikTokVideoProps> = ({
  videoSrc,
  audioSrc,
  words,
  wordsPerLine = 4,
}) => {
  const { width, height } = useVideoConfig();

  return (
    <AbsoluteFill style={{ backgroundColor: "#000000" }}>
      {/* Background video layer */}
      <Video
        src={resolveAsset(videoSrc)}
        style={{
          width,
          height,
          objectFit: "cover",
        }}
      />

      {/* Voiceover audio */}
      <Audio src={resolveAsset(audioSrc)} />

      {/* Animated captions */}
      <CaptionLine words={words} wordsPerLine={wordsPerLine} />
    </AbsoluteFill>
  );
};
