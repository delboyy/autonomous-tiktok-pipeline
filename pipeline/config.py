from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class PipelineConfig:
    # ── ElevenLabs (legacy voice provider) ──────────────────────────────────
    elevenlabs_api_key: str
    elevenlabs_model_id: str
    elevenlabs_output_format: str
    default_voice_id: str

    # ── Fish Audio (new TTS provider) ────────────────────────────────────────
    fish_audio_api_key: str
    fish_audio_reference_id: str
    tts_speed: float | None  # e.g. 1.2 or 1.3 for faster speech; None = default

    # ── fal.ai (AI video generation) ─────────────────────────────────────────
    fal_api_key: str
    fal_clip_duration: str  # "5" or "10" seconds

    # ── Whisper (caption generation) ─────────────────────────────────────────
    whisper_model: str  # tiny / base / small / medium / large

    # ── Visual provider (for image-based pipeline) ────────────────────────────
    visual_provider: str
    pexels_api_key: str
    openai_api_key: str
    openai_image_model: str

    # ── Video output settings ─────────────────────────────────────────────────
    width: int
    height: int
    fps: int

    # ── Project root ──────────────────────────────────────────────────────────
    root: Path


def load_config() -> PipelineConfig:
    root = Path(__file__).resolve().parent.parent
    return PipelineConfig(
        # ElevenLabs
        elevenlabs_api_key=os.getenv("ELEVENLABS_API_KEY", "").strip(),
        elevenlabs_model_id=os.getenv("ELEVENLABS_MODEL_ID", "eleven_multilingual_v2").strip(),
        elevenlabs_output_format=os.getenv("ELEVENLABS_OUTPUT_FORMAT", "mp3_44100_128").strip(),
        default_voice_id=os.getenv("DEFAULT_VOICE_ID", "EXAVITQu4vr4xnSDxMaL").strip(),
        # Fish Audio
        fish_audio_api_key=os.getenv("FISH_AUDIO_API_KEY", "").strip(),
        fish_audio_reference_id=os.getenv("FISH_AUDIO_REFERENCE_ID", "").strip(),
        tts_speed=float(os.getenv("TTS_SPEED", "0")) or None,
        # fal.ai
        fal_api_key=os.getenv("FAL_API_KEY", "").strip(),
        fal_clip_duration=os.getenv("FAL_CLIP_DURATION", "5").strip(),
        # Whisper
        whisper_model=os.getenv("WHISPER_MODEL", "base").strip(),
        # Image visuals
        visual_provider=os.getenv("VISUAL_PROVIDER", "stock").strip().lower(),
        pexels_api_key=os.getenv("PEXELS_API_KEY", "").strip(),
        openai_api_key=os.getenv("OPENAI_API_KEY", "").strip(),
        openai_image_model=os.getenv("OPENAI_IMAGE_MODEL", "gpt-image-1").strip(),
        # Video settings
        width=int(os.getenv("WIDTH", "1080")),
        height=int(os.getenv("HEIGHT", "1920")),
        fps=int(os.getenv("FPS", "30")),
        root=root,
    )
