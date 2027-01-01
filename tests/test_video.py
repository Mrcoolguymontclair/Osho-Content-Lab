"""Render real files and look at the result."""
import json

import pytest

from studio import check, demo, media
from studio.pipeline import make_video, past_titles
from studio.script import parse_script


def test_a_whole_video_is_made_and_passes_inspection(tmp_path):
    data = demo.demo_script().to_dict()
    data["items"] = data["items"][-3:]
    path = make_video(parse_script(data), demo.DemoVoice(), demo.DemoFootage())
    manifest = json.loads((path.parent / "manifest.json").read_text())
    assert manifest["problems"] == [] and manifest["footage"]
    assert check.inspect(path, manifest["seconds"]) == []
    assert "Wood Frog" in past_titles()[0]


def render(path, picture, sound):
    media.ffmpeg("-f", "lavfi", "-i", picture, "-f", "lavfi", "-i", sound, "-t", "4",
                 "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", path)
    return " ".join(check.picture("-i", path) + check.inspect(path, 4))


@pytest.mark.parametrize("picture, sound, problem", [
    ("smptebars=s=1080x1920:r=30", "sine=d=4", "frozen"),
    ("color=black:s=1080x1920:r=30", "sine=d=4", "black"),
    ("color=0xd8b050:s=1080x1920:r=30", "sine=d=4", "empty"),
    ("testsrc2=s=1080x1920:r=30", "anullsrc=d=4", "sound drops out"),
    ("testsrc2=s=1080x1920:r=30", "sine=d=2", "audio is 2"),
    ("testsrc2=s=720x1280:r=30", "sine=d=4", "wrong size"),
])
def test_defects_are_caught(tmp_path, picture, sound, problem):
    assert problem in render(tmp_path / "bad.mp4", picture, sound)


def test_a_lit_subject_on_black_is_not_a_black_screen(tmp_path):
    path = tmp_path / "dark.mp4"
    media.ffmpeg("-f", "lavfi", "-i", "color=black:s=1080x1920:r=30:d=3", "-f", "lavfi", "-i",
                 "testsrc2=s=400x400:r=30:d=3", "-filter_complex", "overlay=340:700",
                 "-c:v", "libx264", "-preset", "ultrafast", path)
    assert check.picture("-i", path) == []
