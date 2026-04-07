"""Resume clip generation from a specific clip index.

Usage:
    python3 -m pipeline.resume_clips --video-id v260401-001-ceo-manipulation --start-clip 3 \
        --prompts "prompt3" "prompt4" "prompt5"
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from pipeline.config import load_config
from pipeline.fal_client import generate_video_clip


def main() -> None:
    parser = argparse.ArgumentParser(description="Resume clip generation from a specific index")
    parser.add_argument("--video-id", required=True)
    parser.add_argument("--start-clip", type=int, required=True)
    parser.add_argument("--prompts", nargs="+", required=True)
    args = parser.parse_args()

    cfg = load_config()
    visuals_dir = cfg.root / "content" / "visuals" / args.video_id
    visuals_dir.mkdir(parents=True, exist_ok=True)

    for i, prompt in enumerate(args.prompts):
        clip_num = args.start_clip + i
        out_file = visuals_dir / f"clip-{clip_num:02d}.mp4"
        if out_file.exists():
            print(f"Clip {clip_num} already exists, skipping: {out_file}")
            continue
        print(f"\nGenerating clip {clip_num}: {prompt[:60]}...")
        generate_video_clip(cfg, prompt, out_file, duration=cfg.fal_clip_duration, timeout=900.0)
        print(f"  Saved: {out_file}")

    print("\nDone.")


if __name__ == "__main__":
    main()
