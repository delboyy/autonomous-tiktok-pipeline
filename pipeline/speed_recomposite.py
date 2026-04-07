"""Speed up existing TTS audio and re-composite videos v002-v007.

Uses FFmpeg atempo to speed up audio by SPEED_FACTOR (1.2x),
then re-runs Whisper to get new captions synced to sped-up audio,
then re-composites final video using existing background clips.

Usage:
    python3 -m pipeline.speed_recomposite
    python3 -m pipeline.speed_recomposite --speed 1.3
    python3 -m pipeline.speed_recomposite --videos v260401-003-never-explain v260401-004-intelligence-vs-power
"""
from __future__ import annotations

import argparse
import datetime as dt
import subprocess
from pathlib import Path

from pipeline.captions import generate_captions, save_word_timestamps_json
from pipeline.config import load_config
from pipeline.ffmpeg_composite import composite_tiktok_video

FFMPEG = "/opt/homebrew/opt/ffmpeg-full/bin/ffmpeg"

DEFAULT_VIDEOS = [
    "v260401-002-respect-trick",
    "v260401-003-never-explain",
    "v260401-004-intelligence-vs-power",
    "v260401-005-body-language-decoded",
    "v260401-006-hidden-lesson",
    "v260401-007-silence-negotiation",
]


def speed_up_audio(input_mp3: Path, output_mp3: Path, speed: float) -> None:
    """Use FFmpeg atempo filter to speed up audio without pitch change."""
    # atempo supports 0.5-2.0x; for >2x chain filters
    if speed <= 2.0:
        atempo = f"atempo={speed}"
    else:
        # Chain for >2x (not needed here but good practice)
        atempo = f"atempo=2.0,atempo={speed / 2.0}"

    cmd = [
        FFMPEG, "-y",
        "-i", str(input_mp3),
        "-filter:a", atempo,
        "-q:a", "2",
        str(output_mp3),
    ]
    print(f"  [FFmpeg] Speeding up audio {speed}x -> {output_mp3.name}")
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"FFmpeg atempo failed:\n{proc.stderr}")


def process_video(video_id: str, cfg, speed: float, ts: str) -> dict:
    """Speed up audio, regenerate captions, re-composite one video."""
    root = cfg.root
    audio_dir = root / "content" / "audio" / video_id
    video_dir = root / "content" / "video" / video_id
    final_dir = root / "content" / "final"

    # Find existing original audio (today's date)
    orig_audio = audio_dir / f"{video_id}__{ts}__vo.mp3"
    if not orig_audio.exists():
        # Try finding any vo.mp3
        matches = sorted(audio_dir.glob("*__vo.mp3"))
        if not matches:
            raise FileNotFoundError(f"No audio file found in {audio_dir}")
        orig_audio = matches[-1]
        print(f"  [warn] Using {orig_audio.name} (not today's date)")

    # Find existing background video
    bg_video = video_dir / f"{video_id}__{ts}__bg.mp4"
    if not bg_video.exists():
        matches = sorted(video_dir.glob("*__bg.mp4"))
        if not matches:
            raise FileNotFoundError(f"No bg video found in {video_dir}")
        bg_video = matches[-1]
        print(f"  [warn] Using {bg_video.name}")

    # Output paths (speed in filename)
    speed_str = str(speed).replace(".", "p")
    sped_audio = audio_dir / f"{video_id}__{ts}__vo_{speed_str}x.mp3"
    sped_ass = audio_dir / f"{video_id}__{ts}__captions_{speed_str}x.ass"
    sped_words = audio_dir / f"{video_id}__{ts}__words_{speed_str}x.json"
    output_file = final_dir / f"{video_id}__{ts}__final_{speed_str}x.mp4"

    print(f"\n[{video_id}] Processing at {speed}x speed...")

    # Step 1: Speed up audio
    speed_up_audio(orig_audio, sped_audio, speed)

    # Step 2: Whisper captions on sped-up audio
    print(f"  [Whisper] Generating captions for sped-up audio...")
    words = generate_captions(sped_audio, sped_ass, whisper_model=cfg.whisper_model)
    save_word_timestamps_json(words, sped_words)

    # Step 3: Re-composite
    print(f"  [ffmpeg] Re-compositing final video...")
    composite_tiktok_video(
        bg_video=bg_video,
        audio=sped_audio,
        ass_captions=sped_ass,
        output_file=output_file,
    )

    size_mb = output_file.stat().st_size / (1024 * 1024)
    print(f"  ✓ {output_file.name} ({size_mb:.1f} MB)")
    return {"video_id": video_id, "output": str(output_file), "size_mb": size_mb}


def main() -> None:
    parser = argparse.ArgumentParser(description="Speed up audio and re-composite TikTok videos")
    parser.add_argument("--speed", type=float, default=1.2, help="Speed factor (default 1.2)")
    parser.add_argument("--videos", nargs="*", default=DEFAULT_VIDEOS, help="Video IDs to process")
    args = parser.parse_args()

    cfg = load_config()
    ts = dt.datetime.now().strftime("%Y%m%d")
    speed = args.speed

    print(f"Speed-recompositing {len(args.videos)} videos at {speed}x...\n")
    results = []
    errors = []

    for vid in args.videos:
        try:
            result = process_video(vid, cfg, speed, ts)
            results.append(result)
        except Exception as e:
            msg = f"FAILED {vid}: {e}"
            print(msg)
            errors.append(msg)

    print("\n" + "=" * 60)
    print(f"COMPLETE: {len(results)}/{len(args.videos)} videos processed")
    for r in results:
        print(f"  ✓ {r['video_id']} -> {r['output']} ({r['size_mb']:.1f} MB)")
    if errors:
        print("\nFailed:")
        for e in errors:
            print(f"  ✗ {e}")


if __name__ == "__main__":
    main()
