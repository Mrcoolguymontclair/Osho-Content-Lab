"""Check a factual script against Wikipedia, and repair what it gets wrong.

The LLM only points at evidence: a claim counts as supported when the sentence it
quotes really is in the article, which is checked here and not taken on trust.
What this can't judge is opinion, such as whether #2 deserves to be above #3.
"""
from __future__ import annotations

import json
import logging
import re
import time
import unicodedata

import requests

from . import config
from .config import StudioError
from .script import FORMATS, MAX_HOOK_WORDS, Script, ask_llm

log = logging.getLogger(__name__)
API = "https://en.wikipedia.org/w/api.php"
# Wikipedia asks automated tools to name themselves
HEADERS = {"User-Agent": "OshoContentLab/1.0 (script fact checker)"}
SUPPORTED, WRONG, UNSUPPORTED = "supported", "wrong", "unsupported"
PASSAGE_CHARS = 5000


def _json(prompt: str, model: str = "") -> dict:
    for _ in range(3):
        try:
            answer = json.loads(ask_llm([{"role": "user", "content": prompt}], 0, 3000, model))
            if isinstance(answer, dict):
                return answer
        except ValueError:
            pass
    raise StudioError("The fact checker kept returning broken JSON")


def _parts(script: Script) -> dict[str, str]:
    """Everything spoken, by where it is: "hook", or an item's rank."""
    if script.format == "quiz":
        return {str(n): f"{i.name}: the question is \"{i.narration}\" The options are {', '.join(i.options)}. The right answer is "
                        f"{i.name}. {i.reveal}" for n, i in enumerate(script.items, 1)}
    return {"hook": script.hook, **{str(i.rank): f"{i.name}: {i.narration}" for i in script.items}}


def find_claims(script: Script) -> list[dict]:
    parts = _parts(script)
    quiz = ("- Each line is a quiz question. Its first claim joins the question and the right answer: \"The octopus has "
            "three hearts.\" Then one claim per fact said after it. Never quote the question or the options.\n"
            if script.format == "quiz" else "")
    listing = "\n".join(f"[{part}] {text}" for part, text in parts.items())
    answer = _json(f"""List every checkable factual claim in this video script, titled "{script.title}".

{listing}

- One fact per claim: split compound sentences. "Built in 1911 as a jail, it now sleeps 40"
  is three claims: "X was built in 1911.", "X was built as a jail.", "X sleeps 40 people."
  Most lines hold 2-4 claims.
- Each is a full sentence that names its subject and keeps exact figures, dates and places. Include what a line takes for granted (that the thing exists, where it is).
- A question that assumes a fact contains that claim. Skip jokes, opinions and plain questions.
{quiz}- article: the Wikipedia article most likely to confirm it, by its usual title.

Return JSON {{"claims": [{{"part": "{' or '.join(parts)}", "claim": "", "article": ""}}]}}""",
        config.setting("CHECK_MODEL", config.CHECK_MODEL))
    claims = []
    for c in answer.get("claims", []):
        if not isinstance(c, dict) or not c.get("claim"):
            continue
        label = re.search(r"hook|\d+", str(c.get("part", "")).lower())  # it may say "rank 5" or "#5"
        if label and label[0] in parts:
            claims.append({"part": label[0], "claim": c["claim"], "article": c.get("article") or ""})
    missing = [p for p in parts if p != "hook" and p not in {c["part"] for c in claims}]
    if missing:  # a narration with nothing to check means the claims were missed
        claims += [{"part": p, "claim": parts[p], "article": parts[p].split(":")[0]} for p in missing]
    return claims


class Wikipedia:
    """Article text, fetched gently: one request per article, kept in the cache for good."""

    def __init__(self) -> None:
        self.cache = config.CACHE_DIR / "wikipedia"
        self.cache.mkdir(parents=True, exist_ok=True)

    def _get(self, **params) -> dict:
        detail = ""
        for attempt in range(6):
            wait = 2.0**attempt
            try:
                response = requests.get(API, headers=HEADERS, timeout=30, params={
                    "action": "query", "format": "json", "formatversion": 2, "redirects": 1, **params})
                if response.status_code == 200:
                    return response.json().get("query", {})
                detail = f"HTTP {response.status_code}"
                asked = response.headers.get("retry-after", "")
                if asked.isdigit():
                    wait = min(int(asked) + 1.0, 90.0)
            except (requests.RequestException, ValueError) as error:
                detail = str(error)
            log.info("  Wikipedia is busy, waiting %.0fs", wait)
            time.sleep(wait)
        raise StudioError(f"Couldn't reach Wikipedia to check the facts. {detail}")

    def article(self, name: str) -> dict | None:
        """The article best matching a name: {title, url, text}."""
        key = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:80]
        path = self.cache / f"{key}.json"
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
        pages = self._get(generator="search", gsrsearch=name, gsrlimit=1, prop="extracts|info",
                          explaintext=1, inprop="url").get("pages", [])
        if not pages or not pages[0].get("extract"):
            return None
        page = {"title": pages[0]["title"], "url": pages[0]["fullurl"], "text": pages[0]["extract"]}
        path.write_text(json.dumps(page, ensure_ascii=False), encoding="utf-8")
        return page


def _words(text: str) -> set[str]:
    return {w[:6] for w in re.findall(r"[a-z]{4,}|\d+", text.lower())}


def passages(text: str, claims: list[str], limit: int = PASSAGE_CHARS) -> str:
    """The opening, then the paragraphs that share most with the claims, in order."""
    paragraphs = [p.strip() for p in text.split("\n") if len(p.strip()) > 40]
    if not paragraphs:
        return text[:limit]
    wanted = _words(" ".join(claims))
    order = sorted(range(1, len(paragraphs)), key=lambda i: -len(wanted & _words(paragraphs[i])))
    chosen, used = [], 0
    for index in [0, *order]:
        room = limit - used
        if room < 200:
            break
        chosen.append((index, paragraphs[index][:room]))
        used += len(chosen[-1][1])
    return "\n".join(paragraph for _, paragraph in sorted(chosen))


def _plain(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", unicodedata.normalize("NFKD", text).lower()).strip()


def is_quoted(quote: str, source: str) -> bool:
    """Whether the words really appear in the source, in that order."""
    wanted = _plain(quote)
    return len(wanted.split()) >= 4 and f" {wanted} " in f" {_plain(source)} "


# metres-feet, km-miles, kg-pounds, cm-inches, and steps of the metric system
CONVERSIONS = [1, 3.281, 1.609, 2.205, 2.54, 10, 100, 1000]


def _figures(text: str) -> list[str]:
    return re.findall(r"\d[\d,]*(?:\.\d+)?", text)


def figures_match(claim: str, quote: str) -> bool:
    """Whether every figure in the claim is in the quote, allowing unit conversion."""
    quoted = [float(q.replace(",", "")) for q in _figures(quote)]
    for figure in _figures(claim):
        value = float(figure.replace(",", ""))
        if re.fullmatch(r"1[5-9]\d\d|20\d\d", figure):  # a year has to be exact
            found = value in quoted
        else:
            found = any(abs(value * a / b - q) <= 0.05 * q
                        for q in quoted for c in CONVERSIONS for a, b in ((c, 1), (1, c)))
        if not found:
            return False
    return True


def _sources(claims: list[dict], wiki: Wikipedia, most: int = 2) -> list[dict]:
    """The articles these claims point to, most-named first."""
    names = [c["article"] for c in claims if c["article"]]
    names = sorted(dict.fromkeys(names), key=lambda name: -names.count(name))
    found = [wiki.article(name) for name in names[:most]]
    return list({page["url"]: page for page in found if page}.values())


def _reading(pages: list[dict], claims: list[dict]) -> str:
    texts = [c["claim"] for c in claims]
    return "\n\n".join(
        f"ARTICLE {page['title']}\n{passages(page['text'], texts, PASSAGE_CHARS // len(pages))}"
        for page in pages)


def verify(claims: list[dict], wiki: Wikipedia) -> list[dict]:
    """Judge claims about one or two parts of a script. Returns one finding per claim."""
    parts = list(dict.fromkeys(c["part"] for c in claims))
    groups = [[c for c in claims if c["part"] == part] for part in parts]
    readings = {part: _sources(group, wiki) for part, group in zip(parts, groups)}
    verdicts: dict[int, dict] = {}
    if any(readings.values()):
        reading = "\n\n".join(_reading(readings[part], group)
                              for part, group in zip(parts, groups) if readings[part])
        numbered = "\n".join(f"{n}. {c['claim']}" for n, c in enumerate(claims))
        answer = _json(f"""Check claims against these Wikipedia passages. Use only the passages, never memory.

{reading}

CLAIMS
{numbered}

For each claim give a verdict:
- "supported": a passage states all of it. Figures must match, allowing rounding and unit conversion.
- "wrong": a passage contradicts any part of it.
- "unsupported": the passages don't settle it, or it goes further than they do.
quote: for supported and wrong, one passage copied word for word, long enough to prove it.
Return JSON {{"verdicts": [{{"claim": 0, "verdict": "", "quote": ""}}]}}""",
                       config.setting("CHECK_MODEL", config.CHECK_MODEL))
        verdicts = {v["claim"]: v for v in answer.get("verdicts", [])
                    if isinstance(v, dict) and isinstance(v.get("claim"), int)}
    findings = []
    for number, claim in enumerate(claims):
        verdict = verdicts.get(number, {})
        quote = str(verdict.get("quote") or "")
        page = next((p for p in readings[claim["part"]] if is_quoted(quote, p["text"])), None)
        known = verdict.get("verdict") in (SUPPORTED, WRONG)
        if verdict.get("verdict") == SUPPORTED and not figures_match(claim["claim"], quote):
            known = False
        findings.append({
            "part": claim["part"], "claim": claim["claim"], "article": claim["article"],
            "verdict": verdict["verdict"] if known and page else UNSUPPORTED,
            "quote": quote if page else "", "url": page["url"] if page else "",
        })
    return findings


def check(script: Script, wiki: Wikipedia | None = None, only: set[str] | None = None) -> list[dict]:
    """Findings for every claim in the script (or in the parts named in `only`)."""
    wiki = wiki or Wikipedia()
    claims = [c for c in find_claims(script) if only is None or c["part"] in only]
    parts = list(dict.fromkeys(c["part"] for c in claims))
    findings: list[dict] = []
    for start in range(0, len(parts), 2):  # two at a time, to spare the daily allowance
        pair = parts[start: start + 2]
        findings += verify([c for c in claims if c["part"] in pair], wiki)
    return findings


def _rewrite(script: Script, part: str, findings: list[dict], wiki: Wikipedia) -> str:
    """New wording for one part that says only what its sources say."""
    item = next((i for i in script.items if str(i.rank) == part), None)
    pages = _sources(findings, wiki)
    if not pages:
        return ""
    faults = "\n".join(f"- {f['claim']} ({f['verdict']}{': ' + f['quote'] if f['quote'] else ''})"
                       for f in findings if f["verdict"] != SUPPORTED)
    low, high = FORMATS["ranking"]
    rules = (f"{low + 4}-{high - 6} words. One concrete, surprising fact, then why it matters. "
             "Don't open with the item's name or rank." if item
             else f"One sentence of at most {MAX_HOOK_WORDS} words that makes a viewer curious.")
    answer = _json(f"""Rewrite one line of a video called "{script.title}" so everything in it is true.

{'Item: ' + item.name if item else 'This is the opening hook.'}
Line: {item.narration if item else script.hook}
Problems:
{faults}

{_reading(pages, findings)}

Use only facts stated in the articles, as strongly as they state them. Conversational, short
sentences. {rules}
Return JSON {{"line": ""}}""")
    return re.sub(r"\s+", " ", str(answer.get("line") or "")).strip()


def _fits(line: str, part: str) -> bool:
    low, high = (1, MAX_HOOK_WORDS) if part == "hook" else FORMATS["ranking"]
    return low <= len(line.split()) <= high


def check_and_repair(script: Script, rounds: int = 2, wiki: Wikipedia | None = None) -> Script:
    """Check a script, rewriting faulty lines from their sources. Fills `script.facts`."""
    wiki = wiki or Wikipedia()
    log.info("Checking the facts against Wikipedia")
    script.facts = check(script, wiki)
    for _ in range(rounds):
        faulty = list(dict.fromkeys(f["part"] for f in script.facts if f["verdict"] != SUPPORTED))
        changed = set()
        for part in faulty:
            findings = [f for f in script.facts if f["part"] == part]
            item = next((i for i in script.items if str(i.rank) == part), None)
            line = _rewrite(script, part, findings, wiki)
            if not line or not _fits(line, part):
                continue
            log.info("  rewrote %s: %s", part if part == "hook" else f"#{part}", line)
            if item:
                item.narration = line
            else:
                script.hook = line
            changed.add(part)
        if not changed:
            break
        script.facts = [f for f in script.facts if f["part"] not in changed] + check(script, wiki, changed)
    return script


def unproven(facts: list[dict]) -> list[dict]:
    return [f for f in facts if f["verdict"] != SUPPORTED]


def report(script: Script) -> str:
    lines = []
    for f in script.facts:
        where = "hook" if f["part"] == "hook" else f"#{f['part']}"
        lines.append(f"  {f['verdict'].upper():11} {where}: {f['claim']}")
        if f["quote"]:
            lines.append(f"{'':14}\"{f['quote'][:160]}\" {f['url']}")
    bad = len(unproven(script.facts))
    lines.append(f"  {len(script.facts) - bad} of {len(script.facts)} claims proven")
    return "\n".join(lines)
