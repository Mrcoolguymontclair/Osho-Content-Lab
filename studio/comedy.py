"""Joke rankings and animal monologues, written around footage that exists.

Finding the clips first means every joke has a picture. The writer then drafts
several jokes per animal, and a separate, stricter judge keeps the few that work.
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
- Surprise in the last few words, then stop. Do not explain it.
- The viewer can already see the clip, so never describe it ("the goose floats on the pond").
- One idea per joke, in one or two sentences. Never a list of three actions
  ("does X, does Y and does Z"): that is the commonest failure. Set up, then turn.
- The turn needs human logic: a motive, a grudge, a technicality or a double standard.
- Short, natural spoken sentences. No similes ("like a..."), puns, emoji or exclamation marks.
- Banned as worn out: Wi-Fi, Zoom, therapists, exes, ovens left on, deadlines, coffee,
  "judging you", "living its best life", "chief ... officer"."""


JOKES = """You write a deadpan video series that ranks animals at human jobs. These lines were good enough
to post (video | animal | line):
{samples}

How they work: the first sentence is a plain event where something everyone knows about the animal
meets this exact situation. The second is new information, true to the animal, that makes the event
funnier: the narrator accepts it, the animal's own logic is revealed, or it turns out worse. It makes
literal sense. Nothing is random or surreal, and the trait is never explained.

Now the video is: {topic}. Write 5 new lines for each of: {animals}. Use only what everyone knows
about that animal and about this situation. Two sentences, 7 to 15 words in all, natural speech. No
reused wording, invented prices, similes, puns or exclamation marks. Return JSON
{{"jokes": [{{"animal": "", "joke": ""}}]}}"""
# Drafts that were turned down. Seeing these taught the judge more than good lines alone did.
REJECTED = """Goat | Ate the chart. I feel much clearer now. | the second sentence doesn't follow
Duck | Sliced deep. He is now wetter than I am. | vague, no picture
Pug | Bumped the post. He just looks at it. He is not sorry. | a list, no turn
Cat | He walks on the bar. It is slow. | nothing happens
Otter | Laughed at the prosecution. The gavel broke. | random
Sheep | Verdict is consensus. The jury is a flock. | explains the animal
Husky | Barked at the mirror. I felt motivated. | could be any animal
Capybara | Entered the puddle. Parked in the middle. | only continues the event"""
JUDGE = """You choose jokes for a deadpan video series that ranks animals at human jobs. These were
good enough (video | animal | line):
{samples}

These were turned down (animal | line | why):
{rejected}

New video: {topic}. For each candidate ask: is it clear on first hearing; does it rest on something
true everyone knows about that animal and about this situation; does the second sentence add news
that makes the first funnier? Random, surreal or vague lines score 1-3. A line that only continues the
event scores 4-5. Lines as good as the ones above score 7-9. Use the whole range.
{jokes}
Return JSON {{"scores": [{{"id": 0, "score": 0}}]}}"""
MOST_EXAMPLES = 60  # 48 examples doubled the share of usable lines over 8; the free tier limits the rest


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


STARTERS = ["Worst Tenants | Pigeon | Paid rent once. He still brings it up.",
            "Bad Coworkers | Llama | Brought a dog to work. The dog has a better title."]


def approved(kind: str) -> list[list[str]]:
    """The lines of every video good enough to be queued on any channel. Jokes say what they're about."""
    found = []
    for path in sorted(config.CHANNELS_DIR.glob("*/queue/*.json")):
        script = json.loads(path.read_text(encoding="utf-8"))["script"]
        if script["format"] == kind:
            found.append([item["narration"] for item in script["items"]] if kind == "monologue" else [
                f"{script['title']} | {item['name'].removeprefix('The ')} | {item['narration']}"
                for item in script["items"]])
    return found


def _examples(kind: str) -> tuple[str, list[str]]:
    """Approved work for the prompt, in a different order each time, and its lines."""
    videos = approved(kind)
    if kind == "joke_ranking":
        jokes = [line for lines in videos for line in lines] or STARTERS
        blocks = random.sample(jokes, min(MOST_EXAMPLES, len(jokes)))
        return "\n".join(blocks), [block.split(" | ")[-1] for block in blocks]
    blocks = [" / ".join(lines) for lines in random.sample(videos, min(2, len(videos)))]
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


def _score(jokes: list[dict], topic: str, samples: str) -> None:
    """Have the main model grade every joke, and sort them best first.

    It is still weak: against Claude's blind marks on 119 jokes it put the better one first 61% of the time
    (51% before it saw rejected lines; 50% is guessing). So every draft is saved for someone to choose
    from. Two rounds are averaged because one alone is noisy. The small model is no stand-in: on 16
    jokes its order didn't match (-0.19)."""
    listing = "\n".join(f"{j['id']}. ({j['animal']}) {j['joke']}" for j in jokes)
    prompt = JUDGE.format(topic=topic, jokes=listing, samples=samples, rejected=REJECTED)
    for joke in jokes:
        joke["score"] = 0.0
    for _ in range(2):
        try:
            answer = json.loads(ask_llm([{"role": "user", "content": prompt}], 0.2, 6000))
            scores = {_number(grade["id"]): float(grade["score"]) for grade in answer["scores"]}
        except (ValueError, KeyError, TypeError) as error:
            raise StudioError(f"The judge's answer made no sense: {error}") from error
        for joke in jokes:
            joke["score"] += scores.get(joke["id"], 0.0) / 2
    jokes.sort(key=lambda j: -j["score"])


def write_joke_ranking(topic: str, footage: PexelsFootage, avoid: list[str]) -> tuple[Script, list[dict]]:
    """Returns the script and every joke drafted, so a person can swap some in."""
    cast: dict[str, dict[int, str]] = {}
    for animal in random.sample(ANIMALS, len(ANIMALS)):
        clips = {n: text for n, text in _find(footage, animal, 80).items() if _alone(text, animal)}
        if clips:  # any good clip will do: the joke comes from the animal, not the picture
            cast[animal] = dict(random.sample(list(clips.items()), 1))
        if len(cast) == 6:
            break
    if len(cast) < 3:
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
    animals = list(cast)
    jokes: list[dict] = []
    for pair in zip(animals[::2], [*animals[1::2], None]):
        names = [name for name in pair if name]
        answer = _ask(JOKES.format(topic=topic, animals=", ".join(names), samples=samples), 0.8)
        for draft in answer.get("jokes", []):
            animal = next((n for n in names if n.split()[0] in str(draft.get("animal", "")).lower()), "")
            joke = str(draft.get("joke", ""))
            if animal and 5 <= len(joke.split()) <= 17 and not _copied(joke, lines):
                jokes.append({"id": len(jokes), "animal": animal, "joke": joke})
    _score(jokes, topic, samples)
    best: dict[str, dict] = {}
    for joke in jokes:  # sorted, so the first of each animal is its best
        best.setdefault(joke["animal"], joke)
    if len(best) < 3:
        raise StudioError("The writer didn't produce enough jokes. Run it again.")
    first, second, third = list(best.values())[:3]
    order = [second, third, first]  # a strong opener, and the best last
    log.info("Best jokes score %s out of 10", ", ".join(str(j["score"]) for j in order))

    def build(problem: str) -> dict:
        words = _ask(f"""A deadpan video ranks animals by: {topic}. The countdown:
{chr(10).join(f"#{3 - i} The {j['animal']}: {j['joke']}" for i, j in enumerate(order))}

Write:
- title: at most 42 characters. It stays on screen and is the only thing that explains the
  premise, so it must be instantly clear. Don't start with "Animals Ranked". Good ones:
  "Worst Getaway Drivers, Ranked", "I Hired A Goat As My Lawyer".
- outro: at most 9 words, one last dry fact about the {order[0]['animal']} from #3, as if it is
  still going on. Mention no animal that isn't in the countdown.{problem}
Return JSON {{"title": "", "outro": ""}}""", 0.5)
        shown = {joke["animal"] for joke in order}
        absent = [a for a in cast if a not in shown and a.split()[0] in words.get("outro", "").lower()]
        if absent:
            raise ValueError(f"the outro mentions the {absent[0]}, which isn't in the countdown")
        return {
            "format": "joke_ranking", "title": words["title"], "hook": "",
            "outro": words.get("outro", ""),
            "items": [{"rank": 3 - i, "name": f"The {j['animal'].removesuffix(' dog').title()}",
                       "narration": j["joke"], "clip_ids": [next(iter(cast[j["animal"]]))],
                       "queries": [j["animal"]]} for i, j in enumerate(order)],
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
