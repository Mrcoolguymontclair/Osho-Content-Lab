"""Settings and API keys, in one place."""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FONTS_DIR = Path(__file__).resolve().parent / "fonts"
OUTPUT_DIR = ROOT / "output"
CACHE_DIR = ROOT / "cache"
MUSIC_DIR = ROOT / "music"
CLIPS_DIR = ROOT / "clips"
TOKENS_DIR = ROOT / "tokens"
CHANNELS_DIR = ROOT / "channels"
REPO_URL = "https://github.com/mrcoolguymontclair/osho-content-lab"

WIDTH, HEIGHT, FPS = 1080, 1920, 30
SAMPLE_RATE = 48000
MAX_SECONDS = 60.0

SHOT_SECONDS = 2.6        # target length of one shot inside an item
HOOK_SHOT_SECONDS = 1.1   # the hook cuts faster
SEGMENT_GAP = 0.28        # breath between narration segments
JOKE_SHOT_SECONDS = 4.0   # a joke needs time to look at the animal
JOKE_GAP = 0.65  # a bit longer than the voice's own pause inside a joke, so jokes don't run together
CLIPS_TARGET_SECONDS = 28.0
THINK_SECONDS = 3.0       # how long a quiz waits for the viewer

MAX_UPLOADS_PER_DAY = 1

LLM_URL = "https://api.groq.com/openai/v1/chat/completions"
LLM_MODEL = "openai/gpt-oss-120b"
COMEDY_MODEL = "qwen/qwen3.8-27b"  # drier and less repetitive than LLM_MODEL
VISION_MODEL = "qwen/qwen3.8-27b"  # the only Groq model that accepts pictures
# Finds the evidence for facts. Its quotes are verified in code, and it has its own daily
# allowance (Groq's free tier gives each model 100 requests a day)
CHECK_MODEL = "openai/gpt-oss-20b"
VOICE = "en-US-ChristopherNeural"
VOICE_RATE = "+12%"
# Comedy reads better drier, with room for pauses; an animal gets a different voice from the narrator
FORMAT_VOICES = {
    "joke_ranking": ("en-US-ChristopherNeural", "+14%"),
    # The service also calls this voice Ryan and Thomas, but only lists it as Oliver now
    "monologue": ("en-GB-OliverNeural", "+6%"),
    "documentary": ("en-GB-OliverNeural", "-4%"),
}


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
    value = str(value).strip()  # keys are often pasted with a stray line break
    return "" if value.startswith("your_") else value


def require_key(name: str, where: str) -> str:
    value = setting(name)
    if not value:
        raise StudioError(
            f"{name} is not set. Get a key at {where}, then put it in .env or "
            ".streamlit/secrets.toml. (Or try --demo, which needs no keys.)"
        )
    return value
