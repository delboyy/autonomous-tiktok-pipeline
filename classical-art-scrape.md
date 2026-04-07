# Classical Art Scraping — Dark Stoic Format (Format #2)

Skill file for the classical painting video format. This runs **alongside** the fal.ai pipeline — do not modify `run_pipeline.py`.

---

## Overview

Instead of AI-generated visuals, Format #2 uses free public-domain classical paintings scraped from two sources. The aesthetic target: **Caravaggio, Baroque, Renaissance** — high contrast, dramatic chiaroscuro, dark and intense.

**Why this works:** Classical paintings carry immediate gravitas. On a TikTok about power dynamics or manipulation, a Caravaggio is more arresting than AI art. It signals seriousness.

---

## Source A: Metropolitan Museum of Art Open Access API

**No API key required. Commercial use OK.**

Base URL: `https://collectionapi.metmuseum.org/public/collection/v1/`

### Key Endpoints

```bash
# Search for public domain paintings
GET /search?q=<term>&isPublicDomain=true&medium=Paintings

# Get object details (includes primaryImage URL)
GET /objects/{objectId}
```

### Search Terms by Script Theme

| Theme | Best Search Terms |
|-------|-------------------|
| power | `power darkness portrait`, `king emperor throne`, `Caravaggio` |
| manipulation | `deceit betrayal`, `Baroque dramatic portrait` |
| silence | `solitude contemplation`, `stoic philosopher` |
| fear | `death battle warrior`, `dark allegory` |
| dominance | `Roman general`, `conqueror warrior`, `Baroque power` |
| intelligence | `scholar philosopher`, `wisdom contemplation` |
| sacrifice | `martyrdom sacrifice`, `battle death sacrifice` |

### Preferred Artists (yields best dark aesthetic)

- Caravaggio
- Rembrandt
- Titian
- Rubens
- Artemisia Gentileschi
- Ribera
- Tintoretto
- Velázquez

### Example API Call

```python
import requests

resp = requests.get(
    "https://collectionapi.metmuseum.org/public/collection/v1/search",
    params={"q": "Caravaggio", "isPublicDomain": "true", "medium": "Paintings"}
)
ids = resp.json()["objectIDs"]

obj = requests.get(f"https://collectionapi.metmuseum.org/public/collection/v1/objects/{ids[0]}").json()
image_url = obj["primaryImage"]  # full-res, free to download
```

### Rate Limiting

- No official rate limit published. Add `time.sleep(0.2)` between requests to be safe.
- The API is generous — 50-100 objects per run is fine.

---

## Source B: Artvee.com

**Free scrape, commercial use OK. No registration required.**

Artvee hosts thousands of high-resolution public-domain artworks. All are cleared for commercial use.

URL pattern: `https://artvee.com/?s=<search_term>&post_type=product`

### Scraping Approach

```python
import requests
from bs4 import BeautifulSoup  # pip install beautifulsoup4

headers = {"User-Agent": "Mozilla/5.0 ..."}
resp = requests.get("https://artvee.com/?s=Caravaggio&post_type=product", headers=headers)
soup = BeautifulSoup(resp.text, "html.parser")

# Find artwork image tags
imgs = soup.select("div.product-image img")
for img in imgs:
    url = img.get("src") or img.get("data-src")
    # Replace thumbnail suffixes for full-res
    full_url = url.replace("-300x", "").replace("-600x", "")
```

### Best Search Terms for Artvee

Same keywords as Met Museum. Also try:
- `baroque chiaroscuro`
- `dramatic dark painting`
- `stoic roman`
- `memento mori`
- `battle scene`

### Rate Limiting

- Add `time.sleep(0.5)` between requests
- Rotate User-Agent strings if scraping large batches
- Artvee does not have an official API — scrape politely

---

## Matching Image Tone to Script Theme

The scraper auto-detects theme from script text via keyword counting (`pipeline/classical_art_scraper.py:detect_theme()`). Override manually in the manifest.

| Script Keywords | Detected Theme | Art Mood |
|----------------|----------------|----------|
| power, control, authority | power | Dark portraits, thrones, rulers |
| manipulate, influence, frame | manipulation | Intrigue, shadows, betrayal |
| silence, stillness, wait | silence | Solitary figures, contemplation |
| fear, threat, vulnerability | fear | Death, allegory, battle |
| sacrifice, cost, pain | sacrifice | Martyrdom, tragedy, endurance |
| dominant, alpha, win | dominance | Conquerors, triumph, warriors |

---

## FFmpeg Assembly — Format #2 Spec

```
Each image: 0.5 seconds, hard cut, no transitions
Background: Black (letterbox/pillarbox fill)
Aspect ratio: 9:16 (1080×1920)
Duration: Matches TTS audio (30–45 seconds = 60–90 images)
Text fragments: 3–5 word overlays burned at timestamp markers
Captions: ASS subtitles via Whisper (synced to audio)
Voice: Fish Audio S2 — use deepest available reference voice
```

### Run Command

```bash
# Single video
python3 -m pipeline.run_classical_format \
  --manifest content/manifests/classical/v260404-001-intelligence-vs-power.yaml

# Batch
python3 -m pipeline.run_classical_format \
  --manifest-dir content/manifests/classical \
  --limit 5
```

---

## Manifest Format

```yaml
video_id: v260404-001-power-example
script_path: content/scripts/v260401-004-intelligence-vs-power.txt
format: classical_painting
theme: power                    # auto-detected if omitted
art_source: met                 # met | artvee | both
art_count: 70                   # images to fetch (70 × 0.5s = 35s)
voice_reference_id: ""          # Fish Audio deep voice ID (optional)
tts_speed: null                 # null = default speed

text_fragments:
  - time: 1.0
    text: "Intelligence is visible."
  - time: 8.0
    text: "Power stays hidden."
  - time: 16.0
    text: "They never explain."
```

---

## Pipeline Files

| File | Purpose |
|------|---------|
| `pipeline/classical_art_scraper.py` | Met Museum + Artvee scrapers, theme detection |
| `pipeline/run_classical_format.py` | Full pipeline: TTS → Whisper → art → slideshow → composite |
| `content/manifests/classical/` | Per-video manifests for Format #2 |

---

## Production Notes

- **Format #2 is additive.** It does not replace the fal.ai pipeline. Run both in parallel.
- **Target: 1 video/day** once the pipeline is stable.
- **Art caching:** Images are saved to `content/visuals/<video_id>-classical/`. Re-runs skip re-downloads.
- **Deep voice is critical** to this format's brand. Always use Fish Audio S2 with the deepest available reference ID. Do not use the default "Energetic Male" voice — it breaks the aesthetic.
- **Text fragments** should be written before running the pipeline. 3–5 words max. Choose the most disruptive lines from the script.
- **Log:** Every produced video is appended to `content/logs/classical_production.jsonl`.

---

## Dependencies

```bash
pip install requests beautifulsoup4 pyyaml
# Already installed: openai-whisper, ffmpeg (or ffmpeg-full for libass captions)
```
