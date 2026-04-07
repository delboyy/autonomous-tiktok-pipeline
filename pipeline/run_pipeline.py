"""Full TikTok video production pipeline (Fish Audio + fal.ai + Remotion).

Pipeline flow per manifest:
  Script JSON / .txt
      ↓
  Fish Audio TTS  → voiceover MP3
      ↓
  Whisper         → word timestamps + ASS captions
      ↓
  fal.ai          → AI background video clips (Kling 2.5 Turbo)
      ↓
  ffmpeg          → concatenate clips into single background.mp4
      ↓
  Remotion        → composite (video + audio + animated captions) → final MP4

Usage:
    python3 -m pipeline.run_pipeline --manifest content/manifests/v260331-001-ai-replacement.yaml
    python3 -m pipeline.run_pipeline --manifest-dir content/manifests --limit 3

Env vars required (set in .env):
    FISH_AUDIO_API_KEY      - Fish Audio API key
    FAL_API_KEY             - fal.ai API key
    (optional) FISH_AUDIO_REFERENCE_ID - voice model ID
    (optional) WHISPER_MODEL - tiny/base/small/medium/large (default: base)
    (optional) FAL_CLIP_DURATION - 5 or 10 seconds per clip (default: 5)
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import subprocess
import sys
from pathlib import Path

import yaml

from pipeline.config import load_config
from pipeline.captions import generate_captions, save_word_timestamps_json
from pipeline.fal_client import generate_video_clips
from pipeline.fish_audio_client import generate_voice_fish
from pipeline.ffmpeg_composite import composite_tiktok_video
from pipeline.io_utils import ensure_dir, probe_duration_seconds, run_cmd


def _extract_primary_tts_text(script_file: Path) -> str:
    """Return only the PRIMARY section narration text for TTS.

    Strips timestamp brackets like [0:00-0:03], metadata lines (HOOK:,
    SCRIPT:, ESTIMATED, etc.), and everything from ALTERNATIVE 1 onwards.
    """
    text = script_file.read_text(encoding="utf-8")
    alt_match = re.search(r"\nALTERNATIVE\s+1", text)
    if alt_match:
        text = text[: alt_match.start()]
    lines = text.splitlines()
    clean: list[str] = []
    for line in lines:
        line = re.sub(r"\[\d+:\d+-\d+:\d+\]\s*", "", line).strip()
        if re.match(
            r"^(PRIMARY|HOOK:|SCRIPT:|ESTIMATED|PSYCHOLOGICAL|MONETIZATION)",
            line,
            re.IGNORECASE,
        ):
            continue
        if line:
            clean.append(line)
    return " ".join(clean).strip()


def load_manifest(path: Path) -> dict:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"Invalid manifest format: {path}")
    return data


def _concat_video_clips(clips: list[Path], out_file: Path, temp_dir: Path) -> None:
    """ffmpeg-concat a list of mp4 clips into a single video file."""
    if len(clips) == 1:
        # Single clip - just copy
        run_cmd(["ffmpeg", "-y", "-i", str(clips[0]), "-c", "copy", str(out_file)])
        return

    concat_list = temp_dir / "clips_concat.txt"
    concat_list.write_text(
        "\n".join(f"file '{c.resolve()}'" for c in clips),
        encoding="utf-8",
    )
    run_cmd([
        "ffmpeg", "-y",
        "-f", "concat", "-safe", "0",
        "-i", str(concat_list),
        "-c", "copy",
        str(out_file),
    ])


def process_video(manifest_path: Path, *, skip_tts: bool = False, skip_video: bool = False) -> None:
    """Process a single manifest through the full pipeline."""
    cfg = load_config()
    manifest = load_manifest(manifest_path)

    video_id: str = manifest["video_id"]
    script_file = cfg.root / manifest["script_path"]
    prompts: list[str] = manifest.get("visual_prompts", [])

    if not prompts:
        raise ValueError(f"No visual_prompts in manifest: {manifest_path}")

    # ── Directories ──────────────────────────────────────────────────────────
    audio_dir = cfg.root / "content" / "audio" / video_id
    visuals_dir = cfg.root / "content" / "visuals" / video_id
    temp_video_dir = cfg.root / "content" / "video" / video_id
    final_dir = cfg.root / "content" / "final"

    for d in [audio_dir, visuals_dir, temp_video_dir, final_dir]:
        ensure_dir(d)

    ts = dt.datetime.now().strftime("%Y%m%d")
    audio_file = audio_dir / f"{video_id}__{ts}__vo.mp3"
    ass_file = audio_dir / f"{video_id}__{ts}__captions.ass"
    words_json = audio_dir / f"{video_id}__{ts}__words.json"
    bg_video_file = temp_video_dir / f"{video_id}__{ts}__bg.mp4"
    output_file = final_dir / f"{video_id}__{ts}__final.mp4"

    script_text = _extract_primary_tts_text(script_file)
    if not script_text:
        raise ValueError(f"Script is empty: {script_file}")

    # ── Step 1: Fish Audio TTS ───────────────────────────────────────────────
    if not skip_tts or not audio_file.exists():
        print(f"\n[{video_id}] Step 1/5: Fish Audio TTS...")
        if not cfg.fish_audio_api_key:
            raise ValueError(
                "FISH_AUDIO_API_KEY not set. Add it to .env to use Fish Audio TTS."
            )
        tts_speed = manifest.get("tts_speed") or cfg.tts_speed
        generate_voice_fish(cfg, script_text=script_text, output_file=audio_file, speed=tts_speed)
        print(f"  → {audio_file}")
    else:
        print(f"\n[{video_id}] Step 1/5: Using existing audio {audio_file.name}")

    # ── Step 2: Whisper caption timing ──────────────────────────────────────
    print(f"\n[{video_id}] Step 2/5: Whisper caption timing...")
    words = generate_captions(
        audio_file,
        ass_file,
        whisper_model=cfg.whisper_model,
    )
    save_word_timestamps_json(words, words_json)
    print(f"  → {ass_file}")

    # ── Step 3: fal.ai video generation ────────────────────────────────────
    if not skip_video or not bg_video_file.exists():
        print(f"\n[{video_id}] Step 3/5: fal.ai video generation ({len(prompts)} clips)...")
        if not cfg.fal_api_key:
            raise ValueError(
                "FAL_API_KEY not set. Add it to .env to use fal.ai video generation."
            )
        clips = generate_video_clips(
            cfg,
            prompts=prompts,
            out_dir=visuals_dir,
            duration=cfg.fal_clip_duration,
        )
        print(f"\n  Concatenating {len(clips)} clip(s) -> {bg_video_file.name}...")
        _concat_video_clips(clips, bg_video_file, temp_video_dir)
        print(f"  → {bg_video_file}")
    else:
        print(f"\n[{video_id}] Step 3/5: Using existing background video {bg_video_file.name}")

    # ── Step 4: Determine audio duration ────────────────────────────────────
    print(f"\n[{video_id}] Step 4/5: Measuring audio duration...")
    duration_seconds = probe_duration_seconds(audio_file)
    print(f"  → {duration_seconds:.2f}s")

    # ── Step 5: ffmpeg composite (scale + captions + audio) ──────────────────
    print(f"\n[{video_id}] Step 5/5: ffmpeg composite (captions + audio)...")
    composite_tiktok_video(
        bg_video=bg_video_file,
        audio=audio_file,
        ass_captions=ass_file,
        output_file=output_file,
    )

    print(f"\n[{video_id}] ✓ Complete: {output_file}")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Full TikTok pipeline: Fish Audio + fal.ai + Remotion"
    )
    grp = parser.add_mutually_exclusive_group(required=True)
    grp.add_argument("--manifest", type=Path, help="Path to a single .yaml manifest")
    grp.add_argument("--manifest-dir", type=Path, help="Directory with .yaml manifests")
    parser.add_argument(
        "--limit", type=int, default=10, help="Max manifests to process (batch mode)"
    )
    parser.add_argument(
        "--skip-tts", action="store_true", help="Skip TTS if audio file already exists"
    )
    parser.add_argument(
        "--skip-video", action="store_true", help="Skip fal.ai if bg video already exists"
    )
    args = parser.parse_args()

    if args.manifest:
        manifests = [args.manifest]
    else:
        manifests = sorted(args.manifest_dir.glob("*.yaml"))[: args.limit]

    if not manifests:
        print("No manifests found.")
        sys.exit(1)

    print(f"Processing {len(manifests)} video(s)...\n")
    errors: list[str] = []
    for manifest in manifests:
        try:
            process_video(
                manifest,
                skip_tts=args.skip_tts,
                skip_video=args.skip_video,
            )
        except Exception as exc:
            msg = f"FAILED {manifest.name}: {exc}"
            print(msg)
            errors.append(msg)

    if errors:
        print("\nFailed videos:")
        for e in errors:
            print(f"  {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
