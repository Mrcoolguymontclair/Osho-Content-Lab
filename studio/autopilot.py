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
import statistics
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from . import config, publish
from .config import StudioError
from .pipeline import make_video
from .script import parse_script

log = logging.getLogger(__name__)
POSTS_A_DAY = 4
QUIET_AFTER = timedelta(days=3)   # no session for this long: stretch the reserve
MAX_REPEATS = 2                   # clips a new video may share with earlier ones
MAX_ALIKE = 3                     # queued or recent titles that may start with the same two words
HIT = 3                           # a hit has this many times the usual views
HIT_VIEWS, HIT_POSTS = 100, 5     # and at least these views, with this many videos to compare to
HIT_DAYS = 7                      # follow it up while people still care
HIT_SHARE = 4                     # one post in this many may be a follow-up
COVER_DAYS = 2                    # keep trying to set a cover for this long
MIN_GAP = timedelta(hours=1)       # GitHub runs the timer up to hours late, so runs can land close together
WATCH_DAYS = 2                    # stats cover the posting day and this many after it
STATS_DELAY = 3                   # days YouTube needs to finish its numbers
GIVE_UP_DAYS = 7                  # no numbers by then means nobody watched
MIN_VIEWS, MIN_VIDEOS = 50, 4
MIN_GAIN, MAX_LUCK = 1.10, 0.10
VIDEOS_URL = "https://www.googleapis.com/youtube/v3/videos"
PLAYLIST_URL = "https://www.googleapis.com/youtube/v3/playlistItems"
THUMBNAIL_URL = "https://www.googleapis.com/upload/youtube/v3/thumbnails/set"
BANNER_URL = "https://www.googleapis.com/upload/youtube/v3/channelBanners/insert"
REPORTS_URL = "https://youtubeanalytics.googleapis.com/v2/reports"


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
        return sorted(entries, key=lambda e: (0 if chase else 3) if e.get("follows") else 1 if e.get("experiment") else 2)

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
        return found


# ---- filling the queue ----

def _start_of(title: str) -> str:
    return " ".join(title.lower().split()[:2])


def add(channel: Channel, folder: Path, experiment: str = "", arm: str = "", follows: str = "") -> str:
    """Queue a finished video, as its script. It is rendered again just before posting."""
    from . import listen

    item = publish.load(folder)
    if item.review.status != publish.APPROVED:
        raise StudioError("Watch the video and approve it first")
    script = parse_script(item.script)
    if not all(i.clip_ids for i in script.items):
        raise StudioError("This script doesn't name its exact clips, so it could come out different")
    if script.format == "ranking":
        raise StudioError("Countdowns can't be queued yet: their fact check isn't carried along")
    if experiment and (experiment not in channel.plan["experiments"] or arm not in ("a", "b")):
        raise StudioError("Name an experiment from plan.json, and arm a or b")
    titles = [publish._plain(e["title"]) for e in channel.queue() + channel.log["posted"]]
    if publish._plain(item.review.title) in titles:
        raise StudioError(f"There's already a video called '{item.review.title}'")
    start = _start_of(item.review.title)
    alike = sum(_start_of(t) == start for t in [e["title"] for e in channel.queue()]
                + [p["title"] for p in channel.log["posted"][-20:]])
    if alike >= MAX_ALIKE and not follows:
        raise StudioError(f"{alike} titles already start with '{start}'. Give this one a different title.")
    if follows and follows not in {p["id"] for p in channel.log["posted"]}:
        raise StudioError(f"Nothing called {follows} has been posted")
    seen = {number for path in (channel.folder / "queue").glob("*.json")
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
    if experiment:  # a b, b a, a b, ... so neither side always gets the same time of day
        first = "a" if number % 2 else "b"
        name = f"{prefix}{number:02d}-{1 if arm == first else 2}-{arm}"
    else:
        name = f"{prefix}{number:03d}"
    data = script.to_dict()
    data.pop("facts")
    publish._write(queue / f"{name}.json", {
        "title": item.review.title.strip(), "description": item.review.description,
        "made_for_kids": item.review.made_for_kids, "synthetic": item.review.synthetic,
        "experiment": experiment, "arm": arm, "follows": follows, "script": data})
    return name


def judge(channel: Channel, folder: Path, status: str, why: str = "", edited: bool = False,
          vouched: bool = False) -> None:
    """Approve or reject a video and remember why, so the commonest fault gets fixed first."""
    item = publish.load(folder)
    if vouched and not why:
        raise StudioError("Say --why the doubts are wrong")
    item.review.vouched = item.review.vouched or vouched
    publish.decide(item, status)
    path = channel.folder / "reviews.json"
    kept = [r for r in publish._read(path).get("reviews", []) if r["video"] != folder.name]
    publish._write(path, {"reviews": kept + [{
        "video": folder.name, "format": item.manifest.get("format", "ranking"), "verdict": status,
        "edited": edited, "vouched": vouched, "why": why, "seconds": item.manifest.get("seconds"),
        "render_seconds": item.manifest.get("render_seconds"), "on": now().date().isoformat()}]})


def note(channel: Channel, change: str, why: str, experiment: str = "") -> None:
    """Record a change to the app or how it's used, and the evidence behind it."""
    if not change or not why:
        raise StudioError("Say what changed, and --why with the numbers behind it")
    path = channel.folder / "changes.json"
    entries = publish._read(path).get("changes", [])
    publish._write(path, {"changes": entries + [{
        "on": now().date().isoformat(), "experiment": experiment, "change": change, "why": why}]})


# ---- posting ----

def posts_allowed(channel: Channel, at: datetime) -> str:
    """Why nothing may be posted right now, or an empty string."""
    if channel.plan.get("status") != "running":
        return "the plan is paused"
    if channel.problem:
        return f"stopped: {channel.problem}"
    times = [datetime.fromisoformat(p["at"]) for p in channel.log["posted"]]
    seen = datetime.fromisoformat(channel.plan["last_session"])
    limit = 1 if at - seen > QUIET_AFTER else POSTS_A_DAY
    if sum(t.date() == at.date() for t in times) >= limit:
        return f"today's {limit} already posted"
    if times and at - max(times) < MIN_GAP:
        return "the last post was under an hour ago"
    return ""


def on_channel(google, details: dict, title: str) -> str:
    """The id of a recent upload with this title, in case a run died after posting it."""
    playlist = details["contentDetails"]["relatedPlaylists"]["uploads"]
    response = publish._call(google, "GET", PLAYLIST_URL,
                             params={"part": "snippet", "playlistId": playlist, "maxResults": 50})
    if response.status_code == 404:  # a channel with no videos has no list
        return ""
    if response.status_code != 200:
        raise StudioError(f"Couldn't list the channel's videos. {publish._explain(response)}")
    return next((v["snippet"]["resourceId"]["videoId"] for v in response.json().get("items", [])
                 if publish._plain(v["snippet"]["title"]) == publish._plain(title)), "")


def render(entry: dict, voice=None, footage=None) -> publish.Finished:
    """Make a queued video again from its script. Raises if it fails any check."""
    from .footage import PexelsFootage
    from .voice import EdgeVoice

    script = parse_script(entry["script"])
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


def post_next(channel: Channel, google, voice=None, footage=None) -> str:
    reason = posts_allowed(channel, now())
    if reason:
        return f"Not posting: {reason}"
    queue = channel.queue()
    if not queue:
        return "Not posting: the queue and the reserve are empty"
    entry = queue[0]
    video_id = on_channel(google, channel.details(google), entry["title"])
    if not video_id:
        item = render(entry, voice, footage)
        for key in ("title", "description", "made_for_kids", "synthetic"):
            setattr(item.review, key, entry[key])
        publish.decide(item, publish.APPROVED)
        publish.upload(item, google, privacy="public", most_a_day=POSTS_A_DAY)
        video_id = publish.load(item.folder).review.video_id
    channel.log["posted"].append({
        "id": entry["id"], "video_id": video_id, "title": entry["title"],
        "experiment": entry.get("experiment", ""), "arm": entry.get("arm", ""), "follows": entry.get("follows", ""),
        "at": now().isoformat(timespec="seconds")})
    channel.save_log()
    return f"Posted {entry['title']}: https://youtube.com/shorts/{video_id}"


def health(channel: Channel, google) -> None:
    """Stop posting if YouTube took down, rejected or hid something. Raises once per video."""
    posted = [p for p in channel.log["posted"] if "problem" not in p][-50:]
    if not posted:
        return
    response = publish._call(google, "GET", VIDEOS_URL, params={
        "part": "status,statistics", "id": ",".join(p["video_id"] for p in posted), "maxResults": 50})
    if response.status_code != 200:
        raise StudioError(f"Couldn't check the channel's videos. {publish._explain(response)}")
    new = []
    found = {v["id"]: v for v in response.json().get("items", [])}
    for post in posted:
        video = found.get(post["video_id"])
        status = video["status"] if video else {}
        if video:
            post["views_now"] = int(video.get("statistics", {}).get("viewCount", 0))
            if now() - datetime.fromisoformat(post["at"]) >= timedelta(days=1):
                post.setdefault("views_day_one", post["views_now"])
        if not video or status.get("uploadStatus") in ("rejected", "failed", "deleted"):
            why = status.get("rejectionReason") or status.get("failureReason") or "it's gone"
            post["problem"] = f"YouTube removed or refused '{post['title']}' ({why})"
        elif status.get("privacyStatus") != "public":
            post["problem"] = f"'{post['title']}' is not public"
        if "problem" in post:
            new.append(post["problem"])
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


def _report(google, video_id: str, start: date, end: date, metrics: str) -> dict:
    response = publish._call(google, "GET", REPORTS_URL, params={
        "ids": "channel==MINE", "startDate": start.isoformat(), "endDate": end.isoformat(),
        "metrics": metrics, "filters": f"video=={video_id}"})
    if response.status_code != 200:
        raise StudioError(f"Couldn't read the stats. {publish._explain(response)}")
    data = response.json()
    rows = data.get("rows") or []
    return dict(zip((h["name"] for h in data.get("columnHeaders", [])), rows[0])) if rows else {}


def measure(channel: Channel, google) -> int:
    """Read stats for every video whose window is complete. Returns how many."""
    count = 0
    for post in channel.log["posted"]:
        start = datetime.fromisoformat(post["at"]).date()
        end = start + timedelta(days=WATCH_DAYS)
        if "stats" in post or now().date() < end + timedelta(days=STATS_DELAY):
            continue
        late = now().date() >= end + timedelta(days=GIVE_UP_DAYS)
        counts = _report(google, post["video_id"], start, end, "views,engagedViews,likes,subscribersGained")
        if not counts and not late:
            continue  # YouTube hasn't finished its numbers; ask again next time
        watched = _report(google, post["video_id"], start, end, "averageViewPercentage,averageViewDuration")
        post["stats"] = {"views": 0, "engagedViews": 0, **counts, **watched}
        count += 1
    return count


def luck(a: list[float], b: list[float]) -> float:
    """Chance of a gap in averages this big if A and B were really the same (permutation test).

    Averages, not medians: with six values a side, medians hardly move when shuffled.
    """
    everything, size = a + b, len(a)
    gap = abs(statistics.mean(a) - statistics.mean(b))
    hits = total = 0
    for chosen in itertools.combinations(range(len(everything)), size):
        left = [everything[i] for i in chosen]
        right = [v for i, v in enumerate(everything) if i not in chosen]
        hits += abs(statistics.mean(left) - statistics.mean(right)) >= gap - 1e-9
        total += 1
    return hits / total


def compare(channel: Channel, experiment: str) -> dict:
    """Decide an experiment by the rule fixed in the README."""
    posts = [p for p in channel.log["posted"] if p["experiment"] == experiment]
    waiting = sum(e.get("experiment") == experiment for e in channel.queue())
    if not posts or waiting or any("stats" not in p for p in posts):
        return {"result": "running", "posted": len(posts), "to_post": waiting}
    stay, watched = {"a": [], "b": []}, {"a": [], "b": []}
    for post in posts:
        stats = post["stats"]
        if stats["views"] >= MIN_VIEWS:
            stay[post["arm"]].append(stats["engagedViews"] / stats["views"])
            watched[post["arm"]].append(stats.get("averageViewPercentage", 0))
    if min(len(stay["a"]), len(stay["b"])) < MIN_VIDEOS:
        return {"result": "not enough reach", "counted": {k: len(v) for k, v in stay.items()}}
    middle = {arm: statistics.median(values) for arm, values in stay.items()}
    kept = {arm: statistics.median(values) for arm, values in watched.items()}
    chance = luck(stay["a"], stay["b"])
    result = "tie"
    for best, other in (("a", "b"), ("b", "a")):
        if (middle[best] >= MIN_GAIN * middle[other] and chance < MAX_LUCK
                and kept[best] >= 0.9 * kept[other]):
            result = best
    return {"result": result, "stayed": middle, "watched": kept, "luck": round(chance, 3)}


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


def tick(channel: Channel, post: bool = True) -> list[str]:
    """One run of the timer. Every outcome is saved in the log, errors included."""
    said: list[str] = []
    try:
        google = channel.google()
        said.append(f"Connected to {channel.plan['name']}")
        # A refusal of either is noted, and doesn't stop posting
        said += filter(None, [hide_old(channel, google), dress(channel, google)])
        if post:
            health(channel, google)
            said.append(f"Measured {measure(channel, google)} videos")
            before = len(channel.log["posted"])
            said.append(post_next(channel, google))
            said += dress_posts(channel, google, patience=6 if len(channel.log["posted"]) > before else 0)
        channel.log.pop("last_error", None)
    except StudioError as error:
        channel.log["last_error"] = str(error)
        raise
    finally:
        channel.log["last_run"] = now().isoformat(timespec="seconds")
        channel.log["said"] = said
        channel.save_log()
    return said


def summary(channel: Channel) -> str:
    """The channel's state in plain words, for the weekly report."""
    week = now() - timedelta(days=7)
    posted = [p for p in channel.log["posted"] if datetime.fromisoformat(p["at"]) > week]
    queue = channel.queue()
    reserve = sum(not e.get("experiment") for e in queue)
    lines = [f"# {channel.plan['name']}", "",
             f"- Posted this week: {len(posted)} (all time {len(channel.log['posted'])})",
             f"- Views on this week's videos so far: {sum(p.get('views_now', 0) for p in posted)}",
             f"- Waiting to post: {len(queue) - reserve}, plus {reserve} in reserve",
             f"- Status: {channel.problem or channel.plan.get('status')}"]
    if channel.log.get("last_error"):
        lines.append(f"- Last error: {channel.log['last_error']}")
    reviews = publish._read(channel.folder / "reviews.json").get("reviews", [])
    if reviews:
        good = sum(r["verdict"] == publish.APPROVED and not r["edited"] for r in reviews)
        lines.append(f"- Videos good enough without edits: {good} of {len(reviews)}")
    for hit in hits(channel):
        made = sum(e.get("follows") == hit["id"] for e in channel.queue() + channel.log["posted"])
        lines.append(f"- **Hit:** {hit['title']} ({hit['id']}, {hit['views_now']} views), {made} of 3 follow-ups made")
    lines += ["", "## Experiments"]
    for name, details in channel.plan["experiments"].items():
        lines.append(f"- **{details['question']}** {json.dumps(compare(channel, name))}")
    lines += ["", "## This week's videos"]
    lines += [f"- [{p['title']}](https://youtube.com/shorts/{p['video_id']}): {p.get('views_now', 0)} views"
              for p in posted] or ["- none"]
    return "\n".join(lines) + "\n"


def _table(heads: list[str], rows: list[list]) -> list[str]:
    def line(cells):
        return "| " + " | ".join("" if c is None else str(c).replace("|", "/") for c in cells) + " |"
    return [line(heads), "|" + "---|" * len(heads), *map(line, rows), ""] if rows else ["None yet.", ""]


def _percent(value) -> str:
    return f"{value:.0%}"


def _result(outcome: dict) -> list[str]:
    if outcome["result"] == "running":
        return [f"Running: {outcome['posted']} posted, {outcome['to_post']} still to post."]
    if outcome["result"] == "not enough reach":
        counted = outcome["counted"]
        return [f"**Not enough reach.** Videos with {MIN_VIEWS}+ views: {counted['a']} of A, {counted['b']} of B. "
                f"{MIN_VIDEOS} of each are needed."]
    stay, kept = outcome["stayed"], outcome["watched"]
    verdict = "Tie" if outcome["result"] == "tie" else f"{outcome['result'].upper()} wins"
    return [f"**{verdict}.** Median share who stayed: A {_percent(stay['a'])}, B {_percent(stay['b'])}. "
            f"Median watched: A {kept['a']:.0f}%, B {kept['b']:.0f}%. "
            f"Chance of a gap this big by luck: {_percent(outcome['luck'])}. "
            f"To win: {MIN_GAIN - 1:.0%} better, under {MAX_LUCK:.0%} luck, and not clearly worse on watching."]


def logbook(channel: Channel) -> str:
    """The whole history with its numbers. Built from the data files, never edited by hand."""
    posted = channel.log["posted"]
    reviews = publish._read(channel.folder / "reviews.json").get("reviews", [])
    changes = publish._read(channel.folder / "changes.json").get("changes", [])
    queue = channel.queue()
    lines = [f"# {channel.plan['name']} log", "",
             "Built by `autopilot.py session` from the JSON files here. Don't edit it by hand.", "",
             "## Totals", ""]
    good = [r for r in reviews if r["verdict"] == publish.APPROVED]
    clean = [r for r in good if not r["edited"]]
    times = [r["render_seconds"] for r in reviews if r.get("render_seconds")]
    lines += _table(["Measure", "Number"], [
        ["Videos reviewed", len(reviews)],
        ["Approved", len(good)],
        ["Approved without edits", len(clean)],
        ["Rejected", len(reviews) - len(good)],
        ["Median render time", f"{statistics.median(times):.0f}s" if times else "not measured"],
        ["Waiting to post", sum(bool(e.get("experiment")) for e in queue)],
        ["In reserve", sum(not e.get("experiment") for e in queue)],
        ["Posted", len(posted)],
        ["Views so far", sum(p.get("views_now", 0) for p in posted)]])
    for name, details in channel.plan["experiments"].items():
        rows = []
        for post in (p for p in posted if p["experiment"] == name):
            stats = post.get("stats")
            stayed = _percent(stats["engagedViews"] / stats["views"]) if stats and stats["views"] else ""
            rows.append([post["at"][:16].replace("T", " "), post["arm"].upper(),
                         f"[{post['title']}](https://youtube.com/shorts/{post['video_id']})",
                         *([stats["views"], stayed, f"{stats.get('averageViewPercentage', 0):.0f}%",
                            stats.get("likes", 0), stats.get("subscribersGained", 0)]
                           if stats else ["waiting", "", "", "", ""])])
        lines += [f"## Experiment {name}: {details['question']}", "",
                  f"A: {details['a']}. B: {details['b']}.", "", *_result(compare(channel, name)), "",
                  *_table(["Posted (UTC)", "Arm", "Video", "Views", "Stayed", "Watched", "Likes", "Subs"], rows)]
    lines += ["## App changes and why", "",
              *_table(["Date", "Experiment", "Change", "Evidence"],
                      [[c["on"], c["experiment"], c["change"], c["why"]] for c in reversed(changes)]),
              "## Reviews", "",
              *_table(["Date", "Video", "Format", "Length", "Verdict", "Edited", "Notes"],
                      [[r["on"], r["video"][16:], r["format"], f"{r['seconds']:.0f}s" if r.get("seconds") else "",
                        r["verdict"], "yes" if r["edited"] else "no", r["why"]] for r in reversed(reviews)])]
    return "\n".join(lines)
