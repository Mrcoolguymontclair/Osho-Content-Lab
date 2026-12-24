import pytest

from studio import footage
from studio.config import StudioError


def video(number, slug, **extra):
    return {"id": number, "duration": 8, "url": f"https://www.pexels.com/video/{slug}-{number}/",
            "video_files": [{"link": f"file{number}", "width": 1080, "height": 1920}], **extra}


@pytest.fixture
def pexels(monkeypatch):
    finder = footage.PexelsFootage()
    monkeypatch.setattr(finder, "_download",
                        lambda v: footage.Clip(f"{v['id']}.mp4", 8, v["url"]))
    return finder


def test_picks_what_the_clip_shows_not_search_order(pexels, monkeypatch):
    results = [video(1, "a-woman-drinking-coffee"), video(2, "a-great-white-shark-swimming")]
    monkeypatch.setattr(pexels, "search", lambda q: results)
    clips = pexels.clips(["great white shark"], 2)
    assert [c.path for c in clips] == ["2.mp4"]  # and the coffee is never used


def test_a_clip_is_not_reused_between_items(pexels, monkeypatch):
    monkeypatch.setattr(pexels, "search", lambda q: [video(1, "white-shark"), video(2, "white-shark")])
    assert pexels.clips(["white shark"], 1)[0].path == "1.mp4"
    assert pexels.clips(["white shark"], 1)[0].path == "2.mp4"
    with pytest.raises(StudioError, match="No footage"):
        pexels.clips(["white shark"], 1)


def test_file_choice_avoids_upscaling_and_waste():
    files = [{"link": "s", "width": 540, "height": 960}, {"link": "m", "width": 1080, "height": 1920},
             {"link": "l", "width": 2160, "height": 3840}]
    assert footage.best_file({"video_files": files})["link"] == "m"
    assert footage.best_file({"video_files": files[:1]})["link"] == "s"
    assert footage.best_file({"video_files": []}) is None


def test_http_error_is_reported(monkeypatch):
    class Refused:
        status_code, text = 401, "Unauthorized"

    monkeypatch.setattr(footage.requests, "get", lambda *a, **k: Refused())
    with pytest.raises(StudioError, match="401"):
        footage.PexelsFootage().search("shark")
