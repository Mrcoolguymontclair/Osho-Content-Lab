"""Review finished videos and send approved ones to YouTube.

Uploads are private unless the caller asks for public, which only the autopilot
does, for a channel it was told to run. Protected channels are never touched.
"""
from __future__ import annotations

import json
import logging
import os
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

from . import config
from .config import StudioError
from .script import FACTUAL

log = logging.getLogger(__name__)
SCOPES = ["https://www.googleapis.com/auth/youtube.upload",
          "https://www.googleapis.com/auth/youtube.readonly"]  # to show which channel it is
PROTECTED = "oshostudios"  # the owner's own channel: nothing here may act on it
UPLOAD_URL = "https://www.googleapis.com/upload/youtube/v3/videos"
CHANNEL_URL = "https://www.googleapis.com/youtube/v3/channels"
CATEGORIES = {"ranking": "27", "quiz": "27"}  # Education; everything else is Comedy
COMEDY = "23"
WAITING, APPROVED, REJECTED, UPLOADED = "waiting", "approved", "rejected", "uploaded"


@dataclass
class Review:
    """What a person decided about one video. Saved beside it as review.json."""
    title: str
    description: str
    status: str = WAITING
    made_for_kids: bool = False
    synthetic: bool = False  # realistic altered or AI-made scenes, which YouTube wants disclosed
    vouched: bool = False    # a person has checked the facts and footage the tool doubts
    session: str = ""        # an upload in progress, so a retry can't post it twice
    video_id: str = ""
    channel: str = ""
    uploaded_at: str = ""


@dataclass
class Finished:
    folder: Path
    manifest: dict
    script: dict
    review: Review = field(repr=False)

    @property
    def video(self) -> Path:
        return self.folder / "video.mp4"

    @property
    def problems(self) -> list[str]:
        """Reasons this video can't go up as it stands."""
        found = list(self.manifest.get("problems", []))
        if not self.review.vouched:
            found += self.doubts
        title, text = self.review.title.strip(), self.review.description
        if not title or len(title) > 100:
            found.append("the title must be 1-100 characters")
        if len(text) > 5000:
            found.append("the description is over 5000 characters")
        if any(c in title + text for c in "<>"):
            found.append("YouTube doesn't allow < or > in the title or description")
        return found

    @property
    def doubts(self) -> list[str]:
        """What the tool couldn't confirm, which a person can settle."""
        found = [f"the footage may not show {name}" for name in self.manifest.get("footage_doubts", [])]
        if self.manifest.get("format", "ranking") in FACTUAL:
            facts = self.manifest.get("facts", [])
            if not facts:
                found.append("the facts haven't been checked")
            found += [f"not proven: {f['claim']}" for f in facts if f["verdict"] != "supported"]
        return found

    def save(self) -> None:
        _write(self.folder / "review.json", asdict(self.review))


def _write(path: Path, data: dict, private: bool = False) -> None:
    partial = path.with_suffix(".part")
    with open(os.open(partial, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600 if private else 0o644),
              "w", encoding="utf-8") as out:
        json.dump(data, out, indent=2, ensure_ascii=False)
    partial.replace(path)


def _read(path: Path) -> dict:
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except ValueError as error:
        raise StudioError(f"{path} is damaged: {error}") from error


def load(folder: Path) -> Finished:
    manifest = _read(folder / "manifest.json")
    saved = _read(folder / "review.json")
    if saved:
        review = Review(**saved)
    else:
        text = folder / "description.txt"
        review = Review(manifest["title"],
                        text.read_text(encoding="utf-8").strip() if text.exists() else "")
    return Finished(folder, manifest, _read(folder / "script.json"), review)


def finished_videos(out_dir: Path | None = None) -> list[Finished]:
    """Every rendered video, newest first."""
    folders = sorted(Path(out_dir or config.OUTPUT_DIR).glob("*/manifest.json"), reverse=True)
    return [load(path.parent) for path in folders if (path.parent / "video.mp4").exists()]


def decide(item: Finished, status: str) -> None:
    if item.review.status == UPLOADED:
        raise StudioError("This video is already on YouTube")
    if status == APPROVED and item.problems:
        raise StudioError("Can't approve: " + "; ".join(item.problems))
    item.review.status = status
    item.save()


# ---- Google account ----

def _token_path() -> Path:
    return config.TOKENS_DIR / "youtube.json"


def _client() -> dict:
    """The OAuth client downloaded from Google Cloud."""
    path = config.ROOT / "client_secret.json"
    text = path.read_text(encoding="utf-8") if path.exists() else config.setting("YOUTUBE_CLIENT_SECRET")
    if not text:
        raise StudioError("Google sign-in isn't set up yet. Follow 'Connect YouTube' in the README.")
    try:
        client = json.loads(text)
    except ValueError as error:
        raise StudioError(f"The Google client secret isn't valid JSON: {error}") from error
    if "installed" not in client:
        raise StudioError("The Google client must be of type 'Desktop app'. Create one like that.")
    return client


def is_signed_in() -> bool:
    return _token_path().exists()


def sign_in() -> str:
    """Open Google's sign-in page in the browser. Returns the channel's name."""
    from google_auth_oauthlib.flow import InstalledAppFlow

    flow = InstalledAppFlow.from_client_config(_client(), SCOPES)
    try:
        credentials = flow.run_local_server(port=0, timeout_seconds=300, access_type="offline",
                                            prompt="consent")
    except Exception as error:  # the library raises many types, including on a timeout
        raise StudioError(f"Google sign-in didn't finish: {error}") from error
    if not credentials.refresh_token:
        raise StudioError("Google gave no lasting sign-in. Try signing in again.")
    config.TOKENS_DIR.mkdir(parents=True, exist_ok=True)
    _write(_token_path(), json.loads(credentials.to_json()), private=True)
    return channel()


def sign_out() -> None:
    _token_path().unlink(missing_ok=True)


def _google():
    """A requests session that signs itself in, and renews that when it runs out."""
    from google.auth.transport.requests import AuthorizedSession
    from google.oauth2.credentials import Credentials

    if not is_signed_in():
        raise StudioError("Sign in to YouTube first")
    return AuthorizedSession(Credentials.from_authorized_user_info(_read(_token_path()), SCOPES))


def _call(google, method: str, url: str, **kwargs):
    from google.auth.exceptions import GoogleAuthError, RefreshError

    try:
        response = google.request(method, url, timeout=300, **kwargs)
        for wait in (5, 20, 60):  # Google has short faults of its own. Only reading is safe to repeat.
            if method != "GET" or response.status_code < 500:
                break
            time.sleep(wait)
            response = google.request(method, url, timeout=300, **kwargs)
        return response
    except RefreshError as error:
        raise StudioError("Your YouTube sign-in has expired. Sign out, then sign in again. If this "
                          "happens every week, set the Google app to 'In production'.") from error
    except GoogleAuthError as error:
        raise StudioError(f"Couldn't reach Google: {error}") from error


def _explain(response) -> str:
    try:
        error = response.json()["error"]
        return f"HTTP {response.status_code}: {error['message']}"
    except (ValueError, KeyError, TypeError):
        return f"HTTP {response.status_code}: {response.text[:200]}"


def _plain(name: str) -> str:
    return "".join(c for c in name.lower() if c.isalnum())


def channel(google=None) -> str:
    """The signed-in channel's name. Refuses the protected channel."""
    return channel_details(google)["snippet"]["title"]


def channel_details(google=None) -> dict:
    response = _call(google or _google(), "GET", CHANNEL_URL, params={
        "part": "snippet,contentDetails,brandingSettings,statistics", "mine": "true"})
    if response.status_code != 200:
        raise StudioError(f"Couldn't read your channel. {_explain(response)}")
    items = response.json().get("items")
    if not items:
        raise StudioError("That Google account has no YouTube channel")
    names = items[0]["snippet"]["title"], items[0]["snippet"].get("customUrl", "")
    if any(_plain(name).startswith(PROTECTED) for name in names):
        raise StudioError(f"This sign-in is for the channel '{names[0]}', which is off limits. "
                          "Sign in again and pick another channel.")
    return items[0]


# ---- Uploading ----

def uploads_today() -> int:
    today = datetime.now().date().isoformat()
    return sum(item.review.uploaded_at.startswith(today) for item in finished_videos())


def _start(item: Finished, google, privacy: str) -> str:
    review = item.review
    body = {
        "snippet": {"title": review.title.strip(), "description": review.description,
                    "categoryId": CATEGORIES.get(item.manifest.get("format", "ranking"), COMEDY)},
        # YouTube makes a video public if privacyStatus is left out
        "status": {"privacyStatus": privacy, "selfDeclaredMadeForKids": review.made_for_kids,
                   "containsSyntheticMedia": review.synthetic},
    }
    response = _call(google, "POST", UPLOAD_URL, json=body,
                     params={"uploadType": "resumable", "part": "snippet,status"},
                     headers={"X-Upload-Content-Type": "video/mp4",
                              "X-Upload-Content-Length": str(item.video.stat().st_size)})
    if response.status_code != 200 or "Location" not in response.headers:
        raise StudioError(f"YouTube refused the upload. {_explain(response)}")
    return response.headers["Location"]


def _send(item: Finished, google) -> dict:
    """Send the file, asking YouTube each time how much it already has."""
    import requests

    size, detail = item.video.stat().st_size, ""
    for attempt in range(6):
        try:
            state = _call(google, "PUT", item.review.session,
                          headers={"Content-Range": f"bytes */{size}"})
            if state.status_code == 308:
                got = state.headers.get("Range")  # "bytes=0-1234", or absent if nothing arrived
                start = int(got.rsplit("-", 1)[1]) + 1 if got else 0
                with open(item.video, "rb") as video:
                    video.seek(start)
                    state = _call(google, "PUT", item.review.session, data=video,
                                  headers={"Content-Range": f"bytes {start}-{size - 1}/{size}",
                                           "Content-Length": str(size - start)})
            if state.status_code in (200, 201):
                return state.json()
            detail = _explain(state)
            if state.status_code in (404, 410):
                item.review.session = ""
                item.save()
                raise StudioError("That upload expired before it finished. Check YouTube Studio "
                                  "for the video; if it isn't there, upload it again.")
            if state.status_code not in (308, 429) and state.status_code < 500:
                break
        except requests.RequestException as error:
            detail = str(error)
        log.warning("Upload interrupted (%s), resuming", detail)
        time.sleep(2**attempt)
    raise StudioError(f"The upload didn't finish. Upload again to resume it. {detail}")


def upload(item: Finished, google=None, privacy: str = "private", most_a_day: int = 0) -> str:
    """Upload one approved video. Returns its YouTube Studio link."""
    item = load(item.folder)  # the decision on disk counts, not a stale screen
    review = item.review
    if review.status != APPROVED:
        raise StudioError(f"Only approved videos can be uploaded; this one is {review.status}")
    if item.problems:
        raise StudioError("Can't upload: " + "; ".join(item.problems))
    limit = most_a_day or config.MAX_UPLOADS_PER_DAY
    if uploads_today() >= limit:
        raise StudioError(f"Today's limit of {limit} is used up. A flood of "
                          "uploads looks like spam to YouTube. Try tomorrow.")
    google = google or _google()
    review.channel = channel(google)
    if not review.session:
        review.session = _start(item, google, privacy)
        item.save()
    result = _send(item, google)
    review.video_id, review.status, review.session = result["id"], UPLOADED, ""
    review.uploaded_at = datetime.now().isoformat(timespec="seconds")
    item.save()
    if result.get("status", {}).get("privacyStatus") != privacy:
        raise StudioError(f"The video went up but YouTube didn't report it as {privacy}. "
                          f"Check it now: {studio_link(review.video_id)}")
    return studio_link(review.video_id)


def studio_link(video_id: str) -> str:
    return f"https://studio.youtube.com/video/{video_id}/edit"
