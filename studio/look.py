"""Look at the footage: does each clip clearly show the animal the script says?

Pexels finds words, not animals: "sloth" also returns sloth bears, and "a cow"
can be a herd on the horizon, and animals walk out of the picture. Three frames of
each shot go to a model that can see, in a single picture because the free tier is
counted in tokens.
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
        "hermit": ("crab",), "border": ("dog", "collie")}


WHEN = {0.08: "start", 0.5: "middle", 0.92: "end"}  # how far through a shot to look
HEAD = ('"face" if {} head and face are easy to see, even from the side, "part" if the head is cut off by the edge, '
        'turned away, hidden, or too dark or small to make out, or "none" if ')
AT_ONCE = 4   # clips in one picture: more, and each is too small to judge


def grid(clips: list, out: Path, moments: list[list[float]]) -> Path:
    """One column a clip, showing its moments from top to bottom."""
    inputs, parts, columns = [], [], []
    for clip, times in zip(clips, moments):
        cells = []
        for at in times:
            n = len(inputs) // 4
            inputs += ["-ss", f"{max(0.0, min(at, clip.seconds - 0.2)):.2f}", "-i", clip.path]
            parts.append(f"[{n}:v]trim=end_frame=1,scale=196:349:force_original_aspect_ratio=increase,"
                         f"crop=196:349,pad=200:356,setsar=1[v{n}]")
            cells.append(f"[v{n}]")
        columns.append(f"[c{len(columns)}]")
        parts.append("".join(cells) + (f"vstack={len(cells)}" if len(cells) > 1 else "null") + columns[-1])
    parts.append("".join(columns) + (f"hstack={len(columns)}" if len(columns) > 1 else "null"))
    media.ffmpeg(*inputs, "-filter_complex", ";".join(parts), "-frames:v", 1, "-update", 1, out)
    return out


def _ask(prompt: str, clips: list, moments: list[list[float]], answers: str) -> dict[int, dict]:
    """The model's answer for each numbered part of the picture."""
    with tempfile.TemporaryDirectory(prefix="studio_") as temp:
        picture = base64.b64encode(grid(clips, Path(temp) / "grid.jpg", moments).read_bytes()).decode()
    answer = json.loads(ask_llm([{"role": "user", "content": [
        {"type": "text", "text": prompt},
        {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{picture}"}}]}],
        0.0, 900, config.setting("VISION_MODEL", config.VISION_MODEL)))
    return {int(part["n"]): part for part in (answer if isinstance(answer, list) else answer[answers])}


def _faceless(clip, animal: str, times: list[float]) -> str:
    """A second, closer look at one doubted clip: when its face can't be seen, or nothing.

    Alone the first look doubted 5 of 34 good clips; both together doubted 1, and still caught 5 of 9 bad ones.
    """
    found = _ask(f"Three separate photos side by side, numbered from the left. Each should show a {animal}. Judge each "
                 f"photo by itself: {HEAD.format('its')}there is no head in the photo. Return JSON "
                 '{"photos":[{"n":1,"sees":"what the photo shows, in a few words","head":""}]}',
                 [clip] * len(times), [[at] for at in times], "photos")
    return " and ".join(when for n, when in enumerate(WHEN.values(), 1) if found[n]["head"] != "face")


def doubts(clips: list, animals: list[str], alone: bool, spans: list[tuple[float, float]]) -> list[str]:
    """What looks wrong, one line per bad clip. Clips, animals and spans (where each clip's shot starts,
    and its seconds) are matched by position."""
    moments = [[start + seconds * part for part in WHEN] for start, seconds in spans]
    parts: dict[int, dict] = {}
    for first in range(0, len(clips), AT_ONCE):
        some = slice(first, first + AT_ONCE)
        count = len(clips[some])
        found = _ask(
            f"This picture is a table of video frames: {count} columns, 3 rows. Each column is one video clip, numbered "
            "from the left, and its rows show the start, middle and end of that clip. Neighbours may show the same animal "
            f"again: count only within one frame. Judge each of the {3 * count} frames by itself. Say which animal the "
            "clip shows (look carefully at fur, feet and shape) and how many of them. Then for start, middle and end say "
            f"what can be seen of the animal's face: {HEAD.format('its')}the animal is not there or only its body or tail "
            'shows. Return JSON {"clips":[{"n":1,"animal":"","count":1,"start":"","middle":"","end":""}]}',
            clips[some], moments[some], "clips")
        parts |= {first + n: part for n, part in found.items()}
    found = []
    for number, animal in enumerate(animals, 1):
        part, name = parts.get(number), animal.lower().removeprefix("the ")
        word = name.split()[0]
        if not part:
            found.append(f"{animal} (clip {number} wasn't looked at)")
            continue
        seen = str(part["animal"]).lower()
        if not any(known in seen for known in (word, *SAME.get(word, ()))) or f"{word} bear" in seen:
            found.append(f"{animal} (clip {number} looks like: {seen or 'nothing'})")
        elif alone and int(part["count"]) > 1:
            found.append(f"{animal} (clip {number} shows {part['count']} of them)")
        elif any(part[when] != "face" for when in WHEN.values()):
            if when := _faceless(clips[number - 1], name, moments[number - 1]):
                found.append(f"{animal} (clip {number}: its face can't be seen at the {when})")
    return found
