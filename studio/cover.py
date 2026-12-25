"""The picture YouTube shows for a video in search, on the channel page and on the home page.

Shorts that people swipe to never show it. Some places crop it to 4:5, so the words stay
inside the middle.
"""
from __future__ import annotations

import io
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from . import config, media
from .config import StudioError
from .script import Script

FONT = "Anton-Regular.ttf"
BOTTOM = 1600  # a 4:5 crop keeps 285 to 1635
WIDEST = 960
WHITE, YELLOW = "#FFFFFF", "#FFD60A"


def _frames(path: Path, start: float, seconds: float) -> list[Image.Image]:
    size = f"{config.WIDTH}:{config.HEIGHT}"
    raw = media.pictures(path, start, seconds, rate=4,
                         look=f"scale={size}:force_original_aspect_ratio=increase,crop={size}")
    return [Image.open(io.BytesIO(b"\xff\xd8" + part)).convert("RGB") for part in raw.split(b"\xff\xd8")[1:]]


def _sharpness(picture: Image.Image) -> float:
    grey = np.asarray(picture.convert("L").resize((270, 480)), float)
    return float(np.abs(np.diff(grey, axis=0)).mean() + np.abs(np.diff(grey, axis=1)).mean())


def _words(title: str) -> tuple[ImageFont.FreeTypeFont, list[str]]:
    """The title at the largest size that fits in three lines."""
    words = title.upper().split()
    for size in range(176, 60, -6):
        font = ImageFont.truetype(str(config.FONTS_DIR / FONT), size)
        lines: list[str] = []
        for word in words:
            if lines and font.getlength(f"{lines[-1]} {word}") <= WIDEST:
                lines[-1] += f" {word}"
            else:
                lines.append(word)
        if len(lines) <= 3 and max(map(font.getlength, lines)) <= WIDEST:
            return font, lines
    raise StudioError(f"The title doesn't fit on a cover: {title}")


def subject(script: Script):
    """The animal named in the title if there is one, else the first one shown."""
    title = script.title.lower()
    named = [i for i in script.items if i.name and i.name.split()[-1].lower() in title]
    return (named or script.items)[0]


def make(script: Script, footage, up: int = 0, item: int | None = None) -> bytes:
    """A JPEG: the sharpest frame of the liveliest moment, with the title in big letters below.

    `up` slides the picture up when the animal is low and the words would hide it. `item` picks
    another line's animal. Both come from someone looking at the cover: the queue's "cover" setting.
    """
    clip = footage.clips(subject(script) if item is None else script.items[item], 1)[0]
    start = media.liveliest(clip.path, max(0.0, clip.seconds - 1.6))
    frames = _frames(clip.path, start, 1.5)
    if not frames:
        raise StudioError(f"Can't get a picture from {clip.path}")
    picture = max(frames, key=_sharpness)
    font, lines = _words(script.title)
    step = round(font.size * 1.18)
    high = step * len(lines)
    top = BOTTOM - high
    moved = Image.new("RGB", picture.size)
    moved.paste(picture, (0, -up))
    # Darken towards the words, and fully before the moved picture ends
    rows = np.arange(config.HEIGHT)
    shade = np.clip((rows - (top - 220)) / 500, 0, 1) * 0.7
    if up:
        shade = np.maximum(shade, np.clip(1 - (config.HEIGHT - up - 20 - rows) / 350, 0, 1))
    picture = Image.fromarray((np.asarray(moved) * (1 - shade)[:, None, None]).astype(np.uint8))
    draw = ImageDraw.Draw(picture)
    for n, line in enumerate(lines):
        draw.text((config.WIDTH // 2, top + n * step), line, font=font, anchor="ma",
                  fill=YELLOW if n == len(lines) - 1 else WHITE, stroke_width=10, stroke_fill="black")
    out = io.BytesIO()
    picture.save(out, "JPEG", quality=88)
    return out.getvalue()


def sheet(covers: list[bytes], out: Path) -> Path:
    """All covers side by side, at about the size a phone shows them."""
    across, wide, high = 8, 200, 356
    page = Image.new("RGB", (across * wide, -(-len(covers) // across) * high))
    for n, cover in enumerate(covers):
        page.paste(Image.open(io.BytesIO(cover)).resize((wide - 6, high - 6)), (n % across * wide, n // across * high))
    out.parent.mkdir(parents=True, exist_ok=True)
    page.save(out, quality=88)
    return out
