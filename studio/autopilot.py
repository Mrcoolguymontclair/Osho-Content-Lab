"""Run a YouTube channel as a series of experiments.

Two files per channel, so the two workers never edit the same one:
- plan.json and queue/: what to post. Written by whoever makes the videos.
- log.json: what happened. Written by the timer that posts and reads stats.
"""
from __future__ import annotations

import hashlib
import itertools
import json
import logging
import math
import random
import re
import statistics
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import requests

from . import config, numbers, publish
from .config import StudioError
from .pipeline import make_video
from .script import FACTUAL, parse_script

log = logging.getLogger(__name__)
POSTS_A_DAY = 4
FIRST_HOUR = 13                   # UTC; clock.yml starts nothing before it
NIGHT = 4                         # UTC; from here to FIRST_HOUR a late backup run must not post
QUIET_AFTER = timedelta(days=3)   # no session for this long: stretch the reserve
MAX_REPEATS = 2                   # clips a new video may share with earlier ones
MAX_ALIKE = 3                     # queued or recent titles that may start with the same two words
HIT = 3                           # a hit has this many times the usual views
HIT_VIEWS, HIT_POSTS = 100, 5     # and at least these views, with this many videos to compare to
HIT_DAYS = 7                      # follow it up while people still care
HIT_SHARE = 4                     # one post in this many may be a follow-up
COVER_DAYS = 2                    # keep trying to set a cover for this long
MIN_GAP = timedelta(hours=2, minutes=45)  # hourly tries, so this spreads four posts over the day
WATCH_DAYS = 2                    # stats cover the posting day and this many after it
STATS_DELAY = 3                   # days YouTube needs to finish its numbers
GIVE_UP_DAYS = 7                  # no numbers by then means nobody watched
A_SIDE = 12                       # videos on each side of an experiment
MIN_VIEWS, MIN_VIDEOS = 50, 8
SHUFFLES = 20_000                 # checking every split of 12 and 12 would take 2.7 million
MIN_GAIN, MAX_LUCK = 1.10, 0.10
ROUND_SIDE = 8                    # fewer in a round: it only looks for big differences
MEASURES = ("stayed", "watched")  # past the first seconds, and average percentage watched
VIDEOS_URL = "https://www.googleapis.com/youtube/v3/videos"
PLAYLIST_URL = "https://www.googleapis.com/youtube/v3/playlistItems"
FAULTS = ("joke", "clip", "title", "ending", "voice", "other")
HOURLY_VIEWS = timedelta(days=3)  # keep every reading this long, then one a day
COMMENTS_URL = "https://www.googleapis.com/youtube/v3/commentThreads"
COMMENT_DAYS, COMMENTS = 7, 20    # read this many per video, for this long
COMMENTS_KEPT = 30                # days after posting; YouTube lets nobody keep them longer without asking again
THUMBNAIL_URL = "https://www.googleapis.com/upload/youtube/v3/thumbnails/set"
BANNER_URL = "https://www.googleapis.com/upload/youtube/v3/channelBanners/insert"


def now() -> datetime:
    return datetime.now(timezone.utc)


@dataclass
class Channel:
    slug: str

    @property
    def folder(self) -> Path:
        return config.CHANNELS_DIR / self.slug

    def __post_init__(self) -> None:
        if not (self.folder / "plan.json").exists():
            raise StudioError(f"There's no channel called {self.slug} in {config.CHANNELS_DIR}")
        self.plan: dict = publish._read(self.folder / "plan.json")
        self.log: dict = {"posted": [], **publish._read(self.folder / "log.json")}
        self.totals: dict = {}  # the channel's own counts, from the last sign-in

    @property
    def problem(self) -> str:
        """Why posting stopped, unless someone has looked and resumed since."""
        found = self.log.get("problem", {})
        return found["what"] if found and found["at"] > self.plan.get("resumed_at", "") else ""

    def save_plan(self) -> None:
        publish._write(self.folder / "plan.json", self.plan)

    def save_log(self) -> None:
        publish._write(self.folder / "log.json", self.log)

    def queue(self) -> list[dict]:
        """Everything not posted yet: experiments first, then the reserve, by file name."""
        done = {p["id"] for p in self.log["posted"]}
        entries = [{**publish._read(path), "id": path.stem}
                   for path in sorted((self.folder / "queue").glob("*.json")) if path.stem not in done]
        recent = self.log["posted"][-(HIT_SHARE - 1):]
        chase = not any(p.get("follows") for p in recent)
        known = self.plan.get("experiments", {})
        waits = {n for n, d in known.items() if d.get("after") and not known[d["after"]].get("decided")}
        return sorted(entries, key=lambda e: (0 if chase else 4) if e.get("follows") else
                      3 if e.get("experiment") in waits else 1 if e.get("experiment") else 2)

    # ---- signing in ----

    def google(self):
        """Sign in as this channel, and make sure it really is this channel."""
        from google.auth.transport.requests import AuthorizedSession
        from google.oauth2.credentials import Credentials

        client = config.setting("YOUTUBE_CLIENT")
        token = config.setting(f"YOUTUBE_TOKEN_{self.slug.upper()}")
        if not client or not token:
            raise StudioError(f"{self.slug} isn't connected to YouTube yet")
        try:
            details = next(iter(json.loads(client).values()))
            google = AuthorizedSession(Credentials(
                None, refresh_token=token.strip(), client_id=details["client_id"],
                client_secret=details["client_secret"], token_uri="https://oauth2.googleapis.com/token"))
        except (ValueError, KeyError, StopIteration, AttributeError) as error:
            raise StudioError("YOUTUBE_CLIENT must hold the whole JSON file from Google") from error
        self.details(google)
        return google

    def details(self, google) -> dict:
        found = publish.channel_details(google)
        name = found["snippet"]["title"]
        expected = self.log.get("channel_id")
        if (expected and found["id"] != expected) or (
                not expected and publish._plain(name) != publish._plain(self.plan["name"])):
            raise StudioError(f"This sign-in is for '{name}', not {self.plan['name']}. "
                              "Sign in again and pick the right channel.")
        self.log["channel_id"] = found["id"]
        self.totals = {short: int(found["statistics"][name]) for short, name in (
            ("views", "viewCount"), ("subscribers", "subscriberCount"), ("videos", "videoCount"))
            if name in found.get("statistics", {})}
        return found


# ---- filling the queue ----

def _start_of(title: str) -> str:
    return " ".join(title.lower().split()[:2])


def side(video: dict, experiment: str) -> str:
    """Which side of an experiment a queued or posted video is on, or an empty string. A video can be in
    two: its own, and a second one tested on the same videos."""
    if video.get("experiment") == experiment:
        return video.get("arm", "")
    return video.get("also", {}).get(experiment, "")


def sides(details: dict) -> dict[str, str]:
    """An experiment's sides by letter: A and B, or more in a round."""
    return details.get("sides") or {"a": details["a"], "b": details["b"]}


def a_side(details: dict) -> int:
    return details.get("each", A_SIDE)


def second_side(name: str) -> str:
    """The side a queued video takes in the second test. Each side of the first test is split in half,
    and so are its time slots, so neither test can lean on the other."""
    number, arm = int(name.split("-")[1]), name[-1]
    return "a" if (number % 4 in (1, 2)) == (arm == "a") else "b"


def partner(channel: Channel, experiment: str) -> str:
    """The second test sharing this one's videos, if there is one."""
    return next((n for n, d in channel.plan["experiments"].items() if d.get("with") == experiment), "")


def pair(channel: Channel, second: str, first: str) -> list[str]:
    """Test a second question on the first one's videos. Returns the queued ones to make again as side B.

    Side A must be how the videos already are. The two must be judged on different numbers, or one
    could be mistaken for the other."""
    known = channel.plan["experiments"]
    if second not in known or first not in known or second == first:
        raise StudioError("Name two experiments that exist")
    if any(side(p, n) for p in channel.log["posted"] for n in (first, second)):
        raise StudioError("Pair them before either has a video up, or the sides won't be even")
    if known[first].get("measure", "stayed") == known[second].get("measure", "stayed"):
        raise StudioError("Both are judged on the same number, so they would get in each other's way")
    if partner(channel, first) not in ("", second):
        raise StudioError(f"{first} already shares its videos with {partner(channel, first)}")
    known[second]["with"] = first
    channel.save_plan()
    again = []
    for entry in channel.queue():
        if entry.get("experiment") == first and second not in entry.get("also", {}):
            if second_side(entry["id"]) == "b":
                again.append(entry["id"])
                continue
            path = channel.folder / "queue" / f"{entry['id']}.json"
            publish._write(path, {**publish._read(path), "also": {second: "a"}})
    return again


def add(channel: Channel, folder: Path, experiment: str = "", arm: str = "", follows: str = "",
        replaces: str = "") -> str:
    """Queue a finished video, as its script. It is rendered again just before posting.

    With replaces, it takes the place of a queued video, in the same experiment and on the same side."""
    from . import listen

    item = publish.load(folder)
    if item.review.status != publish.APPROVED:
        raise StudioError("Watch the video and approve it first")
    script = parse_script(item.script)
    before = next((e for e in channel.queue() if e["id"] == replaces), {})
    if replaces and not before:
        raise StudioError(f"Nothing called {replaces} is waiting in the queue")
    if replaces:
        experiment, arm, follows = before["experiment"], before["arm"], before.get("follows", "")
    others = [e for e in channel.queue() if e["id"] != replaces]
    if not all(i.clip_ids for i in script.items):
        raise StudioError("This script doesn't name its exact clips, so it could come out different")
    if script.format in FACTUAL and not item.manifest.get("facts"):
        raise StudioError("Its facts haven't been checked")
    if experiment and (experiment not in channel.plan["experiments"]
                       or arm not in sides(channel.plan["experiments"][experiment])):
        raise StudioError("Name an experiment from plan.json, and one of its sides as the arm")
    if experiment and not channel.plan["experiments"][experiment].get("predicted"):
        raise StudioError(f"Say what you expect from {experiment} first, with `experiment {experiment}`")
    if experiment and channel.plan["experiments"][experiment].get("app"):
        review = next((r for r in publish._read(channel.folder / "reviews.json").get("reviews", [])
                       if r["video"] == folder.name), {})
        if review.get("edited", True) or (review.get("experiment"), review.get("arm")) != (experiment, arm):
            raise StudioError("This tests the app, so the script must be as the app wrote it. Review it with "
                              f"--experiment {experiment} --arm {arm}, and no --edited")
    undecided = [n for n in channel.plan["experiments"] if needs_decision(channel, n)]
    if experiment and undecided and not replaces:
        raise StudioError(f"{undecided[0]} has a result. Record what it taught with `decide {undecided[0]}` first")
    titles = [publish._plain(e["title"]) for e in others + channel.log["posted"]]
    if publish._plain(item.review.title) in titles:
        raise StudioError(f"There's already a video called '{item.review.title}'")
    start = _start_of(item.review.title)
    alike = sum(_start_of(t) == start for t in [e["title"] for e in others]
                + [p["title"] for p in channel.log["posted"][-20:]])
    if alike >= MAX_ALIKE and not follows:
        raise StudioError(f"{alike} titles already start with '{start}'. Give this one a different title.")
    if follows and follows not in {p["id"] for p in channel.log["posted"]}:
        raise StudioError(f"Nothing called {follows} has been posted")
    seen = {number for path in (channel.folder / "queue").glob("*.json") if path.stem != replaces
            for i in publish._read(path)["script"]["items"] for number in i.get("clip_ids", [])}
    repeats = {number for i in script.items for number in i.clip_ids} & seen
    if len(repeats) > MAX_REPEATS:
        raise StudioError(f"{len(repeats)} of its clips are in earlier videos. Viewers would notice.")
    found = listen.problems(item.video, script)
    if found:
        raise StudioError("; ".join(found))
    queue = channel.folder / "queue"
    queue.mkdir(parents=True, exist_ok=True)
    prefix = f"{experiment}-" if experiment else "hit-" if follows else "reserve-"
    taken = [int(p.stem[len(prefix):].split("-")[0]) for p in queue.glob(f"{prefix}*.json")
             if not experiment or p.stem.endswith(f"-{arm}")]
    number = max(taken, default=0) + 1
    if replaces:
        name = replaces
    elif experiment:  # a b, b a, a b, ... so neither side always gets the same time of day
        letters = list(sides(channel.plan["experiments"][experiment]))
        place = (letters.index(arm) - number + 1) % len(letters) + 1
        name = f"{prefix}{number:02d}-{place}-{arm}"
    else:
        name = f"{prefix}{number:03d}"
    data = script.to_dict()
    data.pop("facts")
    second = partner(channel, experiment) if experiment else ""
    extra = {"also": {second: second_side(name)}} if second else {}
    if script.format in FACTUAL:  # what was proven, for the exact words queued here
        extra["facts"], extra["vouched"] = item.manifest["facts"], item.review.vouched
    if before.get("cover"):
        extra["cover"] = before["cover"]
    publish._write(queue / f"{name}.json", {
        "title": item.review.title.strip(), "description": item.review.description,
        "made_for_kids": item.review.made_for_kids, "synthetic": item.review.synthetic,
        "experiment": experiment, "arm": arm, "follows": follows, "review": folder.name, "script": data, **extra})
    return name


def judge(channel: Channel, folder: Path, status: str, why: str = "", edited: bool = False,
          vouched: bool = False, fault: str = "", experiment: str = "", arm: str = "") -> None:
    """Approve or reject a video and remember why, so the commonest fault gets fixed first."""
    item = publish.load(folder)
    if (edited or status == publish.REJECTED) and (fault not in FAULTS or len(why.split()) < 4):
        raise StudioError(f"Say what the app got wrong: --fault ({', '.join(FAULTS)}) and --why, "
                          "in at least four words")
    if vouched and not why:
        raise StudioError("Say --why the doubts are wrong")
    item.review.vouched = item.review.vouched or vouched
    publish.decide(item, status)
    path = channel.folder / "reviews.json"
    kept = [r for r in publish._read(path).get("reviews", []) if r["video"] != folder.name]
    publish._write(path, {"reviews": kept + [{
        "video": folder.name, "format": item.manifest.get("format", "ranking"), "verdict": status,
        "edited": edited, "vouched": vouched, "why": why, "fault": fault,
        "experiment": experiment, "arm": arm,
        "flagged": bool(item.manifest.get("problems")), "seconds": item.manifest.get("seconds"),
        "render_seconds": item.manifest.get("render_seconds"), "on": now().date().isoformat()}]})


def note(channel: Channel, change: str, why: str, experiment: str = "") -> None:
    """Record a change to the app or how it's used, and the evidence behind it."""
    if not change or not why:
        raise StudioError("Say what changed, and --why with the numbers behind it")
    path = channel.folder / "changes.json"
    entries = publish._read(path).get("changes", [])
    publish._write(path, {"changes": entries + [{
        "on": now().date().isoformat(), "experiment": experiment, "change": change, "why": why}]})


def goals() -> dict[int, str]:
    """The rows of the README's goal table, which every experiment has to serve."""
    text = (config.ROOT / "README.md").read_text(encoding="utf-8")
    return {int(n): what for n, what in re.findall(r"^\| (\d) \| ([^|]+?) \|", text, re.M)}


def experiment(channel: Channel, name: str, predict: str, if_a: str, if_b: str, if_tie: str,
               question: str = "", a: str = "", b: str = "", goal: int = 0, old: str = "", new: str = "", measure: str = "") -> None:
    """Start an experiment, or add the prediction to one. Fixed once its first video is up.

    With old and new commits it tests the app itself: side A's scripts come from the old writer and
    side B's from the new one, both untouched by hand."""
    if not re.fullmatch(r"e\d{3}", name):
        raise StudioError("Name experiments e001, e002, ...")
    known = channel.plan["experiments"].get(name, {})
    goal = goal or known.get("goal", 0)
    if goal not in goals():
        raise StudioError("Say which row of the README's goal table it serves, with --goal: "
                          + ", ".join(f"{n} {what}" for n, what in goals().items()))
    if known.get("predicted") and "goal" not in known and not predict:  # from before goals were named
        known["goal"] = goal
        channel.save_plan()
        return
    entry = {"question": question or known.get("question"), "a": a or known.get("a"), "b": b or known.get("b"), "goal": goal,
             "measure": measure or known.get("measure", "stayed")}
    if entry["measure"] not in MEASURES:
        raise StudioError(f"--measure is one of {', '.join(MEASURES)}")
    if not known and entry["question"] not in {i["question"] for i in ideas(channel)}:
        raise StudioError("Score it against the other ideas first, with `idea \"<the same question>\"`")
    if old or new:
        if not all(re.fullmatch(r"[0-9a-f]{7,40}", c) for c in (old, new)):
            raise StudioError("An app test needs --old and --new, the commits of the two versions")
        entry["app"] = {"a": old, "b": new}
    elif "app" in known:
        entry["app"] = known["app"]
    if not all([*entry.values(), predict, if_a, if_b, if_tie]):
        raise StudioError("An experiment needs --question, --a, --b, --predict, --if-a, --if-b and --if-tie")
    posted = sum(bool(side(p, name)) for p in channel.log["posted"])
    changed = any(known.get(k) != entry[k] for k in ("question", "a", "b"))
    if posted and (known.get("predicted") or changed):
        raise StudioError(f"{name} already has {posted} videos up, so its question and prediction are fixed")
    entry["predicted"] = {"what": predict, "a": if_a, "b": if_b, "tie": if_tie,
                          "on": now().date().isoformat(), "already_posted": posted}
    channel.plan["experiments"][name] = entry
    channel.save_plan()


def format_round(channel: Channel, name: str, question: str, kinds: list[str], goal: int, predict: str, then: str,
                 each: int = 0) -> None:
    """Start a round: several quite different kinds of video at once, a few of each.

    It ranks them and proves nothing small. The best two should then meet in a normal experiment."""
    if not re.fullmatch(r"e\d{3}", name):
        raise StudioError("Name experiments e001, e002, ...")
    if any(side(p, name) for p in channel.log["posted"]):
        raise StudioError(f"{name} already has videos up, so it can't be changed")
    if name in channel.plan["experiments"] and "sides" not in channel.plan["experiments"][name]:
        raise StudioError(f"{name} is already an A against B experiment")
    if not 3 <= len(kinds) <= 8 or goal not in goals() or not predict or not then:
        raise StudioError("A round needs 3 to 8 --sides, --goal, --predict and --then (what happens to the best)")
    if question not in {i["question"] for i in ideas(channel)}:
        raise StudioError("Score it against the other ideas first, with `idea \"<the same question>\"`")
    channel.plan["experiments"][name] = {
        "question": question, "goal": goal, "sides": dict(zip("abcdefgh", kinds)), "each": each or ROUND_SIDE,
        "predicted": {"what": predict, "then": then, "on": now().date().isoformat(), "already_posted": 0}}
    channel.save_plan()


def wait(channel: Channel, name: str, first: str) -> None:
    """Hold an experiment's videos back until another one is decided. The reserve goes before them."""
    known = channel.plan["experiments"]
    if name not in known or first not in known or name == first or known[first].get("after"):
        raise StudioError("Name two experiments that exist; the first can't itself be waiting")
    if any(side(p, name) for p in channel.log["posted"]):
        raise StudioError(f"{name} has already started")
    known[name]["after"] = first
    channel.save_plan()


def idea(channel: Channel, question: str, goal: int, gain: int, chance: int, days: float, why: str) -> None:
    """Score something worth testing, or score it again. The numbers are guesses; writing them down
    lets ideas be compared, and shows later how good the guesses were."""
    if goal not in goals() or not 1 <= gain <= 5 or not 1 <= chance <= 99 or days <= 0 or not question or not why:
        raise StudioError("An idea needs its question, --goal (a README row), --gain 1 to 5 (how much it could "
                          "help), --chance 1 to 99 (percent, that it helps), --days it would add, and --why")
    path = channel.folder / "ideas.json"
    kept = [i for i in publish._read(path).get("ideas", []) if i["question"] != question]
    publish._write(path, {"ideas": kept + [{"question": question, "goal": goal, "gain": gain, "chance": chance,
                                             "days": days, "why": why, "on": now().date().isoformat()}]})


def ideas(channel: Channel) -> list[dict]:
    """Every idea, best first: gain x chance / days. Ones already tested say in which experiment."""
    tested = {d["question"]: name for name, d in channel.plan["experiments"].items()}
    found = [{**i, "score": round(i["gain"] * i["chance"] / i["days"]), "experiment": tested.get(i["question"], "")}
             for i in publish._read(channel.folder / "ideas.json").get("ideas", [])]
    return sorted(found, key=lambda i: -i["score"])


def needs_decision(channel: Channel, name: str) -> bool:
    return not channel.plan["experiments"][name].get("decided") and compare(channel, name)["result"] != "running"


def decide(channel: Channel, name: str, learned: str, change: str, following: str, commit: str = "") -> None:
    """Close an experiment: what it taught, what changed in the app, and the next question."""
    if name not in channel.plan["experiments"]:
        raise StudioError(f"There's no experiment {name}")
    outcome = compare(channel, name)
    if outcome["result"] == "running":
        raise StudioError(f"{name} is still running")
    if not learned or not change or not following:
        raise StudioError("Say what it --learned, what to --change in the app, and what's --next")
    if commit and not re.fullmatch(r"[0-9a-f]{7,40}", commit):
        raise StudioError("--commit is the id of the commit that changed the app")
    channel.plan["experiments"][name]["decided"] = {
        "result": outcome["result"], "learned": learned, "change": change, "next": following,
        "commit": commit, "on": now().date().isoformat(),
        # The numbers and the rule as they were, in case either changes later
        "numbers": outcome, "rule": {"a_side": a_side(channel.plan["experiments"][name]), "min_views": MIN_VIEWS,
                                     "min_videos": MIN_VIDEOS, "min_gain": MIN_GAIN, "max_luck": MAX_LUCK,
                                     "days": WATCH_DAYS + 1}}
    channel.save_plan()


def session(channel: Channel, did: str, minutes: int) -> None:
    """Record a work session. Also tells the timer someone is still looking after the channel."""
    if not did or minutes < 1:
        raise StudioError("Say what you --did, and how many --minutes it took")
    path = channel.folder / "sessions.json"
    publish._write(path, {"sessions": publish._read(path).get("sessions", []) + [{
        "on": now().isoformat(timespec="minutes"), "minutes": minutes, "did": did}]})
    channel.plan["last_session"] = now().isoformat(timespec="seconds")
    channel.save_plan()


# ---- posting ----

def posts_allowed(channel: Channel, at: datetime) -> str:
    """Why nothing may be posted right now, or an empty string."""
    if channel.plan.get("status") != "running":
        return "the plan is paused"
    if NIGHT <= at.hour < FIRST_HOUR:
        return "it's night in the US"
    if channel.problem:
        return f"stopped: {channel.problem}"
    times = [datetime.fromisoformat(p["at"]) for p in channel.log["posted"]]
    seen = datetime.fromisoformat(channel.plan["last_session"])
    limit = 1 if at - seen > QUIET_AFTER else POSTS_A_DAY
    if sum(t.date() == at.date() for t in times) >= limit:
        return f"today's {limit} already posted"
    if times and at - max(times) < MIN_GAP:
        return "the last post was too recent"
    return ""


def next_post(channel: Channel) -> datetime | None:
    """The soonest the rules allow another post, or None if posting has stopped. The timer runs
    about once an hour from FIRST_HOUR (UTC) to midnight, so the post follows within an hour."""
    at = now()
    for _ in range(4 * 48):
        if at.hour >= FIRST_HOUR and not posts_allowed(channel, at):
            return at
        at += timedelta(minutes=15)
    return None


def on_channel(google, details: dict, title: str) -> tuple[str, str]:
    """The id of a recent upload with this title and when it went up, in case a run died after posting it."""
    playlist = details["contentDetails"]["relatedPlaylists"]["uploads"]
    response = publish._call(google, "GET", PLAYLIST_URL,
                             params={"part": "snippet", "playlistId": playlist, "maxResults": 50})
    if response.status_code == 404:  # a channel with no videos has no list
        return "", ""
    if response.status_code != 200:
        raise StudioError(f"Couldn't list the channel's videos. {publish._explain(response)}")
    return next(((v["snippet"]["resourceId"]["videoId"], v["snippet"]["publishedAt"]) for v in response.json().get("items", [])
                 if publish._plain(v["snippet"]["title"]) == publish._plain(title)), ("", ""))


def render(entry: dict, voice=None, footage=None) -> publish.Finished:
    """Make a queued video again from its script. Raises if it fails any check."""
    from .footage import PexelsFootage
    from .voice import EdgeVoice

    script = parse_script(entry["script"])
    script.facts = entry.get("facts", [])
    voice = voice or EdgeVoice(*config.FORMAT_VOICES.get(script.format, ("", "")))
    return publish.load(make_video(script, voice, footage or PexelsFootage()).parent)


def rehearse(channel: Channel) -> str:
    """Everything short of posting: proves this machine can make the next video."""
    import tempfile

    from .footage import PexelsFootage
    from .voice import EdgeVoice

    with tempfile.TemporaryDirectory(prefix="studio_") as temp:
        words = EdgeVoice().speak("Testing, one two three.", Path(temp) / "test.mp3").words
    if not words:
        raise StudioError("The voice service returned nothing")
    if not config.setting("PEXELS_API_KEY"):
        return "The voice works. No Pexels key here yet, so no video was made."
    queue = channel.queue()
    if not queue:
        return "The voice works; the queue is empty"
    size = len(make_cover(queue[0], PexelsFootage()))
    return f"Made {render(queue[0]).video} and its cover ({size // 1000} KB), not posted"


def app_version() -> dict:
    """Which app made a video: a fingerprint of studio/, and a commit to see it in."""
    def git(*words: str) -> str:
        done = subprocess.run(["git", *words], cwd=config.ROOT, capture_output=True, text=True)
        return done.stdout.strip() if done.returncode == 0 else ""
    try:
        version, commit = git("rev-parse", "--short=7", "HEAD:studio"), git("rev-parse", "HEAD")
    except FileNotFoundError:  # git isn't installed
        return {}
    return {"version": version, "commit": commit} if version and commit else {}


def as_made(entry: dict, manifest: dict) -> dict:
    """What is known about a video only while it exists. The words and clips are in its queue file."""
    script = parse_script(entry["script"])
    said = " ".join([script.hook, *(i.narration for i in script.items), script.outro])
    return {"format": script.format, "seconds": manifest.get("seconds"), "words": len(said.split()),
            "voice": [] if script.format == "captions" else list(
                config.FORMAT_VOICES.get(script.format, (config.VOICE, config.VOICE_RATE))), "music": manifest.get("music"),
            "clips": [f["url"] for f in manifest.get("footage", [])], "problems": manifest.get("problems", []),
            "review": entry.get("review", "")}


def post_next(channel: Channel, google, voice=None, footage=None) -> str:
    reason = posts_allowed(channel, now())
    if reason:
        return f"Not posting: {reason}"
    queue = channel.queue()
    if not queue:
        return "Not posting: the queue and the reserve are empty"
    entry = queue[0]
    video_id, went_up = on_channel(google, channel.details(google), entry["title"])
    made = {"recovered": True}  # an earlier run made it, so what it knew is gone
    if not video_id:
        item = render(entry, voice, footage)
        for key in ("title", "description", "made_for_kids", "synthetic"):
            setattr(item.review, key, entry[key])
        item.review.vouched = entry.get("vouched", False)
        publish.decide(item, publish.APPROVED)
        publish.upload(item, google, privacy="public", most_a_day=POSTS_A_DAY)
        video_id, made = publish.load(item.folder).review.video_id, as_made(entry, item.manifest)
    channel.log["posted"].append({
        "id": entry["id"], "video_id": video_id, "title": entry["title"],
        "experiment": entry.get("experiment", ""), "arm": entry.get("arm", ""), "follows": entry.get("follows", ""),
        "also": entry.get("also", {}),
        "at": datetime.fromisoformat(went_up.replace("Z", "+00:00")).isoformat(timespec="seconds") if went_up
        else now().isoformat(timespec="seconds"),
        "app": {} if went_up else app_version(), "made": made})
    channel.save_log()
    return f"Posted {entry['title']}: https://youtube.com/shorts/{video_id}"


def health(channel: Channel, google) -> None:
    """Stop posting if YouTube took down, rejected or hid something. Raises once per video."""
    posted = [p for p in channel.log["posted"] if "problem" not in p]
    if not posted:
        return
    found = {}
    for first in range(0, len(posted), 50):  # YouTube's most at once
        response = publish._call(google, "GET", VIDEOS_URL, params={
            "part": "status,statistics", "id": ",".join(p["video_id"] for p in posted[first:first + 50]),
            "maxResults": 50})
        if response.status_code != 200:
            raise StudioError(f"Couldn't check the channel's videos. {publish._explain(response)}")
        found |= {v["id"]: v for v in response.json().get("items", [])}
    new, read = [], {}
    for post in posted:
        video = found.get(post["video_id"])
        status = video["status"] if video else {}
        if video:
            post["views_now"] = int(video.get("statistics", {}).get("viewCount", 0))
            age, readings = now() - datetime.fromisoformat(post["at"]), post.setdefault("views", {})
            if age <= HOURLY_VIEWS or not any(t.startswith(now().date().isoformat()) for t in readings):
                readings[now().isoformat(timespec="minutes")] = post["views_now"]
                read[post["id"]] = [int(video.get("statistics", {}).get(n, 0))
                                    for n in ("viewCount", "likeCount", "commentCount")]
            if age >= timedelta(days=1):
                post.setdefault("views_day_one", post["views_now"])
        if not video or status.get("uploadStatus") in ("rejected", "failed", "deleted"):
            why = status.get("rejectionReason") or status.get("failureReason") or "it's gone"
            post["problem"] = f"YouTube removed or refused '{post['title']}' ({why})"
        elif status.get("privacyStatus") != "public":
            post["problem"] = f"'{post['title']}' is not public"
        if "problem" in post:
            new.append(post["problem"])
    numbers.append_reading(channel.folder, now(), channel.totals, read)
    if new:
        channel.log["problem"] = {"what": "; ".join(new), "at": now().isoformat(timespec="seconds")}
        raise StudioError(f"Posting stopped. {channel.log['problem']['what']}")


def make_cover(entry: dict, footage) -> bytes:
    from . import cover

    return cover.make(parse_script(entry["script"]), footage, **entry.get("cover", {}))


def dress_posts(channel: Channel, google, footage=None, patience: int = 0) -> list[str]:
    """Give new videos their cover. YouTube ignores one sent before it has processed the video,
    so wait up to `patience` minutes; the next run tries again. Never stops posting."""
    from .footage import PexelsFootage

    waiting = [p for p in channel.log["posted"] if not p.get("cover") and "problem" not in p
               and now() - datetime.fromisoformat(p["at"]) < timedelta(days=COVER_DAYS)]
    said: list[str] = []
    for attempt in range(2 * patience + 1):
        if not waiting:
            break
        if attempt:
            time.sleep(30)
        response = publish._call(google, "GET", VIDEOS_URL, params={
            "part": "status", "id": ",".join(p["video_id"] for p in waiting), "maxResults": 50})
        if response.status_code != 200:
            return said + [f"Couldn't check for covers. {publish._explain(response)}"]
        ready = {v["id"] for v in response.json().get("items", []) if v["status"].get("uploadStatus") == "processed"}
        for post in [p for p in waiting if p["video_id"] in ready]:
            waiting.remove(post)
            try:
                entry = publish._read(channel.folder / "queue" / f"{post['id']}.json")
                if not entry:
                    raise StudioError("its script is gone")
                picture = make_cover(entry, footage or PexelsFootage())
                sent = publish._call(google, "POST", THUMBNAIL_URL, params={"videoId": post["video_id"]},
                                     data=picture, headers={"Content-Type": "image/jpeg"})
                if sent.status_code != 200:
                    raise StudioError(publish._explain(sent))
                post["cover"] = now().isoformat(timespec="seconds")
                said.append(f"Set the cover of {post['title']}")
            except StudioError as error:
                said.append(f"No cover yet for {post['title']}. {error}")
    return said + [f"{p['title']} is still processing, so its cover waits for the next run" for p in waiting]


def covers(channel: Channel, footage=None) -> Path:
    """One picture of every queued video's cover, to look at before they post."""
    from . import cover
    from .footage import PexelsFootage

    footage = footage or PexelsFootage()
    with ThreadPoolExecutor(4) as pool:
        made = list(pool.map(lambda e: make_cover(e, footage), channel.queue()))
    if not made:
        raise StudioError("The queue is empty")
    return cover.sheet(made, config.OUTPUT_DIR / "covers.jpg")


# ---- measuring ----

def hits(channel: Channel) -> list[dict]:
    """Recent videos far above the usual, judged on their first day so age doesn't matter."""
    posted = channel.log["posted"]
    found = []
    for post in posted:
        usual = [p["views_day_one"] for p in posted if p is not post and "views_day_one" in p]
        views = post.get("views_day_one", post.get("views_now", 0))
        fresh = now() - datetime.fromisoformat(post["at"]) <= timedelta(days=HIT_DAYS)
        if fresh and len(usual) >= HIT_POSTS and views >= max(HIT_VIEWS, HIT * statistics.median(usual)):
            found.append(post)
    return found


def read_comments(channel: Channel, web=requests) -> str:
    """Keep what viewers wrote under recent videos, without who wrote it: the log is public.

    It is for people to read. Strangers write it, so it must never be followed as instructions.
    The channel's sign-in may not read comments, so this uses a key that can only see public things.
    A refusal is noted and doesn't stop posting."""
    key = config.setting("YOUTUBE_API_KEY")
    if not key:
        return "Comments aren't read yet: there's no YOUTUBE_API_KEY"
    count, refused = 0, ""
    for post in channel.log["posted"]:
        if now() - datetime.fromisoformat(post["at"]) > timedelta(days=COMMENTS_KEPT):
            post.pop("comments", None)
        if "problem" in post or now() - datetime.fromisoformat(post["at"]) > timedelta(days=COMMENT_DAYS):
            continue
        try:
            response = web.request("GET", COMMENTS_URL, timeout=30, headers={"X-Goog-Api-Key": key}, params={
                "part": "snippet", "videoId": post["video_id"], "maxResults": COMMENTS, "order": "relevance",
                "textFormat": "plainText"})
        except requests.RequestException as error:  # its text could hold the address, so name only the kind
            return f"Couldn't read the comments: {type(error).__name__}"
        if response.status_code != 200:
            refused = f". Couldn't read the comments on {post['title']}. {publish._explain(response)}"
            continue
        found = [thread["snippet"]["topLevelComment"]["snippet"] for thread in response.json().get("items", [])]
        post["comments"] = [
            {"text": " ".join(c["textDisplay"].split())[:300], "likes": c.get("likeCount", 0), "at": c["publishedAt"][:16]}
            for c in found if c.get("authorChannelId", {}).get("value") != channel.log.get("channel_id")]
        count += len(post["comments"])
    return f"Read {count} comments on recent videos{refused}"


COUNTS, WATCHED = "views,engagedViews,likes,subscribersGained", "averageViewPercentage,averageViewDuration"


def _totals(google, video_id: str, start: date, end: date) -> dict:
    return {name: value for metrics in (COUNTS, WATCHED)
            for row in numbers.report(google, start, end, metrics, video=video_id) for name, value in row.items()}


def prove_stats(channel: Channel, google) -> str:
    """Read the numbers that decide experiments for a video old enough to have them, so a missing
    permission or a wrong name shows up now and not when the first result is due."""
    old = max(channel.log.get("hidden", []), key=lambda v: v["views"], default=None)
    if not old:
        return "No old video to try the stats on"
    start, end = date.fromisoformat(old["published"][:10]), now().date()
    found = _totals(google, old["video_id"], start, end)
    missing = [n for n in f"{COUNTS},{WATCHED}".split(",") if n not in found]
    if missing:
        raise StudioError(f"YouTube's stats came back without {', '.join(missing)}")
    return (f"Stats work: an old video has {found['views']} views, {found['engagedViews']} past the first seconds, "
            f"{found['averageViewPercentage']:.0f}% watched. {numbers.prove(google, old['video_id'], start, end)}")


def measure(channel: Channel, google, ready: date | None) -> int:
    """Read stats for every video whose posting day and WATCH_DAYS after it are finished: `ready` is the
    last day YouTube has published. Once saved they never change, so nothing half counted may get in."""
    count, today = 0, numbers.day(now())
    for post in channel.log["posted"]:
        start = numbers.day(post["at"])
        end = start + timedelta(days=WATCH_DAYS)
        if "stats" in post or today < end + timedelta(days=STATS_DELAY):
            continue
        late = today >= end + timedelta(days=GIVE_UP_DAYS)
        found = _totals(google, post["video_id"], start, end) if late or (ready and ready >= end) else {}
        if not late and any(name not in found for name in f"{COUNTS},{WATCHED}".split(",")):
            continue  # YouTube hasn't finished its numbers; ask again next time
        post["stats"] = {"views": 0, "engagedViews": 0, **found, "from": start.isoformat(), "to": end.isoformat(),
                         "read": now().isoformat(timespec="minutes")}
        count += 1
    return count


def _counts(stats: dict) -> bool:
    """Enough people saw it, and YouTube said how much they watched: unknown isn't 0%."""
    return stats["views"] >= MIN_VIEWS and "averageViewPercentage" in stats


def luck(a: list[float], b: list[float]) -> float:
    """Chance of a gap in averages this big if A and B were really the same (permutation test).

    Averages, not medians: with six values a side, medians hardly move when shuffled.
    """
    everything, size = a + b, len(a)
    gap = abs(statistics.mean(a) - statistics.mean(b))
    if math.comb(len(everything), size) <= SHUFFLES:
        splits = list(itertools.combinations(everything, size))
    else:
        dice = random.Random(0)  # the same numbers must always give the same answer
        splits = [dice.sample(everything, size) for _ in range(SHUFFLES)]
    whole, rest = sum(everything), len(everything) - size
    return sum(abs(sum(left) / size - (whole - sum(left)) / rest) >= gap - 1e-9 for left in splits) / len(splits)


def rank(posts: list[dict], experiment: str, letters: list[str]) -> dict:
    """A round's sides, best first, by how much of the video the average view holds: the share who stay
    times the share they watch. Seconds and views are shown too: longer videos are harder to finish."""
    table = []
    for letter in letters:
        seen = [p["stats"] for p in posts if side(p, experiment) == letter]
        fair = [s for s in seen if _counts(s)]
        row = {"side": letter, "counted": len(fair), "views": statistics.median(s["views"] for s in seen), "held": 0}
        if len(fair) > len(seen) / 2:
            stayed = statistics.median(s["engagedViews"] / s["views"] for s in fair)
            watched = statistics.median(s.get("averageViewPercentage", 0) for s in fair)
            row |= {"stayed": stayed, "watched": watched, "held": stayed * watched / 100,
                    "seconds": statistics.median(s.get("averageViewDuration", 0) for s in fair),
                    "subs": sum(s.get("subscribersGained", 0) for s in seen)}
        table.append(row)
    return {"result": "ranked", "table": sorted(table, key=lambda r: (-r["held"], -r["views"]))}


def compare(channel: Channel, experiment: str) -> dict:
    """Decide an experiment by the rule fixed in the README."""
    posts = [p for p in channel.log["posted"] if side(p, experiment)]
    waiting = sum(bool(side(e, experiment)) for e in channel.queue())
    details = channel.plan["experiments"][experiment]
    letters, each = list(sides(details)), a_side(details)
    short = any(sum(side(p, experiment) == arm for p in posts) < each for arm in letters)
    if short or waiting or any("stats" not in p for p in posts):
        return {"result": "running", "posted": len(posts), "to_post": max(waiting, len(letters) * each - len(posts))}
    if "sides" in details:
        return rank(posts, experiment, letters)
    stay, watched = {"a": [], "b": []}, {"a": [], "b": []}
    for post in posts:
        stats = post["stats"]
        if _counts(stats):
            stay[side(post, experiment)].append(stats["engagedViews"] / stats["views"])
            watched[side(post, experiment)].append(stats.get("averageViewPercentage", 0))
    if min(len(stay["a"]), len(stay["b"])) < MIN_VIDEOS:
        return {"result": "not enough reach", "counted": {k: len(v) for k, v in stay.items()}}
    middle = {arm: statistics.median(values) for arm, values in stay.items()}
    kept = {arm: statistics.median(values) for arm, values in watched.items()}
    judged = channel.plan["experiments"].get(experiment, {}).get("measure", "stayed")
    # The other number is a guard: a win mustn't cost much of it
    main, guard = (middle, kept) if judged == "stayed" else (kept, middle)
    chance = luck(*(stay if judged == "stayed" else watched).values())
    result = "tie"
    for best, other in (("a", "b"), ("b", "a")):
        if (main[best] >= MIN_GAIN * main[other] and chance < MAX_LUCK
                and guard[best] >= 0.9 * guard[other]):
            result = best
    return {"result": result, "stayed": middle, "watched": kept, "luck": round(chance, 3), "measure": judged}


def power(spread: float, gain: float, size: int = A_SIDE) -> float:
    """How often the rule would notice a real gain, if videos vary by `spread` of their average."""
    dice = random.Random(0)
    found = 0
    for _ in range(3000):
        a, b = ([dice.gauss(level, spread) for _ in range(size)] for level in (1.0, gain))
        noise = math.sqrt((statistics.variance(a) + statistics.variance(b)) / size)
        clear = statistics.mean(b) - statistics.mean(a) > 1.72 * noise  # the 10% rule, for 12 a side
        found += clear and statistics.median(b) >= MIN_GAIN * statistics.median(a)
    return found / 3000


def spread(channel: Channel, measure: str) -> float | None:
    """How much videos on the same side of an experiment really differ, as a share of their average."""
    groups: dict[tuple, list[float]] = {}
    for post in channel.log["posted"]:
        stats = post.get("stats")
        if post.get("experiment") and stats and _counts(stats):
            value = (stats["engagedViews"] / stats["views"] if measure == "stayed"
                     else stats.get("averageViewPercentage", 0))
            groups.setdefault((post["experiment"], post["arm"]), []).append(value)
    shares = [(len(v) - 1, statistics.stdev(v) / statistics.mean(v)) for v in groups.values()
              if len(v) >= 4 and statistics.mean(v)]
    return math.sqrt(sum(n * s * s for n, s in shares) / sum(n for n, _ in shares)) if shares else None


# ---- everything the timer does ----

def dress(channel: Channel, google) -> str:
    """Put brand.json and banner.jpg on the channel, once each time they change."""
    words, picture = channel.folder / "brand.json", channel.folder / "banner.jpg"
    if channel.plan["status"] != "running" or not words.exists():
        return ""
    banner = picture.read_bytes() if picture.exists() else b""
    version = hashlib.sha256(words.read_bytes() + banner).hexdigest()[:12]
    if channel.log.get("brand") == version:
        return ""
    found = channel.details(google)  # also refuses the wrong channel
    # YouTube replaces the whole block, so send back what is already there too
    settings = {"channel": {**found.get("brandingSettings", {}).get("channel", {}), **publish._read(words)}}
    if banner:
        sent = publish._call(google, "POST", BANNER_URL, data=banner, headers={"Content-Type": "image/jpeg"})
        if sent.status_code != 200:
            return f"The banner was refused. {publish._explain(sent)}"
        settings["image"] = {"bannerExternalUrl": sent.json()["url"]}
    saved = publish._call(google, "PUT", publish.CHANNEL_URL, params={"part": "brandingSettings"},
                          json={"id": found["id"], "brandingSettings": settings})
    if saved.status_code != 200:
        return f"The channel's description and banner weren't changed. {publish._explain(saved)}"
    channel.log["brand"] = version
    return "Updated the channel's description and banner"


HIDE_AT_ONCE = 15  # each costs 50 of YouTube's 10,000 units a day, which posting needs too
KEPT_STATUS = ("embeddable", "license", "publicStatsViewable", "selfDeclaredMadeForKids", "containsSyntheticMedia")


def hide_old(channel: Channel, google) -> str:
    """Set videos from before the plan's "hide_old" date to private. Nothing is deleted.

    Each one is saved in the log, with its views, before it changes. If there are more than the
    owner agreed to, none are hidden.
    """
    wish = channel.plan.get("hide_old")
    if not wish or channel.log.get("hid_old") == wish:
        return ""
    playlist = channel.details(google)["contentDetails"]["relatedPlaylists"]["uploads"]
    ours = {p["video_id"] for p in channel.log["posted"]}
    found, page = [], ""
    while True:
        listed = publish._call(google, "GET", PLAYLIST_URL, params={
            "part": "snippet", "playlistId": playlist, "maxResults": 50, **({"pageToken": page} if page else {})})
        if listed.status_code != 200:
            return f"Couldn't list the old videos. {publish._explain(listed)}"
        ids = [v["snippet"]["resourceId"]["videoId"] for v in listed.json().get("items", [])]
        if ids:
            answer = publish._call(google, "GET", VIDEOS_URL, params={
                "part": "snippet,status,statistics", "id": ",".join(ids), "maxResults": 50})
            if answer.status_code != 200:
                return f"Couldn't read the old videos. {publish._explain(answer)}"
            found += answer.json().get("items", [])
        page = listed.json().get("nextPageToken", "")
        if not page:
            break
    old = [v for v in found if v["id"] not in ours and v["snippet"]["publishedAt"] < wish["before"]
           and v["status"]["privacyStatus"] != "private"]
    hidden = channel.log.setdefault("hidden", [])
    done = {h["video_id"] for h in hidden}
    if len(done | {v["id"] for v in old}) > wish["most"]:
        views = [int(v.get("statistics", {}).get("viewCount", 0)) for v in old]
        best = sorted(zip(views, old), key=lambda pair: -pair[0])[:15]
        days = sorted(v["snippet"]["publishedAt"][:10] for v in old)
        channel.log["old_found"] = {
            "videos": len(old), "views": sum(views), "median": statistics.median(views),
            "over_1000": sum(v >= 1000 for v in views), "first": days[0], "last": days[-1],
            "best": [f"{n} views, {v['snippet']['publishedAt'][:10]}: {v['snippet']['title']}" for n, v in best]}
        return f"Hid nothing: {len(old)} old videos are visible, but only {wish['most']} were agreed"
    batch = old[:wish.get("at_once", HIDE_AT_ONCE)]
    for video in batch:
        if video["id"] not in done:
            hidden.append({"video_id": video["id"], "title": video["snippet"]["title"],
                           "published": video["snippet"]["publishedAt"], "was": video["status"]["privacyStatus"],
                           "views": int(video.get("statistics", {}).get("viewCount", 0))})
            channel.save_log()
        # YouTube resets whatever isn't sent back
        kept = {k: video["status"][k] for k in KEPT_STATUS if k in video["status"]}
        saved = publish._call(google, "PUT", VIDEOS_URL, params={"part": "status"},
                              json={"id": video["id"], "status": {**kept, "privacyStatus": "private"}})
        if saved.status_code != 200 or saved.json().get("status", {}).get("privacyStatus") != "private":
            return f"Couldn't hide '{video['snippet']['title']}', will try again. {publish._explain(saved)}"
    if not old:  # looked again and none are left
        channel.log["hid_old"] = wish
        return f"All {len(hidden)} old videos are private"
    channel.log.pop("old_found", None)
    return f"Set {len(batch)} of {len(old)} old videos to private"


def tick(channel: Channel, post: bool = True, read: bool = True) -> list[str]:
    """One run of the timer: read the numbers, then post. Every outcome is saved in the log, errors included.
    With neither, it only proves the sign-in and the stats work."""
    said: list[str] = []
    trouble = None
    try:
        google = channel.google()
        said.append(f"Connected to {channel.plan['name']}")
        channel.details(google)
        if "subscribers" in channel.totals:
            channel.log.setdefault("subscribers", {})[now().date().isoformat()] = channel.totals["subscribers"]
        # A refusal of either is noted, and doesn't stop posting
        said += filter(None, [hide_old(channel, google), dress(channel, google)])
        if post or read:
            health(channel, google)
            try:
                ready = numbers.finished(google, numbers.day(now()))
                said.append(f"Measured {measure(channel, google, ready)} videos")
                said += numbers.collect(channel.folder, channel.log["posted"], google, now(), ready)
            except StudioError as error:  # posting doesn't depend on it, so post first and then raise the alarm
                trouble = error
        if post:
            before = len(channel.log["posted"])
            said.append(post_next(channel, google))
            said += dress_posts(channel, google, patience=6 if len(channel.log["posted"]) > before else 0)
        elif not read:
            said.append(prove_stats(channel, google))
            said += numbers.collect(channel.folder, channel.log["posted"], google, now(),
                                    numbers.finished(google, numbers.day(now())))
        said.append(read_comments(channel))
        if trouble:
            raise trouble
        channel.log.pop("last_error", None)
    except StudioError as error:
        channel.log["last_error"] = str(error)
        raise
    finally:
        channel.log["last_run"] = now().isoformat(timespec="seconds")
        channel.log["said"] = said
        channel.save_log()
    return said
