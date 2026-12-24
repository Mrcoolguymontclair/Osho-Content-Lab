"""Find stock footage that actually shows what the narration is about."""
from __future__ import annotations

import logging
import re
import time
from dataclasses import dataclass
from pathlib import Path

import requests

from . import config, media
from .config import StudioError

log = logging.getLogger(__name__)
SEARCH_URL = "https://api.pexels.com/videos/search"


@dataclass
class Clip:
    path: Path
    seconds: float
    source: str
    credit: str = ""


def _words(text: str) -> set[str]:
    found = re.findall(r"[a-z]{3,}", text.lower())
    return {w[:-1] if w.endswith("s") and not w.endswith("ss") else w for w in found}


def relevance(query: str, video: dict) -> float:
    """0-1: share of the query's words that appear in the clip's own description."""
    wanted = _words(query)
    slug = video.get("url", "").rstrip("/").rsplit("/", 1)[-1]
    return len(wanted & _words(slug.replace("-", " "))) / len(wanted) if wanted else 0.0


def best_file(video: dict) -> dict | None:
    """Smallest file that still fills 1080x1920; otherwise the largest one."""
    files = [
        f for f in video.get("video_files", [])
        if f.get("link") and f.get("width") and f.get("height")
    ]
    if not files:
        return None

    def cover(f: dict) -> float:
        return min(f["width"] / config.WIDTH, f["height"] / config.HEIGHT)

    enough = [f for f in files if cover(f) >= 1]
    return min(enough, key=cover) if enough else max(files, key=cover)


class PexelsFootage:
    def __init__(self) -> None:
        self.key = config.require_key("PEXELS_API_KEY", "https://www.pexels.com/api/")
        self.used: set[int] = set()
        self.cache = config.CACHE_DIR / "footage"
        self.cache.mkdir(parents=True, exist_ok=True)

    def _get(self, url: str, **kwargs) -> requests.Response:
        detail = ""
        for attempt in range(4):
            try:
                response = requests.get(url, timeout=60, **kwargs)
                if response.status_code == 200:
                    return response
                detail = f"HTTP {response.status_code}: {response.text[:200]}"
                if response.status_code != 429 and response.status_code < 500:
                    break
            except requests.RequestException as error:
                detail = str(error)
            time.sleep(3 * 2**attempt)
        raise StudioError(f"Pexels request failed. {detail}")

    def search(self, query: str) -> list[dict]:
        response = self._get(
            SEARCH_URL,
            headers={"Authorization": self.key},
            params={"query": query, "orientation": "portrait", "per_page": 20},
        )
        return response.json().get("videos", [])

    def clips(self, queries: list[str], wanted: int) -> list[Clip]:
        """Up to `wanted` different clips, best match first, never reused in a video."""
        candidates: list[tuple[float, dict]] = []
        seen: set[int] = set()
        for order, query in enumerate(queries):
            for video in self.search(query):
                if video["id"] in seen or video["id"] in self.used:
                    continue
                if video.get("duration", 0) < 2 or not best_file(video):
                    continue
                seen.add(video["id"])
                # earlier queries are more specific, so they win ties
                candidates.append((relevance(query, video) - 0.1 * order, video))
            if sum(score >= 0.5 for score, _ in candidates) >= wanted:
                break
        candidates.sort(key=lambda pair: -pair[0])

        clips: list[Clip] = []
        for score, video in candidates:
            if len(clips) == wanted:
                break
            if clips and score <= 0:
                break  # a second angle of a good clip beats an unrelated one
            try:
                clips.append(self._download(video))
            except StudioError as error:
                log.warning("Skipping clip %s: %s", video["id"], error)
                continue
            self.used.add(video["id"])
            log.info("  clip %.2f %s", score, video.get("url", ""))
        if not clips:
            raise StudioError(f"No footage found for {queries}. Try different queries.")
        if candidates[0][0] <= 0:
            log.warning("Weak footage match for %s: check this item by eye", queries)
        return clips

    def _download(self, video: dict) -> Clip:
        chosen = best_file(video)
        path = self.cache / f"{video['id']}_{chosen['width']}x{chosen['height']}.mp4"
        if not path.exists():
            partial = path.with_suffix(".part")
            with self._get(chosen["link"], stream=True) as response, open(partial, "wb") as out:
                try:
                    for chunk in response.iter_content(1 << 16):
                        out.write(chunk)
                except requests.RequestException as error:
                    raise StudioError(f"download interrupted: {error}") from error
            media.duration(partial)  # raises if the file is broken
            partial.replace(path)
        credit = (video.get("user") or {}).get("name", "")
        return Clip(path, media.duration(path), video.get("url", ""), credit)
