"""Narration with a timestamp for every word."""
from __future__ import annotations

import asyncio
import logging
import re
import time
from dataclasses import dataclass
from pathlib import Path
from urllib.request import getproxies

from . import config
from .config import StudioError

log = logging.getLogger(__name__)


@dataclass
class Word:
    text: str
    start: float
    end: float


@dataclass
class Speech:
    path: Path
    words: list[Word]


class EdgeVoice:
    """Microsoft Edge neural voices: free, no key, real word timings."""

    def __init__(self, voice: str = "", rate: str = ""):
        self.voice = voice or config.setting("VOICE", config.VOICE)
        self.rate = rate or config.VOICE_RATE

    def speak(self, text: str, path: Path) -> Speech:
        error: Exception | None = None
        for attempt in range(4):
            try:
                words = asyncio.run(self._speak(text, path))
                if words and path.stat().st_size > 1000:
                    return Speech(path, words)
                error = RuntimeError("empty audio")
            except Exception as caught:  # edge-tts raises many network error types
                error = caught
            log.warning("Voice attempt %d failed: %s", attempt + 1, error)
            time.sleep(2**attempt)
        raise StudioError(f"The voice service (Edge TTS) failed: {error}")

    async def _speak(self, text: str, path: Path) -> list[Word]:
        import edge_tts

        words: list[Word] = []
        stream = edge_tts.Communicate(
            text, self.voice, rate=self.rate, boundary="WordBoundary",
            proxy=getproxies().get("https"),  # edge-tts ignores the system proxy itself
        ).stream()
        with open(path, "wb") as out:
            async for chunk in stream:
                if chunk["type"] == "audio":
                    out.write(chunk["data"])
                elif chunk["type"] == "WordBoundary":
                    start = chunk["offset"] / 1e7  # 100 ns ticks
                    words.append(Word(chunk["text"], start, start + chunk["duration"] / 1e7))
        return words


def count_intro_words(words: list[Word], intro: str) -> int:
    """How many spoken words belong to `intro` (the voice may split words oddly)."""
    def letters(text: str) -> int:
        return len(re.sub(r"\W", "", text))

    target, seen = letters(intro), 0
    for index, word in enumerate(words):
        if seen >= target:
            return index
        seen += letters(word.text)
    return len(words)
