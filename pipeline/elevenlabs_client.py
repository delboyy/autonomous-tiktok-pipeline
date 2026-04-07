from __future__ import annotations

from pathlib import Path

import requests

from pipeline.config import PipelineConfig


def generate_voice(
    config: PipelineConfig,
    script_text: str,
    voice_id: str,
    output_file: Path,
) -> None:
    if not config.elevenlabs_api_key:
        raise ValueError("ELEVENLABS_API_KEY is missing in environment")

    url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}"
    headers = {
        "xi-api-key": config.elevenlabs_api_key,
        "Content-Type": "application/json",
    }
    payload = {
        "text": script_text,
        "model_id": config.elevenlabs_model_id,
        "voice_settings": {
            "stability": 0.5,
            "similarity_boost": 0.75,
            "style": 0.25,
            "use_speaker_boost": True,
        },
    }
    params = {"output_format": config.elevenlabs_output_format}

    response = requests.post(url, headers=headers, json=payload, params=params, timeout=180)
    response.raise_for_status()
    output_file.write_bytes(response.content)
