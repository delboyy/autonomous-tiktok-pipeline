"""Fix V3 caption issues and regenerate at 1.4x speed.

Board feedback:
- Two sets of captions appearing (ASS + drawtext fragments in same position)
- Words from later in script overlapping current captions
- Increase voice speed to 1.4x (was 1.25x)
- Reuse existing assets (no new image/audio generation)
- Captions should appear word by word as spoken

Fix strategy:
1. Speed up existing 1.25x audio by 1.12x to reach effective 1.4x
2. Regenerate Whisper word-level captions from new audio (1 word per line)
3. Move drawtext text fragments to TOP of screen (avoid collision with left-side captions)
4. Recomposite using existing slideshow video (reuse images/slideshow)

Usage:
    python3 -m pipeline.fix_v3_captions
"""
from __future__ import annotations

import subprocess
import shutil
import tempfile
import datetime as dt
from pathlib import Path

# ── Config ────────────────────────────────────────────────────────────────────

VIDEO_ID = "v260404-007-generals-skull-on-table"
FFMPEG_FULL = "/opt/homebrew/opt/ffmpeg-full/bin/ffmpeg"
FFMPEG_FALLBACK = "ffmpeg"

ROOT = Path("/Users/a1/Projects/TIKTOK")
AUDIO_DIR = ROOT / "content" / "audio" / VIDEO_ID
VIDEO_DIR = ROOT / "content" / "video" / VIDEO_ID
FINAL_DIR = ROOT / "content" / "final"
VISUALS_DIR = ROOT / "content" / "visuals" / f"{VIDEO_ID}-classical"

# Existing assets
EXISTING_AUDIO_125x = AUDIO_DIR / f"{VIDEO_ID}__20260404__classical_vo.mp3"
EXISTING_SLIDESHOW = VIDEO_DIR / f"{VIDEO_ID}__20260404__classical_slideshow.mp4"

# Output files
TS = dt.datetime.now().strftime("%Y%m%d")
NEW_AUDIO = AUDIO_DIR / f"{VIDEO_ID}__{TS}__classical_vo_1p4x.mp3"
NEW_ASS = AUDIO_DIR / f"{VIDEO_ID}__{TS}__classical_captions_1p4x.ass"
OUTPUT_FILE = FINAL_DIR / f"{VIDEO_ID}__{TS}__classical_final_1p4x.mp4"

# Text fragments with timestamps adjusted for 1.4x speed
# Original timestamps were for ~56s audio (1.25x), new will be ~50s (1.4x)
# Scale factor: 1.25 / 1.4 = 0.8929
TEXT_FRAGMENTS = [
    {"time": 0.89, "text": "Death was the weapon."},
    {"time": 8.04, "text": "Memento mori."},
    {"time": 17.41, "text": "The skull clears the table."},
    {"time": 25.45, "text": "They felt the clock."},
    {"time": 36.16, "text": "Put the skull on your table."},
]

WIDTH = 1080
HEIGHT = 1920


def _ffmpeg_bin() -> str:
    if Path(FFMPEG_FULL).exists():
        return FFMPEG_FULL
    return shutil.which(FFMPEG_FALLBACK) or FFMPEG_FALLBACK


def speed_up_audio(input_mp3: Path, output_mp3: Path, speed: float) -> None:
    """Speed up audio using FFmpeg atempo filter."""
    ffmpeg = _ffmpeg_bin()
    # atempo supports 0.5-2.0x; chain if > 2x
    if speed <= 2.0:
        atempo = f"atempo={speed}"
    else:
        atempo = f"atempo=2.0,atempo={speed / 2.0}"

    cmd = [
        ffmpeg, "-y",
        "-i", str(input_mp3),
        "-filter:a", atempo,
        "-q:a", "2",
        str(output_mp3),
    ]
    print(f"  [FFmpeg] Speeding up audio {speed:.3f}x -> {output_mp3.name}")
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"FFmpeg atempo failed:\n{proc.stderr}")
    print(f"  [FFmpeg] Audio written: {output_mp3}")


def probe_duration(path: Path) -> float:
    """Get duration of audio/video file in seconds."""
    proc = subprocess.run(
        ["ffprobe", "-v", "quiet", "-show_entries", "format=duration",
         "-of", "csv=p=0", str(path)],
        capture_output=True, text=True
    )
    return float(proc.stdout.strip())


def generate_word_captions(audio_file: Path, output_ass: Path) -> None:
    """Run Whisper and write word-level ASS captions (1 word per line).

    Each word appears only for its own spoken duration — true word-level sync.
    Captions are positioned left-side, vertically centered.
    """
    import sys
    sys.path.insert(0, str(ROOT))

    try:
        import whisper
    except ImportError:
        raise ImportError("openai-whisper not installed. Run: pip install openai-whisper")

    print(f"  [Whisper] Transcribing {audio_file.name}...")
    model = whisper.load_model("base")
    result = model.transcribe(str(audio_file), word_timestamps=True, fp16=False)

    # Extract flat word list
    words = []
    for segment in result.get("segments", []):
        for w in segment.get("words", []):
            words.append({
                "word": w["word"].strip(),
                "start": float(w["start"]),
                "end": float(w["end"]),
            })

    print(f"  [Whisper] Got {len(words)} words")

    # Build ASS with 1 word per line (true word-level sync)
    _write_ass_captions(words, output_ass, words_per_line=1)
    print(f"  [Whisper] ASS captions written: {output_ass}")


def _seconds_to_ass_time(seconds: float) -> str:
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = int(seconds % 60)
    cs = int(round((seconds - int(seconds)) * 100))
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def _write_ass_captions(words: list[dict], output_file: Path, words_per_line: int = 1) -> None:
    """Write ASS subtitle file.

    1 word per line = each word appears exactly when spoken.
    Positioned: left-side (MarginL=80), vertically centered (MarginV=960, Alignment=4).
    """
    import textwrap

    header = textwrap.dedent(f"""\
        [Script Info]
        ScriptType: v4.00+
        PlayResX: {WIDTH}
        PlayResY: {HEIGHT}
        ScaledBorderAndShadow: yes
        WrapStyle: 0

        [V4+ Styles]
        Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
        Style: Default,Arial,52,&H00FFFFFF,&H000000FF,&H00000000,&H00000000,-1,0,0,0,100,100,0,0,1,5,0,4,80,60,960,1

        [Events]
        Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
    """)

    events = []
    for i in range(0, len(words), words_per_line):
        chunk = words[i: i + words_per_line]
        line_text = " ".join(w["word"] for w in chunk)
        start_ts = _seconds_to_ass_time(chunk[0]["start"])
        end_ts = _seconds_to_ass_time(chunk[-1]["end"])
        events.append(f"Dialogue: 0,{start_ts},{end_ts},Default,,0,0,0,,{line_text}")

    output_file.parent.mkdir(parents=True, exist_ok=True)
    output_file.write_text(header + "\n".join(events) + "\n", encoding="utf-8")


def _build_text_fragments_filter_top(fragments: list[dict]) -> str:
    """Build FFmpeg drawtext filters for text fragments at TOP of screen.

    Positioned at top-center to avoid collision with left-side word captions.
    """
    if not fragments:
        return ""

    font_candidates = [
        "/System/Library/Fonts/Helvetica.ttc",
        "/System/Library/Fonts/HelveticaNeue.ttc",
        "/System/Library/Fonts/SFNSDisplay.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ]
    font_path = next((f for f in font_candidates if Path(f).exists()), "")
    font_size = 52

    filters = []
    for frag in fragments:
        t_start = float(frag["time"])
        t_end = t_start + 2.5
        text = frag["text"].replace("'", "\\'").replace(":", "\\:")

        if font_path:
            font_opt = f"fontfile='{font_path}'"
        else:
            font_opt = "font='Helvetica'"

        dt_filter = (
            f"drawtext={font_opt}"
            f":text='{text}'"
            f":fontsize={font_size}"
            f":fontcolor=white"
            f":bordercolor=black"
            f":borderw=4"
            f":x=(w-text_w)/2"          # horizontally centered
            f":y=120"                    # near top of screen
            f":enable='between(t\\,{t_start}\\,{t_end})'"
        )
        filters.append(dt_filter)

    return ",".join(filters)


def build_slideshow_from_images(images: list[Path], duration: float, out_file: Path) -> None:
    """Build image slideshow matching new audio duration."""
    ffmpeg = _ffmpeg_bin()
    image_duration = 0.5  # 0.5s per image (unchanged per board spec)

    needed = max(1, int(duration / image_duration) + 1)
    cycled: list[Path] = []
    while len(cycled) < needed:
        cycled.extend(images)
    cycled = cycled[:needed]

    with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False) as f:
        concat_file = Path(f.name)
        for img in cycled:
            f.write(f"file '{img.resolve()}'\n")
            f.write(f"duration {image_duration}\n")
        f.write(f"file '{cycled[-1].resolve()}'\n")

    scale_filter = (
        f"scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=decrease,"
        f"pad={WIDTH}:{HEIGHT}:(ow-iw)/2:(oh-ih)/2:black"
    )

    cmd = [
        ffmpeg, "-y",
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
    ]

    print(f"  [slideshow] Assembling {len(cycled)} images -> {out_file.name}")
    proc = subprocess.run(cmd, capture_output=True, text=True)
    concat_file.unlink(missing_ok=True)

    if proc.returncode != 0:
        raise RuntimeError(f"FFmpeg slideshow failed:\n{proc.stderr}")


def composite_final(slideshow: Path, audio: Path, ass_captions: Path,
                    text_fragments: list[dict], output_file: Path) -> None:
    """Composite slideshow + audio + captions + text fragments."""
    ffmpeg = _ffmpeg_bin()
    has_libass = Path(FFMPEG_FULL).exists()

    output_file.parent.mkdir(parents=True, exist_ok=True)

    vf_parts = []

    # ASS captions (left-side, word-level)
    if has_libass and ass_captions.exists():
        vf_parts.append(f"ass={ass_captions}")
    elif not has_libass:
        print("  [composite] WARNING: ffmpeg-full not found, skipping ASS captions")

    # Text fragments at TOP of screen (no collision with captions)
    if text_fragments:
        frag_filter = _build_text_fragments_filter_top(text_fragments)
        if frag_filter:
            vf_parts.append(frag_filter)

    cmd = [
        ffmpeg, "-y",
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

    cmd += [str(output_file)]

    print(f"  [composite] Compositing final video -> {output_file.name}")
    proc = subprocess.run(cmd, capture_output=True, text=True)

    if proc.returncode != 0:
        raise RuntimeError(
            f"FFmpeg composite failed:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
        )

    size_mb = output_file.stat().st_size / (1024 * 1024)
    print(f"  [composite] Done: {output_file.name} ({size_mb:.1f} MB)")


def main() -> None:
    print(f"\n{'='*60}")
    print(f"V3 Caption Fix + 1.4x Recomposite")
    print(f"Video: {VIDEO_ID}")
    print(f"{'='*60}\n")

    # Verify existing assets
    for p in [EXISTING_AUDIO_125x, EXISTING_SLIDESHOW]:
        if not p.exists():
            raise FileNotFoundError(f"Required asset missing: {p}")

    # Step 1: Speed up audio from 1.25x to 1.4x (factor = 1.4/1.25 = 1.12)
    speed_factor = 1.4 / 1.25  # = 1.12
    print(f"Step 1: Speed up audio (1.25x -> 1.4x, factor={speed_factor:.4f})")
    speed_up_audio(EXISTING_AUDIO_125x, NEW_AUDIO, speed_factor)

    new_duration = probe_duration(NEW_AUDIO)
    print(f"  New audio duration: {new_duration:.2f}s")

    # Step 2: Generate word-level captions from new audio
    print(f"\nStep 2: Generate word-level captions (1 word/line, left-side)")
    generate_word_captions(NEW_AUDIO, NEW_ASS)

    # Step 3: Build new slideshow matching new audio duration
    # (0.5s per image — images cycle to fill duration)
    print(f"\nStep 3: Build image slideshow for {new_duration:.2f}s duration")
    images = sorted(VISUALS_DIR.glob("*.jpg")) + sorted(VISUALS_DIR.glob("*.png"))
    if not images:
        raise FileNotFoundError(f"No images found in {VISUALS_DIR}")
    print(f"  Using {len(images)} images from {VISUALS_DIR.name}")

    new_slideshow = VIDEO_DIR / f"{VIDEO_ID}__{TS}__classical_slideshow_1p4x.mp4"
    VIDEO_DIR.mkdir(parents=True, exist_ok=True)
    build_slideshow_from_images(images, new_duration, new_slideshow)

    # Step 4: Composite final video
    print(f"\nStep 4: Composite final video")
    composite_final(
        slideshow=new_slideshow,
        audio=NEW_AUDIO,
        ass_captions=NEW_ASS,
        text_fragments=TEXT_FRAGMENTS,
        output_file=OUTPUT_FILE,
    )

    final_duration = probe_duration(OUTPUT_FILE)
    size_mb = OUTPUT_FILE.stat().st_size / (1024 * 1024)

    print(f"\n{'='*60}")
    print(f"✓ COMPLETE")
    print(f"  Output: {OUTPUT_FILE}")
    print(f"  Duration: {final_duration:.2f}s")
    print(f"  Size: {size_mb:.1f} MB")
    print(f"  Fixes:")
    print(f"    - Word-level captions (1 word/line, left-side, vertically centered)")
    print(f"    - Text fragments moved to top-center (no collision)")
    print(f"    - Voice speed: 1.4x")
    print(f"    - Images: 0.5s per image (unchanged)")
    print(f"{'='*60}\n")


if __name__ == "__main__":
    main()
