"""Write (or load) the ranking script, and refuse bad ones."""
from __future__ import annotations

import json
import logging
import re
import time
from dataclasses import asdict, dataclass
from pathlib import Path

import requests

from . import config
from .config import StudioError

log = logging.getLogger(__name__)

MAX_HOOK_WORDS = 18
MAX_NAME_CHARS = 26
NARRATION_WORDS = (10, 32)


@dataclass
class Item:
    rank: int
    name: str
    narration: str
    queries: list[str]

    @property
    def intro(self) -> str:
        """Spoken over the reveal card; everything after it gets captions."""
        return f"Number {self.rank}, {self.name}."


@dataclass
class Script:
    title: str
    hook: str
    items: list[Item]  # in playing order: highest number first, 1 last

    def to_dict(self) -> dict:
        return asdict(self)


def parse_script(data: dict, count: int | None = None) -> Script:
    """Build a Script, raising ValueError that lists every problem found."""
    problems: list[str] = []
    if not isinstance(data, dict):
        raise ValueError("the script must be a JSON object")

    def text(source: dict, key: str, where: str) -> str:
        value = source.get(key)
        if not isinstance(value, str) or not value.strip():
            problems.append(f"{where} is missing '{key}'")
            return ""
        return re.sub(r"\s+", " ", value).strip()

    title = text(data, "title", "script")
    hook = text(data, "hook", "script")
    if len(title) > 60:
        problems.append("title is longer than 60 characters")
    if len(hook.split()) > MAX_HOOK_WORDS:
        problems.append(f"hook is longer than {MAX_HOOK_WORDS} words")

    raw_items = data.get("items")
    if not isinstance(raw_items, list) or not raw_items:
        raise ValueError("; ".join(problems + ["script has no 'items' list"]))

    items: list[Item] = []
    for position, raw in enumerate(raw_items, 1):
        where = f"item {position}"
        if not isinstance(raw, dict):
            problems.append(f"{where} is not an object")
            continue
        try:
            rank = int(raw.get("rank"))
        except (TypeError, ValueError):
            problems.append(f"{where} has no numeric 'rank'")
            continue
        name = text(raw, "name", where)
        narration = text(raw, "narration", where)
        queries = raw.get("queries")
        if not isinstance(queries, list):
            queries = []
        queries = [q.strip() for q in queries if isinstance(q, str) and q.strip()]
        if not queries:
            problems.append(f"{where} has no footage 'queries'")
        if len(name) > MAX_NAME_CHARS:
            problems.append(f"{where} name is longer than {MAX_NAME_CHARS} characters")
        low, high = NARRATION_WORDS
        if not low <= len(narration.split()) <= high:
            problems.append(f"{where} narration must be {low}-{high} words")
        items.append(Item(rank, name, narration, queries))

    items.sort(key=lambda item: -item.rank)
    expected = list(range(count or len(raw_items), 0, -1))
    if [item.rank for item in items] != expected:
        problems.append(f"ranks must be exactly {expected}")
    if len({item.name.lower() for item in items}) != len(items):
        problems.append("two items have the same name")
    if problems:
        raise ValueError("; ".join(problems))
    return Script(title, hook, items)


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


def ask_llm(messages: list[dict], temperature: float = 0.8) -> str:
    key = config.require_key("GROQ_API_KEY", "https://console.groq.com/keys")
    body = {
        "model": config.setting("LLM_MODEL", config.LLM_MODEL),
        "messages": messages,
        "temperature": temperature,
        "max_completion_tokens": 6000,
        "response_format": {"type": "json_object"},
    }
    detail = ""
    for attempt in range(4):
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
        if response.status_code != 429 and response.status_code < 500:
            break  # a bad key or retired model won't fix itself
        try:
            wait = float(response.headers.get("retry-after", ""))
        except ValueError:
            wait = 2**attempt
        if wait > 60:
            break
        time.sleep(wait)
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
