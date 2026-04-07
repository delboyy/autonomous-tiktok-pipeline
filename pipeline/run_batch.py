from __future__ import annotations

import argparse
import datetime as dt
from pathlib import Path

import yaml

from pipeline.config import load_config
from pipeline.elevenlabs_client import generate_voice
from pipeline.io_utils import ensure_dir
from pipeline.stitcher import stitch_video
from pipeline.visuals import generate_visuals


def load_manifest(path: Path) -> dict:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"Invalid manifest format: {path}")
    return data


def process_video(manifest_path: Path) -> None:
    cfg = load_config()
    manifest = load_manifest(manifest_path)

    video_id = manifest["video_id"]
    script_file = cfg.root / manifest["script_path"]
    voice_id = manifest.get("voice_id", cfg.default_voice_id)
    prompts = manifest.get("visual_prompts", [])
    if not prompts:
        raise ValueError(f"No visual_prompts in manifest: {manifest_path}")

    audio_dir = cfg.root / "content" / "audio" / video_id
    visuals_dir = cfg.root / "content" / "visuals" / video_id
    temp_video_dir = cfg.root / "content" / "video" / video_id
    final_dir = cfg.root / "content" / "final"

    for d in [audio_dir, visuals_dir, temp_video_dir, final_dir]:
        ensure_dir(d)

    script_text = script_file.read_text(encoding="utf-8").strip()
    if not script_text:
        raise ValueError(f"Script is empty: {script_file}")

    ts = dt.datetime.now().strftime("%Y%m%d")
    audio_file = audio_dir / f"{video_id}__{ts}__vo.mp3"
    output_file = final_dir / f"{video_id}__{ts}__final.mp4"

    print(f"[{video_id}] Generating voice...")
    generate_voice(cfg, script_text=script_text, voice_id=voice_id, output_file=audio_file)

    print(f"[{video_id}] Generating visuals ({cfg.visual_provider})...")
    images = generate_visuals(cfg, prompts=prompts, out_dir=visuals_dir)

    print(f"[{video_id}] Stitching final video...")
    stitch_video(cfg, audio_file=audio_file, images=images, temp_dir=temp_video_dir, output_file=output_file)

    print(f"[{video_id}] Done: {output_file}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Batch content production pipeline")
    parser.add_argument(
        "--manifest-dir",
        default="content/manifests",
        help="Directory with .yaml manifests",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=10,
        help="Max number of videos to process in one run",
    )
    args = parser.parse_args()

    manifest_dir = Path(args.manifest_dir)
    manifests = sorted(manifest_dir.glob("*.yaml"))[: args.limit]
    if not manifests:
        print("No manifests found.")
        return

    print(f"Processing {len(manifests)} video(s)...")
    for manifest in manifests:
        try:
            process_video(manifest)
        except Exception as exc:
            print(f"FAILED {manifest.name}: {exc}")


if __name__ == "__main__":
    main()
