import pytest

from studio import footage
from studio.config import StudioError
from studio.script import Item

SHARK = Item(1, "White Shark", "It bites.", ["great white shark"])


def video(number, slug, **extra):
    return {"id": number, "duration": 8, "url": f"https://www.pexels.com/video/{slug}-{number}/",
            "video_files": [{"link": f"file{number}", "width": 1080, "height": 1920}], **extra}


@pytest.fixture
def pexels(monkeypatch):
    monkeypatch.setattr(footage, "judge", lambda item, videos: None if videos else [])
    finder = footage.PexelsFootage()
    monkeypatch.setattr(finder, "_download",
                        lambda v: footage.Clip(f"{v['id']}.mp4", 8, v["url"]))
    return finder


def test_picks_what_the_clip_shows_not_search_order(pexels, monkeypatch):
    results = [video(1, "a-woman-drinking-coffee"), video(2, "a-great-white-shark-swimming")]
    monkeypatch.setattr(pexels, "search", lambda q: results)
    clips = pexels.clips(SHARK, 2)
    assert [c.path for c in clips] == ["2.mp4"]  # and the coffee is never used


def test_a_clip_is_not_reused_between_items(pexels, monkeypatch):
    monkeypatch.setattr(pexels, "search", lambda q: [video(1, "white-shark"), video(2, "white-shark")])
    assert pexels.clips(SHARK, 1)[0].path == "1.mp4"
    assert pexels.clips(SHARK, 1)[0].path == "2.mp4"
    with pytest.raises(StudioError, match="No footage"):
        pexels.clips(SHARK, 1)


def test_a_pinned_clip_is_looked_up_once(monkeypatch):
    asked = []

    class Reply:
        def json(self):
            return video(7, "a-goose")

    finder = footage.PexelsFootage()
    monkeypatch.setattr(finder, "_get", lambda *a, **k: asked.append(a) or Reply())
    assert finder.get(7)["id"] == footage.PexelsFootage().get(7)["id"] == 7 and len(asked) == 1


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


def test_the_judge_overrules_keywords(monkeypatch):
    videos = [video(1, "uncooked-shrimps"), video(2, "mantis-shrimp"), video(3, "praying-mantis")]
    seen = []
    monkeypatch.setattr(footage, "ask_llm",
                        lambda m, **options: seen.append(m[0]["content"]) or '{"ids": [2, 99, "2"]}')
    assert footage.judge(SHARK, videos) == [videos[1]]  # unknown and repeated ids dropped
    assert "1: uncooked shrimps" in seen[0]
    monkeypatch.setattr(footage, "ask_llm", lambda m, **options: "not json")
    assert footage.judge(SHARK, videos) is None


def test_nothing_suitable_uses_one_clip_not_several(monkeypatch):
    finder = footage.PexelsFootage()
    monkeypatch.setattr(footage, "judge", lambda item, videos: [])
    monkeypatch.setattr(finder, "_download", lambda v: footage.Clip(f"{v['id']}.mp4", 8, v["url"]))
    monkeypatch.setattr(finder, "search", lambda q: [video(1, "ocean"), video(2, "boat")])
    assert len(finder.clips(SHARK, 3)) == 1 and finder.doubts == [SHARK.name]
