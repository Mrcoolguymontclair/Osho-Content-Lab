"""Offline stand-ins, so the whole pipeline runs with no keys and no network.

The result proves the install works. It isn't meant to be published.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

from . import config, media
from .footage import Clip
from .script import Script, parse_script
from .voice import Speech, Word


def _has_flite() -> bool:
    listing = subprocess.run(["ffmpeg", "-hide_banner", "-filters"], capture_output=True, text=True)
    return " flite " in listing.stdout


class DemoVoice:
    """A robot voice where ffmpeg has one, otherwise a tone; timings are estimated."""

    def __init__(self) -> None:
        self.flite = _has_flite()

    def speak(self, text: str, path: Path) -> Speech:
        path = path.with_suffix(".wav")
        words = text.split()
        if self.flite:
            (path.parent / "line.txt").write_text(text, encoding="utf-8")
            media.ffmpeg("-f", "lavfi", "-i", "flite=textfile=line.txt:voice=slt",
                         "-af", "atempo=1.15", path.name, cwd=path.parent)
        else:
            media.ffmpeg("-f", "lavfi", "-i", f"sine=f=220:d={len(words) * 0.36:.2f}", path)
        weights = [len(w) + 2 + 4 * (w[-1] in ".,?!") for w in words]
        scale, clock, timed = media.duration(path) / sum(weights), 0.0, []
        for word, weight in zip(words, weights):
            timed.append(Word(word, clock, clock + weight * scale))
            clock += weight * scale
        return Speech(path, timed)


class DemoFootage:
    """Moving test patterns, or your own .mp4 files from `folder`."""

    def __init__(self, folder: Path | None = None) -> None:
        self.files = sorted(Path(folder).glob("*.mp4")) if folder else []
        self.cache = config.CACHE_DIR / "demo"
        self.cache.mkdir(parents=True, exist_ok=True)
        self.next = 0

    def clips(self, queries: list[str], wanted: int) -> list[Clip]:
        clips = []
        for _ in range(wanted):
            index, self.next = self.next, self.next + 1
            if self.files:
                path = self.files[index % len(self.files)]
            else:
                path = self.cache / f"pattern_{index % 12}.mp4"
                if not path.exists():
                    media.ffmpeg(
                        "-f", "lavfi", "-i",
                        f"testsrc2=s=540x960:r=30:d=4,hue=h={index % 12 * 30}",
                        "-c:v", "libx264", "-preset", "ultrafast", path)
            clips.append(Clip(path, media.duration(path), f"demo:{path.name}"))
        return clips


def demo_script() -> Script:
    return parse_script({
        "title": "5 Animals With Real Superpowers",
        "hook": "One of these animals can survive being frozen solid.",
        "items": [
            {"rank": 5, "name": "Mantis Shrimp", "queries": ["mantis shrimp", "coral reef"],
             "narration": "It punches so fast that the water around its claw boils for an instant."},
            {"rank": 4, "name": "Electric Eel", "queries": ["electric eel", "river fish"],
             "narration": "It can fire hundreds of volts, enough to stun prey without ever touching it."},
            {"rank": 3, "name": "Axolotl", "queries": ["axolotl", "aquarium"],
             "narration": "Lose a leg and it simply grows a new one, bones, muscle, nerves and all."},
            {"rank": 2, "name": "Peregrine Falcon", "queries": ["falcon flying", "bird of prey"],
             "narration": "In a hunting dive it passes two hundred miles an hour, faster than any other animal."},
            {"rank": 1, "name": "Wood Frog", "queries": ["frog forest", "frog"],
             "narration": "In winter its heart stops and its body freezes. In spring it thaws out and hops away."},
        ],
    })
