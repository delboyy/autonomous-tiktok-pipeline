"""ffmpeg-based final composite step.

Replaces Remotion for the final compositing step:
  - Scales background video to 1080x1920 (pillarbox if needed)
  - Overlays ASS captions using libass
  - Mixes in the voiceover audio track
  - Outputs final H.264 MP4 ready for TikTok upload

Requires: ffmpeg-full (brew install ffmpeg-full) for libass subtitle support.
Falls back to plain ffmpeg (no captions) if ffmpeg-full is not available.
"""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

FFMPEG_FULL = "/opt/homebrew/opt/ffmpeg-full/bin/ffmpeg"
FFMPEG_FALLBACK = "ffmpeg"


def _ffmpeg_bin() -> str:
    if Path(FFMPEG_FULL).exists():
        return FFMPEG_FULL
    return shutil.which(FFMPEG_FALLBACK) or FFMPEG_FALLBACK


def composite_tiktok_video(
    bg_video: Path,
    audio: Path,
    ass_captions: Path,
    output_file: Path,
    *,
    width: int = 1080,
    height: int = 1920,
    crf: int = 22,
    preset: str = "fast",
) -> None:
    """Composite background video + voiceover + ASS captions into final MP4.

    Args:
        bg_video: Background video file (any resolution).
        audio: Voiceover MP3/AAC file.
        ass_captions: ASS subtitle file from Whisper captions.
        output_file: Destination MP4 path.
        width: Output width in pixels (default 1080).
        height: Output height in pixels (default 1920).
        crf: H.264 CRF quality (default 22, lower = better quality).
        preset: H.264 encoding preset (default "fast").
    """
    output_file.parent.mkdir(parents=True, exist_ok=True)

    ffmpeg = _ffmpeg_bin()
    has_libass = Path(FFMPEG_FULL).exists()

    scale_filter = (
        f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
        f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2"
    )

    if has_libass:
        vf = f"{scale_filter},ass={ass_captions}"
    else:
        # No libass — output without captions, log a warning
        print("  [ffmpeg] WARNING: ffmpeg-full not found, rendering without captions")
        vf = scale_filter

    cmd = [
        ffmpeg,
        "-stream_loop", "-1",
        "-i", str(bg_video),
        "-i", str(audio),
        "-vf", vf,
        "-map", "0:v",
        "-map", "1:a",
        "-c:v", "libx264",
        "-preset", preset,
        "-crf", str(crf),
        "-movflags", "+faststart",
        "-c:a", "aac",
        "-b:a", "128k",
        "-shortest",
        str(output_file),
        "-y",
    ]

    print(f"  [ffmpeg] Compositing -> {output_file.name}")
    proc = subprocess.run(cmd, capture_output=True, text=True)

    if proc.returncode != 0:
        raise RuntimeError(
            f"ffmpeg composite failed:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
        )

    print(f"  [ffmpeg] Done: {output_file}")
