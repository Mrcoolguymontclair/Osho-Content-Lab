"""Find stock footage that actually shows what the narration is about."""
from __future__ import annotations

import json
import logging
import re
import time
from dataclasses import dataclass
from pathlib import Path

import requests

from . import config, media
from .config import StudioError
from .script import Item, ask_llm

log = logging.getLogger(__name__)
SEARCH_URL = "https://api.pexels.com/videos/search"
VIDEO_URL = "https://api.pexels.com/videos/videos"


@dataclass
class Clip:
    path: Path
    seconds: float
    source: str
    credit: str = ""


def _words(text: str) -> set[str]:
    found = re.findall(r"[a-z]{3,}", text.lower())
    return {w[:-1] if w.endswith("s") and not w.endswith("ss") else w for w in found}


def describe(video: dict) -> str:
    """Pexels puts a clip's description in its URL and nowhere else."""
    slug = video.get("url", "").rstrip("/").rsplit("/", 1)[-1]
    return re.sub(r"-?\d+$", "", slug).replace("-", " ")


def relevance(query: str, video: dict) -> float:
    """0-1: share of the query's words that appear in the clip's own description."""
    wanted = _words(query)
    return len(wanted & _words(describe(video))) / len(wanted) if wanted else 0.0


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


JUDGE = """Pick stock clips for one part of a video. You only see their descriptions.

Subject: {name}
Narration: {narration}

Clips:
{clips}

Return JSON {{"ids": [...]}}, best first, at most 6. Include a clip only if a viewer
would accept it as showing the subject. When the exact subject is rare, a close
relative that looks alike is fine, ranked lower (a flying hawk for a falcon). Leave out
lookalike names (a praying mantis is not a mantis shrimp), seafood or meat as food
(raw or cooked), abstract graphics, toys, and general scenery. If nothing qualifies, return an empty list."""


def judge(item: Item, videos: list[dict]) -> list[dict] | None:
    """Ask the LLM which clips show the subject. None means it couldn't answer."""
    if not videos:
        return []
    if not config.setting("GROQ_API_KEY"):
        return None
    listing = "\n".join(f"{v['id']}: {describe(v)}" for v in videos)
    prompt = JUDGE.format(name=item.name, narration=item.narration, clips=listing)
    try:
        answer = json.loads(ask_llm([{"role": "user", "content": prompt}], temperature=0, max_tokens=1500))
        ids = [int(number) for number in answer["ids"]]
    except (StudioError, ValueError, KeyError, TypeError) as error:
        log.warning("  couldn't judge the footage (%s); matching by keywords", error)
        return None
    by_id = {v["id"]: v for v in videos}
    return [by_id[number] for number in dict.fromkeys(ids) if number in by_id]


class PexelsFootage:
    def __init__(self) -> None:
        self.key = config.require_key("PEXELS_API_KEY", "https://www.pexels.com/api/")
        self.used: set[int] = set()
        self.doubts: list[str] = []  # subjects shown with footage of something else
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

    def _remembered(self, name: str, days: float, url: str, **kwargs) -> dict:
        """A Pexels answer, kept on disk: the free tier allows few requests an hour."""
        saved = config.CACHE_DIR / "pexels" / f"{name}.json"
        if saved.exists() and time.time() - saved.stat().st_mtime < days * 86400:
            return json.loads(saved.read_text(encoding="utf-8"))
        data = self._get(url, headers={"Authorization": self.key}, **kwargs).json()
        saved.parent.mkdir(parents=True, exist_ok=True)
        saved.write_text(json.dumps(data), encoding="utf-8")
        return data

    def search(self, query: str) -> list[dict]:
        name = "search-" + re.sub(r"[^a-z0-9]+", "-", query.lower()).strip("-")[:80]
        return self._remembered(name, 1, SEARCH_URL, params={
            "query": query, "orientation": "portrait", "per_page": 80}).get("videos", [])

    def get(self, number: int) -> dict:
        return self._remembered(f"clip-{number}", 30, f"{VIDEO_URL}/{number}")

    def clips(self, item: Item, wanted: int) -> list[Clip]:
        """Up to `wanted` different clips, best first, never reused in a video.

        Returns fewer rather than pad with footage of something else: another
        moment of a good clip beats an unrelated one.
        """
        if item.clip_ids:
            chosen = [self.get(number) for number in item.clip_ids]
            return self._take(item, chosen, wanted)
        candidates: dict[int, tuple[float, dict]] = {}
        for order, query in enumerate(item.queries):
            for video in self.search(query):
                if video["id"] in candidates or video["id"] in self.used:
                    continue
                if video.get("duration", 0) < 2 or not best_file(video):
                    continue
                # earlier queries are more specific, so they win ties
                candidates[video["id"]] = (relevance(query, video) - 0.1 * order, video)
        ranked = sorted(candidates.values(), key=lambda pair: -pair[0])
        chosen = judge(item, [video for _, video in ranked[:40]])
        if chosen is None:  # no LLM: keep only clips about as relevant as the best
            chosen = [v for score, v in ranked if score > 0 and score >= 0.7 * ranked[0][0]]
        if not chosen and ranked:
            log.warning("  no footage really shows %s: check this item by eye", item.name)
            self.doubts.append(item.name)
            chosen = [ranked[0][1]]
        return self._take(item, chosen, wanted)

    def _take(self, item: Item, chosen: list[dict], wanted: int) -> list[Clip]:
        clips: list[Clip] = []
        for video in chosen:
            if len(clips) == wanted:
                break
            try:
                clips.append(self._download(video))
            except StudioError as error:
                log.warning("  skipping clip %s: %s", video["id"], error)
                continue
            self.used.add(video["id"])
            log.info("  %s", video.get("url", ""))
        if not clips:
            raise StudioError(f"No footage found for {item.name}. Try different queries.")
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
