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
    ids = [part.split("]")[0] for part in prompt.split("[") if part.split("]")[0].isdigit()]
    return {"jokes": [{"clip": f"[{i}]", "joke": f"Joke about clip {i}."}
                      for i in ids] + [{"clip": 1, "joke": "about a clip that does not exist"}]}


def picks(prompt):
    chosen, seen = [], set()
    for line in prompt.splitlines():
        number, _, rest = line.partition(". (")
        animal = rest.partition(")")[0]
        if number.isdigit() and animal not in seen and len(chosen) < 5:
            seen.add(animal)
            chosen.append({"rank": 5 - len(chosen), "id": int(number), "name": f"The {animal}",
                           "joke": "It paid rent once and still brings it up."})
    return {"title": "Roommates", "hook": "Animals ranked as roommates.", "outro": "Rent is due.",
            "picks": chosen}


def test_each_joke_keeps_the_clip_it_was_written_for(monkeypatch):
    writer(monkeypatch, drafts, drafts, picks)
    made, spare = comedy.write_joke_ranking("roommates", Search(), [])
    clip_of = {j["animal"]: j["clip"] for j in reversed(spare)}
    assert [i.rank for i in made.items] == [5, 4, 3, 2, 1] and made.outro
    assert all(i.clip_ids == [clip_of[i.queries[0]]] for i in made.items)
    assert all("not exist" not in j["joke"] for j in spare)


def test_the_outro_cannot_mention_an_animal_that_was_cut(monkeypatch):
    def with_absent(prompt):
        answer = picks(prompt)
        shown = {p["name"].split()[1] for p in answer["picks"]}
        cut = next(line.split("(")[1].split(")")[0] for line in prompt.splitlines()
                   if ". (" in line and line.split("(")[1].split(")")[0].split()[0] not in shown)
        return {**answer, "outro": f"The {cut} is still here."}
    prompts = writer(monkeypatch, drafts, drafts, with_absent, picks)
    comedy.write_joke_ranking("roommates", Search(), [])
    assert "isn't one of your picks" in prompts[3]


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
        {"script": {"format": "joke_ranking", "items": [{"narration": line}]}}))
    prompts = writer(monkeypatch, drafts, drafts, picks)
    comedy.write_joke_ranking("roommates", Search(), [])
    assert line in prompts[0] and comedy.approved("monologue") == []


def test_a_bad_edit_is_sent_back_with_the_reason(monkeypatch):
    prompts = writer(monkeypatch, drafts, drafts, {"title": "x", "hook": "y", "picks": []}, picks)
    comedy.write_joke_ranking("roommates", Search(), [])
    assert "rejected" in prompts[3] and "items" in prompts[3]


def test_a_monologue_only_uses_clips_of_its_animal(monkeypatch):
    sets = comedy._same_animal(Search(), "goose")
    assert [len(s) for s in sets] == [4, 4]  # one per person filming, and not the empty field
    monkeypatch.setattr(comedy.random, "choice", lambda options: options[0])
    ids = [i for i in sets[0] for _ in range(2)]
    lines = [{"clip": i, "say": "This is my pond and everyone knows it."} for i in ids[:6]]
    writer(monkeypatch, {"versions": [{"lines": lines}]}, {"title": "My Pond", "lines": lines})
    made, _ = comedy.write_monologue("goose", Search(), [])
    assert made.format == "monologue" and [i.clip_ids[0] for i in made.items] == ids[:6]
    assert not any(i.intro for i in made.items)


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
