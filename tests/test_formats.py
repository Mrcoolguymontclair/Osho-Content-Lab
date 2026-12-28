"""The quiz, the documentary and captions: rendered for real, and what makes each one work."""
import json

import pytest

from studio import captions, config, demo, facts, listen, publish
from studio.pipeline import make_video, record
from studio.script import parse_script

QUESTION = {"narration": "Which of these animals has three hearts?", "options": ["Shark", "Octopus", "Dolphin"],
            "name": "Octopus", "reveal": "The octopus. Its blood is blue.", "clip_ids": [1, 2]}
QUIZ = {"format": "quiz", "title": "Animal Questions", "outro": "How many did you get?", "items": [QUESTION]}
CAPTIONS = {"format": "captions", "title": "Everyone At The Party", "items": [
    {"narration": "the one who came for the snacks", "clip_ids": [1]},
    {"narration": "me, eleven minutes in", "clip_ids": [2]}]}
DOCUMENTARY = {"format": "documentary", "title": "The Office Worker", "items": [
    {"narration": "Dawn. The office worker approaches the machine.", "clip_ids": [1]}]}


@pytest.mark.parametrize("data, spoken", [(QUIZ, True), (CAPTIONS, False), (DOCUMENTARY, True)])
def test_each_format_renders_and_passes_every_check(data, spoken):
    script = parse_script(data)
    path = make_video(script, demo.DemoVoice(), demo.DemoFootage())  # raises if a check fails
    assert json.loads((path.parent / "manifest.json").read_text())["format"] == data["format"]
    assert bool(listen.spoken(script).strip()) == spoken


def test_a_quiz_waits_and_shows_the_answer_only_afterwards(tmp_path):
    question = record(parse_script(QUIZ), demo.DemoVoice(), tmp_path)[0]
    asked, told = question.think
    assert told - asked == pytest.approx(config.THINK_SECONDS)
    assert not any(asked < w.start < told for w in question.words)  # nobody talks while you think
    assert any(w.start >= told for w in question.words)
    lines = captions.build("Quiz", [question], question.end, "quiz").splitlines()
    lit = [line for line in lines if captions.GREEN in line]
    assert len(lit) == 1 and "OCTOPUS" in lit[0] and f",{captions._time(told)}," in lit[0]


@pytest.mark.parametrize("change, message", [
    ({"options": ["Shark", "Dolphin"]}, "right answer"), ({"options": ["Octopus", "Octopus"]}, "different"),
    ({"options": ["Octopus", "x" * 30]}, "characters"), ({"reveal": ""}, "reveal")])
def test_a_broken_quiz_is_refused(change, message):
    with pytest.raises(ValueError, match=message):
        parse_script({**QUIZ, "items": [{**QUESTION, **change}]})


def test_captions_need_no_voice(tmp_path):
    segments = record(parse_script(CAPTIONS), object(), tmp_path)
    assert [len(s.words) for s in segments] == [0, 0] and segments[0].frames > segments[1].frames


def test_quiz_answers_are_checked_like_any_fact(monkeypatch):
    asked = []
    monkeypatch.setattr(facts, "ask_llm", lambda messages, *a: asked.append(messages[0]["content"]) or '{"claims": []}')
    found = facts.find_claims(parse_script(QUIZ))
    assert "The right answer is Octopus" in asked[0] and "joins the question" in asked[0] and '"part": "1"' in asked[0]
    assert found[0]["article"] == "Octopus"
    item = publish.Finished(config.OUTPUT_DIR, {"format": "quiz"}, {}, publish.Review("t", ""))
    assert item.doubts == ["the facts haven't been checked"]
