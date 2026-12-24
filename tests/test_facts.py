import copy
import json

import pytest

from studio import config, demo, facts, publish, script
from studio.config import StudioError

ARTICLE = ("The giant isopod is a crustacean found in the cold, deep waters of the Atlantic Ocean.\n"
           "Adults usually reach between 19 and 37 centimetres in length.\n"
           "One in captivity went five years without eating before it died in 2014.\n"
           + "Filler paragraph about something entirely unrelated to any question here.\n" * 200)


class Wiki:
    def article(self, name):
        return {"title": "Giant isopod", "url": "https://w/Giant_isopod", "text": ARTICLE} if name else None


def answers(monkeypatch, *replies):
    prompts, queue = [], list(replies)

    def ask(messages, *args):
        prompts.append(messages[0]["content"])
        return json.dumps(queue.pop(0))

    monkeypatch.setattr(facts, "ask_llm", ask)
    return prompts


CLAIM = {"part": "5", "claim": "Giant isopods grow to 37 centimetres.", "article": "Giant isopod"}


def verdict(name, quote):
    return {"verdicts": [{"claim": 0, "verdict": name, "quote": quote}]}


def test_a_claim_needs_a_quote_that_is_really_in_the_article(monkeypatch):
    real = "Adults usually reach between 19 and 37 centimetres"
    answers(monkeypatch, verdict("wrong", real), verdict("supported", real),
            verdict("supported", "Adults often reach 1.5 metres in length"), {"verdicts": []})
    results = [facts.verify([CLAIM], Wiki())[0]["verdict"] for _ in range(4)]
    assert results == ["wrong", "supported", "unsupported", "unsupported"]


def test_quotes_survive_punctuation_but_not_changed_figures():
    assert facts.is_quoted("between 19 and 37 centimetres, in length", ARTICLE)
    assert not facts.is_quoted("between 19 and 57 centimetres in length", ARTICLE)
    assert not facts.is_quoted("isopod", ARTICLE)


def test_no_article_means_unsupported_without_asking(monkeypatch):
    prompts = answers(monkeypatch)
    assert facts.verify([{**CLAIM, "article": ""}], Wiki())[0]["verdict"] == "unsupported"
    assert not prompts


def test_the_relevant_paragraph_is_read_even_when_buried():
    text = "Opening paragraph that is long enough to be kept.\n" + ARTICLE[::1]
    chosen = facts.passages(text, ["went five years without eating"], 600)
    assert "five years without eating" in chosen and len(chosen) < 700


def test_an_item_with_no_claims_found_is_still_checked(monkeypatch):
    made = demo.demo_script()
    answers(monkeypatch, {"claims": [{**CLAIM, "part": "rank 5"}]}, {"claims": [CLAIM]})
    assert facts.find_claims(made)[0] == CLAIM
    assert {c["part"] for c in facts.find_claims(made)} == {"1", "2", "3", "4", "5"}


def test_a_false_line_is_rewritten_and_checked_again(monkeypatch):
    made = demo.demo_script()
    made.items, made.hook = made.items[:1], "Ready?"
    line = "One of these in captivity went five years without eating a single thing before it died."
    good = {**CLAIM, "claim": "One giant isopod went five years without eating."}
    answers(monkeypatch, {"claims": [CLAIM]}, verdict("wrong", "between 19 and 37 centimetres"),
            {"line": line}, {"claims": [good]},
            verdict("supported", "One in captivity went five years without eating"))
    facts.check_and_repair(made, wiki=Wiki())
    assert made.items[0].narration == line and not facts.unproven(made.facts)


def test_a_line_that_cannot_be_fixed_stays_flagged(monkeypatch):
    made = demo.demo_script()
    made.items, made.hook = made.items[:1], "Ready?"
    before = made.items[0].narration
    answers(monkeypatch, {"claims": [CLAIM]}, verdict("unsupported", ""), {"line": "Too short."})
    facts.check_and_repair(made, wiki=Wiki())
    assert made.items[0].narration == before and len(facts.unproven(made.facts)) == 1


def test_wikipedia_being_down_is_not_a_pass(monkeypatch):
    monkeypatch.setattr(facts.requests, "get", lambda *a, **k: type("R", (), {"status_code": 503, "headers": {}})())
    with pytest.raises(StudioError, match="Wikipedia"):
        facts.Wikipedia().article("Giant isopod")


def test_a_saved_verdict_is_never_trusted_when_loading():
    data = copy.deepcopy(demo.demo_script().to_dict())
    data["facts"] = [{"verdict": "supported"}]
    assert script.parse_script(data).facts == []


@pytest.mark.parametrize("found, vouched, blocked", [
    ([], False, True), (["supported"], False, False), (["wrong"], False, True), (["wrong"], True, False)])
def test_unproven_countdowns_cannot_be_published(found, vouched, blocked):
    folder = config.OUTPUT_DIR / "a"
    folder.mkdir(parents=True)
    (folder / "manifest.json").write_text(json.dumps({"title": "T", "format": "ranking", "facts": [
        {"claim": "c", "verdict": v, "url": ""} for v in found]}))
    item = publish.load(folder)
    item.review.vouched = vouched
    assert bool(item.problems) == blocked


def test_wikipedia_is_waited_for_and_asked_only_once(monkeypatch):
    page = {"title": "Giant isopod", "fullurl": "https://w/G", "extract": ARTICLE}
    replies = [(429, {"retry-after": "29"}, {}), (200, {}, {"query": {"pages": [page]}})]
    waits = []

    def get(*args, **kwargs):
        status, headers, data = replies.pop(0)
        return type("R", (), {"status_code": status, "headers": headers, "json": lambda self: data})()

    monkeypatch.setattr(facts.requests, "get", get)
    monkeypatch.setattr("time.sleep", waits.append)
    assert facts.Wikipedia().article("Giant isopod")["text"] == ARTICLE
    assert facts.Wikipedia().article("Giant isopod")["url"] == "https://w/G" and waits == [30]


@pytest.mark.parametrize("claim, quote, match", [
    ("It lives at 1,000 to 2,000 metres.", "could dive to 1,300 m (4,270 ft)", False),
    ("It reaches 43 feet.", "is estimated at 13 m", True),
    ("Built in 1907.", "It was built in 1911.", False),
    ("It has hairy claws.", "setae covering its claws", True),
])
def test_figures_must_be_in_the_quote(claim, quote, match):
    assert facts.figures_match(claim, quote) == match
