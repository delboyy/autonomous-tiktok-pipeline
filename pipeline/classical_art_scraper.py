"""Classical art scraper — public domain paintings for dark-stoic format.

Sources:
  - Metropolitan Museum of Art Open Access API (no key required)
  - Artvee.com (free scrape, commercial use OK)

Preferred aesthetic: Caravaggio, Baroque, Renaissance — high contrast,
dark dramatic lighting, chiaroscuro. Matches dark-stoic script themes.

Usage:
    from pipeline.classical_art_scraper import fetch_classical_images

    images = fetch_classical_images(theme="power", count=8, out_dir=Path("content/visuals/v001"))
"""
from __future__ import annotations

import hashlib
import random
import time
from pathlib import Path

import requests

# ── Met Museum API ────────────────────────────────────────────────────────────
MET_BASE = "https://collectionapi.metmuseum.org/public/collection/v1"

# Map content themes to Met search terms that yield dark/dramatic paintings
THEME_TO_SEARCH_TERMS: dict[str, list[str]] = {
    "power": ["power darkness portrait", "king emperor throne", "Caravaggio"],
    "manipulation": ["deceit betrayal", "Baroque dramatic portrait", "conspiracy dark"],
    "status": ["aristocrat nobility portrait", "Renaissance power", "Baroque prestige"],
    "influence": ["Roman general", "philosopher power", "Caravaggio dramatic"],
    "silence": ["solitude contemplation", "stoic philosopher", "meditation darkness"],
    "fear": ["death battle warrior", "dark allegory", "Baroque violence"],
    "control": ["Roman emperor", "authority dominance", "power darkness portrait"],
    "intelligence": ["scholar philosopher", "wisdom contemplation", "stoic thinker"],
    "sacrifice": ["martyrdom sacrifice", "battle death sacrifice", "Baroque tragedy"],
    "dominance": ["conqueror warrior", "Baroque power portrait", "Roman triumph"],
    "default": ["Caravaggio", "Baroque dramatic", "dark portrait chiaroscuro"],
}

# Art periods that match the dark-stoic aesthetic
PREFERRED_PERIODS = {
    "Baroque", "Renaissance", "Dutch Golden Age",
    "Flemish Baroque", "Italian Baroque", "Mannerism"
}

# Artists that reliably produce the right aesthetic
PREFERRED_ARTISTS = {
    "caravaggio", "rembrandt", "rubens", "titian", "tintoretto",
    "artemisia gentileschi", "velázquez", "velazquez", "poussin",
    "jordaens", "ribera", "guerrino", "guercino"
}


def _is_preferred_art(obj: dict) -> bool:
    """Return True if the object matches preferred aesthetic criteria."""
    artist = obj.get("artistDisplayName", "").lower()
    period = obj.get("period", "") or ""
    classification = obj.get("classification", "") or ""

    if any(a in artist for a in PREFERRED_ARTISTS):
        return True
    if any(p.lower() in period.lower() for p in PREFERRED_PERIODS):
        return True
    if "painting" in classification.lower():
        return True
    return False


def _download_image(url: str, target: Path, timeout: int = 60) -> bool:
    """Download image from URL to target path. Returns True on success."""
    try:
        response = requests.get(url, timeout=timeout, stream=True)
        response.raise_for_status()
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("wb") as fh:
            for chunk in response.iter_content(chunk_size=8192):
                if chunk:
                    fh.write(chunk)
        return True
    except Exception as e:
        print(f"  [scraper] Download failed {url}: {e}")
        return False


def fetch_from_met(
    theme: str,
    count: int,
    out_dir: Path,
    *,
    prefer_portrait_orientation: bool = True,
) -> list[Path]:
    """Fetch public-domain classical paintings from the Met Museum API.

    Args:
        theme: Content theme to drive search term selection.
        count: Number of images to fetch.
        out_dir: Directory to save downloaded images.
        prefer_portrait_orientation: Prefer portrait-oriented images (better for 9:16).

    Returns:
        List of downloaded image paths.
    """
    search_terms = THEME_TO_SEARCH_TERMS.get(theme.lower(), THEME_TO_SEARCH_TERMS["default"])
    out_dir.mkdir(parents=True, exist_ok=True)

    # Collect candidate object IDs from multiple search terms
    candidate_ids: list[int] = []
    for term in search_terms:
        url = f"{MET_BASE}/search"
        params = {
            "q": term,
            "isPublicDomain": "true",
            "medium": "Paintings",
        }
        try:
            resp = requests.get(url, params=params, timeout=30)
            resp.raise_for_status()
            data = resp.json()
            ids = data.get("objectIDs") or []
            candidate_ids.extend(ids)
        except Exception as e:
            print(f"  [met] Search failed for '{term}': {e}")
        time.sleep(0.2)  # be polite to the API

    # Deduplicate and shuffle
    candidate_ids = list(set(candidate_ids))
    random.shuffle(candidate_ids)

    results: list[Path] = []
    idx = 0

    for obj_id in candidate_ids:
        if len(results) >= count:
            break

        try:
            obj_url = f"{MET_BASE}/objects/{obj_id}"
            resp = requests.get(obj_url, timeout=30)
            resp.raise_for_status()
            obj = resp.json()
        except Exception as e:
            print(f"  [met] Object fetch failed {obj_id}: {e}")
            continue

        # Must be public domain and have an image
        if not obj.get("isPublicDomain"):
            continue
        image_url = obj.get("primaryImage") or obj.get("primaryImageSmall")
        if not image_url:
            continue

        # Score: prefer aesthetically matching art
        is_preferred = _is_preferred_art(obj)
        artist = obj.get("artistDisplayName", "Unknown")
        title = obj.get("title", "Untitled")

        idx += 1
        ext = "jpg" if "jpg" in image_url.lower() else "png"
        safe_title = "".join(c if c.isalnum() else "_" for c in title[:30])
        filename = f"met-{idx:02d}-{safe_title}.{ext}"
        target = out_dir / filename

        if target.exists():
            print(f"  [met] Reusing {filename}")
            results.append(target)
            continue

        print(f"  [met] Downloading: {title} — {artist} {'(preferred)' if is_preferred else ''}")
        if _download_image(image_url, target):
            results.append(target)
        time.sleep(0.1)

    print(f"  [met] Fetched {len(results)}/{count} images from Met Museum")
    return results


def fetch_from_artvee(
    theme: str,
    count: int,
    out_dir: Path,
) -> list[Path]:
    """Scrape public-domain classical paintings from Artvee.com.

    Artvee allows free commercial use of all artworks (public domain).
    Uses their search endpoint with dark/stoic aesthetic keywords.

    Args:
        theme: Content theme to drive search term selection.
        count: Number of images to fetch.
        out_dir: Directory to save downloaded images.

    Returns:
        List of downloaded image paths.
    """
    try:
        from bs4 import BeautifulSoup  # type: ignore
    except ImportError:
        raise ImportError(
            "beautifulsoup4 is required for Artvee scraping. Run: pip install beautifulsoup4"
        )

    search_terms = THEME_TO_SEARCH_TERMS.get(theme.lower(), THEME_TO_SEARCH_TERMS["default"])
    out_dir.mkdir(parents=True, exist_ok=True)

    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/120.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "en-US,en;q=0.9",
    }

    results: list[Path] = []

    for term in search_terms:
        if len(results) >= count:
            break

        search_url = f"https://artvee.com/?s={requests.utils.quote(term)}&post_type=product"
        try:
            resp = requests.get(search_url, headers=headers, timeout=30)
            resp.raise_for_status()
        except Exception as e:
            print(f"  [artvee] Search failed for '{term}': {e}")
            continue

        soup = BeautifulSoup(resp.text, "html.parser")

        # Artvee uses product cards with artwork images
        # Look for image tags within product/artwork containers
        img_tags = soup.select("div.product-image img, .artwork-image img, figure img")
        if not img_tags:
            # Fallback: grab all og:image or large images
            img_tags = soup.find_all("img", src=lambda s: s and ("artvee" in s or "cdn" in s))

        for img in img_tags:
            if len(results) >= count:
                break

            src = img.get("src") or img.get("data-src") or img.get("data-lazy-src")
            if not src or "placeholder" in src.lower():
                continue

            # Get full-res URL (Artvee thumbnails usually have -300x or -600x suffixes)
            full_src = src.replace("-300x", "").replace("-600x", "").replace("-150x", "")

            url_hash = hashlib.md5(full_src.encode()).hexdigest()[:8]
            ext = full_src.split(".")[-1].split("?")[0]
            if ext not in ("jpg", "jpeg", "png", "webp"):
                ext = "jpg"
            filename = f"artvee-{term[:15].replace(' ', '_')}-{url_hash}.{ext}"
            target = out_dir / filename

            if target.exists():
                results.append(target)
                continue

            print(f"  [artvee] Downloading from '{term}'...")
            if _download_image(full_src, target):
                results.append(target)
            time.sleep(0.5)  # be polite

    print(f"  [artvee] Fetched {len(results)}/{count} images from Artvee")
    return results


def fetch_classical_images(
    theme: str,
    count: int,
    out_dir: Path,
    *,
    source: str = "met",
) -> list[Path]:
    """Fetch classical paintings for the dark-stoic video format.

    Args:
        theme: Script content theme (e.g. "power", "manipulation", "silence").
            Used to select appropriate search terms. Falls back to "default" if unknown.
        count: Total number of images to fetch.
        out_dir: Output directory for downloaded images.
        source: Image source — "met" (Metropolitan Museum API, default),
            "artvee" (Artvee.com scraper), or "both" (try Met first, fill with Artvee).

    Returns:
        List of paths to downloaded images, ready for FFmpeg assembly.

    Example:
        >>> images = fetch_classical_images("power", count=8, out_dir=Path("content/visuals/v001"))
        >>> # Images are sorted for consistent ordering
        >>> images.sort()
    """
    if source == "met":
        return fetch_from_met(theme, count, out_dir)
    elif source == "artvee":
        return fetch_from_artvee(theme, count, out_dir)
    elif source == "both":
        half = count // 2
        images = fetch_from_met(theme, half, out_dir)
        if len(images) < count:
            remaining = count - len(images)
            artvee_images = fetch_from_artvee(theme, remaining, out_dir)
            images.extend(artvee_images)
        return images[:count]
    else:
        raise ValueError(f"Unknown source: {source!r}. Use 'met', 'artvee', or 'both'.")


# ── Theme detection from script text ─────────────────────────────────────────

THEME_KEYWORDS: dict[str, list[str]] = {
    "power": ["power", "control", "dominate", "authority", "rule", "leverage"],
    "manipulation": ["manipulate", "influence", "persuade", "frame", "reframe", "play"],
    "silence": ["silence", "quiet", "pause", "say nothing", "wait", "stillness"],
    "fear": ["fear", "threat", "intimidate", "weak", "vulnerability", "danger"],
    "intelligence": ["intelligence", "smart", "think", "strategy", "logic", "observe"],
    "status": ["status", "respect", "prestige", "hierarchy", "rank", "position"],
    "sacrifice": ["sacrifice", "cost", "price", "lose", "pain", "endure"],
    "dominance": ["dominant", "alpha", "top", "win", "beat", "defeat"],
}


def detect_theme(script_text: str) -> str:
    """Detect the dominant theme from a script to pick matching art.

    Args:
        script_text: Raw script text.

    Returns:
        Theme string matching THEME_TO_SEARCH_TERMS keys.
    """
    text_lower = script_text.lower()
    scores: dict[str, int] = {}

    for theme, keywords in THEME_KEYWORDS.items():
        scores[theme] = sum(text_lower.count(kw) for kw in keywords)

    best = max(scores, key=lambda t: scores[t])
    if scores[best] == 0:
        return "default"
    return best
