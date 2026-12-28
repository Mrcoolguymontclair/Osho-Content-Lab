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


def funny_bed(seconds: float, seed: int = 0) -> np.ndarray:
    """A sneaky pizzicato tune over an oom-pah bass, mono."""
    rng = np.random.default_rng(seed)
    beat = 60 / rng.choice([116, 122, 128])
    root = rng.choice([48, 50, 53])  # MIDI note
    track = np.zeros(int(seconds * SR) + 1)

    def note(midi: float, length: float, decay: float, power: float) -> np.ndarray:
        t = np.arange(int(length * SR)) / SR
        freq = 440 * 2 ** ((midi - 69) / 12)
        tone = sum(np.sin(2 * np.pi * freq * k * t) / k**power * np.exp(-t * k / decay / 4)
                   for k in (1, 2, 3, 4, 5))
        return tone * _env(len(t), decay) * np.minimum(1, t / 0.004)

    chords = [(0, 4, 7), (0, 4, 7), (5, 9, 12), (7, 11, 14)]
    # semitones per eighth note; None rests. The chromatic steps are the "sneaking"
    phrases = [
        [12, None, 11, 12, None, 7, None, None], [4, None, 3, 4, None, 7, None, None],
        [9, None, 8, 9, None, 12, 14, None], [11, None, 10, 11, None, 7, 5, None],
        [12, 14, 16, None, 12, None, 7, None], [17, None, 16, 14, None, 12, None, None],
    ]
    tune = [phrases[i] for i in (rng.integers(0, 2), 1, 2, 3, 4, 1, 5, 3)]
    woodblock = note(88, 0.08, 0.02, 1.0)
    for step in range(int(seconds / (beat / 2)) + 1):
        at, bar, eighth = step * beat / 2, step // 8, step % 8
        chord = chords[bar % 4]
        if eighth % 4 == 0:  # oom
            low = chord[0] if eighth == 0 else chord[2] - 12
            _add(track, 0.62 * note(root - 12 + low, 0.4, 0.13, 1.5), at)
        elif eighth % 4 == 2:  # pah
            for interval in chord:
                _add(track, 0.15 * note(root + 12 + interval, 0.2, 0.05, 1.3), at)
        pitch = tune[bar % 8][eighth]
        if pitch is not None:
            _add(track, 0.42 * note(root + 12 + pitch, 0.35, 0.09, 1.1), at)
        if eighth in (3, 7):
            _add(track, 0.10 * woodblock, at)
    return track / (np.abs(track).max() or 1)


def calm_bed(seconds: float, seed: int = 0) -> np.ndarray:
    """Slow, warm chords with a sparse harp over them, mono: a nature documentary."""
    rng = np.random.default_rng(seed)
    root, bar = rng.choice([48, 50, 53]), 4.0
    track = np.zeros(int(seconds * SR) + 1)
    chords = [(0, 7, 12, 16), (-3, 4, 12, 16), (5, 9, 12, 17), (-5, 7, 11, 14)]

    def freq(step: float) -> float:
        return 440 * 2 ** ((root + step - 69) / 12)
    for number in range(int(seconds / bar) + 1):
        chord = chords[number % 4]
        t = np.arange(int((bar + 1.5) * SR)) / SR  # each chord melts into the next
        shape = np.minimum(1, np.minimum((t + 0.4) / 1.5, (t[-1] - t) / 1.5))
        pad = sum(np.sin(2 * np.pi * freq(c) * d * k * t) / k**2.2
                  for c in chord for d in (0.998, 1.002) for k in (1, 2, 3))
        _add(track, 0.10 * pad * shape, number * bar)
        for beat in range(4):
            tone = np.arange(int(1.2 * SR)) / SR
            pluck = sum(np.sin(2 * np.pi * freq(12 + chord[(beat * 2 + number) % 4]) * k * tone) / k**2 for k in (1, 2, 3))
            _add(track, 0.22 * pluck * _env(len(tone), 0.35) * np.minimum(1, tone / 0.005), number * bar + beat)
    return track / (np.abs(track).max() or 1)


BEDS = {"funny": funny_bed, "calm": calm_bed, "tense": synth_bed}


def tick() -> np.ndarray:
    t = np.arange(int(0.05 * SR)) / SR
    return np.sin(2 * np.pi * 1500 * t) * _env(len(t), 0.01)


def ding() -> np.ndarray:
    """Two rising bell notes: the answer."""
    t = np.arange(int(0.7 * SR)) / SR
    bell = sum(np.sin(2 * np.pi * 988 * k * t) / k**2 for k in (1, 2, 3)) * _env(len(t), 0.16)
    sound = np.zeros(int(0.8 * SR))
    _add(sound, bell, 0)
    _add(sound, np.interp(np.arange(len(t)) * 1.335, np.arange(len(t)), bell, right=0), 0.09)
    return sound


def boing() -> np.ndarray:
    """A springy pop. It starts 0.25 s in, to line up like `reveal_hit`."""
    t = np.arange(int(0.4 * SR)) / SR
    pitch = 260 + 240 * np.minimum(1, t / 0.12) + 28 * np.sin(2 * np.pi * 17 * t)
    tone = np.sin(2 * np.pi * np.cumsum(pitch) / SR) * _env(len(t), 0.1) * np.minimum(1, t / 0.005)
    return np.concatenate([np.zeros(int(0.25 * SR)), tone])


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


def pick_track(mood: str = "tense") -> tuple[Path, str] | None:
    """A user track from music/ and its credit line, but only if its licence is
    written down. A track with no `mood` suits every video."""
    library = config.MUSIC_DIR / "music_library.json"
    try:
        entries = json.loads(library.read_text(encoding="utf-8")).get("music_files", [])
    except (OSError, ValueError):
        return None
    usable = [
        (path, entry.get("credit", "")) for entry in entries
        if entry.get("license") and entry.get("mood", mood) == mood and (path := config.MUSIC_DIR / entry.get("filename", "")).is_file()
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


def _level(sound: np.ndarray, target: float) -> np.ndarray:
    """Scale to a loudness, ignoring silent stretches."""
    loud = sound[np.abs(sound) > 0.01]
    return sound * target / np.sqrt(np.mean(loud**2)) if len(loud) else sound


def _music(total: float, mood: str, seed: int) -> tuple[np.ndarray, str, str]:
    """Music at background level, with its name and credit."""
    samples = round(total * SR)
    track = pick_track(mood)
    if track:
        path, credit = track
        music = media.read_audio(path)[:, 0].astype(float)
        music, name = np.tile(music, samples // len(music) + 1), path.name
    else:
        music = BEDS[mood](total, seed)
        name, credit = "original (synthesised)", ""
    music = music[:samples]
    music *= 0.075 / (np.sqrt(np.mean(music**2)) or 1)
    fade = min(samples, int(0.5 * SR))
    music[-fade:] *= np.linspace(1, 0, fade)
    log.info("Music: %s", name)
    return music, name, credit


def _write(out: Path, sound: np.ndarray) -> None:
    media.write_wav(out, np.repeat(np.tanh(sound)[:, None], 2, axis=1))


def mix_clips(sounds: list[tuple[float, np.ndarray]], total: float, out: Path, seed: int = 0) -> tuple[str, str]:
    """Funny music under each clip's own sound, given (start, samples) pairs."""
    music, name, credit = _music(total, "funny", seed)
    mixed = music * 1.3
    edge = int(0.02 * SR)
    for index, (start, sound) in enumerate(sounds):
        sound = np.clip(_level(sound.astype(float), 0.11), -0.8, 0.8)
        if len(sound) > 2 * edge:  # no clicks where the cut falls
            sound[:edge] *= np.linspace(0, 1, edge)
            sound[-edge:] *= np.linspace(1, 0, edge)
        _add(mixed, sound, start)
        if index:
            _add(mixed, 0.12 * boing(), start - 0.25)
    _write(out, mixed)
    return name, credit


def mix(segments: list, total: float, out: Path, seed: int = 0, mood: str = "tense") -> tuple[str, str]:
    """Write the full soundtrack; returns the music's name and credit."""
    samples = round(total * SR)
    voice = np.zeros(samples)
    for segment in segments:
        _add(voice, segment.audio, segment.start)
    voice = _level(voice, 0.16)
    music, name, credit = _music(total, mood, seed)
    music *= _duck(segments, samples)

    effects = np.zeros(samples)
    for segment in segments:
        if segment.item and segment.item.rank:
            hit = 0.16 * boing() if mood == "funny" else 0.3 * reveal_hit(segment.item.rank == 1)
            _add(effects, hit, max(0, segment.start - 0.25))
        elif segment.item and not segment.words and segment.start:  # a caption nobody reads out
            _add(effects, 0.16 * boing(), segment.start - 0.25)
        if segment.think:
            start, end = segment.think
            for beat in range(int((end - start) * 2)):
                _add(effects, 0.10 * tick(), start + beat / 2)
            _add(effects, 0.10 * ding(), end)
    _write(out, voice + music + effects)
    return name, credit
