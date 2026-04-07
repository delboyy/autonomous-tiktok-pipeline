"""Fix video durations for v260401-003 through v260401-007.

Root cause: TTS was run on the full script file (including ALTERNATIVE 1 and
ALTERNATIVE 2 sections), producing ~200s audio. Only the PRIMARY section text
should be used.

This script:
1. Extracts the PRIMARY section text from each script file.
2. Re-runs Fish Audio TTS to produce a correctly-sized audio file (~40-50s).
3. Re-runs Whisper to generate synced captions.
4. Re-composites the final video using existing background clips.
"""
from __future__ import annotations

import re
import datetime as dt
import sys
from pathlib import Path

# Ensure the TIKTOK project root is on sys.path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from pipeline.captions import generate_captions, save_word_timestamps_json
from pipeline.config import load_config
from pipeline.ffmpeg_composite import composite_tiktok_video
from pipeline.fish_audio_client import generate_voice_fish
from pipeline.io_utils import probe_duration_seconds


SLUGS = [
    "v260401-003-never-explain",
    "v260401-004-intelligence-vs-power",
    "v260401-005-body-language-decoded",
    "v260401-006-hidden-lesson",
    "v260401-007-silence-negotiation",
]

VOICE_ID = "EXAVITQu4vr4xnSDxMaL"  # from manifest voice_id field


def extract_primary_tts_text(script_file: Path) -> str:
    """Extract only the PRIMARY section narration text for TTS.

    Strips timestamp markers like [0:00-0:03], metadata lines, and everything
    from ALTERNATIVE 1 onwards.
    """
    text = script_file.read_text(encoding="utf-8")

    # Trim to PRIMARY section only
    alt_match = re.search(r"\nALTERNATIVE\s+1", text)
    if alt_match:
        text = text[: alt_match.start()]

    lines = text.splitlines()
    clean: list[str] = []
    for line in lines:
        # Strip timestamp brackets
        line = re.sub(r"\[\d+:\d+-\d+:\d+\]\s*", "", line).strip()
        # Skip metadata lines
        if re.match(
            r"^(PRIMARY|HOOK:|SCRIPT:|ESTIMATED|PSYCHOLOGICAL|MONETIZATION)",
            line,
            re.IGNORECASE,
        ):
            continue
        if line:
            clean.append(line)

    return " ".join(clean)


def fix_video(slug: str, cfg, *, force_tts: bool = True) -> None:
    ts = "20260402"  # keep original datestamp for file naming consistency

    audio_dir = ROOT / "content" / "audio" / slug
    video_dir = ROOT / "content" / "video" / slug
    final_dir = ROOT / "content" / "final"

    audio_file = audio_dir / f"{slug}__{ts}__vo.mp3"
    ass_file = audio_dir / f"{slug}__{ts}__captions.ass"
    words_json = audio_dir / f"{slug}__{ts}__words.json"
    bg_video = video_dir / f"{slug}__{ts}__bg.mp4"
    output_file = final_dir / f"{slug}__{ts}__final.mp4"

    script_file = ROOT / "content" / "scripts" / f"{slug}.txt"
    if not script_file.exists():
        print(f"  [ERROR] Script not found: {script_file}")
        return

    if not bg_video.exists():
        print(f"  [ERROR] Background video not found: {bg_video}")
        return

    # Step 1: Extract primary TTS text
    print(f"\n[{slug}] Extracting PRIMARY script text...")
    tts_text = extract_primary_tts_text(script_file)
    words = len(tts_text.split())
    print(f"  → {words} words")

    # Step 2: Re-generate TTS audio
    if force_tts or not audio_file.exists():
        print(f"[{slug}] Generating TTS audio...")
        generate_voice_fish(cfg, script_text=tts_text, output_file=audio_file)
        dur = probe_duration_seconds(audio_file)
        print(f"  → {audio_file.name} ({dur:.2f}s)")
    else:
        dur = probe_duration_seconds(audio_file)
        print(f"[{slug}] Using existing audio ({dur:.2f}s)")

    # Step 3: Re-generate captions
    print(f"[{slug}] Generating captions (Whisper)...")
    word_timestamps = generate_captions(
        audio_file,
        ass_file,
        whisper_model=cfg.whisper_model,
    )
    save_word_timestamps_json(word_timestamps, words_json)
    print(f"  → {ass_file.name}")

    # Step 4: Re-composite final video
    print(f"[{slug}] Compositing final video...")
    composite_tiktok_video(
        bg_video=bg_video,
        audio=audio_file,
        ass_captions=ass_file,
        output_file=output_file,
    )

    final_dur = probe_duration_seconds(output_file)
    size_mb = output_file.stat().st_size / (1024 * 1024)
    print(f"  → {output_file.name}: {final_dur:.2f}s | {size_mb:.1f}MB")


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="Fix video durations for v003-v007")
    parser.add_argument(
        "--slugs",
        nargs="*",
        default=SLUGS,
        help="Specific slugs to fix (default: all 5)",
    )
    parser.add_argument(
        "--skip-tts",
        action="store_true",
        help="Skip TTS re-generation if audio file already exists",
    )
    args = parser.parse_args()

    cfg = load_config()

    print(f"Fixing {len(args.slugs)} video(s)...\n")
    errors: list[str] = []

    for slug in args.slugs:
        try:
            fix_video(slug, cfg, force_tts=not args.skip_tts)
        except Exception as exc:
            msg = f"FAILED {slug}: {exc}"
            print(f"\n{msg}")
            errors.append(msg)

    print("\n=== Summary ===")
    for slug in args.slugs:
        final = ROOT / "content" / "final" / f"{slug}__20260402__final.mp4"
        if final.exists():
            dur = probe_duration_seconds(final)
            size_mb = final.stat().st_size / (1024 * 1024)
            status = "OK" if 35 <= dur <= 65 else "WARN"
            print(f"  [{status}] {slug}: {dur:.2f}s | {size_mb:.1f}MB")
        else:
            print(f"  [MISS] {slug}: output not found")

    if errors:
        print("\nErrors:")
        for e in errors:
            print(f"  {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
