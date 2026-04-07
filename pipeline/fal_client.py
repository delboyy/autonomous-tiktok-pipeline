"""fal.ai video generation client.

Uses the Kling 2.5 Turbo model for cost-efficient text-to-video generation.
Model: fal-ai/kling-video/v2.5/turbo/text-to-video  ($0.07/sec)
Docs: https://fal.ai/models/fal-ai/kling-video/v2.5/turbo/text-to-video

API key: set FAL_API_KEY environment variable.
"""
from __future__ import annotations

import os
import time
from pathlib import Path

import requests

from pipeline.config import PipelineConfig


# fal.ai REST queue endpoints
# Using wan-t2v as primary model (verified working, supports 9:16 aspect ratio)
# Kling v2.5 turbo returns instant COMPLETED with no video on this account tier
FAL_QUEUE_SUBMIT = "https://queue.fal.run/fal-ai/wan-t2v"
FAL_QUEUE_STATUS = "https://queue.fal.run/fal-ai/wan-t2v/requests/{request_id}/status"
FAL_QUEUE_RESULT = "https://queue.fal.run/fal-ai/wan-t2v/requests/{request_id}"


def _fal_headers(api_key: str) -> dict[str, str]:
    return {
        "Authorization": f"Key {api_key}",
        "Content-Type": "application/json",
    }


def generate_video_clip(
    config: PipelineConfig,
    prompt: str,
    output_file: Path,
    *,
    duration: str = "5",
    aspect_ratio: str = "9:16",
    poll_interval: float = 10.0,
    timeout: float = 600.0,
) -> None:
    """Generate a vertical video clip via fal.ai Kling 2.5 Turbo.

    Args:
        config: Pipeline config (must have ``fal_api_key``).
        prompt: Text description for the video scene.
        output_file: Destination path for the output MP4 file.
        duration: Clip duration in seconds – ``"5"`` or ``"10"``.
        aspect_ratio: ``"9:16"`` for TikTok vertical.
        poll_interval: Seconds between status poll requests.
        timeout: Max seconds to wait for job completion.
    """
    api_key = config.fal_api_key
    if not api_key:
        raise ValueError(
            "FAL_API_KEY is not set. Add it to your .env file."
        )

    headers = _fal_headers(api_key)

    # Submit the job
    payload = {
        "prompt": prompt,
        "duration": duration,
        "aspect_ratio": aspect_ratio,
    }

    submit_resp = requests.post(
        FAL_QUEUE_SUBMIT,
        headers=headers,
        json=payload,
        timeout=60,
    )
    if submit_resp.status_code not in (200, 201, 202):
        raise RuntimeError(
            f"fal.ai submit error {submit_resp.status_code}: {submit_resp.text}"
        )

    submit_data = submit_resp.json()
    request_id = submit_data.get("request_id")
    if not request_id:
        raise RuntimeError(f"fal.ai did not return a request_id: {submit_data}")

    print(f"  [fal.ai] Job submitted: {request_id}")

    # Use URLs returned by the submit response (more reliable than hardcoded templates)
    status_url = submit_data.get("status_url") or FAL_QUEUE_STATUS.format(request_id=request_id)
    result_url = submit_data.get("response_url") or FAL_QUEUE_RESULT.format(request_id=request_id)
    start = time.time()

    while True:
        elapsed = time.time() - start
        if elapsed > timeout:
            raise TimeoutError(
                f"fal.ai job {request_id} timed out after {timeout}s"
            )

        status_resp = requests.get(status_url, headers=headers, timeout=30)
        if status_resp.status_code not in (200, 202):
            raise RuntimeError(
                f"fal.ai status error {status_resp.status_code}: {status_resp.text}"
            )

        status_data = status_resp.json()
        status = status_data.get("status")
        print(f"  [fal.ai] status={status} (elapsed {elapsed:.0f}s)")

        if status == "COMPLETED":
            break
        if status in ("FAILED", "CANCELLED"):
            raise RuntimeError(
                f"fal.ai job {request_id} ended with status={status}: {status_data}"
            )

        time.sleep(poll_interval)

    # Fetch result
    result_resp = requests.get(result_url, headers=headers, timeout=30)
    if result_resp.status_code != 200:
        raise RuntimeError(
            f"fal.ai result error {result_resp.status_code}: {result_resp.text}"
        )

    result_data = result_resp.json()
    # Response structure: {"video": {"url": "...", ...}}
    video_url = None
    if isinstance(result_data.get("video"), dict):
        video_url = result_data["video"].get("url")
    if not video_url:
        # Fallback: check top-level keys
        for key in ("url", "video_url"):
            if result_data.get(key):
                video_url = result_data[key]
                break

    if not video_url:
        raise RuntimeError(
            f"fal.ai result did not contain a video URL: {result_data}"
        )

    print(f"  [fal.ai] Downloading video from {video_url}")
    output_file.parent.mkdir(parents=True, exist_ok=True)
    video_resp = requests.get(video_url, timeout=300, stream=True)
    video_resp.raise_for_status()
    with output_file.open("wb") as fh:
        for chunk in video_resp.iter_content(chunk_size=65536):
            if chunk:
                fh.write(chunk)

    print(f"  [fal.ai] Saved to {output_file}")


def generate_video_clips(
    config: PipelineConfig,
    prompts: list[str],
    out_dir: Path,
    *,
    duration: str = "5",
) -> list[Path]:
    """Generate multiple video clips sequentially, returning their paths."""
    results: list[Path] = []
    for idx, prompt in enumerate(prompts, start=1):
        out_file = out_dir / f"clip-{idx:02d}.mp4"
        print(f"  Generating clip {idx}/{len(prompts)}: {prompt[:60]}...")
        generate_video_clip(config, prompt, out_file, duration=duration)
        results.append(out_file)
    return results
