import io
from types import SimpleNamespace

import pytest
from PIL import Image

from studio import cover, media
from studio.config import StudioError
from studio.script import parse_script


def made(title, *names):
    return parse_script({"title": title, "format": "joke_ranking", "outro": "", "items": [
        {"rank": len(names) - n, "name": f"The {name}", "narration": "He is late. He is asleep.",
         "queries": [name]} for n, name in enumerate(names)]})


def test_the_cover_shows_the_animal_in_the_title():
    assert cover.subject(made("I Hired A Goat", "Husky", "Goat")).name == "The Goat"
    assert cover.subject(made("Worst Lawyers", "Husky", "Goat")).name == "The Husky"


def test_a_cover_is_the_right_size_and_its_words_fit(tmp_path):
    clip = tmp_path / "clip.mp4"
    media.ffmpeg("-f", "lavfi", "-i", "color=white:s=540x960:d=3:r=10", "-pix_fmt", "yuv420p", clip)
    footage = SimpleNamespace(clips=lambda item, n: [SimpleNamespace(path=clip, seconds=3.0)])
    data = cover.make(made("Never Let A Seagull Take Your Order", "Seagull"), footage, up=300)
    picture = Image.open(io.BytesIO(data))
    assert picture.size == (1080, 1920) and len(data) < 2_000_000
    assert picture.getpixel((540, 200))[0] > 240 and picture.getpixel((540, 1700))[0] < 60
    for title in ("Neighbors", "The Extraordinarily Uncomfortable Hippopotamus Situation"):
        font, lines = cover._words(title)
        assert len(lines) <= 3 and all(font.getlength(line) <= cover.WIDEST for line in lines)
    with pytest.raises(StudioError):
        cover._words("A" * 60)
