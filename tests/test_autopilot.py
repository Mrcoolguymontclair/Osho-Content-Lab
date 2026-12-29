import json
from datetime import date, datetime, timedelta, timezone

import pytest

from studio import autopilot, config, listen, numbers, pages, publish
from studio.config import StudioError
from studio.script import parse_script

GUESS = {"what": "B, it is faster", "a": "keep x", "b": "use y", "tie": "drop it", "on": "2027-01-03",
         "already_posted": 0}
START = datetime(2027, 1, 4, 14, 17, tzinfo=timezone.utc)


class Reply:
    def __init__(self, status, data):
        self.status_code, self.data, self.text = status, data, str(data)

    def json(self):
        return self.data


class Google:
    def __init__(self, name="RankRiot"):
        self.name, self.videos, self.stats, self.titles = name, {}, {}, {}
        self.branding, self.banner_status = [], 200
        self.covers, self.cover_status = [], 200
        self.comments, self.comment_status = [], 200
        self.asked, self.ready, self.jobs = [], None, []

    def reach(self, method, url, sent):
        if method == "POST":
            self.jobs.append({"id": "j", **sent["json"]})
            return Reply(200, {})
        if url.endswith("/reports"):
            return Reply(200, {"reports": [{"id": "r1", "startTime": "2027-01-04T08:00:00Z",
                                            "createTime": "2027-01-06T08:00:00Z", "downloadUrl": "https://file"}]})
        return Reply(200, {"jobs": self.jobs})

    def request(self, method, url, timeout, params=None, **sent):
        if url == autopilot.BANNER_URL:
            return Reply(self.banner_status, {"url": "https://banner", "error": {"message": "too small"}})
        if url == autopilot.THUMBNAIL_URL:
            self.covers.append((params["videoId"], sent["data"]))
            return Reply(self.cover_status, {"error": {"message": "not allowed"}})
        if method == "PUT" and url == autopilot.VIDEOS_URL:
            self.videos[sent["json"]["id"]]["status"] = sent["json"]["status"]
            return Reply(200, sent["json"])
        if method == "PUT":
            self.branding.append(sent["json"])
            return Reply(200, {})
        if url == publish.CHANNEL_URL:
            return Reply(200, {"items": [{"id": "UC1", "snippet": {"title": self.name},
                                          "brandingSettings": {"channel": {"country": "US"}},
                                          "contentDetails": {"relatedPlaylists": {"uploads": "UU1"}}}]})
        if url == autopilot.COMMENTS_URL:
            return Reply(self.comment_status, {"items": [{"snippet": {"topLevelComment": {"snippet": {
                "textDisplay": text, "likeCount": likes, "publishedAt": "2027-01-04T15:00:00Z",
                "authorDisplayName": "@someone", "authorChannelId": {"value": who}}}}}
                for text, likes, who in self.comments], "error": {"message": "no permission"}})
        if url == autopilot.PLAYLIST_URL:
            return Reply(200, {"items": [{"snippet": {"title": t, "publishedAt": "2027-01-04T10:00:00Z", "resourceId": {"videoId": v}}}
                                         for v, t in self.titles.items()]})
        if url == autopilot.VIDEOS_URL:
            return Reply(200, {"items": [{"id": v, **self.videos[v]} for v in params["id"].split(",")
                                         if v in self.videos]})
        if url.startswith(numbers.JOBS_URL):
            return self.reach(method, url, sent)
        if url == "https://file":
            return Reply(200, "date,video_id\n20270104,v\n")
        assert url == numbers.REPORTS_URL
        names = params["metrics"].split(",")
        self.asked.append(params)
        if "dimensions" in params:
            first, last = (date.fromisoformat(params[k]) for k in ("startDate", "endDate"))
            days = [first + timedelta(days=n) for n in range((last - first).days + 1)]
            labels = ([d.isoformat() for d in days if self.ready and d <= self.ready]
                      if params["dimensions"] == "day" else ["x"])
            return Reply(200, {"columnHeaders": [{"name": n} for n in [params["dimensions"], *names]],
                               "rows": [[label, *[1] * len(names)] for label in labels]})
        row = self.stats.get(params["filters"].split("==")[1])
        names = [n for n in names if not row or n in row]
        return Reply(200, {"columnHeaders": [{"name": n} for n in names],
                           "rows": [[row[n] for n in names]] if row else []})


def stats(stay, watched=80, views=100):
    return {"views": views, "engagedViews": stay * views, "likes": 1, "subscribersGained": 0,
            "averageViewPercentage": watched, "averageViewDuration": 20}


@pytest.fixture
def clock(monkeypatch):
    time = {"now": START}
    monkeypatch.setattr(autopilot, "now", lambda: time["now"])
    return time


@pytest.fixture
def channel(clock):
    folder = config.CHANNELS_DIR / "rankriot"
    (folder / "queue").mkdir(parents=True)
    (folder / "plan.json").write_text(json.dumps({
        "name": "RankRiot", "status": "running", "last_session": START.isoformat(),
        "experiments": {"e1": {"question": "Which?", "a": "x", "b": "y", "predicted": GUESS}}}))
    return autopilot.Channel("rankriot")


SCRIPT = {"title": "Goose", "hook": "Look at this goose.", "format": "monologue", "outro": "Bye now.",
          "items": [{"narration": f"This is line number {n} from the goose.", "footage": ["goose"],
                     "clip_ids": [n]} for n in (1, 2, 3)]}


def queued(channel, name, experiment="", arm=""):
    (channel.folder / "queue" / f"{name}.json").write_text(json.dumps({
        "title": name, "description": "", "made_for_kids": False, "synthetic": False,
        "experiment": experiment, "arm": arm, "script": SCRIPT}))


@pytest.fixture
def posting(monkeypatch):
    """Rendering and uploading are tested elsewhere; record what would go up."""
    sent = []

    def make(script, voice, footage):
        folder = config.OUTPUT_DIR / f"v{len(sent)}"
        folder.mkdir(parents=True)
        (folder / "manifest.json").write_text(json.dumps({"title": script.title, "format": script.format}))
        return folder / "video.mp4"

    def upload(item, google, privacy, most_a_day):
        sent.append((item.review.title, privacy))
        item.review.video_id = f"id{len(sent)}"
        item.save()

    monkeypatch.setattr(autopilot, "make_video", make)
    monkeypatch.setattr(publish, "upload", upload)
    return sent


def test_experiments_go_first_and_nothing_posts_twice(channel, posting, clock):
    queued(channel, "reserve-001")
    queued(channel, "e1-01-1-a", "e1", "a")
    google = Google()
    for _ in range(3):
        autopilot.post_next(channel, google, voice=1, footage=1)
        clock["now"] += timedelta(hours=3)
    assert posting == [("e1-01-1-a", "public"), ("reserve-001", "public")]
    assert "empty" in autopilot.post_next(channel, google)


def test_a_rehearsal_makes_the_next_video_but_never_posts(channel, posting, monkeypatch):
    from types import SimpleNamespace

    from studio import footage, voice
    monkeypatch.setattr(voice, "EdgeVoice", lambda *a: SimpleNamespace(
        speak=lambda *a: SimpleNamespace(words=["one"])))
    monkeypatch.setattr(footage, "PexelsFootage", lambda: None)
    monkeypatch.setattr("studio.cover.make", lambda *a, **k: b"jpeg")
    queued(channel, "reserve-001")
    assert "not posted" in autopilot.rehearse(channel)
    assert posting == [] and len(channel.queue()) == 1
    monkeypatch.setenv("PEXELS_API_KEY", "")
    assert "No Pexels key" in autopilot.rehearse(channel)


def test_a_video_already_up_is_recorded_not_reposted(channel, posting):
    queued(channel, "reserve-001")
    google = Google()
    google.titles = {"old": "reserve-001"}
    autopilot.post_next(channel, google, voice=1, footage=1)
    assert posting == [] and channel.log["posted"][0]["video_id"] == "old"
    post = channel.log["posted"][0]  # when it really went up, and not this run's version of the app
    assert post["at"] == "2027-01-04T10:00:00+00:00" and post["app"] == {} and post["made"] == {"recovered": True}


def test_posting_slows_down_when_no_session_comes(channel, clock):
    def allowed_in_a_day():
        channel.log["posted"], count = [], 0
        for hour in range(0, 24, 2):
            at = clock["now"].replace(hour=hour)
            if not autopilot.posts_allowed(channel, at):
                channel.log["posted"].append({"id": str(hour), "at": at.isoformat()})
                count += 1
        return count
    assert allowed_in_a_day() == 4
    clock["now"] += timedelta(days=5)
    assert allowed_in_a_day() == 1


def test_a_pause_or_a_wrong_channel_stops_everything(channel, posting):
    queued(channel, "reserve-001")
    channel.plan["status"] = "paused"
    assert "paused" in autopilot.post_next(channel, Google())
    for name in ("OshoStudios", "Someone Else"):
        with pytest.raises(StudioError):
            channel.details(Google(name))
    assert posting == []


def test_a_takedown_stops_posting_until_someone_resumes(channel, clock):
    channel.log["posted"] = [{"id": "a", "video_id": "gone", "title": "Goose", "at": START.isoformat()}]
    clock["now"] += timedelta(days=1)
    with pytest.raises(StudioError, match="removed"):
        autopilot.health(channel, Google())
    assert "stopped" in autopilot.posts_allowed(channel, clock["now"])
    autopilot.health(channel, Google())  # reported once, not on every run
    channel.plan["resumed_at"] = (clock["now"] + timedelta(hours=1)).isoformat()
    assert not autopilot.posts_allowed(channel, clock["now"])


def test_stats_are_saved_only_once_youtube_has_finished_counting(channel, clock):
    channel.log["posted"] = [{"id": "a", "video_id": "v", "title": "G", "at": START.isoformat()}]
    google, post = Google(), channel.log["posted"][0]
    google.stats["v"] = stats(0.5)
    clock["now"] += timedelta(days=6)
    assert autopilot.measure(channel, google, date(2027, 1, 5)) == 0  # its last day isn't published yet
    del google.stats["v"]["averageViewPercentage"]
    assert autopilot.measure(channel, google, date(2027, 1, 6)) == 0 and "stats" not in post  # half an answer
    google.stats["v"] = stats(0.5)
    assert autopilot.measure(channel, google, date(2027, 1, 6)) == 1
    assert post["stats"]["engagedViews"] == 50 and (post["stats"]["from"], post["stats"]["to"]) == ("2027-01-04", "2027-01-06")


def test_a_video_belongs_to_the_day_it_was_in_california(channel, clock):
    channel.log["posted"] = [{"id": "a", "video_id": "v", "title": "G", "at": "2027-01-05T02:58:00+00:00"}]
    google = Google()
    google.stats["v"] = stats(0.5)
    clock["now"] += timedelta(days=7)
    autopilot.measure(channel, google, date(2027, 1, 9))
    assert google.asked[0]["startDate"] == "2027-01-04"  # 6:58 pm the evening before


def test_unknown_watch_time_is_not_zero(channel):
    half = {k: v for k, v in stats(0.5).items() if k != "averageViewPercentage"}
    channel.log["posted"] = [{"id": f"{arm}{i}", "experiment": "e1", "arm": arm,
                              "stats": half if (arm, i) == ("a", 0) else stats(.5 + i / 100)}
                             for arm in "ab" for i in range(12)]
    assert autopilot.compare(channel, "e1")["watched"] == {"a": 80, "b": 80}
    channel.log["posted"][1:6] = [{**p, "stats": half} for p in channel.log["posted"][1:6]]
    assert autopilot.compare(channel, "e1")["counted"] == {"a": 6, "b": 12}


def test_every_video_is_read_and_the_readings_are_kept(channel, clock):
    google = Google()
    for n in range(60):
        google.videos[f"v{n}"] = {"status": {"privacyStatus": "public"},
                                  "statistics": {"viewCount": str(n), "likeCount": "2", "commentCount": "1"}}
    channel.log["posted"] = [{"id": f"p{n}", "video_id": f"v{n}", "title": "x", "at": START.isoformat()} for n in range(60)]
    channel.totals = {"views": 9}
    for _ in range(2):
        autopilot.health(channel, google)
        clock["now"] += timedelta(hours=1)
    lines = [json.loads(x) for x in (channel.folder / "numbers" / "readings-2027-01.jsonl").read_text().splitlines()]
    assert len(lines) == 2 and lines[0]["channel"] == {"views": 9}
    assert len(lines[0]["videos"]) == 60 and lines[0]["videos"]["p7"] == [7, 2, 1]


def test_deep_readings_are_taken_as_a_video_ages_and_all_kept(channel, clock):
    google = Google()
    google.ready = date(2027, 1, 5)
    posted = [{"id": "a", "video_id": "v", "title": "G", "at": START.isoformat()}]
    path = channel.folder / "numbers" / "videos" / "a.json"

    def take():
        return numbers.deepen(channel.folder, posted, google, clock["now"], google.ready)
    assert take() == "Took 0 deep readings"  # the third day isn't finished
    google.ready = date(2027, 1, 6)
    assert take() == "Took 1 deep readings" and take() == "Took 0 deep readings"
    google.ready = date(2027, 1, 20)
    take()
    kept = json.loads(path.read_text())["readings"]
    assert list(kept) == ["3", "14"] and len(kept["3"]["days"]) == 3 and len(kept["14"]["days"]) == 14
    assert {"shares", "subscribersLost", "averageViewDuration"} <= set(kept["3"]["days"][0])
    assert kept["3"]["leaving"] and kept["3"]["sources"] and kept["3"]["countries"]


def test_the_dashboard_gets_likes_length_and_where_people_leave(channel):
    channel.log["posted"] = [{"id": n, "video_id": n, "title": n, "at": START.isoformat(), "likes_now": 4,
                              "made": {"seconds": 18.5}} for n in ("a", "b", "c")]
    for name, end in (("a", 20), ("b", 40)):
        rows = [{"elapsedVideoTimeRatio": n / 100, "audienceWatchRatio": (100 - n) / 100 if n < 100 else end / 100}
                for n in range(100, 0, -1)]
        numbers._save(channel.folder / "numbers" / "videos" / f"{name}.json", {"readings": {"3": {"leaving": rows}}})
    shown = pages.status(channel)
    assert [p["end"] for p in shown["posts"]] == [20, 40, None] and [p["deep"] for p in shown["posts"]] == [True, True, False]
    assert shown["posts"][0]["likes_now"] == 4 and shown["posts"][0]["seconds"] == 18.5
    assert shown["leaving"]["videos"] == 2 and (shown["leaving"]["curve"][0], shown["leaving"]["curve"][-1]) == (99, 30)


def test_cover_numbers_are_asked_for_once_then_kept(channel):
    google = Google()
    assert "Asked" in numbers.reach(channel.folder, google) and len(google.jobs) == 1
    assert numbers.reach(channel.folder, google) == "Saved 1 days of cover numbers"
    assert numbers.reach(channel.folder, google) == ""
    assert "20270104" in (channel.folder / "numbers" / "reach" / "2027-01-04-r1.csv").read_text()


def test_trouble_with_the_stats_still_posts_and_then_raises_the_alarm(channel, posting, monkeypatch):
    google = Google()
    monkeypatch.setattr(autopilot.Channel, "google", lambda self: google)
    monkeypatch.setattr(autopilot, "dress_posts", lambda *a, **k: [])
    monkeypatch.setattr(autopilot, "render", lambda entry, *a: publish.load(autopilot.make_video(
        parse_script(entry["script"]), 1, 1).parent))
    queued(channel, "e1-01-1-a", "e1", "a")

    def broken(*args):
        raise StudioError("Couldn't read the stats")
    monkeypatch.setattr(numbers, "finished", broken)
    with pytest.raises(StudioError, match="read the stats"):
        autopilot.tick(channel)
    assert len(posting) == 1 and "read the stats" in channel.log["last_error"]


def test_reading_never_posts(channel, posting, monkeypatch):
    google = Google()
    monkeypatch.setattr(autopilot.Channel, "google", lambda self: google)
    queued(channel, "e1-01-1-a", "e1", "a")
    autopilot.tick(channel, post=False)
    assert not posting and not channel.log["posted"]


def test_a_post_remembers_how_it_was_made(channel, posting):
    queued(channel, "e1-01-1-a", "e1", "a")
    autopilot.post_next(channel, Google(), voice=1, footage=1)
    made = channel.log["posted"][0]["made"]
    assert made["format"] == "monologue" and made["words"] > 20 and made["voice"][0].startswith("en-")


def test_old_comments_are_dropped(channel, clock, monkeypatch):
    monkeypatch.setenv("YOUTUBE_API_KEY", "k")
    channel.log["posted"] = [{"id": "a", "video_id": "v", "title": "G", "at": START.isoformat(), "comments": [{"text": "x"}]}]
    clock["now"] += timedelta(days=31)
    autopilot.read_comments(channel, Google())
    assert "comments" not in channel.log["posted"][0]


@pytest.mark.parametrize("a,b,watched_b,views,result", [
    ([.5, .52, .54, .51, .53, .5], [.7, .72, .74, .71, .73, .7], 80, 100, "b"),
    ([.5, .52, .54, .51, .53, .5], [.7, .72, .74, .71, .73, .7], 50, 100, "tie"),   # people left sooner
    ([.5, .52, .54, .51, .53, .5], [.51, .53, .55, .52, .54, .51], 80, 100, "tie"),  # under 10%
    ([.3, .9, .5, .7, .4, .8], [.9, .4, .8, .5, .95, .6], 80, 100, "tie"),           # could be luck
    ([.5] * 6, [.9] * 6, 80, 20, "not enough reach"),
])
def test_the_rule_for_a_winner(channel, a, b, watched_b, views, result):
    channel.log["posted"] = [
        {"id": f"{arm}{i}", "experiment": "e1", "arm": arm, "stats": stats(v, w, views)}
        for arm, values, w in (("a", a, 80), ("b", b, watched_b)) for i, v in enumerate(values * 2)]
    assert autopilot.compare(channel, "e1")["result"] == result
    del channel.log["posted"][-1]  # one short of 12 a side: too early to say
    assert autopilot.compare(channel, "e1") == {"result": "running", "posted": 23, "to_post": 1}


COUNT = iter(range(1000, 99999))


def scored(channel, *questions):
    for question in questions:
        autopilot.idea(channel, question, 5, 3, 40, 6, "a guess")


def approved(name="v", **changes):
    folder = config.OUTPUT_DIR / name
    folder.mkdir(parents=True)
    items = [{**item, "clip_ids": [next(COUNT)]} for item in SCRIPT["items"]]
    script = parse_script({**SCRIPT, "items": items, **changes})
    (folder / "video.mp4").write_bytes(b"x")
    (folder / "manifest.json").write_text(json.dumps({"title": name, "format": script.format}))
    (folder / "script.json").write_text(json.dumps(script.to_dict()))
    publish.decide(publish.load(folder), publish.APPROVED)
    return folder


def test_only_videos_that_sound_right_are_queued(channel, monkeypatch):
    folder = approved()
    heard = {"text": "static noise"}
    monkeypatch.setattr(listen, "transcribe", lambda video: heard["text"])
    with pytest.raises(StudioError, match="can be heard"):
        autopilot.add(channel, folder)
    heard["text"] = listen.spoken(parse_script(SCRIPT))
    assert autopilot.add(channel, folder, "e1", "a") == "e1-01-1-a"
    with pytest.raises(StudioError, match="already"):
        autopilot.add(channel, folder)


def test_a_video_made_of_used_clips_is_refused(channel, monkeypatch):
    monkeypatch.setattr(listen, "problems", lambda *_: [])
    autopilot.add(channel, approved("a", items=SCRIPT["items"]))
    with pytest.raises(StudioError, match="earlier videos"):
        autopilot.add(channel, approved("b", items=SCRIPT["items"]))


def test_numbers_written_differently_still_match():
    assert listen.match("Step two. I charge forty dollars.", "Step 2. I charge $40.") == 1
    assert listen.match("Step two. I charge forty dollars.", "static noise") == 0


def test_arms_swap_order_so_neither_owns_a_time_slot(channel, monkeypatch):
    monkeypatch.setattr(listen, "problems", lambda *_: [])
    for i in range(2):
        for arm in "ab":
            autopilot.add(channel, approved(f"{arm}{i}"), "e1", arm)
    assert [e["arm"] for e in channel.queue()] == ["a", "b", "b", "a"]


def test_reviews_are_counted(channel):
    autopilot.judge(channel, approved("a"), "approved")
    autopilot.judge(channel, approved("b"), "rejected", "crowds, not one animal", fault="clip")
    assert "without edits: 1 of 2" in pages.summary(channel)


def test_a_doubted_video_needs_someone_to_vouch_and_say_why(channel):
    folder = approved("a")
    (folder / "review.json").unlink()
    data = json.loads((folder / "manifest.json").read_text())
    (folder / "manifest.json").write_text(json.dumps({**data, "footage_doubts": ["goose"]}))
    with pytest.raises(StudioError, match="may not show"):
        autopilot.judge(channel, folder, "approved")
    with pytest.raises(StudioError, match="why"):
        autopilot.judge(channel, folder, "approved", vouched=True)
    autopilot.judge(channel, folder, "approved", "looked: it is a goose", vouched=True)


def test_the_log_shows_the_numbers_behind_a_result(channel):
    channel.log["posted"] = [
        {"id": f"{arm}{i}", "experiment": "e1", "arm": arm, "stats": stats(v), "title": "G",
         "video_id": "v", "at": START.isoformat()}
        for arm, v in (("a", .5), ("b", .75)) for i in range(12)]
    autopilot.judge(channel, approved("20260101-000000-goose"), "rejected", "crowds, not one animal", fault="clip")
    autopilot.note(channel, "Film one animal", "1 of 1 rejected")
    text = pages.logbook(channel) + pages.experiment_page(channel, "e1")
    for part in ("**B wins.**", "A 50%, B 75%", "| 75% | 80% |", "crowds", "Film one animal",
                 "B, it is faster", "before its first video", "B wins, needs a decision"):
        assert part in text
    with pytest.raises(StudioError, match="why"):
        autopilot.note(channel, "Something", "")


def test_an_error_is_saved_in_the_log(channel):
    with pytest.raises(StudioError, match="isn't connected"):
        autopilot.tick(channel)
    assert "isn't connected" in autopilot.Channel("rankriot").log["last_error"]
    assert "Last error" in pages.summary(channel)


def test_the_channel_is_dressed_once_and_keeps_its_other_settings(channel):
    google = Google()
    assert autopilot.dress(channel, google) == ""  # nothing to put up
    (channel.folder / "brand.json").write_text(json.dumps({"description": "Animals."}))
    (channel.folder / "banner.jpg").write_bytes(b"picture")
    google.banner_status = 400
    assert "refused" in autopilot.dress(channel, google) and not google.branding
    google.banner_status = 200
    channel.plan["status"] = "paused"
    assert autopilot.dress(channel, google) == "" and not google.branding
    channel.plan["status"] = "running"
    assert "Updated" in autopilot.dress(channel, google) and autopilot.dress(channel, google) == ""
    (sent,) = google.branding
    assert sent["id"] == "UC1" and sent["brandingSettings"] == {
        "channel": {"country": "US", "description": "Animals."}, "image": {"bannerExternalUrl": "https://banner"}}


def test_another_channel_is_never_dressed(channel):
    (channel.folder / "brand.json").write_text("{}")
    for name in ("oshostudios", "Somebody Else"):
        google = Google(name)
        with pytest.raises(StudioError):
            autopilot.dress(channel, google)
        assert not google.branding


def test_a_hit_is_found_and_gets_one_post_in_four(channel, clock):
    at = (START - timedelta(days=2)).isoformat()
    def post(name, views, **more):
        return {"id": name, "video_id": name, "title": name, "experiment": "", "arm": "", "at": at,
                "views_now": views, "views_day_one": views, **more}
    channel.log["posted"] = [post(f"v{n}", 50) for n in range(4)] + [post("big", 400)]
    assert autopilot.hits(channel) == []  # too few videos to know what's usual
    channel.log["posted"].append(post("v5", 50))
    assert [h["id"] for h in autopilot.hits(channel)] == ["big"]
    assert "Hit:** big" in pages.summary(channel)
    for name, extra in (("e1-01-1-a", {"experiment": "e1"}), ("hit-001", {"follows": "big"}), ("reserve-001", {})):
        (channel.folder / "queue" / f"{name}.json").write_text(json.dumps({"title": name, **extra}))
    assert [e["id"] for e in channel.queue()] == ["hit-001", "e1-01-1-a", "reserve-001"]
    channel.log["posted"].append(post("f", 50, follows="big"))
    assert [e["id"] for e in channel.queue()] == ["e1-01-1-a", "reserve-001", "hit-001"]
    clock["now"] = START + timedelta(days=8)
    assert autopilot.hits(channel) == []  # old news


def test_views_after_one_day_are_kept(channel, clock):
    google = Google()
    channel.log["posted"] = [{"id": "x", "video_id": "v", "title": "x", "at": START.isoformat()}]
    for hours, views in ((3, "10"), (25, "70"), (50, "900")):
        clock["now"] = START + timedelta(hours=hours)
        google.videos["v"] = {"status": {"privacyStatus": "public"}, "statistics": {"viewCount": views}}
        autopilot.health(channel, google)
    assert channel.log["posted"][0]["views_day_one"] == 70 and channel.log["posted"][0]["views_now"] == 900


def test_titles_that_all_start_the_same_are_refused(channel, monkeypatch):
    monkeypatch.setattr("studio.listen.problems", lambda *a: [])
    for n in range(autopilot.MAX_ALIKE):
        (channel.folder / "queue" / f"reserve-{n:03d}.json").write_text(json.dumps(
            {"title": f"Look Here {n}", "script": {"items": []}}))
    folder = config.OUTPUT_DIR / "v"
    folder.mkdir(parents=True)
    (folder / "video.mp4").write_bytes(b"x")
    (folder / "manifest.json").write_text(json.dumps({"title": "Look Here Again", "format": "monologue", "problems": []}))
    (folder / "script.json").write_text(json.dumps({**SCRIPT, "title": "Look Here Again"}))
    item = publish.load(folder)
    publish.decide(item, publish.APPROVED)
    with pytest.raises(StudioError, match="start with 'look here'"):
        autopilot.add(channel, folder)
    with pytest.raises(StudioError, match="has been posted"):
        autopilot.add(channel, folder, follows="nothing")


def test_the_sound_check_waits_out_a_busy_minute(monkeypatch, tmp_path):
    replies = [Reply(429, {}), Reply(200, {"text": "hello"})]
    naps = []
    monkeypatch.setenv("GROQ_API_KEY", "x")
    monkeypatch.setattr("studio.media.ffmpeg", lambda *a: (tmp_path / "v.listen.mp3").write_bytes(b"x"))
    monkeypatch.setattr(listen.requests, "post", lambda *a, **k: replies.pop(0))
    monkeypatch.setattr(listen.time, "sleep", naps.append)
    assert listen.transcribe(tmp_path / "v.mp4") == "hello" and len(naps) == 1


def test_a_cover_waits_for_youtube_and_never_stops_posting(channel, clock, monkeypatch):
    made = []
    monkeypatch.setattr("studio.cover.make", lambda script, footage, **how: made.append(how) or b"jpeg")
    queued(channel, "one")
    path = channel.folder / "queue" / "one.json"
    path.write_text(json.dumps({**json.loads(path.read_text()), "cover": {"up": 200}}))
    channel.log["posted"] = [{"id": "one", "video_id": "v", "title": "one", "at": START.isoformat()}]
    google = Google()
    google.videos["v"] = {"status": {"uploadStatus": "uploaded"}}
    assert "still processing" in autopilot.dress_posts(channel, google, footage=object())[0] and not google.covers
    google.videos["v"]["status"]["uploadStatus"] = "processed"
    google.cover_status = 403
    assert "No cover yet" in autopilot.dress_posts(channel, google, footage=object())[0]
    google.cover_status = 200
    assert autopilot.dress_posts(channel, google, footage=object()) == ["Set the cover of one"]
    assert google.covers[-1] == ("v", b"jpeg") and made[-1] == {"up": 200}
    assert autopilot.dress_posts(channel, google, footage=object()) == []  # once is enough


def test_old_videos_are_listed_then_hidden_and_never_ours(channel):
    google = Google()
    for name, day, privacy in (("old1", "2026-01-05", "public"), ("old2", "2026-01-06", "unlisted"),
                               ("ours", "2026-01-07", "public"), ("new", "2026-12-26", "public")):
        google.titles[name] = name
        google.videos[name] = {"snippet": {"title": name, "publishedAt": f"{day}T00:00:00Z"},
                               "status": {"privacyStatus": privacy, "embeddable": True, "uploadStatus": "processed"},
                               "statistics": {"viewCount": "7"}}
    channel.log["posted"] = [{"id": "x", "video_id": "ours", "title": "ours", "at": START.isoformat()}]
    assert autopilot.hide_old(channel, google) == ""  # not asked to
    channel.plan["hide_old"] = {"before": "2026-12-25T00:00:00Z", "most": 1}
    assert "Hid nothing" in autopilot.hide_old(channel, google)
    assert channel.log["old_found"]["videos"] == 2 and channel.log["old_found"]["views"] == 14
    assert google.videos["old1"]["status"]["privacyStatus"] == "public"
    channel.plan["hide_old"]["most"] = 2
    assert autopilot.hide_old(channel, google) == "Set 2 of 2 old videos to private"
    assert google.videos["old1"]["status"] == {"privacyStatus": "private", "embeddable": True}
    assert [google.videos[v]["status"]["privacyStatus"] for v in ("ours", "new")] == ["public", "public"]
    assert [(h["video_id"], h["was"], h["views"]) for h in channel.log["hidden"]] == [
        ("old1", "public", 7), ("old2", "unlisted", 7)]
    assert "All 2 old videos are private" == autopilot.hide_old(channel, google)
    assert autopilot.hide_old(channel, google) == ""


def test_edits_and_rejections_must_say_what_was_wrong(channel):
    folder = approved("a")
    for kind in ({"edited": True}, {"edited": True, "fault": "joke", "why": "by hand"}, {"why": "one two three four"}):
        with pytest.raises(StudioError, match="got wrong"):
            autopilot.judge(channel, folder, "approved" if "edited" in kind else "rejected", **kind)
    autopilot.judge(channel, folder, "approved", "two jokes had no ending", edited=True, fault="joke")
    assert "| joke | 1 |" in pages.logbook(channel)


def test_an_experiment_needs_a_prediction_which_then_stays(channel, monkeypatch):
    monkeypatch.setattr(listen, "problems", lambda *a: [])
    channel.plan["experiments"]["e002"] = {"question": "Q?", "a": "x", "b": "y"}
    with pytest.raises(StudioError, match="what you expect"):
        autopilot.add(channel, approved("a"), "e002", "a")
    with pytest.raises(StudioError, match="needs"):
        autopilot.experiment(channel, "e002", "A", "x", "y", "", goal=5)
    channel.log["posted"] = [{"id": "e002-01-1-a", "experiment": "e002", "arm": "a", "title": "T", "video_id": "v",
                              "at": START.isoformat()}]
    with pytest.raises(StudioError, match="--goal: 1 Make good videos alone"):
        autopilot.experiment(channel, "e002", "A", "x", "y", "z")
    autopilot.experiment(channel, "e002", "A", "x", "y", "z", goal=5)
    assert "Serves goal 5:** Learn from results" in pages.experiment_page(channel, "e002")
    assert "after 1 of its videos" in pages.experiment_page(channel, "e002")
    with pytest.raises(StudioError, match="fixed"):
        autopilot.experiment(channel, "e002", "B", "x", "y", "z")


def test_a_finished_experiment_must_be_decided_before_the_next(channel, monkeypatch):
    monkeypatch.setattr(listen, "problems", lambda *a: [])
    with pytest.raises(StudioError, match="running"):
        autopilot.decide(channel, "e1", "l", "c", "e002")
    channel.log["posted"] = [
        {"id": f"{arm}{i}", "experiment": "e1", "arm": arm, "stats": stats(v), "title": "G", "video_id": "v",
         "at": START.isoformat()} for arm, v in (("a", .5), ("b", .75)) for i in range(12)]
    with pytest.raises(StudioError, match="Score it"):
        autopilot.experiment(channel, "e002", "A", "x", "y", "z", "Q?", "x", "y", 5)
    scored(channel, "Q?")
    autopilot.experiment(channel, "e002", "A", "x", "y", "z", "Q?", "x", "y", 5)
    with pytest.raises(StudioError, match="has a result"):
        autopilot.add(channel, approved("a"), "e002", "a")
    with pytest.raises(StudioError, match="learned"):
        autopilot.decide(channel, "e1", "", "c", "e002")
    autopilot.decide(channel, "e1", "Speed wins", "Faster cuts", "e002", "abcdef1")
    assert autopilot.add(channel, config.OUTPUT_DIR / "a", "e002", "a") == "e002-01-1-a"
    page = pages.experiment_page(autopilot.Channel("rankriot"), "e1")
    assert "Speed wins" in page and "[Q?](e002.md)" in page and "/commit/abcdef1" in page


def test_views_are_kept_over_time(channel, clock):
    google = Google()
    google.videos["v"] = {"status": {"privacyStatus": "public"}, "statistics": {}}
    post = {"id": "e1-01-1-a", "experiment": "e1", "arm": "a", "title": "G", "video_id": "v", "at": START.isoformat()}
    channel.log["posted"] = [post]
    for hour in range(1, 24 * 6):
        clock["now"] = START + timedelta(hours=hour)
        google.videos["v"]["statistics"]["viewCount"] = str(hour * 10)
        autopilot.health(channel, google)
    assert "| 10 (1.0h) | 240 (24.0h) | 480 (48.0h) | 1430 |" in pages.experiment_page(channel, "e1")
    assert len(post["views"]) < 80  # hourly for 3 days, then daily
    late = {**post, "views": {}}
    assert pages.views_at(late, 1, 0.5, 3) == "not read"


def test_a_post_remembers_the_app_that_made_it(channel, posting):
    queued(channel, "e1-01-1-a", "e1", "a")
    autopilot.post_next(channel, Google(), voice=1, footage=1)
    app = channel.log["posted"][0]["app"]
    assert len(app["commit"]) == 40 and f"[{app['version']}]" in pages.experiment_page(channel, "e1")


def test_sessions_and_pages_are_written(channel):
    with pytest.raises(StudioError, match="did"):
        autopilot.session(channel, "", 5)
    autopilot.session(channel, "Made videos", 25)
    assert set(pages.build(channel)) == {"LOG.md", "status.json", "experiments/e1.md"}
    assert "| 25 | Made videos |" in (channel.folder / "LOG.md").read_text()


def test_the_dashboard_says_when_the_next_post_can_go(channel, clock):
    def soonest():
        return json.loads(json.dumps(pages.status(channel)))["next_post"]
    assert soonest() == ""  # nothing queued
    queued(channel, "e1-01-1-a", "e1", "a")
    assert soonest() == "2027-01-04T14:17+00:00"
    channel.log["posted"] = [{"id": f"p{h}", "experiment": "", "arm": "", "title": "T", "video_id": "v",
                              "at": START.replace(hour=h).isoformat()} for h in (13, 16, 19, 22)]
    clock["now"] = START.replace(hour=22, minute=30)
    assert soonest() == "2027-01-05T13:00+00:00"  # four are up, so tomorrow
    channel.plan["status"] = "paused"
    assert soonest() == ""


def test_a_check_proves_the_stats_can_be_read(channel, monkeypatch):
    google = Google()
    monkeypatch.setattr(autopilot.Channel, "google", lambda self: google)
    channel.log["hidden"] = [{"video_id": "old", "views": 9, "published": "2026-01-02T00:00:00Z"}]
    with pytest.raises(StudioError, match="without views, engagedViews"):
        autopilot.tick(channel, post=False, read=False)
    google.stats["old"] = stats(.5)
    said = " ".join(autopilot.tick(channel, post=False, read=False))
    assert "50.0 past the first seconds" in said and "leaving 1 rows" in said and "REFUSED" not in said


def test_nothing_posts_in_the_middle_of_the_us_night(channel):
    assert "night" in autopilot.posts_allowed(channel, START.replace(hour=5))
    assert not autopilot.posts_allowed(channel, START.replace(hour=2))


def test_comments_are_kept_without_names_and_as_plain_text(channel, monkeypatch):
    google = Google()
    assert "no YOUTUBE_API_KEY" in autopilot.read_comments(channel, google)
    monkeypatch.setenv("YOUTUBE_API_KEY", "k")
    channel.log.update(channel_id="UC1", posted=[{"id": "e1-01-1-a", "experiment": "e1", "arm": "a", "title": "G",
                                                  "video_id": "v", "at": START.isoformat()}])
    google.comments = [("the goose\nkilled me", 3, "UC9"), ("[x](http://bad) <b> | hi", 0, "UC8"), ("thanks!", 9, "UC1")]
    assert autopilot.read_comments(channel, google) == "Read 2 comments on recent videos"
    assert "someone" not in json.dumps(channel.log)
    page = pages.experiment_page(channel, "e1")
    assert "| 3 | the goose killed me |" in page and "http://bad" not in page and "<b>" not in page.replace("\\<b", "")
    google.comment_status = 403
    assert "Couldn't read" in autopilot.read_comments(channel, google)
    assert len(channel.log["posted"][0]["comments"]) == 2  # a refusal loses nothing


def test_an_app_test_takes_only_scripts_nobody_edited(channel, monkeypatch):
    scored(channel, "New writer?")
    monkeypatch.setattr(listen, "problems", lambda *a: [])
    with pytest.raises(StudioError, match="both|two versions"):
        autopilot.experiment(channel, "e002", "B", "x", "y", "z", "New writer?", "old", "new", 1, old="abcdef1")
    autopilot.experiment(channel, "e002", "B", "x", "y", "z", "New writer?", "old", "new", 1, "abcdef1", "abcdef2")
    folder = approved("a")
    autopilot.judge(channel, folder, "approved", "two jokes had no ending", True, fault="joke",
                    experiment="e002", arm="a")
    with pytest.raises(StudioError, match="as the app wrote it"):
        autopilot.add(channel, folder, "e002", "a")
    autopilot.judge(channel, folder, "approved", experiment="e002", arm="a")
    with pytest.raises(StudioError, match="as the app wrote it"):
        autopilot.add(channel, folder, "e002", "b")
    assert autopilot.add(channel, folder, "e002", "a") == "e002-01-1-a"
    assert "tree/abcdef1/studio) | 1 | 1 |" in pages.experiment_page(channel, "e002")


def test_ideas_are_ranked_by_what_they_give_for_the_days(channel):
    autopilot.idea(channel, "Slow?", 6, 5, 50, 10, "big but slow")
    autopilot.idea(channel, "Cheap?", 6, 3, 40, 1, "shares videos")
    assert [(i["question"], i["score"]) for i in autopilot.ideas(channel)] == [("Cheap?", 120), ("Slow?", 25)]
    with pytest.raises(StudioError, match="--chance"):
        autopilot.idea(channel, "Sure thing?", 6, 3, 100, 1, "never certain")
    autopilot.experiment(channel, "e002", "A", "x", "y", "z", "Cheap?", "x", "y", 6)
    assert autopilot.ideas(channel)[0]["experiment"] == "e002"
    assert [i["question"] for i in pages.status(channel)["ideas"]] == ["Slow?"]


def paired(channel, monkeypatch):
    """e002 filled with 12 a side, and e003 (judged on watching) sharing its videos."""
    monkeypatch.setattr(listen, "problems", lambda *a: [])
    scored(channel, "Titles?", "Endings?")
    autopilot.experiment(channel, "e002", "A", "x", "y", "z", "Titles?", "x", "y", 5)
    autopilot.experiment(channel, "e003", "A", "x", "y", "z", "Endings?", "stops", "loops", 5)
    for n in range(12):
        for arm in "ab":
            autopilot.add(channel, approved(f"{arm}{n} video"), "e002", arm)
    with pytest.raises(StudioError, match="same number"):
        autopilot.pair(channel, "e003", "e002")
    autopilot.experiment(channel, "e003", "A", "x", "y", "z", measure="watched")
    return autopilot.pair(channel, "e003", "e002")


def test_two_tests_share_videos_without_leaning_on_each_other(channel, monkeypatch):
    again = paired(channel, monkeypatch)
    assert len(again) == 12
    # a video that still has the old ending counts for neither side of the second test
    assert sum(bool(autopilot.side(e, "e003")) for e in channel.queue()) == 12
    for i, name in enumerate(again):
        assert autopilot.add(channel, approved(f"new{i} video"), replaces=name) == name
    queue = channel.queue()
    assert len(queue) == 24
    cells = [(autopilot.side(e, "e002"), autopilot.side(e, "e003")) for e in queue]
    assert all(cells.count((x, y)) == 6 for x in "ab" for y in "ab")
    slots = [(i % 4, autopilot.side(e, "e003")) for i, e in enumerate(queue)]
    assert all(slots.count((t, x)) == 3 for t in range(4) for x in "ab")  # each time of day, evenly
    with pytest.raises(StudioError, match="waiting in the queue"):
        autopilot.add(channel, config.OUTPUT_DIR / "a0 video", replaces="e002-99-1-a")


def test_each_shared_test_is_decided_on_its_own_number(channel, monkeypatch):
    for i, name in enumerate(paired(channel, monkeypatch)):
        autopilot.add(channel, approved(f"new{i} video"), replaces=name)
    channel.log["posted"] = [
        {"id": e["id"], "title": e["title"], "video_id": "v", "at": START.isoformat(), "experiment": "e002",
         "arm": e["arm"], "also": e["also"],
         "stats": stats({"a": .5, "b": .7}[e["arm"]] + n / 1000, {"a": 60, "b": 80}[e["also"]["e003"]] + n / 10)}
        for n, e in enumerate(channel.queue())]
    assert autopilot.compare(channel, "e002")["result"] == "b"
    assert autopilot.compare(channel, "e003")["result"] == "b"
    page = pages.experiment_page(channel, "e003")
    assert "Judged on:** the average percentage watched" in page and "| B | 81% (6) | 81% (6) |" in page
    assert "better at watching" in page and "24 a side" not in page
    assert autopilot.spread(channel, "stayed") < 0.05
    assert "12 a side would notice a real 20% gain 100%" in pages.logbook(channel)


def test_a_second_test_cannot_join_once_videos_are_up(channel, monkeypatch):
    scored(channel, "Endings?")
    autopilot.experiment(channel, "e003", "A", "x", "y", "z", "Endings?", "stops", "loops", 5, measure="watched")
    channel.log["posted"] = [{"id": "e1-01-1-a", "experiment": "e1", "arm": "a", "title": "T", "video_id": "v",
                              "at": START.isoformat()}]
    with pytest.raises(StudioError, match="before either"):
        autopilot.pair(channel, "e003", "e1")


def a_round(channel, each=2):
    scored(channel, "Which kind?")
    autopilot.format_round(channel, "e004", "Which kind?", ["jokes", "quiz", "captions"], 5, "quiz", "best two meet", each)


def test_a_round_takes_turns_and_ranks_its_sides(channel, posting, clock, monkeypatch):
    monkeypatch.setattr(listen, "problems", lambda *a: [])
    a_round(channel)
    names = [autopilot.add(channel, approved(f"{arm}{n} video"), "e004", arm) for n in range(2) for arm in "abc"]
    # each number holds one of every kind, and the kind that goes first moves along
    assert sorted(names) == ["e004-01-1-a", "e004-01-2-b", "e004-01-3-c", "e004-02-1-b", "e004-02-2-c", "e004-02-3-a"]
    assert autopilot.compare(channel, "e004") == {"result": "running", "posted": 0, "to_post": 6}
    with pytest.raises(StudioError, match="one of its sides"):
        autopilot.add(channel, approved("d video"), "e004", "d")
    stay = {"a": 0.5, "b": 0.8, "c": 0.9}
    channel.log["posted"] = [{"id": n, "title": n, "video_id": n, "experiment": "e004", "arm": n[-1], "at": START.isoformat(),
                              "stats": stats(stay[n[-1]], watched=40 if n[-1] == "c" else 80)} for n in names]
    outcome = autopilot.compare(channel, "e004")
    assert [r["side"] for r in outcome["table"]] == ["b", "a", "c"]  # c keeps most at first, then loses them
    assert autopilot.needs_decision(channel, "e004")
    page = pages.experiment_page(channel, "e004")
    assert "| B | 64% | 80% | 80% |" in page and "**C:** captions" in page and "best two meet" in page
    assert pages.status(channel)["experiments"][-1]["sides"]["c"] == "captions"


def test_a_side_nobody_saw_is_not_ranked_on_its_stats(channel):
    a_round(channel, 1)
    channel.log["posted"] = [{"id": s, "title": s, "video_id": s, "experiment": "e004", "arm": s, "at": START.isoformat(),
                              "stats": stats(0.9 if s == "a" else 0.5, views=10 if s == "a" else 100)} for s in "abc"]
    last = autopilot.compare(channel, "e004")["table"][-1]
    assert last["side"] == "a" and last["counted"] == 0
    assert "too few views" in pages.experiment_page(channel, "e004")


def test_a_waiting_experiment_posts_after_the_reserve_until_the_other_is_decided(channel):
    a_round(channel)
    autopilot.wait(channel, "e1", "e004")
    for name, experiment, arm in (("e1-01-1-a", "e1", "a"), ("e004-01-1-a", "e004", "a"), ("reserve-001", "", "")):
        queued(channel, name, experiment, arm)
    assert [e["id"] for e in channel.queue()] == ["e004-01-1-a", "reserve-001", "e1-01-1-a"]
    assert "waits for e004" in pages.logbook(channel)
    channel.plan["experiments"]["e004"]["decided"] = {"learned": "quiz"}
    assert channel.queue()[-1]["id"] == "reserve-001"


def test_a_countdown_carries_its_fact_check_into_the_queue(channel, posting, monkeypatch):
    from studio import demo
    monkeypatch.setattr(listen, "problems", lambda *a: [])
    folder = approved("Superpowers")
    script = demo.demo_script().to_dict()
    for number, item in enumerate(script["items"]):
        item["clip_ids"] = [900 + number]
    (folder / "script.json").write_text(json.dumps(script))
    manifest = json.loads((folder / "manifest.json").read_text())
    (folder / "manifest.json").write_text(json.dumps({**manifest, "format": "ranking"}))
    with pytest.raises(StudioError, match="haven't been checked"):
        autopilot.add(channel, folder)
    proof = [{"part": "1", "claim": "It thaws.", "verdict": "supported", "quote": "it thaws", "url": "https://w"}]
    (folder / "manifest.json").write_text(json.dumps({**manifest, "format": "ranking", "facts": proof}))
    autopilot.add(channel, folder)
    seen = []
    make = autopilot.make_video
    monkeypatch.setattr(autopilot, "make_video", lambda script, *a: seen.append(script.facts) or make(script, *a))
    autopilot.render(channel.queue()[0], voice=1, footage=1)
    assert seen == [proof]
