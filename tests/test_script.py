import copy
import json

import pytest

from studio.script import parse_script

from studio import config, demo, script
from studio.config import StudioError

GOOD = demo.demo_script().to_dict()


class Reply:
    def __init__(self, content="", status=200):
        self.status_code, self.content, self.text, self.headers = status, content, content, {}

    def json(self):
        return {"choices": [{"message": {"content": self.content}}]}


def test_items_are_put_in_countdown_order():
    data = copy.deepcopy(GOOD)
    data["items"].reverse()
    assert [i.rank for i in script.parse_script(data).items] == [5, 4, 3, 2, 1]


@pytest.mark.parametrize("change, message", [
    (lambda d: d["items"].pop(), "ranks must be"),
    (lambda d: d["items"][0].update(narration="Too short."), "narration"),
    (lambda d: d["items"][0].update(queries=[]), "queries"),
    (lambda d: d["items"][0].update(name=d["items"][1]["name"]), "same name"),
    (lambda d: d.pop("hook"), "hook"),
    (lambda d: d.update(items="none"), "items"),
])
def test_bad_scripts_are_rejected(change, message):
    data = copy.deepcopy(GOOD)
    change(data)
    with pytest.raises(ValueError, match=message):
        script.parse_script(data, 5)


def test_writer_is_told_what_was_wrong_and_retries(monkeypatch):
    bad = copy.deepcopy(GOOD)
    bad["items"].pop()
    replies, sent = [Reply(json.dumps(bad)), Reply(json.dumps(GOOD))], []

    def post(url, json, **kwargs):
        sent.append(copy.deepcopy(json["messages"]))
        return replies.pop(0)

    monkeypatch.setattr(script.requests, "post", post)
    result = script.write_script("animals", 5, ["Old video"])
    assert result.title == GOOD["title"]
    assert "Old video" in sent[0][0]["content"]
    assert "ranks must be" in sent[1][-1]["content"]


def test_rate_limits_retry_but_a_bad_key_fails_at_once(monkeypatch):
    replies = [Reply("slow down", 429), Reply(json.dumps(GOOD))]
    monkeypatch.setattr(script.requests, "post", lambda *a, **k: replies.pop(0))
    assert script.write_script("animals")

    calls = []
    monkeypatch.setattr(
        script.requests, "post", lambda *a, **k: calls.append(1) or Reply("bad key", 401))
    with pytest.raises(StudioError, match="401"):
        script.write_script("animals")
    assert len(calls) == 1


def test_missing_key_says_where_to_get_one(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "your_groq_api_key_here")
    with pytest.raises(StudioError, match="console.groq.com"):
        config.require_key("GROQ_API_KEY", "https://console.groq.com/keys")


def test_a_model_that_runs_out_of_room_is_told_to_think_less(monkeypatch):
    sent, replies = [], [Reply('{"error": {"code": "json_validate_failed"}}', 400), Reply("{}")]
    monkeypatch.setattr(script.requests, "post",
                        lambda *a, json, **k: sent.append(dict(json)) or replies.pop(0))
    assert script.ask_llm([]) == "{}"
    assert "reasoning_effort" not in sent[0] and sent[1]["reasoning_effort"] == "low"


def test_a_key_pasted_with_line_breaks_still_works(monkeypatch):
    monkeypatch.setenv("PEXELS_API_KEY", " abc123\n\n")
    assert config.setting("PEXELS_API_KEY") == "abc123"


def test_a_joke_starts_right_after_the_name():
    data = {"title": "Worst Lawyers", "outro": "", "items": [
        {"rank": 1, "name": "The Goat", "narration": "He ate the evidence. We won.", "queries": ["goat"]}]}
    joke = parse_script({**data, "format": "joke_ranking"})
    assert joke.intro(joke.items[0]) == "The Goat," and joke.hook == ""
    with pytest.raises(ValueError, match="hook"):
        parse_script({**data, "format": "ranking"})


def test_a_joke_and_its_animal_are_said_as_one_sentence():
    made = parse_script({"title": "Lawyers", "outro": "", "format": "joke_ranking", "items": [
        {"rank": 2, "name": "The Goat", "narration": "Ate the evidence. We won.", "queries": ["goat"]},
        {"rank": 1, "name": "The Penguin", "narration": "It's his first case. He cried.", "queries": ["penguin"]}]})
    assert [made.spoken(i) for i in made.items] == [
        "The Goat ate the evidence. We won.", "The Penguin, It's his first case. He cried."]
    assert not any(map(script._starts_with_verb, ["Nobody saw.", "His car.", "Beautiful.", "Every day.", "Asleep."]))
    assert all(map(script._starts_with_verb, ["Copies me.", "Hasn't moved.", "Warmed up.", "Got them up."]))
