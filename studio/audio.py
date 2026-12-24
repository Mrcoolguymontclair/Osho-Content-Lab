"""Soundtrack: narration, ducked music and reveal sounds, mixed sample-exactly.

With no licensed track in music/, an original beat is synthesised, so a video
never depends on (or gets claimed for) somebody else's song.
"""
from __future__ import annotations

import json
import logging
import random
from pathlib import Path

import numpy as np

from . import config, media

log = logging.getLogger(__name__)
SR = config.SAMPLE_RATE


def _env(n: int, decay: float) -> np.ndarray:
    return np.exp(-np.arange(n) / SR / decay)


def _add(track: np.ndarray, sound: np.ndarray, at: float) -> None:
    start = int(at * SR)
    if 0 <= start < len(track):
        end = min(len(track), start + len(sound))
        track[start:end] += sound[: end - start]


def synth_bed(seconds: float, seed: int = 0) -> np.ndarray:
    """A tense minor-key beat, mono."""
    rng = np.random.default_rng(seed)
    beat = 60 / rng.choice([100, 106, 112])
    root = rng.choice([49.0, 51.9, 55.0])
    chords = [(0, 3, 7), (-4, 0, 3), (-2, 2, 5), (0, 3, 7)]
    track = np.zeros(int(seconds * SR) + 1)

    t = np.arange(int(0.35 * SR)) / SR
    kick = np.sin(2 * np.pi * (45 * t + 9 * (1 - np.exp(-t * 28)))) * _env(len(t), 0.11)
    hat = np.diff(rng.standard_normal(int(0.06 * SR)), prepend=0) * _env(int(0.06 * SR), 0.014)
    clap = np.diff(rng.standard_normal(int(0.2 * SR)), prepend=0) * _env(int(0.2 * SR), 0.045)

    step = 0
    while step * beat / 2 < seconds:
        at, bar = step * beat / 2, step // 8
        chord = chords[bar % 4]
        if step % 8 in (0, 5):
            _add(track, 0.9 * kick, at)
        if step % 8 == 4:
            _add(track, 0.22 * clap, at)
        _add(track, (0.10 if step % 2 else 0.05) * hat, at)
        # plucked arpeggio
        n = int(0.45 * SR)
        tone = np.arange(n) / SR
        freq = root * 4 * 2 ** (chord[step % 3] / 12)
        pluck = sum(np.sin(2 * np.pi * freq * k * tone) / k**1.6 for k in (1, 2, 3, 4))
        _add(track, 0.13 * pluck * _env(n, 0.13), at)
        if step % 8 == 0:  # bass and pad hold for the bar
            n = int(4 * beat * SR)
            tone = np.arange(n) / SR
            shape = np.minimum(1, np.minimum(tone / 0.08, (tone[-1] - tone) / 0.12))
            bass = np.tanh(1.8 * np.sin(2 * np.pi * root * 2 ** (chord[0] / 12) * tone))
            pad = sum(
                np.sin(2 * np.pi * root * 4 * 2 ** (c / 12) * d * tone)
                for c in chord for d in (0.997, 1.003)
            )
            _add(track, (0.30 * bass + 0.035 * pad) * shape, at)
        step += 1
    return track / (np.abs(track).max() or 1)


def reveal_hit(big: bool = False) -> np.ndarray:
    """A short riser into a low impact. The impact lands 0.25 s in."""
    rng = np.random.default_rng(3)
    n, rise = int(1.1 * SR), int(0.25 * SR)
    sound = np.zeros(n)
    noise = np.diff(rng.standard_normal(rise), prepend=0)
    sound[:rise] = 0.16 * noise * np.linspace(0, 1, rise) ** 2
    t = np.arange(n - rise) / SR
    boom = np.sin(2 * np.pi * (42 * t + 7 * (1 - np.exp(-t * 16))))
    sound[rise:] = (1.0 if big else 0.7) * boom * _env(len(t), 0.32 if big else 0.18)
    return sound


def pick_track() -> Path | None:
    """A user track from music/, but only if its licence is written down."""
    library = config.MUSIC_DIR / "music_library.json"
    try:
        entries = json.loads(library.read_text(encoding="utf-8")).get("music_files", [])
    except (OSError, ValueError):
        return None
    usable = [
        path for entry in entries
        if entry.get("license") and (path := config.MUSIC_DIR / entry.get("filename", "")).is_file()
    ]
    return random.choice(usable) if usable else None


def _duck(segments: list, samples: int) -> np.ndarray:
    """Music gain: low while someone is speaking, up in the gaps, smooth between."""
    gain = np.ones(samples)
    for segment in segments:
        if segment.words:
            start, end = segment.words[0].start - 0.08, segment.words[-1].end + 0.05
            gain[max(0, int(start * SR)): int(end * SR)] = 0.42
    window = int(0.12 * SR)
    padded = np.pad(gain, (window, window), mode="edge")
    total = np.cumsum(padded)
    return ((total[window:] - total[:-window]) / window)[window // 2: window // 2 + samples]


def mix(segments: list, total: float, out: Path, seed: int = 0) -> str:
    """Write the full soundtrack and return where the music came from."""
    samples = round(total * SR)
    voice = np.zeros(samples)
    for segment in segments:
        _add(voice, segment.audio, segment.start)
    rms = np.sqrt(np.mean(voice[np.abs(voice) > 0.01] ** 2)) if np.any(np.abs(voice) > 0.01) else 1
    voice *= 0.16 / rms

    track = pick_track()
    if track:
        music = media.read_audio(track)[:, 0].astype(float)
        music = np.tile(music, samples // len(music) + 1)
        music_name = track.name
    else:
        music = synth_bed(total, seed)
        music_name = "original (synthesised)"
    music = music[:samples]
    music *= 0.075 / (np.sqrt(np.mean(music**2)) or 1)
    music *= _duck(segments, samples)
    fade = min(samples, int(0.5 * SR))
    music[-fade:] *= np.linspace(1, 0, fade)

    effects = np.zeros(samples)
    for segment in segments:
        if segment.item:
            _add(effects, 0.3 * reveal_hit(segment.item.rank == 1), max(0, segment.start - 0.25))

    mono = np.tanh(voice + music + effects)
    media.write_wav(out, np.repeat(mono[:, None], 2, axis=1))
    log.info("Music: %s", music_name)
    return music_name
