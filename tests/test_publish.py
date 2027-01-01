import json
import time
from pathlib import Path

import pytest
import requests

from studio import config, publish
from studio.config import StudioError

REAL_SLEEP = time.sleep
DASHBOARD = Path(__file__).resolve().parent.parent / "dashboard.py"


def finished(name="20260101-000000-goose", problems=(), **review):
    folder = config.OUTPUT_DIR / name
    folder.mkdir(parents=True)
    (folder / "video.mp4").write_bytes(bytes(1000))
    (folder / "manifest.json").write_text(json.dumps(
        {"title": "Goose", "format": "monologue", "items": [], "problems": list(problems)}))
    (folder / "description.txt").write_text("Clips: Ana\n")
    item = publish.load(folder)
    for key, value in review.items():
        setattr(item.review, key, value)
    item.save()
    return item


class Reply:
    def __init__(self, status, data=None, **headers):
        self.status_code, self.data, self.headers, self.text = status, data, headers, str(data)

    def json(self):
        return self.data


class YouTube:
    """Acts like the resumable upload API, dropping the connection `drops` times."""

    def __init__(self, drops=0, privacy="private"):
        self.drops, self.privacy, self.received, self.started = drops, privacy, 0, []

    def request(self, method, url, timeout, headers=None, data=None, json=None, params=None):
        if url == publish.CHANNEL_URL:
            return Reply(200, {"items": [{"snippet": {"title": "My Channel"}}]})
        if method == "POST":
            self.started.append(json)
            return Reply(200, Location="https://upload/session")
        size = int(headers["Content-Range"].split("/")[1])
        if data is not None:
            sent = data.read()
            assert headers["Content-Range"].startswith(f"bytes {self.received}-")
            if self.drops:
                self.drops -= 1
                self.received += len(sent) // 2
                raise requests.ConnectionError("dropped")
            self.received += len(sent)
        if self.received == size:
            return Reply(200, {"id": "abc", "status": {"privacyStatus": self.privacy}})
        return Reply(308, **({"Range": f"bytes=0-{self.received - 1}"} if self.received else {}))


def test_uploads_are_private_and_recorded():
    item, youtube = finished(status="approved"), YouTube()
    assert publish.upload(item, youtube).endswith("/abc/edit")
    sent = youtube.started[0]
    assert sent["status"]["privacyStatus"] == "private" and sent["snippet"]["categoryId"] == "23"
    saved = publish.load(item.folder).review
    assert (saved.status, saved.channel, saved.session) == ("uploaded", "My Channel", "")


def test_a_dropped_upload_resumes_where_it_stopped():
    youtube = YouTube(drops=2)
    publish.upload(finished(status="approved"), youtube)
    assert youtube.received == 1000 and len(youtube.started) == 1


def test_retrying_after_giving_up_never_posts_twice():
    item, youtube = finished(status="approved"), YouTube(drops=6)
    with pytest.raises(StudioError, match="resume"):
        publish.upload(item, youtube)
    publish.upload(item, youtube)
    assert len(youtube.started) == 1
    with pytest.raises(StudioError, match="uploaded"):
        publish.upload(item, youtube)


def test_only_good_approved_videos_go_up():
    with pytest.raises(StudioError, match="waiting"):
        publish.upload(finished("a"), YouTube())
    with pytest.raises(StudioError, match="frozen"):
        publish.decide(finished("b", ["picture is frozen"]), "approved")
    with pytest.raises(StudioError, match="<"):
        publish.decide(finished("c", title="1 < 2"), "approved")


def test_the_daily_limit_holds():
    publish.upload(finished("a", status="approved"), YouTube())
    second = YouTube()
    with pytest.raises(StudioError, match="limit"):
        publish.upload(finished("b", status="approved"), second)
    assert not second.started


def test_a_video_that_did_not_stay_private_raises_the_alarm():
    with pytest.raises(StudioError, match="Check it now"):
        publish.upload(finished(status="approved"), YouTube(privacy="public"))


def test_the_tool_cannot_ask_to_change_videos_later():
    assert {s.rsplit("/", 1)[1] for s in publish.SCOPES} == {"youtube.upload", "youtube.readonly"}


@pytest.mark.parametrize("name", ["oshostudios", "Osho Studios", "OshoStudios.official"])
def test_the_owners_own_channel_is_never_touched(name, monkeypatch):
    youtube = YouTube()
    normal = youtube.request
    monkeypatch.setattr(youtube, "request", lambda method, url, **k: Reply(
        200, {"items": [{"snippet": {"title": name}}]}) if url == publish.CHANNEL_URL else normal(method, url, **k))
    with pytest.raises(StudioError, match="off limits"):
        publish.upload(finished(status="approved"), youtube)
    assert not youtube.started


def test_an_expired_sign_in_says_what_to_do():
    from google.auth.exceptions import RefreshError

    class Expired:
        def request(self, *args, **kwargs):
            raise RefreshError("invalid_grant")

    with pytest.raises(StudioError, match="In production"):
        publish.channel(Expired())


def test_the_saved_sign_in_is_readable_only_by_its_owner(monkeypatch, tmp_path):
    from google_auth_oauthlib.flow import InstalledAppFlow

    class Credentials:
        refresh_token = "r"

        def to_json(self):
            return '{"refresh_token": "r"}'

    monkeypatch.setattr(publish, "_client", lambda: {"installed": {
        "client_id": "x", "client_secret": "y", "auth_uri": "https://a", "token_uri": "https://t"}})
    monkeypatch.setattr(InstalledAppFlow, "run_local_server", lambda self, **options: Credentials())
    monkeypatch.setattr(publish, "channel", lambda: "My Channel")
    assert publish.sign_in() == "My Channel" and publish.is_signed_in()
    assert (config.TOKENS_DIR / "youtube.json").stat().st_mode & 0o077 == 0


def test_the_dashboard_edits_approves_and_uploads(monkeypatch):
    testing = pytest.importorskip("streamlit.testing.v1")
    monkeypatch.setattr("time.sleep", REAL_SLEEP)  # Streamlit's own threads need it
    item, youtube = finished(), YouTube()
    monkeypatch.setattr(publish, "is_signed_in", lambda: True)
    monkeypatch.setattr(publish, "_google", lambda: youtube)
    app = testing.AppTest.from_file(str(DASHBOARD), default_timeout=30).run()
    assert not app.exception
    app.text_input[0].set_value("A Better Title")
    next(b for b in app.button if b.label == "Approve").click().run()
    saved = publish.load(item.folder).review
    assert (saved.title, saved.status) == ("A Better Title", "approved")
    app.session_state["show"] = "approved"
    app.run()
    next(b for b in app.button if b.label == "Upload as private").click().run()
    assert not app.exception and youtube.started[0]["snippet"]["title"] == "A Better Title"
    assert publish.load(item.folder).review.status == "uploaded"


def test_wrong_looking_footage_blocks_approval_until_a_person_vouches():
    item = finished()
    item.manifest["footage_doubts"] = ["Vampire Squid"]
    with pytest.raises(StudioError, match="Vampire Squid"):
        publish.decide(item, "approved")
    item.review.vouched = True
    publish.decide(item, "approved")


def test_reading_waits_out_a_fault_at_google_but_writing_is_never_repeated(monkeypatch):
    waits, asked = [], []
    monkeypatch.setattr(publish.time, "sleep", waits.append)

    class Shaky:
        def request(self, method, url, **kwargs):
            asked.append(method)
            return Reply(500 if len(asked) < 3 else 200, {})

    assert publish._call(Shaky(), "GET", "x").status_code == 200
    assert waits == [5, 20]
    asked.clear()
    assert publish._call(Shaky(), "POST", "x").status_code == 500
    assert asked == ["POST"]
