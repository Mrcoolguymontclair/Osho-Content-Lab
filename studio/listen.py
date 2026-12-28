"""Listen to a finished video: transcribe it and compare that with the script."""
from __future__ import annotations

import difflib
import re
import time
from pathlib import Path

import requests

from . import config
from .config import StudioError
from .script import Script

URL = "https://api.groq.com/openai/v1/audio/transcriptions"
MODEL = "whisper-large-v3-turbo"
ENOUGH = 0.9  # good videos score 0.97 and up; names and numbers get spelled differently


def spoken(script: Script) -> str:
    return " ".join([script.hook, *(script.spoken(i) for i in script.items), script.outro])


NUMBERS = set("""zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen
sixteen seventeen eighteen nineteen twenty thirty forty fifty sixty seventy eighty ninety hundred thousand
million dollars percent""".split())


def _words(text: str) -> list[str]:
    """Words without numbers, which are heard as "$40" when the script says "forty dollars"."""
    return [w for w in re.findall(r"[a-z]+", re.sub(r"[’']", "", text.lower())) if w not in NUMBERS]


def match(script_text: str, heard: str) -> float:
    """0-1: how much of the script can be heard, in order."""
    wanted, got = _words(script_text), _words(heard)
    blocks = difflib.SequenceMatcher(None, wanted, got, autojunk=False).get_matching_blocks()
    return sum(b.size for b in blocks) / len(wanted) if wanted else 1.0


def transcribe(video: Path) -> str:
    from . import media

    sound = video.with_suffix(".listen.mp3")
    media.ffmpeg("-i", video, "-vn", "-ac", 1, "-ar", 16000, "-b:a", "48k", sound)
    try:
        for _ in range(4):
            with open(sound, "rb") as audio:
                response = requests.post(
                    URL, timeout=120, files={"file": ("sound.mp3", audio, "audio/mpeg")},
                    data={"model": MODEL, "language": "en", "response_format": "json"},
                    headers={"Authorization": f"Bearer {config.require_key('GROQ_API_KEY', 'https://console.groq.com/keys')}"})
            if response.status_code != 429:
                break
            time.sleep(15)  # the free tier allows 10 a minute
    finally:
        sound.unlink(missing_ok=True)
    if response.status_code != 200:
        raise StudioError(f"Couldn't transcribe the sound. HTTP {response.status_code}: {response.text[:200]}")
    return response.json()["text"]


def problems(video: Path, script: Script) -> list[str]:
    if not spoken(script).strip():  # captions only
        return []
    heard = transcribe(video)
    score = match(spoken(script), heard)
    return [] if score >= ENOUGH else [f"only {score:.0%} of the script can be heard. Heard: {heard[:200]}"]
