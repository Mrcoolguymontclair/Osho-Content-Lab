"""Joke rankings and animal monologues, written around footage that exists.

Finding the clips first means every joke has a picture. The writer then drafts
several jokes per clip and a separate, stricter pass keeps the few that work.
"""
from __future__ import annotations

import json
import logging
import random
import re

from . import config
from .config import COMEDY_MODEL, StudioError, setting
from .footage import PexelsFootage, describe
from .script import Script, ask_llm, parse_script

log = logging.getLogger(__name__)

# Animals Pexels covers well, with a recognisable manner to joke about
ANIMALS = [
    "goose", "sloth", "llama", "meerkat", "otter", "raccoon", "pigeon", "cat", "goat",
    "pug dog", "hamster", "penguin", "ostrich", "capybara", "seagull", "donkey", "owl",
    "camel", "monkey", "rooster", "sheep", "cow", "duck", "squirrel", "lemur", "husky dog",
]
SOLOISTS = ["cat", "goose", "llama", "husky dog", "penguin", "camel", "owl", "sheep", "dachshund dog",
            "rooster", "koala", "tortoise", "ostrich", "meerkat", "hippo", "iguana", "lemur", "parrot"]
SECONDS_A_LINE = 3.5  # roughly how long a monologue line stays on screen

VOICE_NOTES = """How to be funny here:
- Deadpan. State the ridiculous as plain fact. Never signal that it's a joke.
- Specific beats general: a named habit, object, time or sum of money.
- The joke must come from how this animal looks or behaves in the clip.
- Surprise in the last few words, then stop. Do not explain it.
- The viewer can already see the clip, so never describe it ("the goose floats on the pond").
- One idea per joke, in one or two sentences. Never a list of three actions
  ("does X, does Y and does Z"): that is the commonest failure. Set up, then turn.
- The turn needs human logic: a motive, a grudge, a technicality or a double standard.
- Short, natural spoken sentences. No similes ("like a..."), puns, emoji or exclamation marks.
- Banned as worn out: Wi-Fi, Zoom, therapists, exes, ovens left on, deadlines, coffee,
  "judging you", "living its best life", "chief ... officer"."""


# One device per draft, or every joke comes out the same shape
DEVICES = """A) a petty rule or paperwork the animal takes seriously
B) a past incident mentioned as if everyone knows about it
C) an oddly exact number, date or price
D) faint praise that is worse than an insult
E) the narrator quietly admitting the animal is better than them
F) what the neighbours, the landlord or a colleague said about it"""


def _ask(prompt: str, temperature: float) -> dict:
    # The comedy model's free tier allows 1000 output tokens a minute, so ask for
    # little at a time. If it still refuses, the main model is a duller stand-in.
    model, limit = setting("COMEDY_MODEL", COMEDY_MODEL), 900
    for _ in range(4):
        try:
            answer = json.loads(
                ask_llm([{"role": "user", "content": prompt}], temperature, limit, model))
            if isinstance(answer, dict):
                return answer
        except StudioError as error:
            if not model:
                raise
            log.warning("%s won't answer (%s). Using the main model.", model, error)
            model, limit = "", 4000
        except ValueError:
            pass
        else:
            log.warning("The writer returned the wrong thing, asking again")
    raise StudioError("The writer kept returning broken JSON")


def _number(value) -> int | None:
    """The writer sometimes returns ids as "[123]" or "123"."""
    digits = "".join(c for c in str(value) if c.isdigit())
    return int(digits) if digits else None


def _find(footage: PexelsFootage, animal: str, most: int) -> dict[int, str]:
    """Usable clips of one animal: id -> description."""
    word = animal.split()[0]
    found = {}
    for video in footage.search(animal):
        text = describe(video)
        if word in text and 4 <= video.get("duration", 0) <= 60:
            found[video["id"]] = text
    return dict(list(found.items())[:most])


CROWDS = {"group", "flock", "herd", "pack", "two", "three", "pair", "family", "crowd", "several",
          "many", "gathering", "colony", "feeding"}


STARTERS = ["The llama brings a dog to work. The dog has a better title.",
            "The pigeon paid rent once, in 2019, and still brings it up."]


def approved(kind: str) -> list[list[str]]:
    """The lines of every video good enough to be queued on any channel."""
    found = []
    for path in sorted(config.CHANNELS_DIR.glob("*/queue/*.json")):
        script = json.loads(path.read_text(encoding="utf-8"))["script"]
        if script["format"] == kind:
            found.append([item["narration"] for item in script["items"]])
    return found


def _examples(kind: str) -> tuple[str, list[str]]:
    """A different handful of approved work each time, for the prompt, and its lines."""
    videos = approved(kind)
    if kind == "monologue":
        chosen = random.sample(videos, min(2, len(videos)))
        blocks = [" / ".join(lines) for lines in chosen]
    else:
        jokes = [line for lines in videos for line in lines] or STARTERS
        blocks = random.sample(jokes, min(8, len(jokes)))
    if not blocks:
        return "", []
    text = ("Work that was good enough before. Match how it thinks: a calm fact, then a turn that "
            "reveals the animal's logic. Never reuse its subjects or wording:\n"
            + "\n".join(f'  "{block}"' for block in blocks) + "\n")
    return text, blocks


def _copied(joke: str, examples: list[str]) -> bool:
    """Whether a joke repeats four words in a row from any example."""
    def runs(text: str) -> set[tuple[str, ...]]:
        words = re.findall(r"[a-z0-9']+", text.lower())
        return {tuple(words[i:i + 4]) for i in range(len(words) - 3)}
    return any(runs(joke) & runs(example) for example in examples)


def _alone(text: str, animal: str) -> bool:
    """Whether a description sounds like one animal, not a crowd of them."""
    words, word = set(text.split()), animal.split()[0]
    plurals = {word + "s", word + "es", {"goose": "geese"}.get(word, word + "s")}
    return not words & (CROWDS | plurals)


def _same_animal(footage: PexelsFootage, animal: str) -> list[dict[int, tuple[str, int]]]:
    """Sets of clips that likely show one individual: id -> (description, seconds).

    Clips one person uploaded together were usually filmed together. Each set is
    long enough for a whole monologue.
    """
    people: dict[int, list[dict]] = {}
    for video in footage.search(animal):
        text = describe(video)
        if animal.split()[0] in text and _alone(text, animal) and 4 <= video.get("duration", 0) <= 120:
            people.setdefault(video["user"]["id"], []).append(video)
    sets = []
    for videos in people.values():
        videos.sort(key=lambda v: v["id"])
        batches = [[videos[0]]]
        for before, video in zip(videos, videos[1:]):
            if video["id"] - before["id"] > 2000:
                batches.append([])
            batches[-1].append(video)
        sets += [{v["id"]: (describe(v), v["duration"]) for v in batch[:8]} for batch in batches
                 if sum(v["duration"] for v in batch) >= 8 * SECONDS_A_LINE]
    return sets


def _finish(build, notes: str) -> Script:
    """Run `build(problem)` until it yields a valid script."""
    problem = ""
    for _ in range(3):
        try:
            return parse_script(build(problem))
        except (ValueError, KeyError, TypeError) as error:
            problem = f"\nYour last answer was rejected: {error}"
            log.warning("%s rejected (%s), trying again", notes, error)
    raise StudioError(f"No usable {notes} after 3 tries.{problem}")


def write_joke_ranking(topic: str, footage: PexelsFootage, avoid: list[str]) -> tuple[Script, list[dict]]:
    """Returns the script and every joke drafted, so a person can swap some in."""
    cast: dict[str, dict[int, str]] = {}
    for animal in random.sample(ANIMALS, len(ANIMALS)):
        clips = _find(footage, animal, 5)
        if clips:
            cast[animal] = clips
        if len(cast) == 7:
            break
    if len(cast) < 5:
        raise StudioError("Not enough animal footage found")
    if not topic:
        ideas = _ask(
            "Suggest 6 premises for a deadpan video ranking animals by one absurd human "
            'standard, such as "how they would handle being your landlord". Everyday, '
            f"instantly clear, under 9 words each. Avoid: {'; '.join(avoid[:15]) or 'nothing'}. "
            'Return JSON {"premises": ["..."]}', 1.0)
        topic = random.choice(ideas["premises"])
    log.info("Premise: %s", topic)

    samples, lines = _examples("joke_ranking")
    drafts: list[dict] = []
    animals = list(cast)
    for group in (animals[:4], animals[4:]):
        if not group:
            continue
        listing = "\n".join(
            f"{animal}: " + "; ".join(f"[{number}] {text}" for number, text in cast[animal].items())
            for animal in group
        )
        drafts += _ask(f"""Write jokes for a short video ranking animals by: {topic}

{VOICE_NOTES}
{samples}
Clips you have, by animal:
{listing}

For every animal write 3 jokes of 6-14 words, each about one of its clips. Every joke uses a
different one of these devices from the animal's other two:
{DEVICES}
Refer to the animal by name or "it". Never write "claims to", "promises to", "offers to",
"insists on" or "says he'll ..., but".
Return compact JSON {{"jokes": [{{"clip": 123, "joke": ""}}]}}""", 0.9).get("jokes", [])
    owner = {number: animal for animal, clips in cast.items() for number in clips}
    jokes = []
    for draft in drafts:
        clip = _number(draft.get("clip"))
        if clip in owner and draft.get("joke") and not _copied(draft["joke"], lines):
            jokes.append({"id": len(jokes), "animal": owner[clip], "clip": clip,
                          "joke": draft["joke"]})
    if len({j["animal"] for j in jokes}) < 5:
        raise StudioError("The writer didn't produce enough jokes. Run it again.")

    def build(problem: str) -> dict:
        pick = _ask(f"""You are a hard-to-please comedy editor. Video: animals ranked by: {topic}

Drafts:
{chr(10).join(f"{j['id']}. ({j['animal']}) {j['joke']}" for j in jokes)}

Choose the 5 funniest, all different animals, no two with the same kind of joke. Order them
for a countdown: a strong one opens at #5, the funniest is #1, and the order must make sense
as a ranking by the premise. You may tighten wording, never pad it: 14 words at most each.
{VOICE_NOTES}
Also write:
- title: at most 45 characters
- hook: one sentence of at most 9 words, says the premise plainly
- outro: one sentence of at most 9 words, a last dry line that calls back to the #5 animal{problem}
Return JSON {{"title": "", "hook": "", "outro": "",
 "picks": [{{"rank": 5, "id": 0, "name": "The Goose", "joke": ""}}]}}""", 0.4)
        by_id = {joke["id"]: joke for joke in jokes}
        picks = [(p, by_id[_number(p["id"])]) for p in pick["picks"]]
        shown = {joke["animal"] for _, joke in picks}
        absent = [a for a in cast if a not in shown and a.split()[0] in pick.get("outro", "").lower()]
        if absent:
            raise ValueError(f"the outro mentions the {absent[0]}, which isn't one of your picks")
        return {
            "format": "joke_ranking", "title": pick["title"], "hook": pick["hook"],
            "outro": pick.get("outro", ""),
            "items": [{"rank": p["rank"], "name": p["name"], "narration": p["joke"],
                       "clip_ids": [joke["clip"]], "queries": [joke["animal"]]}
                      for p, joke in picks],
        }

    return _finish(build, "joke ranking"), jokes


def write_monologue(animal: str, footage: PexelsFootage, avoid: list[str]) -> tuple[Script, list[dict]]:
    """One animal, one petty grievance, told over several clips of it."""
    sets: list = []
    for animal in [animal] if animal else random.sample(SOLOISTS, len(SOLOISTS)):
        sets = _same_animal(footage, animal)
        if sets:
            break
    if not sets:
        raise StudioError(f"Pexels has no long enough footage of one {animal}. Try another animal.")
    clips = random.choice(sets)
    log.info("Starring: %s (%d clips of it)", animal, len(clips))
    listing = "\n".join(f"[{number}] {text}, {seconds}s: up to {max(1, int(seconds / SECONDS_A_LINE))} lines"
                        for number, (text, seconds) in clips.items())
    samples, _ = _examples("monologue")
    drafts = _ask(f"""A video is the inner monologue of one {animal}: a petty grievance treated as
a matter of enormous importance. Write 3 completely different versions.

{samples}
{VOICE_NOTES}
- First person. One storyline that escalates, with one named rival or object that returns.
- It is really a {animal}, describing events from its actual life with total self-importance.
- Each line adds a concrete new fact that makes the situation worse or the narrator less
  reliable. The viewer should realise the narrator is the problem before the narrator does.
- 6 lines of 6-18 words. Line 1 must make a stranger curious. Line 6 is the payoff.
- Each line plays over one clip and must suit it. A long clip can carry several lines.

Clips:
{listing}

Not these again: {'; '.join(avoid[:10]) or 'none'}
Return JSON {{"versions": [{{"title": "at most 45 characters",
 "lines": [{{"clip": 123, "say": ""}}]}}]}}""", 0.95).get("versions", [])
    if not drafts:
        raise StudioError("The writer produced no monologue. Run it again.")

    def build(problem: str) -> dict:
        best = _ask(f"""You are a hard-to-please comedy editor. Here are versions of one {animal}'s
inner monologue:
{json.dumps(drafts)}

Pick the funniest, most coherent one and sharpen it: cut spare words, make every line follow
from the last, make the final line land. Keep 6 lines and their clips.
{VOICE_NOTES}{problem}
Return JSON {{"title": "at most 45 characters", "lines": [{{"clip": 123, "say": ""}}]}}""", 0.4)
        lines = [line for line in best["lines"] if _number(line["clip"]) in clips]
        if len(lines) < 5:
            raise ValueError("use only the listed clip ids, one per line")
        for number, (_, seconds) in clips.items():
            uses = sum(_number(line["clip"]) == number for line in lines)
            if uses > max(1, int(seconds / SECONDS_A_LINE)):
                raise ValueError(f"clip {number} is only {seconds}s long, too short for {uses} lines")
        return {
            "format": "monologue", "title": best["title"], "hook": "",
            "items": [{"name": "", "narration": line["say"], "clip_ids": [_number(line["clip"])],
                       "queries": [animal]} for line in lines],
        }

    return _finish(build, "monologue"), drafts
