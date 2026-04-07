from __future__ import annotations

from pathlib import Path

from pipeline.config import PipelineConfig
from pipeline.io_utils import probe_duration_seconds, run_cmd


def stitch_video(
    config: PipelineConfig,
    audio_file: Path,
    images: list[Path],
    temp_dir: Path,
    output_file: Path,
) -> None:
    if not images:
        raise ValueError("No images provided for stitching")

    total_duration = probe_duration_seconds(audio_file)
    shot_duration = max(total_duration / len(images), 1.0)

    segment_files: list[Path] = []
    for idx, image in enumerate(images, start=1):
        segment = temp_dir / f"segment-{idx:02d}.mp4"
        segment_files.append(segment)

        # Scale and crop source image to exact vertical frame, then produce fixed-duration shot.
        vf = (
            f"scale={config.width}:{config.height}:force_original_aspect_ratio=increase,"
            f"crop={config.width}:{config.height}"
        )
        run_cmd(
            [
                "ffmpeg",
                "-y",
                "-loop",
                "1",
                "-i",
                str(image),
                "-t",
                f"{shot_duration:.3f}",
                "-vf",
                vf,
                "-r",
                str(config.fps),
                "-pix_fmt",
                "yuv420p",
                str(segment),
            ]
        )

    concat_list = temp_dir / "concat.txt"
    concat_list.write_text(
        "\n".join(f"file '{segment.resolve()}'" for segment in segment_files),
        encoding="utf-8",
    )

    joined_video = temp_dir / "joined.mp4"
    run_cmd(
        [
            "ffmpeg",
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(concat_list),
            "-c",
            "copy",
            str(joined_video),
        ]
    )

    run_cmd(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(joined_video),
            "-i",
            str(audio_file),
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            "-shortest",
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            "20",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            str(output_file),
        ]
    )
