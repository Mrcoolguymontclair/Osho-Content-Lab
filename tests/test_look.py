import json
from types import SimpleNamespace

import pytest

from studio import look, media, pipeline
from studio.footage import Clip


@pytest.mark.parametrize("animal,answer,alone,word", [
    ("goose", {"animal": "Canada goose", "count": 1, "seen": "clear"}, True, ""),
    ("llama", {"animal": "alpaca", "count": 1, "seen": "clear"}, True, ""),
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
