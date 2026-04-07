from __future__ import annotations

import base64
from pathlib import Path

import requests

from pipeline.config import PipelineConfig


def _download(url: str, target: Path) -> None:
    response = requests.get(url, timeout=60)
    response.raise_for_status()
    target.write_bytes(response.content)


def fetch_stock_images(config: PipelineConfig, prompts: list[str], out_dir: Path) -> list[Path]:
    if not config.pexels_api_key:
        raise ValueError("PEXELS_API_KEY is required for stock visual provider")

    headers = {"Authorization": config.pexels_api_key}
    results: list[Path] = []

    for idx, prompt in enumerate(prompts, start=1):
        query = prompt[:90]
        url = "https://api.pexels.com/v1/search"
        params = {"query": query, "orientation": "portrait", "per_page": 1, "size": "large"}
        response = requests.get(url, headers=headers, params=params, timeout=60)
        response.raise_for_status()
        payload = response.json()
        photos = payload.get("photos", [])
        if not photos:
            raise RuntimeError(f"No stock image found for prompt: {prompt}")

        image_url = photos[0]["src"]["large2x"]
        target = out_dir / f"shot-{idx:02d}.jpg"
        _download(image_url, target)
        results.append(target)

    return results


def generate_ai_images(config: PipelineConfig, prompts: list[str], out_dir: Path) -> list[Path]:
    if not config.openai_api_key:
        raise ValueError("OPENAI_API_KEY is required for ai visual provider")

    headers = {
        "Authorization": f"Bearer {config.openai_api_key}",
        "Content-Type": "application/json",
    }
    results: list[Path] = []

    for idx, prompt in enumerate(prompts, start=1):
        body = {
            "model": config.openai_image_model,
            "prompt": prompt,
            "size": "1024x1536",
        }
        response = requests.post(
            "https://api.openai.com/v1/images/generations",
            headers=headers,
            json=body,
            timeout=180,
        )
        response.raise_for_status()
        data = response.json().get("data", [])
        if not data:
            raise RuntimeError(f"No AI image returned for prompt: {prompt}")

        b64 = data[0].get("b64_json")
        if b64:
            raw = base64.b64decode(b64)
        else:
            image_url = data[0].get("url")
            if not image_url:
                raise RuntimeError("OpenAI image response did not include b64_json or url")
            raw = requests.get(image_url, timeout=60).content

        target = out_dir / f"shot-{idx:02d}.png"
        target.write_bytes(raw)
        results.append(target)

    return results


def generate_visuals(config: PipelineConfig, prompts: list[str], out_dir: Path) -> list[Path]:
    provider = config.visual_provider
    if provider == "stock":
        return fetch_stock_images(config, prompts, out_dir)
    if provider == "ai":
        return generate_ai_images(config, prompts, out_dir)
    raise ValueError(f"Unsupported VISUAL_PROVIDER={provider}. Use 'stock' or 'ai'.")
