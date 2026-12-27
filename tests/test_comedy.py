import json

import pytest

from studio import comedy, config, demo, script
from studio.config import StudioError
from studio.footage import PexelsFootage
from studio.pipeline import make_video


class Search:
    """Every animal has clips; one result is always something else."""

    def search(self, query):
        word = query.split()[0]
        base = sum(map(ord, word)) * 100
        slugs = [f"a-{word}-resting-{i}" for i in range(8)] + ["empty-field"]
        return [{"id": base + i, "duration": 9, "user": {"id": i % 2}, "url": f"https://x/video/{s}-{base + i}/"}
                for i, s in enumerate(slugs)]


def writer(monkeypatch, *answers):
    prompts = []

    def ask(messages, *args):
        prompts.append(messages[0]["content"])
        answer = answers[min(len(prompts), len(answers)) - 1]
        return json.dumps(answer(prompts[-1]) if callable(answer) else answer)

    monkeypatch.setattr(comedy, "ask_llm", ask)
    return prompts


def drafts(prompt):
    names = prompt.split("lines for each of: ")[1].split(". Use only")[0].split(", ")
    return {"jokes": [{"animal": n, "joke": f"The {n} did thing {i} today. I paid."}
                      for n in names for i in range(5)] + [{"animal": "unicorn", "joke": "It is not here. I paid."}]}


def grades(prompt):
    ids = [int(line.split(".")[0]) for line in prompt.splitlines() if line.split(".")[0].isdigit()]
    return {"scores": [{"id": i, "score": i % 10} for i in ids]}


WORDS = {"title": "Roommates", "outro": "Rent is due."}
ROUND = [drafts] * 3 + [grades] * 2  # six animals, two at a time, graded twice


def test_only_the_best_joke_of_each_animal_is_used(monkeypatch):
    writer(monkeypatch, *ROUND, WORDS)
    made, spare = comedy.write_joke_ranking("roommates", Search(), [])
    assert [i.rank for i in made.items] == [3, 2, 1] and made.outro and not made.hook
    assert len({i.queries[0] for i in made.items}) == 3
    score = {j["joke"]: j["score"] for j in spare}
    marks = [score[i.narration] for i in made.items]
    assert marks[-1] == max(marks) and marks[0] == sorted(marks)[-2]  # best last, second best first
    for item in made.items:  # each joke is shown over a clip of its own animal
        assert item.clip_ids[0] in {clip["id"] for clip in Search().search(item.queries[0])[:-1]}
    assert all("not here" not in j["joke"] for j in spare)


def test_the_outro_cannot_mention_an_animal_that_was_cut(monkeypatch):
    def with_absent(prompt):
        cut = next(a for a in cast if f"The {a}:" not in prompt)
        return {**WORDS, "outro": f"The {cut} is still here."}
    cast = []
    def remember(prompt):
        cast.extend(prompt.split("lines for each of: ")[1].split(". Use only")[0].split(", "))
        return drafts(prompt)
    prompts = writer(monkeypatch, *[remember] * 3, grades, grades, with_absent, WORDS)
    comedy.write_joke_ranking("roommates", Search(), [])
    assert "isn't in the countdown" in prompts[6]


@pytest.mark.parametrize("text,alone", [
    ("a pigeon on a wall", True), ("pigeons in a park", False), ("flock of birds and a pigeon", False)])
def test_a_monologue_needs_the_animal_by_itself(text, alone):
    assert comedy._alone(text, "pigeon") is alone


def test_example_jokes_are_not_reused():
    assert comedy._copied("The dog has a better title.", comedy.STARTERS)
    assert not comedy._copied("The llama spat during the vows.", comedy.STARTERS)


def test_the_writer_learns_from_approved_videos(monkeypatch, tmp_path):
    queue = tmp_path / "channels" / "x" / "queue"
    queue.mkdir(parents=True)
    line = "Head out the window. The police got a lovely photo."
    (queue / "a.json").write_text(json.dumps(
        {"script": {"format": "joke_ranking", "title": "Getaway Drivers", "items": [
            {"name": "The Husky", "narration": line}]}}))
    prompts = writer(monkeypatch, *ROUND, WORDS)
    comedy.write_joke_ranking("roommates", Search(), [])
    assert f"Getaway Drivers | Husky | {line}" in prompts[0] and line in prompts[3]  # the judge sees it too
    assert comedy._copied("Head out the window again.", comedy._examples("joke_ranking")[1])
    assert comedy.approved("monologue") == []


def test_a_bad_title_is_sent_back_with_the_reason(monkeypatch):
    prompts = writer(monkeypatch, *ROUND, {"outro": "y"}, WORDS)
    comedy.write_joke_ranking("roommates", Search(), [])
    assert "rejected" in prompts[6] and "title" in prompts[6].split("rejected")[1]


def test_a_monologue_only_uses_clips_of_its_animal(monkeypatch):
    sets = comedy._same_animal(Search(), "goose")
    assert [len(s) for s in sets] == [4, 4]  # one per person filming, and not the empty field
    monkeypatch.setattr(comedy.random, "choice", lambda options: options[0])
    ids = [i for i in sets[0] for _ in range(2)]
    lines = [{"clip": i, "say": "This is my pond and everyone knows it."} for i in ids[:6]]
    writer(monkeypatch, {"versions": [{"lines": lines}]}, {"title": "My Pond", "lines": lines})
    made, _ = comedy.write_monologue("goose", Search(), [])
    assert made.format == "monologue" and [i.clip_ids[0] for i in made.items] == ids[:6]
    assert not any(made.intro(i) for i in made.items)


def test_an_animal_without_footage_is_refused():
    class Empty:
        def search(self, query):
            return []
    with pytest.raises(StudioError, match="long enough footage"):
        comedy.write_monologue("quokka", Empty(), [])


def test_a_pinned_clip_skips_the_search(monkeypatch):
    finder = PexelsFootage()
    monkeypatch.setattr(finder, "get", lambda number: {"id": number, "url": ""})
    monkeypatch.setattr(finder, "_download", lambda video: video["id"])
    assert finder.clips(script.Item(1, "Owl", "", [], [42]), 3) == [42]


def test_a_monologue_renders_without_a_countdown():
    made = script.parse_script({"format": "monologue", "title": "My Pond", "items": [
        {"narration": "This is my pond and everyone knows it.", "queries": ["goose"]},
        {"narration": "The duck knows it best of all.", "queries": ["goose"]}]})
    path = make_video(made, demo.DemoVoice(), demo.DemoFootage())
    manifest = json.loads((path.parent / "manifest.json").read_text())
    assert manifest["problems"] == [] and manifest["format"] == "monologue"
    assert config.FORMAT_VOICES["monologue"][0] != config.VOICE


def test_the_main_model_steps_in_when_the_comedy_one_refuses(monkeypatch):
    models = []

    def ask(messages, temperature, max_tokens, model):
        models.append(model)
        if model:
            raise StudioError("too large")
        return '{"ok": 1}'

    monkeypatch.setattr(comedy, "ask_llm", ask)
    assert comedy._ask("hi", 1) == {"ok": 1} and models == [config.COMEDY_MODEL, ""]


def test_a_used_up_daily_limit_says_when_to_come_back(monkeypatch):
    class Refused:
        status_code, text, headers = 429, "requests per day", {"retry-after": "864"}

    monkeypatch.setenv("GROQ_API_KEY", "x")
    monkeypatch.setattr(script.requests, "post", lambda *a, **k: Refused())
    with pytest.raises(StudioError, match="Try again in 14 minutes"):
        script.ask_llm([{"role": "user", "content": "hi"}])


def test_two_rounds_of_grades_are_averaged_and_the_judge_sees_rejected_lines(monkeypatch):
    prompts = writer(monkeypatch, {"scores": [{"id": 0, "score": 8}, {"id": 1, "score": 5}]},
                     {"scores": [{"id": 0, "score": 2}, {"id": 1, "score": 7}]})
    jokes = [{"id": 0, "animal": "owl", "joke": "One."}, {"id": 1, "animal": "cat", "joke": "Two."}]
    comedy._score(jokes, "roommates", "")
    assert [(j["id"], j["score"]) for j in jokes] == [(1, 6.0), (0, 5.0)]
    assert all(comedy.REJECTED in p for p in prompts)
