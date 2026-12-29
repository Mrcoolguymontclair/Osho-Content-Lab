"""Topic in, finished Short out.

The narration is recorded first and every other length is derived from it, in
whole frames, so picture, captions and voice cannot drift apart.
"""
from __future__ import annotations

import json
import logging
import math
import re
import shutil
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from . import audio, captions, check, config, media
from .config import FPS, HEIGHT, SAMPLE_RATE, WIDTH, StudioError
from .footage import Clip
from .script import FACTUAL, Item, Script
from .voice import Word, count_intro_words

log = logging.getLogger(__name__)
MOODS = {"ranking": "tense", "quiz": "tense", "documentary": "calm"}  # the rest are "funny"


@dataclass
class Segment:
    item: Item | None  # None for the hook
    audio: np.ndarray
    words: list[Word]
    frames: int
    intro_words: int = 0
    first_frame: int = 0
    clips: list[Clip] = field(default_factory=list)
    think: tuple[float, float] | None = None  # when a quiz waits for the viewer

    @property
    def start(self) -> float:
        return self.first_frame / FPS

    @property
    def end(self) -> float:
        return (self.first_frame + self.frames) / FPS

    @property
    def caption_words(self) -> list[Word]:
        return self.words[self.intro_words:]

    @property
    def intro_end(self) -> float:
        """When the reveal card gives way to the captions."""
        if self.intro_words < len(self.words):
            return self.words[self.intro_words].start
        return self.end


@dataclass
class Shot:
    clip: Clip
    offset: float
    frames: int
    zoom: float = 1.0
    whole: bool = False  # show the full frame over a blurred copy, not cropped to fill


def reading_time(text: str) -> float:
    """Long enough to read a caption and look at the clip."""
    return 1.4 + 0.32 * len(text.split())


def _trim(speech) -> tuple[np.ndarray, list[Word], float]:
    """A recording without its silent ends, its words timed from the new start, and its length."""
    if not speech.words:
        raise StudioError("The voice returned no word timings")
    samples = media.read_audio(speech.path)[:, 0]
    cut = max(0.0, speech.words[0].start - 0.04)
    stop = min(len(samples) / SAMPLE_RATE, speech.words[-1].end + 0.12)
    return (samples[int(cut * SAMPLE_RATE): int(stop * SAMPLE_RATE)],
            [Word(w.text, w.start - cut, w.end - cut) for w in speech.words], stop - cut)


def record(script: Script, voice, work: Path) -> list[Segment]:
    """Narrate each part, trim its silence, and lay the parts end to end."""
    parts: list[tuple[Item | None, str]] = [(None, script.hook)] if script.hook else []
    parts += [(item, script.spoken(item)) for item in script.items]
    if script.outro:
        parts.append((None, script.outro))
    gap = config.SEGMENT_GAP if script.format in FACTUAL else config.JOKE_GAP
    # A quiz question and its answer are two recordings with a pause between; a caption has none
    texts = [[item.narration, item.reveal] if item and script.format == "quiz" else [text] if text else []
             for item, text in parts]
    segments: list[Segment] = []
    frame = 0
    flat = [text for group in texts for text in group]
    with ThreadPoolExecutor(3) as pool:  # mostly waiting on the voice service
        speeches = iter(list(pool.map(lambda job: voice.speak(job[1], work / f"voice_{job[0]}.mp3"), enumerate(flat))))
    for (item, _), group in zip(parts, texts):
        sounds = [_trim(next(speeches)) for _ in group]
        start, think = frame / FPS, None
        if not sounds:
            sound, words, seconds = np.zeros(0), [], reading_time(item.narration)
        else:
            sound, words, seconds = sounds[0]
        if len(sounds) == 2:
            answer, more, extra = sounds[1]
            # whole frames, so the picture can change exactly when the answer comes
            asked = math.ceil(seconds * FPS) / FPS
            told = asked + round(config.THINK_SECONDS * FPS) / FPS
            joined = np.zeros(round(told * SAMPLE_RATE) + len(answer))
            joined[: len(sound)], joined[len(joined) - len(answer):] = sound, answer
            words = words + [Word(w.text, w.start + told, w.end + told) for w in more]
            sound, seconds, think = joined, told + extra, (start + asked, start + told)
        frames = math.ceil((seconds + (gap if sounds else 0)) * FPS)
        segments.append(Segment(
            item=item,
            audio=sound,
            words=[Word(w.text, w.start + start, w.end + start) for w in words],
            frames=frames,
            intro_words=count_intro_words(words, script.intro(item)) if item and script.intro(item) else 0,
            first_frame=frame,
            think=think,
        ))
        frame += frames
    if frame / FPS > config.MAX_SECONDS:
        raise StudioError(
            f"The narration runs {frame / FPS:.0f}s; the limit is {config.MAX_SECONDS:.0f}s. "
            "Shorten the script or use fewer items."
        )
    return segments


def split_frames(frames: int, target_seconds: float) -> list[int]:
    count = max(1, round(frames / FPS / target_seconds))
    edges = [round(frames * i / count) for i in range(count + 1)]
    return [b - a for a, b in zip(edges, edges[1:])]


def plan_shots(clips: list[Clip], lengths: list[int]) -> list[Shot]:
    """Cycle through the clips; a repeated clip shows a later part, punched in."""
    shots = []
    uses = math.ceil(len(lengths) / len(clips))
    for i, frames in enumerate(lengths):
        clip, use = clips[i % len(clips)], i // len(clips)
        spare = max(0.0, clip.seconds - frames / FPS - 0.1)
        # skip a slow first moment when there is footage to spare
        lead = min(0.4, spare) if uses == 1 else 0.0
        offset = lead + (spare * use / (uses - 1) if uses > 1 else 0.0)
        shots.append(Shot(clip, offset, frames, 1.0 + 0.14 * (use % 2)))
    return shots


def spread(shots: list[Shot]) -> None:
    """When several lines share one clip, give each a later moment of it, not the same one again."""
    by_clip: dict[str, list[Shot]] = {}
    for shot in shots:
        by_clip.setdefault(shot.clip.source, []).append(shot)
    for same in by_clip.values():
        spare = max(0.0, same[0].clip.seconds - max(s.frames for s in same) / FPS - 0.1)
        for use, shot in enumerate(same[1:], 1):
            shot.offset, shot.zoom = spare * use / (len(same) - 1), 1.0 + 0.14 * (use % 2)
        if len(same) > 1:
            same[0].offset = 0.0


def open_lively(shots: list[Shot]) -> None:
    """Start the video on its first clip's liveliest moment: people decide in a second or two.

    A clip that carries on through later shots only skips within its first third, so its story
    still runs in order.
    """
    first = shots[0]
    same = [s for s in shots if s.clip.source == first.clip.source]
    spare = max(0.0, first.clip.seconds - max(s.frames for s in same) / FPS - 0.1)
    first.offset = media.liveliest(first.clip.path, spare / 3 if len(same) > 1 else spare)
    for shot in same[1:]:
        shot.offset = first.offset + shot.offset * (1 - first.offset / spare) if spare else shot.offset


def look_closely(script: Script, segments: list[Segment], shots: list[Shot]) -> list[str]:
    """Ask a model that can see whether the clips show the right animal."""
    from . import look

    shown, moments, frame = [s for s in segments if s.item], {}, 0
    for shot in shots:
        moments[frame] = min(shot.offset + shot.frames / FPS / 2, max(0.0, shot.clip.seconds - 0.2))
        frame += shot.frames
    try:
        return look.doubts([s.clips[0] for s in shown], [(s.item.queries or [s.item.name])[0] for s in shown],
                           alone=script.format == "monologue",
                           moments=[moments[s.first_frame] for s in shown])
    except (StudioError, ValueError, KeyError, TypeError) as error:
        return [f"any of it (nothing could look at the clips: {error})"]


def choose_footage(segments: list[Segment], footage, shot_seconds: float = config.SHOT_SECONDS) -> list[Shot]:
    items = [s for s in segments if s.item]
    planned: dict[int, list[Shot]] = {}
    for segment in items:
        log.info("Footage: %s", segment.item.name or segment.item.narration)
        lengths = split_frames(segment.frames, shot_seconds)
        if segment.think:  # the first clip asks, the second shows the answer
            asking = round(segment.think[1] * FPS) - segment.first_frame
            lengths = [asking, segment.frames - asking]
        elif not segment.words:  # one caption, one clip, no cuts
            lengths = [segment.frames]
        segment.clips = footage.clips(segment.item, len(lengths))
        planned[id(segment)] = plan_shots(segment.clips, lengths)
    spread([shot for segment in items for shot in planned[id(segment)]])
    shots: list[Shot] = []
    for segment in segments:
        if segment.item:
            shots += planned[id(segment)]
        elif segment is not segments[0]:  # the outro calls back to the first item
            segment.clips = items[0].clips
            shots += plan_shots(segment.clips[:1], [segment.frames])
        else:
            # Tease the countdown in quick cuts, without giving away #1
            teasers = [s.clips[-1] for s in reversed(items) if s.item.rank != 1]
            segment.clips = teasers or items[0].clips
            shots += plan_shots(
                segment.clips, split_frames(segment.frames, config.HOOK_SHOT_SECONDS)
            )
    open_lively(shots)
    return shots


def render_shot(shot: Shot, path: Path) -> None:
    width, height = (2 * round(x * shot.zoom / 2) for x in (WIDTH, HEIGHT))
    loop = ["-stream_loop", "-1"] if shot.clip.seconds < shot.offset + shot.frames / FPS + 0.1 else []
    fill = (f"scale={width}:{height}:force_original_aspect_ratio=increase:flags=bicubic,"
            f"crop={WIDTH}:{HEIGHT},setsar=1")
    if shot.whole:
        fill = (f"split[a][b];[a]scale=270:480:force_original_aspect_ratio=increase,crop=270:480,"
                f"gblur=12,eq=brightness=-0.12,scale={WIDTH}:{HEIGHT},setsar=1[back];"
                f"[b]scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=decrease:flags=bicubic,"
                "setsar=1[front];[back][front]overlay=(W-w)/2:(H-h)/2")
    media.ffmpeg(
        *loop, "-ss", f"{shot.offset:.3f}", "-i", shot.clip.path.resolve(),
        "-vf", f"fps={FPS},{fill},eq=contrast=1.05:saturation=1.12,format=yuv420p",
        "-frames:v", shot.frames, "-an",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-video_track_timescale", "15360",
        path,
    )


def assemble(shots: list[Shot], ass: Path, soundtrack: Path, total: float, work: Path, out: Path) -> list[str]:
    """Render everything to `out`; returns any problems seen in the footage."""
    paths = [work / f"shot_{i:03d}.mp4" for i in range(len(shots))]
    with ThreadPoolExecutor(2) as pool:  # each ffmpeg is itself multi-threaded
        list(pool.map(render_shot, shots, paths))
    (work / "shots.txt").write_text("".join(f"file '{p.name}'\n" for p in paths), encoding="utf-8")
    footage = ("-f", "concat", "-safe", "0", "-i", "shots.txt")
    shutil.copytree(config.FONTS_DIR, work / "fonts", dirs_exist_ok=True)
    with ThreadPoolExecutor(1) as pool:
        problems = pool.submit(check.picture, *footage, cwd=work)
        # Run inside `work` with bare names: no path escaping inside filters.
        # veryfast at 17 measures the same as fast at 19 (SSIM 0.969) in 42% less time.
        media.ffmpeg(
            *footage, "-i", soundtrack.name,
            "-vf", f"ass={ass.name}:fontsdir=fonts",
            "-af", f"loudnorm=I=-14:TP=-1.5:LRA=11,aresample={SAMPLE_RATE}",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "17", "-profile:v", "high",
            "-c:a", "aac", "-b:a", "192k", "-t", f"{total:.3f}", "-movflags", "+faststart",
            out.resolve(), cwd=work,
        )
        return problems.result()


def new_folder(title: str, out_dir: Path | None = None) -> Path:
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:50] or "video"
    folder = Path(out_dir or config.OUTPUT_DIR) / f"{time.strftime('%Y%m%d-%H%M%S')}-{slug}"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def finish(folder: Path, title: str, total: float, problems: list[str], music: tuple[str, str],
           credits: dict[str, str], **details) -> Path:
    """Inspect the video, write its manifest and description, raise if it isn't good."""
    video = folder / "video.mp4"
    problems = problems + check.inspect(video, total)
    name, credit = music
    (folder / "manifest.json").write_text(json.dumps({
        "title": title, "seconds": round(total, 2), "music": name,
        "footage": [{"url": url, "by": by} for url, by in credits.items()],
        "problems": problems, **details,
    }, indent=2, ensure_ascii=False), encoding="utf-8")
    people = ", ".join(dict.fromkeys(by for by in credits.values() if by))
    lines = [title, ""] + ([f"Clips: {people}"] if people else []) + ([f"Music: {credit}"] if credit else [])
    sources = dict.fromkeys(f["url"] for f in details.get("facts", []) if f["url"])
    lines += ["", "Sources:", *sources] if sources else []
    (folder / "description.txt").write_text("\n".join(lines).strip() + "\n", encoding="utf-8")
    if problems:
        raise StudioError(f"{video} was rendered but failed checks: {'; '.join(problems)}")
    return video


def make_video(script: Script, voice, footage, out_dir: Path | None = None, look: bool = False) -> Path:
    """Render `script`. With `look`, a model checks the clips show the right animals.

    Returns the video path; raises StudioError if it isn't good."""
    started = time.monotonic()
    folder = new_folder(script.title, out_dir)
    funny = script.format in ("joke_ranking", "monologue")  # one animal a line, so a model can check it
    (folder / "script.json").write_text(
        json.dumps(script.to_dict(), indent=2, ensure_ascii=False), encoding="utf-8"
    )
    with tempfile.TemporaryDirectory(prefix="studio_") as temp:
        work = Path(temp)
        log.info("Recording narration")
        segments = record(script, voice, work)
        total = segments[-1].end
        shots = choose_footage(
            segments, footage, config.SHOT_SECONDS if script.format == "ranking" else config.JOKE_SHOT_SECONDS)
        doubts = list(getattr(footage, "doubts", []))
        if look and funny:
            log.info("Looking at the clips")
            doubts += look_closely(script, segments, shots)
            for doubt in doubts:
                log.warning("  the footage may not show %s", doubt)
        (work / "overlay.ass").write_text(
            captions.build(script.title, segments, total, script.format), encoding="utf-8")
        music = audio.mix(segments, total, work / "sound.wav", seed=len(script.title),
                          mood=MOODS.get(script.format, "funny"))
        log.info("Rendering %.1fs from %d shots", total, len(shots))
        problems = assemble(shots, work / "overlay.ass", work / "sound.wav", total, work,
                            folder / "video.mp4")

    credits = {c.source: c.credit for s in segments for c in s.clips}
    return finish(folder, script.title, total, problems, music, credits, format=script.format,
                  render_seconds=round(time.monotonic() - started),
                  facts=script.facts, footage_doubts=doubts,
                  items=[item.name for item in script.items if item.name])


def past_titles(out_dir: Path | None = None) -> list[str]:
    """Titles and items already made, newest first."""
    found = []
    for path in sorted(Path(out_dir or config.OUTPUT_DIR).glob("*/manifest.json"), reverse=True):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            names = ", ".join(data["items"])
            found.append(f"{data['title']} ({names})" if names else data["title"])
        except (OSError, ValueError, KeyError):
            continue
    return found
