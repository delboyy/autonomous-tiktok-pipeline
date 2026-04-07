"""Remotion rendering helper.

Calls the Remotion CLI to render the TikTokVideo composition with injected
props (video, audio, word timestamps).

Requires: Node.js 18+ and Remotion installed (cd remotion && npm install).
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path


REMOTION_DIR = Path(__file__).resolve().parent.parent / "remotion"
REMOTION_ENTRY = REMOTION_DIR / "src" / "index.ts"


def render_tiktok_video(
    video_src: str,
    audio_src: str,
    words: list[dict],
    output_file: Path,
    *,
    duration_seconds: float,
    words_per_line: int = 4,
    fps: int = 30,
    composition_id: str = "TikTokVideo",
    concurrency: int = 1,
) -> None:
    """Render final TikTok MP4 via Remotion CLI.

    Args:
        video_src: Absolute path or URL to the background video clip.
        audio_src: Absolute path or URL to the voiceover audio.
        words: Word-timestamp list from Whisper
               (``[{"word": ..., "start": ..., "end": ...}, ...]``).
        output_file: Destination MP4 path.
        duration_seconds: Total video duration in seconds.
        words_per_line: How many words per caption line.
        fps: Frames per second (default 30).
        composition_id: Remotion composition ID (default "TikTokVideo").
        concurrency: Number of render threads (default 1 to keep RAM low).
    """
    output_file.parent.mkdir(parents=True, exist_ok=True)

    # Remotion serves publicDir (project root) as static files.
    # Convert absolute paths to paths relative to project root so Remotion can find them.
    project_root = REMOTION_DIR.parent

    def to_static_path(p: str) -> str:
        try:
            rel = Path(p).resolve().relative_to(project_root)
            return str(rel)
        except ValueError:
            return p  # Not under project root — pass as-is (URL or external path)

    props = {
        "videoSrc": to_static_path(str(video_src)),
        "audioSrc": to_static_path(str(audio_src)),
        "words": words,
        "durationSeconds": round(duration_seconds, 3),
        "wordsPerLine": words_per_line,
    }

    # Write props to a temp JSON file so the shell doesn't choke on large payloads
    props_file = output_file.parent / f"{output_file.stem}_remotion_props.json"
    props_file.write_text(json.dumps(props), encoding="utf-8")

    cmd = [
        "npx",
        "remotion",
        "render",
        str(REMOTION_ENTRY),
        composition_id,
        str(output_file),
        f"--props={props_file}",
        f"--concurrency={concurrency}",
        f"--overwrite",
        f"--public-dir={REMOTION_DIR.parent}",
        "--timeout=60000",
    ]

    print(f"  [Remotion] Rendering {composition_id} -> {output_file.name}")
    proc = subprocess.run(
        cmd,
        cwd=str(REMOTION_DIR),
        capture_output=True,
        text=True,
    )

    # Clean up temp props file
    try:
        props_file.unlink()
    except OSError:
        pass

    if proc.returncode != 0:
        raise RuntimeError(
            f"Remotion render failed:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
        )

    print(f"  [Remotion] Done: {output_file}")
