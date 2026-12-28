"""Write (or load) the ranking script, and refuse bad ones."""
from __future__ import annotations

import json
import logging
import re
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

import requests

from . import config
from .config import StudioError

log = logging.getLogger(__name__)

MAX_HOOK_WORDS = 18
MAX_NAME_CHARS = 26
# format -> allowed narration length in words
FORMATS = {"ranking": (10, 32), "joke_ranking": (4, 15), "monologue": (3, 18), "documentary": (4, 24),
           "quiz": (4, 18), "captions": (3, 16)}
COUNTDOWNS = ("ranking", "joke_ranking")
FACTUAL = ("ranking", "quiz")  # nothing in these is shown to anyone before its facts are checked
MAX_OPTION_CHARS = 20


VERBS = set("""ate bit bought brought built came caught did does drove fell flew forgot found gave got had has held
hid is kept knew left lost made paid put quit ran said sat saw slept sold spat spent stole stood swam taught
thought threw told took was went woke won wore wrote can't didn't doesn't hasn't isn't wasn't won't""".split())
NOT_VERBS = set("his its this yes always sometimes besides perhaps unless red".split())


def _starts_with_verb(line: str) -> bool:
    """Whether a line continues "The goose ...". Unsure means no."""
    word = line.split()[0].lower().replace("’", "'").strip(".,") if line.split() else ""
    regular = len(word) > 3 and "'" not in word and word.endswith(("ed", "s")) and not word.endswith("ss")
    return word in VERBS or (regular and word not in NOT_VERBS)


@dataclass
class Item:
    rank: int | None  # None when the format has no countdown
    name: str
    narration: str
    queries: list[str] = field(default_factory=list)
    clip_ids: list[int] = field(default_factory=list)  # exact Pexels clips, tried first
    options: list[str] = field(default_factory=list)  # a quiz question's choices; `name` is the right one
    reveal: str = ""  # said after a quiz question's pause


@dataclass
class Script:
    title: str
    hook: str
    items: list[Item]  # in playing order; a countdown ends at 1
    format: str = "ranking"
    outro: str = ""
    facts: list[dict] = field(default_factory=list)  # filled in by facts.py, never loaded

    def intro(self, item: Item) -> str:
        """Spoken over the reveal card; everything after it gets captions."""
        if not item.rank:
            return ""
        # A joke starts at once: the number is on the card, so only the name is said.
        # The comma matters: after a full stop the voice waits 0.75s, after a comma 0.2s.
        return f"{item.name}," if self.format == "joke_ranking" else f"Number {item.rank}, {item.name}."

    def spoken(self, item: Item) -> str:
        """The intro and the line as one natural sentence where they make one.

        "The goose, boarded first" has a pause in the middle of a sentence; "The goose boarded
        first" doesn't. Lines that don't start with a verb keep the comma: "The penguin, it's
        his first flight".
        """
        if self.format == "captions":  # read, not heard
            return ""
        if self.format == "quiz":
            return f"{item.narration} {item.reveal}"
        intro, line = self.intro(item), item.narration
        if self.format == "joke_ranking" and intro and _starts_with_verb(line):
            return f"{intro.rstrip(',')} {line[0].lower()}{line[1:]}"
        return f"{intro} {line}".strip()

    def to_dict(self) -> dict:
        return asdict(self)


def parse_script(data: dict, count: int | None = None) -> Script:
    """Build a Script, raising ValueError that lists every problem found."""
    problems: list[str] = []
    if not isinstance(data, dict):
        raise ValueError("the script must be a JSON object")
    kind = data.get("format") or "ranking"
    if kind not in FORMATS:
        raise ValueError(f"unknown format '{kind}'; use one of {', '.join(FORMATS)}")
    ranked, quiz = kind in COUNTDOWNS, kind == "quiz"

    def text(source: dict, key: str, where: str, required: bool = True) -> str:
        value = source.get(key)
        if not isinstance(value, str) or not value.strip():
            if required:
                problems.append(f"{where} is missing '{key}'")
            return ""
        return re.sub(r"\s+", " ", value).strip()

    title = text(data, "title", "script")
    hook = text(data, "hook", "script", required=kind == "ranking")
    outro = text(data, "outro", "script", required=False)
    if len(title) > 60:
        problems.append("title is longer than 60 characters")
    for label, line in (("hook", hook), ("outro", outro)):
        if len(line.split()) > MAX_HOOK_WORDS:
            problems.append(f"{label} is longer than {MAX_HOOK_WORDS} words")

    raw_items = data.get("items")
    if not isinstance(raw_items, list) or not raw_items:
        raise ValueError("; ".join(problems + ["script has no 'items' list"]))

    items: list[Item] = []
    low, high = FORMATS[kind]
    for position, raw in enumerate(raw_items, 1):
        where = f"item {position}"
        if not isinstance(raw, dict):
            problems.append(f"{where} is not an object")
            continue
        rank = None
        if ranked:
            try:
                rank = int(raw.get("rank"))
            except (TypeError, ValueError):
                problems.append(f"{where} has no numeric 'rank'")
                continue
        name = text(raw, "name", where, required=ranked or quiz)
        narration = text(raw, "narration", where)
        queries = raw.get("queries") if isinstance(raw.get("queries"), list) else []
        queries = [q.strip() for q in queries if isinstance(q, str) and q.strip()]
        clip_ids = raw.get("clip_ids") if isinstance(raw.get("clip_ids"), list) else []
        clip_ids = [c for c in clip_ids if isinstance(c, int)]
        if not queries and not clip_ids:
            problems.append(f"{where} has no footage 'queries' or 'clip_ids'")
        if len(name) > MAX_NAME_CHARS:
            problems.append(f"{where} name is longer than {MAX_NAME_CHARS} characters")
        if not low <= len(narration.split()) <= high:
            problems.append(f"{where} narration must be {low}-{high} words, not {len(narration.split())}")
        item = Item(rank, name, narration, queries, clip_ids)
        if quiz:
            options = raw.get("options") if isinstance(raw.get("options"), list) else []
            item.options, item.reveal = [str(o).strip() for o in options], text(raw, "reveal", where)
            if not 2 <= len(set(item.options)) == len(item.options) <= 3 or item.options.count(name) != 1:
                problems.append(f"{where} needs 2 or 3 different options, and one must be its name, the right answer")
            if any(not 0 < len(o) <= MAX_OPTION_CHARS for o in item.options):
                problems.append(f"{where} options must be 1-{MAX_OPTION_CHARS} characters")
            if len(item.reveal.split()) > MAX_HOOK_WORDS:
                problems.append(f"{where} reveal is longer than {MAX_HOOK_WORDS} words")
        items.append(item)

    if ranked:
        items.sort(key=lambda item: -item.rank)
        expected = list(range(count or len(raw_items), 0, -1))
        if [item.rank for item in items] != expected:
            problems.append(f"ranks must be exactly {expected}")
        if len({item.name.lower() for item in items}) != len(items):
            problems.append("two items have the same name")
    if problems:
        raise ValueError("; ".join(problems))
    return Script(title, hook, items, kind, outro)


def load_script(path: Path) -> Script:
    try:
        return parse_script(json.loads(Path(path).read_text(encoding="utf-8")))
    except (OSError, ValueError) as error:
        raise StudioError(f"Can't use script {path}: {error}") from error


PROMPT = """Write a YouTube Shorts countdown script, {count} items, played from #{count} down to #1.

Topic: {topic}
{avoid}
What makes it good:
- hook: one spoken sentence, at most 14 words, that opens a specific question the
  viewer needs answered. No "wait till you see", no "you won't believe".
- Each narration gives ONE concrete, surprising, true detail (a number, a place, an
  event), then why it matters. {low}-{high} words. Conversational, short sentences.
- Only state facts you are confident are true. If unsure of a figure, leave it out.
- Every item is clearly a better answer than the one before it.
- Do not say the rank or repeat the item name at the start; that is added for you.
- queries: 3 stock-footage searches of 2-4 plain words, most specific first. Describe
  something a stock library really has on video ("great white shark", not
  "scariest predator"). The last one is a safe, broader fallback.

Return only JSON:
{{"title": "at most 45 characters, no hashtags",
 "hook": "...",
 "items": [{{"rank": {count}, "name": "at most {name_chars} characters",
            "narration": "...", "queries": ["...", "...", "..."]}}]}}"""


def ask_llm(messages: list[dict], temperature: float = 0.8, max_tokens: int = 4000,
            model: str = "") -> str:
    key = config.require_key("GROQ_API_KEY", "https://console.groq.com/keys")
    body = {
        "model": model or config.setting("LLM_MODEL", config.LLM_MODEL),
        "messages": messages,
        "temperature": temperature,
        "max_completion_tokens": max_tokens,
        "response_format": {"type": "json_object"},
    }
    detail = ""
    for attempt in range(6):
        try:
            response = requests.post(
                config.LLM_URL,
                json=body,
                headers={"Authorization": f"Bearer {key}"},
                timeout=90,
            )
        except requests.RequestException as error:
            detail = str(error)
            time.sleep(2**attempt)
            continue
        if response.status_code == 200:
            return response.json()["choices"][0]["message"]["content"] or ""
        detail = f"HTTP {response.status_code}: {response.text[:300]}"
        if "json_validate_failed" in response.text and attempt < 3:
            # It ran out of room while thinking, or slipped in the JSON: think less, try again
            if "gpt-oss" in body["model"]:
                body["reasoning_effort"] = "low"
            body["temperature"] = max(temperature, 0.3 * (attempt + 1))  # or it may repeat itself
            continue
        if response.status_code != 429 and response.status_code < 500:
            break  # a bad key or retired model won't fix itself
        try:
            wait = float(response.headers.get("retry-after", ""))
        except ValueError:
            wait = 2**attempt
        if wait > 60:
            raise StudioError(f"Groq's free limit for {body['model']} is used up. "
                              f"Try again in {wait / 60:.0f} minutes.")
        log.info("  Groq is busy or at its free limit, waiting %.0fs", wait)
        time.sleep(wait + 0.5)
    raise StudioError(f"Groq failed. {detail}")


def write_script(topic: str, count: int = 5, avoid: list[str] | None = None) -> Script:
    """Ask the LLM for a script; feed validation problems back until it's right."""
    avoid_line = ""
    if avoid:
        avoid_line = "Already made, choose different items: " + "; ".join(avoid[:20])
    messages = [
        {
            "role": "user",
            "content": PROMPT.format(
                topic=topic, count=count, avoid=avoid_line, name_chars=MAX_NAME_CHARS,
                low=14, high=26,
            ),
        }
    ]
    problem = ""
    for _ in range(3):
        answer = ask_llm(messages)
        try:
            return parse_script(json.loads(answer), count)
        except ValueError as error:
            problem = str(error)
            log.warning("Script rejected (%s), asking for a fix", problem)
            messages += [
                {"role": "assistant", "content": answer},
                {"role": "user", "content": f"Fix this and return the full JSON: {problem}"},
            ]
    raise StudioError(f"No usable script after 3 tries: {problem}")
