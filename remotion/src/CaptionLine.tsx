import React from "react";
import { useCurrentFrame, useVideoConfig, interpolate } from "remotion";
import { WordTimestamp } from "./types";

interface CaptionLineProps {
  words: WordTimestamp[];
  wordsPerLine: number;
}

interface CaptionGroup {
  text: string;
  startFrame: number;
  endFrame: number;
}

function groupWords(
  words: WordTimestamp[],
  wordsPerLine: number,
  fps: number
): CaptionGroup[] {
  const groups: CaptionGroup[] = [];
  for (let i = 0; i < words.length; i += wordsPerLine) {
    const chunk = words.slice(i, i + wordsPerLine);
    groups.push({
      text: chunk.map((w) => w.word).join(" "),
      startFrame: Math.round(chunk[0].start * fps),
      endFrame: Math.round(chunk[chunk.length - 1].end * fps),
    });
  }
  return groups;
}

export const CaptionLine: React.FC<CaptionLineProps> = ({
  words,
  wordsPerLine,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const groups = groupWords(words, wordsPerLine, fps);

  const activeGroup = groups.find(
    (g) => frame >= g.startFrame && frame <= g.endFrame
  );

  if (!activeGroup) return null;

  // Fade in over 4 frames
  const opacity = interpolate(
    frame,
    [activeGroup.startFrame, activeGroup.startFrame + 4],
    [0, 1],
    { extrapolateLeft: "clamp", extrapolateRight: "clamp" }
  );

  return (
    <div
      style={{
        position: "absolute",
        bottom: 160,
        left: 0,
        right: 0,
        display: "flex",
        justifyContent: "center",
        alignItems: "center",
        opacity,
        padding: "0 40px",
      }}
    >
      <div
        style={{
          backgroundColor: "rgba(0, 0, 0, 0.65)",
          borderRadius: 12,
          padding: "12px 28px",
          maxWidth: "90%",
        }}
      >
        <span
          style={{
            color: "#FFFFFF",
            fontSize: 72,
            fontFamily: "Arial, sans-serif",
            fontWeight: 900,
            textAlign: "center",
            lineHeight: 1.2,
            letterSpacing: "-0.5px",
            textShadow: "2px 2px 6px rgba(0,0,0,0.8)",
            display: "block",
          }}
        >
          {activeGroup.text}
        </span>
      </div>
    </div>
  );
};
