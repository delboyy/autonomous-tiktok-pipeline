"""Whisper-based caption timing and ASS subtitle generation.

Transcribes an audio file with word-level timestamps and outputs an ASS
subtitle file for use with ffmpeg or Remotion.

Requires: openai-whisper  (pip install openai-whisper)
ffmpeg must also be installed and in PATH for Whisper to decode audio.
"""
from __future__ import annotations

import json
import textwrap
from pathlib import Path
from typing import Any


def transcribe_audio(audio_file: Path, model_name: str = "base") -> dict[str, Any]:
    """Run Whisper on *audio_file* and return the raw result dict.

    The result contains ``"segments"`` each with ``"words"`` when
    word_timestamps=True.
    """
    try:
        import whisper  # type: ignore
    except ImportError as exc:
        raise ImportError(
            "openai-whisper is not installed. Run: pip install openai-whisper"
        ) from exc

    model = whisper.load_model(model_name)
    result = model.transcribe(str(audio_file), word_timestamps=True, fp16=False)
    return result  # type: ignore[return-value]


def extract_word_timestamps(whisper_result: dict[str, Any]) -> list[dict[str, Any]]:
    """Extract a flat list of word + start/end time dicts from Whisper output."""
    words: list[dict[str, Any]] = []
    for segment in whisper_result.get("segments", []):
        for w in segment.get("words", []):
            words.append(
                {
                    "word": w["word"].strip(),
                    "start": float(w["start"]),
                    "end": float(w["end"]),
                }
            )
    return words


def _seconds_to_ass_time(seconds: float) -> str:
    """Convert float seconds to ASS timestamp format H:MM:SS.cc"""
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = int(seconds % 60)
    cs = int(round((seconds - int(seconds)) * 100))
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def words_to_ass(
    words: list[dict[str, Any]],
    output_file: Path,
    *,
    words_per_line: int = 2,
    font_name: str = "Arial",
    font_size: int = 48,
    primary_colour: str = "&H00FFFFFF",  # white
    outline_colour: str = "&H00000000",  # black outline
    margin_v: int = 960,
) -> None:
    """Write an ASS subtitle file from word-timestamp list.

    Groups words into lines of up to *words_per_line* words.  Each line is
    displayed for the duration from the first to the last word in the group.

    Args:
        words: List of ``{"word": str, "start": float, "end": float}`` dicts.
        output_file: Destination ``.ass`` file path.
        words_per_line: How many words to group per caption line.
        font_name: ASS font family.
        font_size: Font size in points.
        primary_colour: ASS colour code for text fill.
        outline_colour: ASS colour code for outline.
        margin_v: Vertical margin for vertical centering (960 = center of 1920px).
    """
    header = textwrap.dedent(f"""\
        [Script Info]
        ScriptType: v4.00+
        PlayResX: 1080
        PlayResY: 1920
        ScaledBorderAndShadow: yes
        WrapStyle: 0

        [V4+ Styles]
        Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
        Style: Default,{font_name},{font_size},{primary_colour},&H000000FF,{outline_colour},&H00000000,-1,0,0,0,100,100,0,0,1,4,0,4,80,60,{margin_v},1

        [Events]
        Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
    """)

    events: list[str] = []
    # Group into lines
    for i in range(0, len(words), words_per_line):
        chunk = words[i : i + words_per_line]
        line_text = " ".join(w["word"] for w in chunk)
        start_ts = _seconds_to_ass_time(chunk[0]["start"])
        end_ts = _seconds_to_ass_time(chunk[-1]["end"])
        events.append(
            f"Dialogue: 0,{start_ts},{end_ts},Default,,0,0,0,,{line_text}"
        )

    output_file.parent.mkdir(parents=True, exist_ok=True)
    output_file.write_text(header + "\n".join(events) + "\n", encoding="utf-8")


def generate_captions(
    audio_file: Path,
    output_ass: Path,
    *,
    whisper_model: str = "base",
    words_per_line: int = 4,
) -> list[dict[str, Any]]:
    """High-level: transcribe *audio_file* and write ASS captions.

    Returns the list of word-timestamp dicts for downstream use.
    """
    print(f"  [Whisper] Transcribing {audio_file.name} (model={whisper_model})...")
    result = transcribe_audio(audio_file, model_name=whisper_model)
    words = extract_word_timestamps(result)
    print(f"  [Whisper] Got {len(words)} words")
    words_to_ass(words, output_ass, words_per_line=words_per_line)
    print(f"  [Whisper] ASS captions written to {output_ass}")
    return words


def save_word_timestamps_json(words: list[dict[str, Any]], output_json: Path) -> None:
    """Save word timestamps as JSON for use by Remotion or other consumers."""
    output_json.parent.mkdir(parents=True, exist_ok=True)
    output_json.write_text(json.dumps(words, indent=2), encoding="utf-8")
