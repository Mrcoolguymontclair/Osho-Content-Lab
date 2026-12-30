import json
from types import SimpleNamespace

import pytest

from studio import look, media, pipeline
from studio.footage import Clip


@pytest.mark.parametrize("animal,answer,alone,word", [
    ("goose", {"animal": "Canada goose", "count": 1, "seen": "clear"}, True, ""),
    ("llama", {"animal": "alpaca", "count": 1, "seen": "clear"}, True, ""),
    ("The Pelican", {"animal": "pelican", "count": 1, "seen": "clear"}, False, ""),
    ("The Hermit Crab", {"animal": "crab", "count": 1, "seen": "clear"}, False, ""),
    ("sloth", {"animal": "sloth bear", "count": 1, "seen": "clear"}, False, "looks like"),
    ("cow", {"animal": "cow", "count": 1, "seen": "small"}, False, "small"),
    ("camel", {"animal": "camel", "count": 6, "seen": "clear"}, True, "6 of them"),
    ("camel", {"animal": "camel", "count": 6, "seen": "clear"}, False, ""),
])
def test_wrong_tiny_or_crowded_animals_are_doubted(monkeypatch, tmp_path, animal, answer, alone, word):
    monkeypatch.setattr(look, "grid", lambda clips, out, moments: out.write_bytes(b"x") and out)
    monkeypatch.setattr(look, "ask_llm", lambda *a: json.dumps({"frames": [{"n": 1, **answer}]}))
    found = look.doubts([None], [animal], alone)
    assert bool(found) == bool(word) and all(word in line for line in found)


def test_a_bare_list_is_understood_too(monkeypatch):
    monkeypatch.setattr(look, "grid", lambda clips, out, moments: out.write_bytes(b"x") and out)
    monkeypatch.setattr(look, "ask_llm", lambda *a: json.dumps(
        [{"n": 1, "animal": "goose", "count": 1, "seen": "clear"}]))
    assert look.doubts([None], ["goose"], True) == []


def test_the_grid_holds_one_frame_per_clip(tmp_path):
    clips = []
    for i, size in enumerate(("360x640", "640x360")):
        path = tmp_path / f"{i}.mp4"
        media.ffmpeg("-f", "lavfi", "-i", f"testsrc=s={size}:d=2", path)
        clips.append(Clip(path, 2.0, str(i), ""))
    from PIL import Image
    assert Image.open(look.grid(clips, tmp_path / "g.jpg")).size == (512, 456)


def test_lines_sharing_a_clip_show_different_moments():
    clip = SimpleNamespace(source="a", seconds=20.0)
    shots = [pipeline.Shot(clip, 0.4, 90) for _ in range(4)]
    pipeline.spread(shots)
    gaps = [b.offset - a.offset for a, b in zip(shots, shots[1:])]
    assert min(gaps) > 3 and shots[-1].offset + 3 <= 20


def test_the_check_looks_at_the_moment_that_is_shown(monkeypatch):
    clip = SimpleNamespace(source="a", seconds=20.0)
    shots = [pipeline.Shot(clip, offset, 60) for offset in (0.0, 10.0)]
    segments = [SimpleNamespace(item=SimpleNamespace(queries=["owl"]), clips=[clip], first_frame=f) for f in (0, 60)]
    seen = {}
    monkeypatch.setattr(look, "doubts", lambda *a, **k: seen.update(k) or [])
    pipeline.look_closely(SimpleNamespace(format="monologue"), segments, shots)
    assert seen["moments"] == [1.0, 11.0]


def test_a_part_without_search_words_is_checked_by_its_name(monkeypatch):
    """Scripts that name their clips have no search words; this used to stop the video."""
    clip = SimpleNamespace(source="a", seconds=20.0)
    segments = [SimpleNamespace(item=SimpleNamespace(queries=[], name="The Pelican"), clips=[clip], first_frame=0)]
    asked = []
    monkeypatch.setattr(look, "doubts", lambda clips, animals, **k: asked.extend(animals) or [])
    pipeline.look_closely(SimpleNamespace(format="joke_ranking"), segments, [pipeline.Shot(clip, 0.0, 60)])
    assert asked == ["The Pelican"]


def test_the_opening_shot_starts_on_the_movement(tmp_path):
    """A small square moves only from 4s to 6s; a slow pan of everything doesn't count."""
    clip = tmp_path / "clip.mp4"
    media.ffmpeg("-f", "lavfi", "-i", "color=gray:s=240x240:r=20:d=10", "-f", "lavfi", "-i",
                 "color=white:s=60x60:r=20:d=10", "-filter_complex",
                 "[0][1]overlay=x='if(between(t,4,6),90+60*sin(12*t),90)':y=90", "-pix_fmt", "yuv420p", clip)
    assert 3.5 <= media.liveliest(clip, 8) <= 5
    assert media.liveliest(clip, 0) == 0
    made = SimpleNamespace(source="a", seconds=10.0, path=clip)
    alone, shared = [pipeline.Shot(made, 0.0, 60)], [pipeline.Shot(made, o, 60) for o in (0.0, 3.0, 6.9)]
    pipeline.open_lively(alone)
    pipeline.open_lively(shared)
    assert alone[0].offset >= 3.5
    offsets = [s.offset for s in shared]
    assert offsets == sorted(offsets) and 0 < offsets[0] <= 7.9 / 3 and offsets[-1] <= 7.9
