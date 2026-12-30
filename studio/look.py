"""Look at the footage: does each clip clearly show the animal the script says?

Pexels finds words, not animals: "sloth" also returns sloth bears, and "a cow"
can be a herd on the horizon. One frame per clip goes to a model that can see,
side by side in a single picture because the free tier is counted in tokens.
"""
from __future__ import annotations

import base64
import json
import logging
import tempfile
from pathlib import Path

from . import config, media
from .script import ask_llm

log = logging.getLogger(__name__)
SAME = {"llama": ("alpaca",), "alpaca": ("llama",), "husky": ("dog",), "dachshund": ("dog",), "pug": ("dog",),
        "golden": ("dog",), "corgi": ("dog",), "bulldog": ("dog",), "duck": ("mallard",), "rooster": ("chicken",),
        "goose": ("geese",), "kitten": ("cat",), "puppy": ("dog",), "seagull": ("gull",), "tortoise": ("turtle",), "toad": ("frog",),
        "hermit": ("crab",)}


def grid(clips: list, out: Path, moments: list[float] | None = None) -> Path:
    """The moment used from each clip, side by side."""
    inputs, scaled = [], []
    for i, clip in enumerate(clips):
        inputs += ["-ss", f"{moments[i] if moments else min(1.0, clip.seconds / 3):.2f}", "-i", clip.path]
        scaled.append(f"[{i}:v]trim=end_frame=1,scale=256:456:force_original_aspect_ratio=increase,"
                      f"crop=256:456,setsar=1[v{i}]")
    row = "".join(f"[v{i}]" for i in range(len(clips)))
    join = f"{row}hstack={len(clips)}" if len(clips) > 1 else f"{row}null"
    media.ffmpeg(*inputs, "-filter_complex", ";".join([*scaled, join]), "-frames:v", 1, "-update", 1, out)
    return out


def doubts(clips: list, animals: list[str], alone: bool, moments: list[float] | None = None) -> list[str]:
    """What looks wrong, one line per bad clip. Clips and animals are matched by position."""
    with tempfile.TemporaryDirectory(prefix="studio_") as temp:
        picture = base64.b64encode(grid(clips, Path(temp) / "grid.jpg", moments).read_bytes()).decode()
    prompt = (f"{len(clips)} separate video frames side by side, numbered from the left. Neighbours may show the same "
              "animal again: count only within one frame. For each, say which animal it "
              "is (look carefully at fur, feet and shape), how many there are, and how easy it is to see: "
              '"clear", "small" or "hidden". Return JSON {"frames":[{"n":1,"animal":"","count":1,"seen":""}]}')
    answer = json.loads(ask_llm([{"role": "user", "content": [
        {"type": "text", "text": prompt},
        {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{picture}"}}]}],
        0.0, 800, config.setting("VISION_MODEL", config.VISION_MODEL)))
    frames = {int(frame["n"]): frame for frame in (answer if isinstance(answer, list) else answer["frames"])}
    found = []
    for number, animal in enumerate(animals, 1):
        frame, word = frames.get(number), animal.lower().removeprefix("the ").split()[0]
        if not frame:
            found.append(f"{animal} (clip {number} wasn't looked at)")
            continue
        seen = str(frame["animal"]).lower()
        if not any(name in seen for name in (word, *SAME.get(word, ()))) or f"{word} bear" in seen:
            found.append(f"{animal} (clip {number} looks like: {seen or 'nothing'})")
        elif frame["seen"] != "clear":
            found.append(f"{animal} (clip {number}: too {frame['seen']})")
        elif alone and int(frame["count"]) > 1:
            found.append(f"{animal} (clip {number} shows {frame['count']} of them)")
    return found
