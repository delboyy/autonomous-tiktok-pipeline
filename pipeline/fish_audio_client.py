"""Fish Audio TTS client.

Docs: https://docs.fish.audio/developer-guide/core-features/text-to-speech
API key: set FISH_AUDIO_API_KEY environment variable.
"""
from __future__ import annotations

from pathlib import Path

import requests

from pipeline.config import PipelineConfig


FISH_AUDIO_TTS_URL = "https://api.fish.audio/v1/tts"
# Default model/voice reference ID – a neutral English voice.
# Users can override this via FISH_AUDIO_REFERENCE_ID env var.
DEFAULT_REFERENCE_ID = "802e3bc2b27e49c2995d23ef70e6ac89"  # Energetic Male - social media voice
# S2-Pro is the latest Fish Audio model (released March 2026); specified via request header
FISH_AUDIO_MODEL = "s2-pro"


def generate_voice_fish(
    config: PipelineConfig,
    script_text: str,
    output_file: Path,
    *,
    reference_id: str | None = None,
    latency: str = "normal",
    format: str = "mp3",
    speed: float | None = None,
) -> None:
    """Generate TTS audio via Fish Audio API and write to *output_file*.

    Args:
        config: Pipeline config (must have ``fish_audio_api_key``).
        script_text: The text to synthesise.
        output_file: Destination path for the output audio file.
        reference_id: Fish Audio voice reference ID.  Falls back to
            ``config.fish_audio_reference_id`` then ``DEFAULT_REFERENCE_ID``.
        latency: ``"normal"`` (default) or ``"balanced"``.
        format: Output audio format – ``"mp3"`` (default) or ``"wav"``.
        speed: Playback speed multiplier (e.g. 1.2 for 20% faster). Falls back
            to ``config.tts_speed`` if set, otherwise no speed adjustment.
    """
    api_key = config.fish_audio_api_key
    if not api_key:
        raise ValueError(
            "FISH_AUDIO_API_KEY is not set. Add it to your .env file."
        )

    ref_id = reference_id or config.fish_audio_reference_id or DEFAULT_REFERENCE_ID
    effective_speed = speed if speed is not None else config.tts_speed

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "model": FISH_AUDIO_MODEL,
    }

    payload: dict = {
        "text": script_text,
        "reference_id": ref_id,
        "latency": latency,
        "format": format,
        "mp3_bitrate": 128,
    }

    if effective_speed is not None and effective_speed != 1.0:
        payload["speed"] = effective_speed

    response = requests.post(
        FISH_AUDIO_TTS_URL,
        headers=headers,
        json=payload,
        timeout=180,
        stream=True,
    )

    if response.status_code != 200:
        raise RuntimeError(
            f"Fish Audio API error {response.status_code}: {response.text}"
        )

    output_file.parent.mkdir(parents=True, exist_ok=True)
    with output_file.open("wb") as fh:
        for chunk in response.iter_content(chunk_size=8192):
            if chunk:
                fh.write(chunk)
