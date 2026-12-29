"""Everything YouTube will say about a channel's videos, kept for good in channels/<name>/numbers/.

- readings-2027-01.jsonl: one line per run, never changed. Views, likes and comments of each video and
  the channel's totals. YouTube doesn't keep these by the hour, so a reading missed is gone.
- videos/<post id>.json: day by day numbers, where people leave, where they came from, countries and
  whether they subscribe. Read again as the video ages, and each reading is kept.
- channel.json: who watches the channel, once a month. One video has too few viewers for YouTube to say.
- reach/<date>-<id>.csv: YouTube's own daily files on how often covers were shown and clicked.

Experiments are decided on post["stats"] in log.json. Nothing here changes a result, and a refusal is
noted and never stops posting.
"""
from __future__ import annotations

import json
import re
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from . import publish
from .config import StudioError

REPORTS_URL = "https://youtubeanalytics.googleapis.com/v2/reports"
JOBS_URL = "https://youtubereporting.googleapis.com/v1/jobs"
PACIFIC = ZoneInfo("America/Los_Angeles")   # YouTube's days start and end here
READS = (3, 14, 28, 90)                     # days of a video's life covered by each deep reading
AT_ONCE = 6                                 # deep readings in one run, each about 8 requests
WHO_DAYS = 90                               # days of viewers behind the monthly look at the channel
REACH = "channel_reach_basic_a1"

DAILY = ("views,engagedViews,likes,dislikes,comments,shares,subscribersGained,subscribersLost",
         "views,estimatedMinutesWatched,averageViewDuration,averageViewPercentage")
VIDEO = {  # name: (dimensions, metrics)
    "leaving": ("elapsedVideoTimeRatio", "audienceWatchRatio,relativeRetentionPerformance"),
    "sources": ("insightTrafficSourceType", "views,estimatedMinutesWatched"),
    "countries": ("country", "views,estimatedMinutesWatched,averageViewPercentage"),
    "subscribed": ("subscribedStatus", "views,estimatedMinutesWatched,averageViewPercentage"),
}
WHO = {
    "ages": ("ageGroup,gender", "viewerPercentage"),
    "devices": ("deviceType", "views,estimatedMinutesWatched"),
    "countries": ("country", "views,estimatedMinutesWatched"),
    "sources": ("insightTrafficSourceType", "views,estimatedMinutesWatched"),
}


def day(at: str | datetime) -> date:
    """The day YouTube counts a moment under."""
    return (datetime.fromisoformat(at) if isinstance(at, str) else at).astimezone(PACIFIC).date()


def report(google, start: date, end: date, metrics: str, dimensions: str = "", video: str = "") -> list[dict]:
    asked = {"ids": "channel==MINE", "startDate": start.isoformat(), "endDate": end.isoformat(), "metrics": metrics}
    if dimensions:
        asked["dimensions"] = dimensions
    if dimensions == "day":
        asked["sort"] = "day"
    if video:
        asked["filters"] = f"video=={video}"
    response = publish._call(google, "GET", REPORTS_URL, params=asked)
    if response.status_code != 200:
        raise StudioError(f"Couldn't read the stats. {publish._explain(response)}")
    data = response.json()
    names = [h["name"] for h in data.get("columnHeaders", [])]
    return [dict(zip(names, row)) for row in data.get("rows") or []]


def finished(google, today: date) -> date | None:
    """The last day YouTube has published. It leaves out days it is still counting."""
    rows = report(google, today - timedelta(days=14), today, "views,engagedViews", "day")
    return date.fromisoformat(max(r["day"] for r in rows)) if rows else None


def append_reading(folder: Path, at: datetime, channel: dict, videos: dict) -> None:
    path = folder / "numbers" / f"readings-{at:%Y-%m}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    line = {"at": at.isoformat(timespec="minutes"), "channel": channel, "videos": videos}
    with path.open("a", encoding="utf-8") as out:
        out.write(json.dumps(line, separators=(",", ":")) + "\n")


def _save(path: Path, data: dict) -> None:
    """One table row a line: small, and git shows what changed."""
    path.parent.mkdir(parents=True, exist_ok=True)
    text = re.sub(r"\{[^{}\[\]]*\}", lambda m: " ".join(m[0].split()), json.dumps(data, indent=1, ensure_ascii=False))
    partial = path.with_suffix(".part")
    partial.write_text(text + "\n", encoding="utf-8")
    partial.replace(path)


def deepen(folder: Path, posted: list[dict], google, at: datetime, ready: date | None) -> str:
    """Take every deep reading that is due and that YouTube has finished counting."""
    taken = 0
    for post in posted:
        start = day(post["at"])
        path = folder / "numbers" / "videos" / f"{post['id']}.json"
        kept = publish._read(path) or {"video_id": post["video_id"], "readings": {}}
        # Only the newest one due: the days before it are all in it
        due = [n for n in READS if ready and start + timedelta(days=n - 1) <= ready][-1:]
        if not due or str(due[0]) in kept["readings"] or taken == AT_ONCE:
            continue
        end = start + timedelta(days=due[0] - 1)
        rows: dict[str, dict] = {}
        for metrics in DAILY:
            for row in report(google, start, end, metrics, "day", post["video_id"]):
                rows.setdefault(row["day"], {}).update(row)
        found = {name: report(google, start, end, metrics, dimensions, post["video_id"])
                 for name, (dimensions, metrics) in VIDEO.items()}
        kept["readings"][str(due[0])] = {
            "read": at.isoformat(timespec="minutes"), "from": start.isoformat(), "to": end.isoformat(),
            "days": [rows[d] for d in sorted(rows)], **found}
        _save(path, kept)
        taken += 1
    return f"Took {taken} deep readings"


def leaving(folder: Path, post: dict) -> list[int]:
    """The share still watching at each hundredth of a video, from its newest deep reading. It can
    pass 100% early on, because Shorts loop."""
    readings = publish._read(folder / "numbers" / "videos" / f"{post['id']}.json").get("readings", {})
    rows = list(readings.values())[-1]["leaving"] if readings else []
    return [round(r["audienceWatchRatio"] * 100) for r in sorted(rows, key=lambda r: r["elapsedVideoTimeRatio"])]


def who(folder: Path) -> dict:
    """The newest monthly look at who watches the channel."""
    kept = publish._read(folder / "numbers" / "channel.json")
    return kept[max(kept)] if kept else {}


def prove(google, video: str, start: date, end: date) -> str:
    """Try every deep request on an old video, so one YouTube won't answer shows up before it's needed."""
    said = []
    for name, (dimensions, metrics) in {"days": ("day", DAILY[0]), "minutes": ("day", DAILY[1]), **VIDEO}.items():
        try:
            said.append(f"{name} {len(report(google, start, end, metrics, dimensions, video))} rows")
        except StudioError as error:
            said.append(f"{name} REFUSED: {error}")
    return "Deep readings on an old video: " + ", ".join(said)


def who_watches(folder: Path, google, at: datetime, ready: date | None) -> str:
    path = folder / "numbers" / "channel.json"
    kept = publish._read(path)
    month = f"{at:%Y-%m}"
    if month in kept or not ready:
        return ""
    start = ready - timedelta(days=WHO_DAYS - 1)
    kept[month] = {"read": at.isoformat(timespec="minutes"), "from": start.isoformat(), "to": ready.isoformat(),
                   **{name: report(google, start, ready, metrics, dimensions)
                      for name, (dimensions, metrics) in WHO.items()}}
    _save(path, kept)
    return "Saved who watches the channel this month"


def reach(folder: Path, google) -> str:
    """Ask YouTube to write a daily file of how often covers are shown and clicked, and keep each one.
    It only covers from 30 days before it is first asked, and deletes its files after 60 days."""
    def get(url: str, **params) -> dict:
        response = publish._call(google, "GET", url, params=params)
        if response.status_code != 200:
            raise StudioError(f"No cover numbers yet. {publish._explain(response)}")
        return response.json()

    job = next((j for j in get(JOBS_URL).get("jobs", []) if j["reportTypeId"] == REACH), None)
    if not job:
        response = publish._call(google, "POST", JOBS_URL, json={"reportTypeId": REACH, "name": "covers"})
        if response.status_code != 200:
            raise StudioError(f"Couldn't ask for cover numbers. {publish._explain(response)}")
        return "Asked YouTube for daily cover numbers"
    files, page = [], ""
    while True:
        found = get(f"{JOBS_URL}/{job['id']}/reports", pageSize=100, **({"pageToken": page} if page else {}))
        files += found.get("reports", [])
        page = found.get("nextPageToken", "")
        if not page:
            break
    new = 0
    for file in sorted(files, key=lambda f: f["createTime"]):  # a correction has the same day and a later time
        path = folder / "numbers" / "reach" / f"{file['startTime'][:10]}-{file['id']}.csv"
        if path.exists():
            continue
        response = publish._call(google, "GET", file["downloadUrl"])
        if response.status_code != 200:
            raise StudioError(f"Couldn't fetch cover numbers. {publish._explain(response)}")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(response.text, encoding="utf-8")
        new += 1
    return f"Saved {new} days of cover numbers" if new else ""


def collect(folder: Path, posted: list[dict], google, at: datetime, ready: date | None) -> list[str]:
    said = []
    for job in (lambda: deepen(folder, posted, google, at, ready), lambda: who_watches(folder, google, at, ready),
                lambda: reach(folder, google)):
        try:
            said.append(job())
        except StudioError as error:
            said.append(str(error))
    return [s for s in said if s]
