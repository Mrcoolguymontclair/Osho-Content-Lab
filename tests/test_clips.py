import json

import pytest

from studio import clips, media
from studio.config import StudioError


def film(tmp_path, name, size="540x960", sound=True, seconds=4):
    path = tmp_path / name
    audio = ["-f", "lavfi", "-i", f"sine=d={seconds}"] if sound else []
    media.ffmpeg("-f", "lavfi", "-i", f"testsrc2=s={size}:r=30:d={seconds}", *audio,
                 "-c:v", "libx264", "-preset", "ultrafast", path)
    return path


def test_a_clip_needs_an_owner_a_permission_and_a_real_moment(tmp_path):
    path = film(tmp_path, "dog.mp4")
    for change in ({"by": " "}, {"permission": ""}, {"end": 9}, {"start": 3.5}, {"rating": 6}):
        with pytest.raises(StudioError):
            clips.add(path, **{"by": "Sam", "permission": "mine", **change})
    assert clips.load() == []
    clips.add(path, "Sam", "mine", 1, 3)
    with pytest.raises(StudioError, match="already"):
        clips.add(path, "Sam", "mine")


def test_a_library_entry_without_permission_blocks_the_video(tmp_path):
    clips.add(film(tmp_path, "dog.mp4"), "Sam", "mine")
    library = clips.load()
    library[0].permission = ""
    clips.save(library)
    with pytest.raises(StudioError, match="permission"):
        clips.make_clip_video("Dogs")


def make(name, rating, used=()):
    return clips.FunnyClip(name, "Sam", "mine", 0, 5, "", rating, list(used))


def test_the_best_clip_closes_and_used_ones_stay_out():
    library = [make("ok", 3), make("best", 5), make("good", 4), make("old", 5, ["x"]), make("weak", 1)]
    assert [c.file for c in clips.choose(library, 15)] == ["good", "ok", "best"]
    with pytest.raises(StudioError, match="at least 3"):
        clips.choose(library[:2] + library[3:4])


def test_a_clip_video_is_made_and_marks_its_clips_used(tmp_path):
    clips.add(film(tmp_path, "tall.mp4"), "Sam", "mine", 0, 2, "He has a plan", 5)
    clips.add(film(tmp_path, "wide.mp4", "960x540"), "Ana", "text, 3 Jan", 1, 3, "", 4)
    clips.add(film(tmp_path, "mute.mp4", sound=False), "Sam", "mine", 0, 2)
    assert clips._is_wide(clips.load()[1].path) and not clips._is_wide(clips.load()[0].path)
    path = clips.make_clip_video("No Plan")
    manifest = json.loads((path.parent / "manifest.json").read_text())
    assert manifest["problems"] == [] and manifest["seconds"] == 6
    assert "Ana, Sam" in (path.parent / "description.txt").read_text()
    assert all(c.used for c in clips.load())
