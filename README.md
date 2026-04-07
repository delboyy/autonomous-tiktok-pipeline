# TikTok Video Pipeline

Automated end-to-end TikTok video production system.

## Architecture

```
[Script JSON / .txt]
        ↓
[Fish Audio TTS]  ─── generates voiceover MP3
        ↓
[OpenAI Whisper]  ─── word-level timestamps → ASS captions
        ↓
[fal.ai Kling 2.5 Turbo]  ─── AI video clips (9:16)
        ↓
[ffmpeg]  ─── concatenate video clips
        ↓
[Remotion]  ─── composite video + audio + animated captions
        ↓
[Output MP4]  ─── 1080×1920 TikTok-ready
```

## Prerequisites

- **Python 3.10+** with virtual environment
- **Node.js 18+**
- **ffmpeg** (install via `brew install ffmpeg`)
- API keys: `FISH_AUDIO_API_KEY`, `FAL_API_KEY`

## Setup

### 1. Python environment

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Remotion (Node.js)

```bash
cd remotion
npm install
cd ..
```

### 3. Environment variables

```bash
cp .env.example .env
# Edit .env and add your API keys:
#   FISH_AUDIO_API_KEY=...
#   FAL_API_KEY=...
```

Required keys:
| Variable | Description |
|---|---|
| `FISH_AUDIO_API_KEY` | Fish Audio API key (get at fish.audio) |
| `FAL_API_KEY` | fal.ai API key (get at fal.ai) |

Optional tuning:
| Variable | Default | Description |
|---|---|---|
| `FISH_AUDIO_REFERENCE_ID` | built-in | Voice model ID from Fish Audio |
| `FAL_CLIP_DURATION` | `5` | Seconds per AI video clip (5 or 10) |
| `WHISPER_MODEL` | `base` | Whisper model size (tiny/base/small/medium/large) |

## Running the Pipeline

### Single video

```bash
source .venv/bin/activate
python3 -m pipeline.run_pipeline --manifest content/manifests/v260331-001-ai-replacement.yaml
```

### Batch (up to N videos)

```bash
python3 -m pipeline.run_pipeline --manifest-dir content/manifests --limit 5
```

### Skip steps (resume after partial run)

```bash
# Skip TTS if audio already exists, skip video if bg video already exists
python3 -m pipeline.run_pipeline --manifest content/manifests/v260331-001-ai-replacement.yaml \
  --skip-tts --skip-video
```

## Manifest Format

```yaml
video_id: v260331-001-ai-replacement
script_path: content/scripts/v260331-001-ai-replacement.txt
visual_prompts:
  - "Futuristic office with AI dashboards, cinematic vertical shot"
  - "Customer support bot interface, modern UI, 9:16 vertical"
  - "Developer coding with AI assistant, moody lighting"
```

Each prompt generates one AI video clip via fal.ai. Clips are concatenated as the background video behind the voiceover + captions.

## Output

Final MP4s are written to `content/final/`:

```
content/final/v260331-001-ai-replacement__20260331__final.mp4
```

Format: 1080×1920, H.264, 30fps, AAC audio — ready to upload to TikTok/Instagram Reels.

## File Structure

```
content/
  scripts/        ← script .txt files
  manifests/      ← .yaml manifest per video
  audio/          ← Fish Audio voiceover MP3s + Whisper caption files
  visuals/        ← fal.ai generated video clips
  video/          ← temp concatenated background video
  final/          ← finished MP4 outputs
  queue/          ← batch queue metadata
  archive/        ← completed campaigns

pipeline/
  config.py              ← env var loading
  fish_audio_client.py   ← Fish Audio TTS integration
  fal_client.py          ← fal.ai video generation integration
  captions.py            ← Whisper transcription + ASS subtitle generation
  remotion_render.py     ← Remotion CLI wrapper
  run_pipeline.py        ← main full pipeline runner
  run_batch.py           ← legacy ElevenLabs + FFmpeg + Pexels pipeline
  stitcher.py            ← FFmpeg video stitcher
  visuals.py             ← stock/AI image fetching
  io_utils.py            ← shared utilities

remotion/
  src/
    Root.tsx             ← Remotion composition registry
    TikTokVideo.tsx      ← main composition (video + audio + captions)
    CaptionLine.tsx      ← animated word-by-word caption component
    types.ts             ← TypeScript interfaces
  package.json
  remotion.config.ts
```

## Known Limitations

- **fal.ai jobs take 2–5 min per clip** — generating 5 clips per video = ~10–25 min total.
  Use `FAL_CLIP_DURATION=5` (default) to keep costs down (~$0.35 per clip at $0.07/sec).
- **Whisper `base` model** is fast but less accurate than `small`/`medium`.
  Upgrade `WHISPER_MODEL=small` for better caption alignment at ~2× speed cost.
- **Remotion requires Node.js + npm install** in `remotion/` before first use.
- The board uploads final MP4s to TikTok manually — no auto-upload is built yet.

## Legacy Pipeline (image-based)

The original ElevenLabs + Pexels/OpenAI images pipeline is still available:

```bash
python3 -m pipeline.run_batch --limit 5
```

This requires `ELEVENLABS_API_KEY` and either `PEXELS_API_KEY` (stock) or `OPENAI_API_KEY` (AI images).
