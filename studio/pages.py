"""The channel's records as pages to read on GitHub, built from the data files.

LOG.md is the front page, experiments/ has one page per experiment, and status.json feeds the live
dashboard in docs/. Only the timer commits them, so they never clash with other work.
"""
from __future__ import annotations

import json
import re
import statistics
from collections import Counter
from datetime import datetime, timedelta

from . import autopilot, config, numbers, publish
from .autopilot import (A_SIDE, MAX_LUCK, MIN_GAIN, MIN_VIDEOS, MIN_VIEWS, Channel, compare, hits, needs_decision)

MARKS = (("1 hour", 1, 0.5, 3), ("1 day", 24, 18, 30), ("2 days", 48, 42, 54))  # aim, earliest, latest
BUILT = "Built by the timer from the JSON files. Don't edit it by hand."


def _table(heads: list[str], rows: list[list]) -> list[str]:
    def line(cells):
        return "| " + " | ".join("" if c is None else str(c).replace("|", "/") for c in cells) + " |"
    return [line(heads), "|" + "---|" * len(heads), *map(line, rows), ""] if rows else ["None yet.", ""]


def _percent(value) -> str:
    return f"{value:.0%}"


def _link(post: dict) -> str:
    return f"[{post['title']}](https://youtube.com/shorts/{post['video_id']})"


def views_at(post: dict, aim: float, earliest: float, latest: float) -> str:
    """The reading closest to a mark, with its real age. The timer runs about once an hour."""
    start = datetime.fromisoformat(post["at"])
    ages = [((datetime.fromisoformat(t) - start).total_seconds() / 3600, n) for t, n in post.get("views", {}).items()]
    near = [(abs(age - aim), age, n) for age, n in ages if earliest <= age <= latest]
    if near:
        _, age, count = min(near)
        return f"{count} ({age:.1f}h)"
    return "not read" if autopilot.now() - start > timedelta(hours=latest) else "waiting"


def _app(post: dict) -> str:
    app = post.get("app")
    return f"[{app['version']}]({config.REPO_URL}/tree/{app['commit']}/studio)" if app else "not recorded"


def _quote(text: str) -> str:
    """A stranger's words as plain text: no links, pictures or HTML of theirs on our pages."""
    return re.sub(r"([\\`*_\[\]<>()#!~@])", r"\\\1", re.sub(r"(https?://|www\.)\S+", "(link)", text))


def _comments(posted: list[dict]) -> list[str]:
    rows = [(c["likes"], p, c) for p in posted for c in p.get("comments", [])]
    rows.sort(key=lambda row: (-row[0], row[2]["at"]))
    return _table(["Likes", "Comment", "Video"], [[likes, _quote(c["text"]), _link(p)] for likes, p, c in rows[:40]])


def _verdict(result: str) -> str:
    return {"a": "A wins", "b": "B wins", "tie": "Tie", "not enough reach": "Not enough reach", "ranked": "Ranked"}[result]


def _status(channel: Channel, name: str) -> str:
    outcome = compare(channel, name)
    if outcome["result"] == "running":
        done, left = outcome["posted"], outcome["to_post"]
        after = channel.plan["experiments"][name].get("after")
        if after and not done and not channel.plan["experiments"][after].get("decided"):
            return f"Ready, waits for {after}"
        return f"{done} of {done + left} posted" + (", waiting for YouTube's stats" if done and not left else "")
    return _verdict(outcome["result"]) + (", needs a decision" if needs_decision(channel, name) else "")


def _result(outcome: dict) -> str:
    if outcome["result"] == "running":
        return "Not yet. YouTube's numbers come 5 days or more after the last video."
    if outcome["result"] == "ranked":
        return "\n".join(["Best first, by how much of the video the average view holds (stayed x watched). A few videos "
                          "each only show big differences.", "", *_table(
                              ["Side", "Held", "Stayed", "Watched", "Seconds watched", "Median views", "Subs", "Videos counted"],
                              [[r["side"].upper(), *([_percent(r["held"]), _percent(r["stayed"]), f"{r['watched']:.0f}%",
                                                      f"{r['seconds']:.0f}"] if "stayed" in r else ["too few views", "", "", ""]),
                                f"{r['views']:.0f}", r.get("subs", ""), r["counted"]] for r in outcome["table"]])])
    if outcome["result"] == "not enough reach":
        counted = outcome["counted"]
        return (f"**Not enough reach.** Videos with {MIN_VIEWS}+ views: {counted['a']} of A, {counted['b']} of B. "
                f"{MIN_VIDEOS} of each are needed.")
    main = "staying" if outcome["measure"] == "stayed" else "watching"
    other = "watching" if main == "staying" else "staying"
    stay, kept = outcome["stayed"], outcome["watched"]
    return (f"**{_verdict(outcome['result'])}.** Median share who stayed: A {_percent(stay['a'])}, B {_percent(stay['b'])}. "
            f"Median watched: A {kept['a']:.0f}%, B {kept['b']:.0f}%. "
            f"Chance of a gap this big by luck: {_percent(outcome['luck'])}. "
            f"To win: {MIN_GAIN - 1:.0%} better at {main}, under {MAX_LUCK:.0%} luck, and not clearly worse on {other}.")


def _shared(channel: Channel, name: str) -> list[str]:
    """What it's judged on, and how it does within each side of a test sharing its videos."""
    details = channel.plan["experiments"][name]
    if "sides" in details:
        return [f"**Judged on:** the share who stay x the share they watch, over {details['each']} videos of each", ""]
    judged = details.get("measure", "stayed")
    lines = ["**Judged on:** " + ("the share who stay past the first seconds" if judged == "stayed"
                                  else "the average percentage watched"), ""]
    other = details.get("with") or autopilot.partner(channel, name)
    if not other:
        return lines
    lines += [f"Shares its videos with [{other}]({other}.md), judged on the other number. Each side here is half A and "
              "half B there. If one test's gap depends on the other's side, it shows here:", ""]
    rows = []
    for mine in "ab":
        cells = []
        for theirs in "ab":
            seen = [p["stats"] for p in channel.log["posted"] if autopilot.side(p, name) == mine
                    and autopilot.side(p, other) == theirs and p.get("stats", {}).get("views", 0) >= MIN_VIEWS]
            values = [s["engagedViews"] / s["views"] if judged == "stayed" else s.get("averageViewPercentage", 0) / 100
                      for s in seen]
            cells.append(f"{_percent(statistics.mean(values))} ({len(values)})" if values else "waiting")
        rows.append([mine.upper(), *cells])
    return lines + _table(["Side", f"{other} A", f"{other} B"], rows)


def _ideas(channel: Channel) -> list[str]:
    return _table(["Score", "Question", "Goal", "Could help (1-5)", "Chance", "Days", "Why", "Status"], [
        [i["score"], i["question"], i["goal"], i["gain"], f"{i['chance']}%", f"{i['days']:g}", i["why"],
         f"[{i['experiment']}](experiments/{i['experiment']}.md)" if i["experiment"] else "waiting"]
        for i in autopilot.ideas(channel)])


def _strength(channel: Channel) -> str:
    """Whether 12 videos a side are enough, from how much our own videos really vary."""
    lines = []
    for measure in autopilot.MEASURES:
        found = autopilot.spread(channel, measure)
        if found is not None:
            lines.append(f"{measure.capitalize()}: videos on the same side vary by {_percent(found)} of their average, so "
                         f"{A_SIDE} a side would notice a real 20% gain {_percent(autopilot.power(found, 1.2))} of the time and "
                         f"a 10% gain {_percent(autopilot.power(found, 1.1))}.")
    return "\n\n".join(lines) or "Not known yet: it needs stats on at least 4 videos of one side."


def experiment_page(channel: Channel, name: str) -> str:
    details = channel.plan["experiments"][name]
    guess, end = details.get("predicted"), details.get("decided")
    rows = []
    for post in (p for p in channel.log["posted"] if autopilot.side(p, name)):
        stats = post.get("stats")
        stayed = _percent(stats["engagedViews"] / stats["views"]) if stats and stats["views"] else ""
        rows.append([post["at"][:16].replace("T", " "), autopilot.side(post, name).upper(), _link(post), _app(post),
                     *(views_at(post, *mark[1:]) for mark in MARKS), post.get("views_now", ""),
                     *([stayed, f"{stats.get('averageViewPercentage', 0):.0f}%", stats.get("likes", 0),
                        stats.get("subscribersGained", 0)] if stats else ["waiting", "", "", ""])])
    rows += [["queued", autopilot.side(e, name).upper(), e["title"]] + [""] * 9
             for e in channel.queue() if autopilot.side(e, name)]
    lines = [f"# {name}: {details['question']}", "", f"{BUILT} [All experiments](../LOG.md)", "",
             f"**Status:** {_status(channel, name)}", "", f"**Serves goal {details['goal']}:** {autopilot.goals()[details['goal']]}" if "goal" in details else "", "",
             *(f"- **{letter.upper()}:** {what}" for letter, what in autopilot.sides(details).items()), "",
             *_shared(channel, name), "## Prediction", ""]
    if guess:
        late = guess["already_posted"]
        lines += [guess["what"], "",
                  f"Written {guess['on']}, " + (f"**after {late} of its videos were already up.**" if late
                                                else "before its first video."), "",
                  *([f"- **Then:** {guess['then']}"] if "then" in guess else [
                      f"- **If A wins:** {guess['a']}", f"- **If B wins:** {guess['b']}", f"- **If it's a tie:** {guess['tie']}"]), ""]
    else:
        lines += ["None written.", ""]
    lines += ["## Videos", "", *_table(
        ["Posted (UTC)", "Arm", "Video", "App version", *(f"Views at {m[0]}" for m in MARKS), "Latest views",
         "Stayed", "Watched", "Likes", "Subs"], rows),
        "Views are the reading closest to each mark, with the video's real age then. "
        "Stayed, watched, likes and subs cover the day it was posted and the next 2, by YouTube's Pacific clock.", "",
        "## Result", "", _result(compare(channel, name)), "", "## Decision", ""]
    if end:
        link = f" ([see the change]({config.REPO_URL}/commit/{end['commit']}))" if end["commit"] else ""
        after = channel.plan["experiments"].get(end["next"])
        lines += [f"- **Learned:** {end['learned']}", f"- **App change:** {end['change']}{link}",
                  "- **Next question:** " + (f"[{after['question']}]({end['next']}.md)" if after else end["next"]), ""]
    else:
        lines += ["Not yet.", ""]
    if details.get("app"):
        reviews = [r for r in publish._read(channel.folder / "reviews.json").get("reviews", [])
                   if r.get("experiment") == name]
        lines += ["## Drafts that passed untouched", "",
                  "No script here was edited by hand, so each side shows what that version writes alone.", "",
                  *_table(["Side", "App version", "Passed", "Reviewed"], [
                      [arm.upper(), f"[{commit[:7]}]({config.REPO_URL}/tree/{commit}/studio)",
                       sum(r["arm"] == arm and r["verdict"] == publish.APPROVED for r in reviews),
                       sum(r["arm"] == arm for r in reviews)] for arm, commit in details["app"].items()])]
    changes = publish._read(channel.folder / "changes.json").get("changes", [])
    lines += ["## What viewers said", "",
              *_comments([p for p in channel.log["posted"] if autopilot.side(p, name)])]
    lines += ["## Notes along the way", "", *_table(
        ["Date", "What", "Evidence"], [[c["on"], c["change"], c["why"]] for c in changes if c["experiment"] == name])]
    return "\n".join(lines)


def _experiments(channel: Channel, folder: str) -> list[str]:
    rows = []
    for name, details in channel.plan["experiments"].items():
        end = details.get("decided", {})
        rows.append([f"[{name}]({folder}{name}.md)", details["question"],
                     f"{details['goal']}. {autopilot.goals()[details['goal']]}" if "goal" in details else "",
                     _status(channel, name),
                     end.get("learned", ""), end.get("change", "")])
    return _table(["Test", "Question", "Goal it serves", "Status", "Learned", "App change"], rows)


def summary(channel: Channel) -> str:
    """The channel's state in plain words, for the weekly report."""
    week = autopilot.now() - timedelta(days=7)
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
    lines += ["", "## Experiments", "",
              *_experiments(channel, f"{config.REPO_URL}/blob/main/channels/{channel.slug}/experiments/"),
              "## This week's videos"]
    lines += [f"- {_link(p)}: {p.get('views_now', 0)} views" for p in posted] or ["- none"]
    return "\n".join(lines) + "\n"


def logbook(channel: Channel) -> str:
    """The front page: totals, a line per experiment, and the whole history."""
    posted, queue = channel.log["posted"], channel.queue()
    reviews, changes, sessions = (publish._read(channel.folder / f"{n}.json").get(n, [])
                                  for n in ("reviews", "changes", "sessions"))
    good = [r for r in reviews if r["verdict"] == publish.APPROVED]
    bad = [r for r in reviews if r["verdict"] != publish.APPROVED]
    times = [r["render_seconds"] for r in reviews if r.get("render_seconds")]
    checked = [r for r in reviews if "flagged" in r]
    missed = sum(r["verdict"] != publish.APPROVED and not r["flagged"] for r in checked)
    faults = Counter(r.get("fault") or "not recorded" for r in reviews if r["edited"] or r in bad)
    since = [p for p in posted if sessions and p["at"][:10] >= sessions[0]["on"][:10]]
    minutes = sum(s["minutes"] for s in sessions)
    lines = [f"# {channel.plan['name']} log", "", BUILT, "", "## Totals", "", *_table(["Measure", "Number"], [
        ["Posted", len(posted)],
        ["Views so far", sum(p.get("views_now", 0) for p in posted)],
        ["Subscribers", next(reversed(channel.log.get("subscribers", {"": "not read"}).values()))],
        ["Waiting to post", sum(bool(e.get("experiment")) for e in queue)],
        ["In reserve", sum(not e.get("experiment") for e in queue)],
        ["Videos reviewed", len(reviews)],
        ["Approved", len(good)],
        ["Approved without edits", sum(not r["edited"] for r in good)],
        ["Rejected", len(bad)],
        ["Rejected after passing every check", f"{missed} of {len(checked)} (counted from 2026-12-26)"],
        ["Work per posted video", f"{minutes / len(since):.0f} minutes ({minutes} minutes, {len(since)} videos)"
         if since else "not measured yet"],
        ["Median render time", f"{statistics.median(times):.0f}s" if times else "not measured"]]),
        "## Experiments", "", *_experiments(channel, "experiments/"),
        "## What to test next", "", "Score = how much it could help x its chance / the days it adds. The numbers are "
        "guesses, made before the test.", "", *_ideas(channel),
        "## Are the tests big enough?", "", _strength(channel), "",
        "## What viewers said", "", *_comments(posted),
        "## What the app got wrong", "", "Every edited or rejected video, by its main fault.", "",
        *_table(["Fault", "Videos"], [list(pair) for pair in faults.most_common()]),
        "## Work sessions", "",
        *_table(["When (UTC)", "Minutes", "Done"],
                [[s["on"][:16].replace("T", " "), s["minutes"], s["did"]] for s in reversed(sessions)]),
        "## App changes and why", "",
        *_table(["Date", "Experiment", "Change", "Evidence"],
                [[c["on"], c["experiment"], c["change"], c["why"]] for c in reversed(changes)]),
        "## Reviews", "",
        *_table(["Date", "Video", "Format", "Length", "Verdict", "Edited", "Fault", "Notes"],
                [[r["on"], r["video"][16:], r["format"], f"{r['seconds']:.0f}s" if r.get("seconds") else "",
                  r["verdict"], "yes" if r["edited"] else "no", r.get("fault", ""), r["why"]]
                 for r in reversed(reviews)])]
    return "\n".join(lines)


def _seconds(channel: Channel, post: dict, reviews: dict) -> float | None:
    """How long a video is. Posts from before 29 December 2026 didn't record it, but their reviews did."""
    if post.get("made", {}).get("seconds"):
        return post["made"]["seconds"]
    entry = publish._read(channel.folder / "queue" / f"{post['id']}.json")
    return reviews.get(entry.get("review", ""), {}).get("seconds")


def status(channel: Channel) -> dict:
    """Everything docs/index.html shows. It is public, like the rest of the repository."""
    posted, queue = channel.log["posted"], channel.queue()
    changes = publish._read(channel.folder / "changes.json").get("changes", [])
    soonest = autopilot.next_post(channel) if queue else None
    reviews = {r["video"]: r for r in publish._read(channel.folder / "reviews.json").get("reviews", [])}
    curves = {p["id"]: numbers.leaving(channel.folder, p) for p in posted}
    full = [c for c in curves.values() if len(c) == 100]
    return {
        "name": channel.plan["name"], "status": channel.plan["status"], "problem": channel.problem,
        "last_error": channel.log.get("last_error", ""), "last_run": channel.log.get("last_run", ""),
        "said": channel.log.get("said", []), "first_hour": autopilot.FIRST_HOUR,
        "subscribers": channel.log.get("subscribers", {}), "posts_a_day": autopilot.POSTS_A_DAY, "next_post": soonest.isoformat(timespec="minutes") if soonest else "",
        "posts": [{**{k: p.get(k) for k in ("id", "title", "video_id", "experiment", "arm", "also", "at", "views_now",
                                            "likes_now", "comments_now", "views", "stats")},
                   "seconds": _seconds(channel, p, reviews), "end": curves[p["id"]][-1] if curves[p["id"]] else None,
                   "deep": (channel.folder / "numbers" / "videos" / f"{p['id']}.json").exists()} for p in posted],
        "leaving": {"videos": len(full), "curve": [round(sum(at) / len(at)) for at in zip(*full)]},
        "who": numbers.who(channel.folder),
        "queue": [{k: e.get(k, "") for k in ("title", "experiment", "arm")} for e in queue],
        "experiments": [{
            "id": name, "question": d["question"], "sides": autopilot.sides(d),
            "goal": autopilot.goals().get(d.get("goal"), ""), "status": _status(channel, name),
            "posted": sum(bool(autopilot.side(p, name)) for p in posted),
            "to_post": max(sum(bool(autopilot.side(e, name)) for e in queue),
                           len(autopilot.sides(d)) * autopilot.a_side(d) - sum(bool(autopilot.side(p, name)) for p in posted)),
            "prediction": d.get("predicted", {}).get("what", ""),
            "learned": d.get("decided", {}).get("learned", "")} for name, d in channel.plan["experiments"].items()],
        "ideas": [{k: i[k] for k in ("question", "score", "why")} for i in autopilot.ideas(channel)
                  if not i["experiment"]][:5],
        "comments": sorted(({**c, "title": p["title"]} for p in posted for c in p.get("comments", [])),
                           key=lambda c: c["at"], reverse=True)[:8],
        "changes": changes[-6:][::-1]}


def build(channel: Channel) -> list[str]:
    folder = channel.folder / "experiments"
    folder.mkdir(exist_ok=True)
    made = {channel.folder / "LOG.md": logbook(channel),
            channel.folder / "status.json": json.dumps(status(channel), indent=1, ensure_ascii=False) + "\n",
            **{folder / f"{name}.md": experiment_page(channel, name) for name in channel.plan["experiments"]}}
    for path, text in made.items():
        path.write_text(text, encoding="utf-8")
    return [str(path.relative_to(channel.folder)) for path in made]
