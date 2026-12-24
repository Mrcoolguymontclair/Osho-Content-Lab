import json
import sys
import types
from pathlib import Path

import numpy as np
import pytest

from studio import audio, captions, config
from studio.footage import Clip
from studio.pipeline import Segment, plan_shots, split_frames
from studio.script import Item
from studio.voice import EdgeVoice, Word, count_intro_words


def test_shots_add_up_to_the_exact_frame_count():
    for frames in range(20, 400, 7):
        lengths = split_frames(frames, 2.6)
        assert sum(lengths) == frames and min(lengths) > 0


def test_a_repeated_clip_shows_a_different_moment():
    shots = plan_shots([Clip(Path("a"), 10, "")], [60, 60, 60])
    assert len({s.offset for s in shots}) == 3
    assert all(s.offset + s.frames / config.FPS <= 10 for s in shots)
    short = plan_shots([Clip(Path("a"), 1, "")], [90])
    assert short[0].offset == 0


def test_intro_is_found_however_the_voice_splits_it():
    words = [Word(t, 0, 0) for t in ["Number", "5", "Box", "Jellyfish", "It", "stings"]]
    assert count_intro_words(words, "Number 5, Box Jellyfish.") == 4


def segment(words, **kwargs):
    item = Item(1, kwargs.pop("name", "Shark"), "", [])
    return Segment(item=item, audio=np.zeros(10), words=words, frames=120, **kwargs)


def test_captions_follow_the_words_and_never_overlap():
    words = [Word(f"word{i}", i * 0.4, i * 0.4 + 0.3) for i in range(9)]
    text = captions.build("Title", [segment(words, intro_words=1)], 4.0)
    times = [line.split(",")[1:3] for line in text.splitlines() if ",Caption," in line]
    assert len(times) == 8 and times[0][0] == "0:00:00.40"
    assert all(a[1] <= b[0] for a, b in zip(times, times[1:]))


def test_overlay_text_cannot_inject_formatting():
    text = captions.build(r"A {\fs999} title", [segment([Word("{x}", 0, 1)], name="a{b}")], 4.0)
    assert r"\FS999" not in text and "(/FS999)" in text
    assert "{X}" not in text and "{B}" not in text and "(X)" in text


def test_long_text_is_shrunk_to_fit():
    size = captions.fit("W" * 40, "Montserrat-Black.ttf", 124)
    assert captions._width("W" * 40, "Montserrat-Black.ttf", size) <= captions.TEXT_WIDTH


def test_only_music_with_a_recorded_licence_is_used():
    config.MUSIC_DIR.mkdir()
    for name in ("hit.mp3", "free.mp3"):
        (config.MUSIC_DIR / name).write_bytes(b"x")
    library = config.MUSIC_DIR / "music_library.json"
    library.write_text(json.dumps({"music_files": [{"filename": "hit.mp3"}]}))
    assert audio.pick_track() is None
    library.write_text(json.dumps(
        {"music_files": [{"filename": "hit.mp3"}, {"filename": "free.mp3", "license": "CC0"}]}))
    assert audio.pick_track()[0].name == "free.mp3"


def test_edge_voice_reads_word_timings_and_retries(monkeypatch, tmp_path):
    attempts = []

    class Communicate:
        def __init__(self, text, voice, *, rate, boundary, proxy):
            assert boundary == "WordBoundary"
            attempts.append(voice)

        async def stream(self):
            if len(attempts) == 1:
                raise ConnectionError("dropped")
            yield {"type": "audio", "data": b"x" * 2000}
            yield {"type": "WordBoundary", "offset": 5_000_000, "duration": 2_500_000, "text": "Hi"}

    monkeypatch.setitem(sys.modules, "edge_tts", types.SimpleNamespace(Communicate=Communicate))
    speech = EdgeVoice().speak("Hi", tmp_path / "v.mp3")
    assert len(attempts) == 2 and speech.words == [Word("Hi", 0.5, 0.75)]


def test_the_real_edge_tts_accepts_our_arguments():
    edge_tts = pytest.importorskip("edge_tts")
    edge_tts.Communicate("Hi", config.VOICE, rate=config.VOICE_RATE, boundary="WordBoundary")
