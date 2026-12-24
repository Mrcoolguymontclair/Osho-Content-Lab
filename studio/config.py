"""Settings and API keys, in one place."""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FONTS_DIR = Path(__file__).resolve().parent / "fonts"
OUTPUT_DIR = ROOT / "output"
CACHE_DIR = ROOT / "cache"
MUSIC_DIR = ROOT / "music"

WIDTH, HEIGHT, FPS = 1080, 1920, 30
SAMPLE_RATE = 48000
MAX_SECONDS = 60.0

SHOT_SECONDS = 2.6        # target length of one shot inside an item
HOOK_SHOT_SECONDS = 1.1   # the hook cuts faster
SEGMENT_GAP = 0.28        # breath between narration segments

LLM_URL = "https://api.groq.com/openai/v1/chat/completions"
LLM_MODEL = "openai/gpt-oss-120b"
VOICE = "en-US-ChristopherNeural"
VOICE_RATE = "+12%"


class StudioError(RuntimeError):
    """A problem the user can act on. The message is shown without a traceback."""


def _file_values() -> dict:
    values: dict = {}
    env_file = ROOT / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                values[key.strip()] = value.strip().strip("'\"")
    secrets = ROOT / ".streamlit" / "secrets.toml"
    if secrets.exists():
        import toml

        values.update(toml.load(secrets))
    return values


def setting(name: str, default: str = "") -> str:
    """Environment variable first, then .streamlit/secrets.toml, then .env."""
    value = os.environ.get(name) or _file_values().get(name) or default
    return "" if str(value).startswith("your_") else str(value)


def require_key(name: str, where: str) -> str:
    value = setting(name)
    if not value:
        raise StudioError(
            f"{name} is not set. Get a key at {where}, then put it in .env or "
            ".streamlit/secrets.toml. (Or try --demo, which needs no keys.)"
        )
    return value
