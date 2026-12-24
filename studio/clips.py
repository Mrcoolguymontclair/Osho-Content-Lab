"""The library of funny clips, and videos cut from it.

A clip only gets in with a record of who filmed it and why we may use it.
Each one stores its funny moment, a rating and a joke caption, which is what
makes the finished video more than a compilation of other people's footage.
"""
from __future__ import annotations

import json
import logging
import shutil
import tempfile
from dataclasses import asdict, dataclass, field
from pathlib import Path

from . import audio, captions, config, media
from .config import FPS, HEIGHT, SAMPLE_RATE, WIDTH, StudioError
from .footage import Clip
from .pipeline import Shot, assemble, finish, new_folder

log = logging.getLogger(__name__)
SHORTEST, LONGEST = 1.5, 12.0


@dataclass
class FunnyClip:
    file: str
    by: str          # who filmed it
    permission: str  # how we know we may use it
    start: float
    end: float
    caption: str = ""
    rating: int = 3  # 1-5, how funny
    used: list[str] = field(default_factory=list)  # videos it has been in

    @property
    def path(self) -> Path:
        return config.CLIPS_DIR / self.file

    @property
    def seconds(self) -> float:
        return self.end - self.start


def _library() -> Path:
    return config.CLIPS_DIR / "library.json"


def load() -> list[FunnyClip]:
    if not _library().exists():
        return []
    try:
        clips = [FunnyClip(**entry) for entry in json.loads(_library().read_text(encoding="utf-8"))]
    except (ValueError, TypeError) as error:
        raise StudioError(f"{_library()} is damaged: {error}") from error
    for clip in clips:
        if not clip.by.strip() or not clip.permission.strip():
            raise StudioError(f"{clip.file} has no owner or permission recorded")
        if not clip.path.is_file():
            raise StudioError(f"{clip.path} is in the library but the file is missing")
    return clips


def save(clips: list[FunnyClip]) -> None:
    config.CLIPS_DIR.mkdir(parents=True, exist_ok=True)
    partial = _library().with_suffix(".part")
    partial.write_text(json.dumps([asdict(c) for c in clips], indent=2, ensure_ascii=False),
                       encoding="utf-8")
    partial.replace(_library())


def add(source: Path, by: str, permission: str, start: float = 0.0, end: float | None = None,
        caption: str = "", rating: int = 3) -> FunnyClip:
    """Copy a video into the library."""
    if not source.is_file():
        raise StudioError(f"No such file: {source}")
    if not by.strip() or not permission.strip():
        raise StudioError("Say who filmed the clip (--by) and how you may use it (--permission)")
    if not 1 <= rating <= 5:
        raise StudioError("The rating goes from 1 to 5")
    length = media.duration(source)
    end = length if end is None else end
    if not 0 <= start < end <= length + 0.05:
        raise StudioError(f"The moment must be inside the clip, which is {length:.1f}s long")
    if not SHORTEST <= end - start <= LONGEST:
        raise StudioError(f"The moment is {end - start:.1f}s; mark {SHORTEST}-{LONGEST:.0f}s "
                          "of the funniest part with --start and --end")
    clips = load()
    target = config.CLIPS_DIR / source.name
    if any(c.file == source.name for c in clips) or (
            target.exists() and target.resolve() != source.resolve()):
        raise StudioError(f"The library already has a clip called {source.name}")
    config.CLIPS_DIR.mkdir(parents=True, exist_ok=True)
    if not target.exists():
        shutil.copy2(source, target)
    clip = FunnyClip(source.name, by.strip(), permission.strip(), start, min(end, length),
                     caption.strip(), rating)
    save([*clips, clip])
    return clip


def choose(clips: list[FunnyClip], target: float = config.CLIPS_TARGET_SECONDS) -> list[FunnyClip]:
    """The best unused clips that fit: second best opens, the best closes."""
    fresh = sorted((c for c in clips if not c.used), key=lambda c: -c.rating)
    picked: list[FunnyClip] = []
    for clip in fresh:
        if sum(c.seconds for c in picked) + clip.seconds <= target:
            picked.append(clip)
    if len(picked) < 3:
        raise StudioError(f"A clip video needs at least 3 unused clips; there are {len(fresh)}. "
                          "Add more with clips.py")
    best, opener, *middle = picked
    return [opener, *middle, best]


def _sound(clip: FunnyClip):
    if not any(s["codec_type"] == "audio" for s in media.probe(clip.path)["streams"]):
        return None
    samples = media.read_audio(clip.path)[:, 0]
    return samples[int(clip.start * SAMPLE_RATE): int(clip.end * SAMPLE_RATE)]


def _is_wide(path: Path) -> bool:
    """Whether filling the screen would crop much away (allowing for phone rotation)."""
    video = next(s for s in media.probe(path)["streams"] if s["codec_type"] == "video")
    width, height = video["width"], video["height"]
    if any(abs(int(d.get("rotation", 0))) % 180 == 90 for d in video.get("side_data_list", [])):
        width, height = height, width
    return width / height > 1.25 * WIDTH / HEIGHT


def make_clip_video(title: str, out_dir: Path | None = None) -> Path:
    library = load()
    picked = choose(library)
    shots, sounds, lines, frame = [], [], [], 0
    for clip in picked:
        log.info("Clip: %s (rated %d, by %s)", clip.file, clip.rating, clip.by)
        frames = int(clip.seconds * FPS)
        source = Clip(clip.path, media.duration(clip.path), clip.file, clip.by)
        shots.append(Shot(source, clip.start, frames, whole=_is_wide(clip.path)))
        start, frame = frame / FPS, frame + frames
        sound = _sound(clip)
        if sound is not None:
            sounds.append((start, sound[: frames * SAMPLE_RATE // FPS]))
        lines.append((start, frame / FPS, clip.caption))
        if not clip.caption:
            log.warning("  no caption: your own joke on it is what makes this video yours")
    total = frame / FPS
    folder = new_folder(title, out_dir)
    with tempfile.TemporaryDirectory(prefix="studio_") as temp:
        work = Path(temp)
        (work / "overlay.ass").write_text(captions.build_clips(title, lines, total), encoding="utf-8")
        music = audio.mix_clips(sounds, total, work / "sound.wav", seed=len(title))
        problems = assemble(shots, work / "overlay.ass", work / "sound.wav", total, work,
                            folder / "video.mp4")
    video = finish(folder, title, total, problems, music, {c.file: c.by for c in picked},
                   format="clips", items=[c.file for c in picked])
    for clip in picked:
        clip.used.append(folder.name)
    save(library)
    return video
