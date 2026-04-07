# Local Content Production Pipeline

A simple local pipeline for TikTok/Reels-style vertical videos.

## 1) Folder Structure

```
content/
  ideas/        # raw hooks, angles, references
  scripts/      # final script text files
  manifests/    # one YAML manifest per video job
  audio/        # generated voiceovers (ElevenLabs)
  visuals/      # downloaded/generated image assets
  video/        # temporary stitched segments
  final/        # ready-to-publish mp4 outputs
  logs/         # optional run logs
  queue/        # optional batch queue metadata
  archive/      # completed campaign snapshots
pipeline/
  config.py
  elevenlabs_client.py
  visuals.py
  stitcher.py
  run_batch.py
```

## 2) Naming Convention

Use this ID format everywhere:

`vYYMMDD-###-slug`

Examples:
- `v260331-001-ai-replacement`
- `v260331-002-automation-stack`

File naming pattern:
- Script: `content/scripts/<video_id>.txt`
- Manifest: `content/manifests/<video_id>.yaml`
- Voiceover: `content/audio/<video_id>/<video_id>__YYYYMMDD__vo.mp3`
- Final output: `content/final/<video_id>__YYYYMMDD__final.mp4`

## 3) What the System Does

Per manifest, the pipeline will:
1. Read script text.
2. Generate voiceover with ElevenLabs.
3. Generate visuals from prompts using `stock` (Pexels) or `ai` (OpenAI images).
4. Stitch vertical video with `ffmpeg` (images timed to voice length).
5. Export final mp4.

## 4) Setup

1. Install dependencies:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

2. Copy environment template and set keys:

```bash
cp .env.example .env
```

Required:
- `ELEVENLABS_API_KEY`
- `VISUAL_PROVIDER=stock` and `PEXELS_API_KEY`, or `VISUAL_PROVIDER=ai` and `OPENAI_API_KEY`

3. Ensure `ffmpeg` + `ffprobe` are installed and in `PATH`.

## 5) Batch Processing (5-10 Videos)

Process up to 10 manifests in one run:

```bash
python3 -m pipeline.run_batch --limit 10
```

Process only 5:

```bash
python3 -m pipeline.run_batch --limit 5
```

Pipeline behavior:
- Keeps going when one manifest fails.
- Prints `FAILED <manifest>: <reason>` for quick retry.
- Deterministic outputs by `video_id` folder.

## 6) Manifest Example

```yaml
video_id: v260331-004-new-topic
script_path: content/scripts/v260331-004-new-topic.txt
voice_id: EXAVITQu4vr4xnSDxMaL
visual_prompts:
  - "Prompt 1"
  - "Prompt 2"
  - "Prompt 3"
  - "Prompt 4"
  - "Prompt 5"
```

## 7) CapCut Integration (Practical)

CapCut has no stable public automation API for full programmatic timeline editing. Reliable approach:
1. Auto-generate baseline mp4 with this pipeline.
2. Import `content/final/*.mp4` into CapCut.
3. Add captions, transitions, brand overlays.
4. Export platform-specific variants.

This keeps the automated core stable while still allowing creative finishing in CapCut.
