"""Dark-stoic classical painting format pipeline (Format #2).

Produces TikTok-ready videos using:
  - Fish Audio S2 deepest voice for TTS
  - Public domain classical paintings (Met Museum / Artvee) as visuals
  - Hard-cut FFmpeg assembly: 0.5s per image, no transitions
  - Burned-in 3–5 word text fragments at timestamp markers
  - Black background, 9:16 aspect ratio, 1080x1920

This runs ALONGSIDE the existing fal.ai pipeline (run_pipeline.py).
Do NOT modify run_pipeline.py — this is Format #2 only.

Usage:
    python3 -m pipeline.run_classical_format --manifest content/manifests/classical/v260404-001-power.yaml
    python3 -m pipeline.run_classical_format --manifest-dir content/manifests/classical --limit 5

Manifest format:
    video_id: v260404-001-power
    script_path: content/scripts/v260401-004-intelligence-vs-power.txt
    theme: power                          # drives art selection
    text_fragments:                       # 3-5 word overlays per timestamp
      - time: 2.0
        text: "They never say it."
      - time: 6.5
        text: "They just do it."
    art_source: met                       # met | artvee | both
    art_count: 60                         # images to fetch (0.5s each = 30s)
    voice_reference_id: ""               # Fish Audio deep voice ID (optional)
    tts_speed: null                       # null = default speed

Env vars required:
    FISH_AUDIO_API_KEY         - Fish Audio API key
    (optional) FISH_AUDIO_REFERENCE_ID  - deep voice clone reference ID
    (optional) WHISPER_MODEL   - tiny/base/small/medium/large (default: base)
"""
from __future__ import annotations

import argparse
import datetime as dt
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml

from pipeline.config import load_config
from pipeline.captions import generate_captions, save_word_timestamps_json
from pipeline.classical_art_scraper import fetch_classical_images, detect_theme
from pipeline.fish_audio_client import generate_voice_fish
from pipeline.io_utils import ensure_dir, probe_duration_seconds, run_cmd

# ── Fish Audio deep voice reference IDs ──────────────────────────────────────
# Override with FISH_AUDIO_REFERENCE_ID env var or manifest voice_reference_id
# S2 model: select the deepest, most authoritative available voice
DEEP_VOICE_REFERENCE_ID = "fe0b21aebda94c06846762e5d0e9daa9"  # Deep Male - authoritative

FFMPEG_FULL = "/opt/homebrew/opt/ffmpeg-full/bin/ffmpeg"
FFMPEG_FALLBACK = "ffmpeg"


def _ffmpeg_bin() -> str:
    if Path(FFMPEG_FULL).exists():
        return FFMPEG_FULL
    return shutil.which(FFMPEG_FALLBACK) or FFMPEG_FALLBACK


def _load_manifest(path: Path) -> dict:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"Invalid manifest format: {path}")
    return data


def _extract_script_text(script_file: Path) -> str:
    """Extract clean narration text (strip metadata, timestamps, alternatives)."""
    import re
    text = script_file.read_text(encoding="utf-8")
    # Cut at ALTERNATIVE 1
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


def build_image_slideshow(
    images: list[Path],
    audio_duration: float,
    out_file: Path,
    *,
    width: int = 1080,
    height: int = 1920,
    image_duration: float = 0.5,
) -> None:
    """Assemble images into a hard-cut slideshow video matching audio duration.

    Each image shows for exactly `image_duration` seconds (default 0.5s).
    Images are scaled and padded (letterbox/pillarbox) to fill 9:16.
    Black background. No transitions — hard cuts only.

    Args:
        images: Ordered list of image paths.
        audio_duration: Total audio length in seconds (determines video length).
        out_file: Output video file path (silent — audio added separately).
        width: Output width (default 1080).
        height: Output height (default 1920).
        image_duration: Seconds each image displays (default 0.5).
    """
    if not images:
        raise ValueError("No images provided for slideshow assembly")

    ffmpeg = _ffmpeg_bin()
    out_file.parent.mkdir(parents=True, exist_ok=True)

    # Calculate how many images we need; cycle if we have fewer than required
    needed = max(1, int(audio_duration / image_duration) + 1)
    cycled_images: list[Path] = []
    while len(cycled_images) < needed:
        cycled_images.extend(images)
    cycled_images = cycled_images[:needed]

    # Build ffmpeg concat file with explicit durations
    with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False) as f:
        concat_file = Path(f.name)
        for img in cycled_images:
            f.write(f"file '{img.resolve()}'\n")
            f.write(f"duration {image_duration}\n")
        # ffmpeg concat requires the last file listed twice (without duration) to flush
        f.write(f"file '{cycled_images[-1].resolve()}'\n")

    # Scale + pad to 9:16 with black background
    scale_filter = (
        f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
        f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:black"
    )

    cmd = [
        ffmpeg,
        "-f", "concat",
        "-safe", "0",
        "-i", str(concat_file),
        "-vf", scale_filter,
        "-c:v", "libx264",
        "-preset", "fast",
        "-crf", "22",
        "-r", "30",
        "-pix_fmt", "yuv420p",
        "-movflags", "+faststart",
        str(out_file),
        "-y",
    ]

    print(f"  [slideshow] Assembling {len(cycled_images)} images -> {out_file.name}")
    proc = subprocess.run(cmd, capture_output=True, text=True)
    concat_file.unlink(missing_ok=True)

    if proc.returncode != 0:
        raise RuntimeError(
            f"FFmpeg slideshow failed:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
        )


def _build_text_fragments_filter(
    fragments: list[dict],
    width: int = 1080,
    height: int = 1920,
) -> str:
    """Build FFmpeg drawtext filter chain for text fragment burn-in.

    Args:
        fragments: List of {"time": float, "text": str} dicts.
        width: Video width.
        height: Video height.

    Returns:
        FFmpeg filter string for -vf.
    """
    if not fragments:
        return ""

    filters = []
    font_size = 48
    # Use system font path that exists on macOS
    # On Linux: /usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf
    font_candidates = [
        "/System/Library/Fonts/Helvetica.ttc",
        "/System/Library/Fonts/HelveticaNeue.ttc",
        "/System/Library/Fonts/SFNSDisplay.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ]
    font_path = next((f for f in font_candidates if Path(f).exists()), "")

    for i, frag in enumerate(fragments):
        t_start = float(frag["time"])
        t_end = t_start + 2.5  # each fragment shows for 2.5 seconds
        text = frag["text"].replace("'", "\\'").replace(":", "\\:")

        # Font options
        if font_path:
            font_opt = f"fontfile='{font_path}'"
        else:
            font_opt = "font='Helvetica'"

        # Commas inside FFmpeg filter option values (like between() args) must be
        # escaped with \, otherwise the filter graph parser treats them as filter
        # separators and raises "No such filter: '<value>'" errors.
        dt_filter = (
            f"drawtext={font_opt}"
            f":text='{text}'"
            f":fontsize={font_size}"
            f":fontcolor=white"
            f":bordercolor=black"
            f":borderw=4"
            f":x=60"
            f":y=(h-text_h)/2"
            f":enable='between(t\\,{t_start}\\,{t_end})'"
        )
        filters.append(dt_filter)

    return ",".join(filters)


def composite_classical_video(
    slideshow: Path,
    audio: Path,
    ass_captions: Path | None,
    output_file: Path,
    text_fragments: list[dict] | None = None,
    *,
    width: int = 1080,
    height: int = 1920,
) -> None:
    """Composite slideshow + audio + captions + text fragments into final MP4.

    Args:
        slideshow: Silent slideshow video from build_image_slideshow().
        audio: Fish Audio TTS MP3.
        ass_captions: ASS subtitle file (from Whisper). Pass None to skip.
        output_file: Final output MP4 path.
        text_fragments: List of {"time": float, "text": str} for burn-in text.
        width: Output width.
        height: Output height.
    """
    ffmpeg = _ffmpeg_bin()
    output_file.parent.mkdir(parents=True, exist_ok=True)

    has_libass = Path(FFMPEG_FULL).exists()

    # Build video filter chain
    vf_parts = []

    # Add ASS captions if available
    if ass_captions and ass_captions.exists() and has_libass:
        vf_parts.append(f"ass={ass_captions}")
    elif ass_captions and not has_libass:
        print("  [composite] WARNING: ffmpeg-full not found, skipping ASS captions")

    # Add burned-in text fragments
    if text_fragments:
        frag_filter = _build_text_fragments_filter(text_fragments, width, height)
        if frag_filter:
            vf_parts.append(frag_filter)

    cmd = [
        ffmpeg,
        "-i", str(slideshow),
        "-i", str(audio),
        "-map", "0:v",
        "-map", "1:a",
        "-c:v", "libx264",
        "-preset", "fast",
        "-crf", "22",
        "-movflags", "+faststart",
        "-c:a", "aac",
        "-b:a", "128k",
        "-shortest",
    ]

    if vf_parts:
        cmd += ["-vf", ",".join(vf_parts)]

    cmd += [str(output_file), "-y"]

    print(f"  [composite] Compositing classical format -> {output_file.name}")
    proc = subprocess.run(cmd, capture_output=True, text=True)

    if proc.returncode != 0:
        raise RuntimeError(
            f"FFmpeg composite failed:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
        )

    print(f"  [composite] Done: {output_file}")


def process_classical_video(manifest_path: Path) -> None:
    """Process a single manifest through the classical format pipeline."""
    cfg = load_config()
    manifest = _load_manifest(manifest_path)

    video_id: str = manifest["video_id"]
    script_file = cfg.root / manifest["script_path"]
    theme: str = manifest.get("theme", "default")
    art_source: str = manifest.get("art_source", "met")
    art_count: int = manifest.get("art_count", 60)
    text_fragments: list[dict] = manifest.get("text_fragments", [])
    voice_reference_id: str | None = manifest.get("voice_reference_id") or cfg.fish_audio_reference_id or DEEP_VOICE_REFERENCE_ID
    tts_speed: float | None = manifest.get("tts_speed") or cfg.tts_speed

    # ── Directories ─────────────────────────────────────────────────────────
    audio_dir = cfg.root / "content" / "audio" / video_id
    visuals_dir = cfg.root / "content" / "visuals" / f"{video_id}-classical"
    temp_video_dir = cfg.root / "content" / "video" / video_id
    final_dir = cfg.root / "content" / "final"

    for d in [audio_dir, visuals_dir, temp_video_dir, final_dir]:
        ensure_dir(d)

    ts = dt.datetime.now().strftime("%Y%m%d")
    audio_file = audio_dir / f"{video_id}__{ts}__classical_vo.mp3"
    ass_file = audio_dir / f"{video_id}__{ts}__classical_captions.ass"
    words_json = audio_dir / f"{video_id}__{ts}__classical_words.json"
    slideshow_file = temp_video_dir / f"{video_id}__{ts}__classical_slideshow.mp4"
    output_file = final_dir / f"{video_id}__{ts}__classical_final.mp4"

    script_text = _extract_script_text(script_file)
    if not script_text:
        raise ValueError(f"Script is empty: {script_file}")

    # Auto-detect theme from script if not specified in manifest
    if theme == "default":
        theme = detect_theme(script_text)
        print(f"\n[{video_id}] Auto-detected theme: {theme}")

    # ── Step 1: Fish Audio TTS (deep voice) ─────────────────────────────────
    if not audio_file.exists():
        print(f"\n[{video_id}] Step 1/5: Fish Audio TTS (deep voice)...")
        if not cfg.fish_audio_api_key:
            raise ValueError("FISH_AUDIO_API_KEY not set. Add it to .env")
        generate_voice_fish(
            cfg,
            script_text=script_text,
            output_file=audio_file,
            reference_id=voice_reference_id,
            speed=tts_speed,
        )
        print(f"  → {audio_file}")
    else:
        print(f"\n[{video_id}] Step 1/5: Using existing audio {audio_file.name}")

    # ── Step 2: Whisper captions ─────────────────────────────────────────────
    print(f"\n[{video_id}] Step 2/5: Whisper caption timing...")
    words = generate_captions(audio_file, ass_file, whisper_model=cfg.whisper_model)
    save_word_timestamps_json(words, words_json)
    print(f"  → {ass_file}")

    # ── Step 3: Fetch classical art images ───────────────────────────────────
    print(f"\n[{video_id}] Step 3/5: Fetching classical art ({art_source}, theme={theme})...")
    images = fetch_classical_images(theme, art_count, visuals_dir, source=art_source)
    if not images:
        raise RuntimeError(f"No classical art images fetched for theme={theme}, source={art_source}")
    images.sort()  # deterministic ordering
    print(f"  → {len(images)} images in {visuals_dir}")

    # ── Step 4: Measure audio duration, build slideshow ──────────────────────
    print(f"\n[{video_id}] Step 4/5: Building image slideshow...")
    duration_seconds = probe_duration_seconds(audio_file)
    print(f"  → Audio duration: {duration_seconds:.2f}s")
    build_image_slideshow(
        images,
        audio_duration=duration_seconds,
        out_file=slideshow_file,
    )

    # ── Step 5: Composite final video ────────────────────────────────────────
    print(f"\n[{video_id}] Step 5/5: Compositing final video...")
    composite_classical_video(
        slideshow=slideshow_file,
        audio=audio_file,
        ass_captions=ass_file,
        output_file=output_file,
        text_fragments=text_fragments,
    )

    print(f"\n[{video_id}] ✓ Classical format complete: {output_file}")
    _log_video(video_id, output_file)


def _log_video(video_id: str, output_file: Path) -> None:
    """Append an entry to the production log."""
    import json
    log_file = output_file.parent.parent / "logs" / "classical_production.jsonl"
    log_file.parent.mkdir(parents=True, exist_ok=True)
    entry = {
        "video_id": video_id,
        "output_path": str(output_file),
        "timestamp": dt.datetime.now().isoformat(),
        "format": "classical_painting",
    }
    with log_file.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry) + "\n")
    print(f"  [log] Logged to {log_file}")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Classical painting format pipeline (Format #2)"
    )
    grp = parser.add_mutually_exclusive_group(required=True)
    grp.add_argument("--manifest", type=Path, help="Path to a single .yaml manifest")
    grp.add_argument("--manifest-dir", type=Path, help="Directory with .yaml manifests")
    parser.add_argument(
        "--limit", type=int, default=10, help="Max manifests to process (batch mode)"
    )
    args = parser.parse_args()

    if args.manifest:
        manifests = [args.manifest]
    else:
        manifests = sorted(args.manifest_dir.glob("*.yaml"))[: args.limit]

    if not manifests:
        print("No manifests found.")
        sys.exit(1)

    print(f"[classical format] Processing {len(manifests)} video(s)...\n")
    errors: list[str] = []
    for manifest in manifests:
        try:
            process_classical_video(manifest)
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
