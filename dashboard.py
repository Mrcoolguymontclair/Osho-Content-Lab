"""Watch, edit, approve and upload finished videos.

    streamlit run dashboard.py
"""
from __future__ import annotations

import streamlit as st

from studio import config, publish
from studio.config import StudioError

st.set_page_config(page_title="Osho Content Lab", layout="wide")


def attempt(action, *args) -> None:
    """Run a button's action and carry the outcome over the page refresh."""
    try:
        st.session_state.message = ("success", action(*args) or "Saved")
    except StudioError as error:
        st.session_state.message = ("error", str(error))


def approve(item: publish.Finished) -> str:
    publish.decide(item, publish.APPROVED)
    return "Approved. It's ready to upload."


def move(item: publish.Finished, status: str) -> str:
    publish.decide(item, status)
    return f"Moved to {status}"


def send(item: publish.Finished) -> str:
    with st.spinner("Uploading as private..."):
        return f"Uploaded as private. Make it public when you're ready: {publish.upload(item)}"


def sidebar() -> None:
    with st.sidebar:
        st.header("YouTube")
        if publish.is_signed_in():
            if "channel" not in st.session_state:
                try:
                    st.session_state.channel = publish.channel()
                except StudioError as error:
                    st.error(str(error))
            st.write(f"Uploading to **{st.session_state.get('channel', 'unknown channel')}**")
            if st.button("Sign out"):
                publish.sign_out()
                st.session_state.pop("channel", None)
                st.rerun()
        elif st.button("Sign in to YouTube", type="primary"):
            with st.spinner("Finish signing in on the page Google opened"):
                attempt(publish.sign_in)
            st.rerun()
        st.caption(f"{publish.uploads_today()} of {config.MAX_UPLOADS_PER_DAY} uploaded today. "
                   "Everything goes up as private; you make it public in YouTube Studio.")


def card(item: publish.Finished) -> None:
    review, key = item.review, item.folder.name
    watch, edit = st.columns([1, 2], gap="large")
    with watch:
        st.video(str(item.video))
    with edit:
        if review.status == publish.UPLOADED:
            st.subheader(review.title)
            st.write(f"On {review.channel} since {review.uploaded_at.replace('T', ' ')}")
            st.link_button("Open in YouTube Studio", publish.studio_link(review.video_id))
            return
        locked = bool(review.session)  # YouTube already has these details
        review.title = st.text_input("Title", review.title, max_chars=100, key=f"t{key}", disabled=locked)
        review.description = st.text_area("Description", review.description, key=f"d{key}", disabled=locked)
        review.made_for_kids = st.checkbox(
            "Made for kids", review.made_for_kids, key=f"k{key}", disabled=locked,
            help="Tick it only if children are the main audience. It's a legal declaration.")
        review.synthetic = st.checkbox(
            "Contains realistic altered or AI-made scenes", review.synthetic, key=f"s{key}", disabled=locked,
            help="For example, making a real person seem to say something they didn't.")
        if item.doubts:
            review.vouched = st.checkbox(
                "I checked the doubts below myself", review.vouched, key=f"f{key}", disabled=locked,
                help="Facts the tool couldn't prove, or footage that may show something else.")
            if review.vouched:
                st.caption("; ".join(item.doubts))
        if locked:
            st.info("An upload was interrupted. Upload again to resume it.")
        for problem in item.problems:
            st.error(problem)
        with st.expander("Script and footage"):
            script = item.script
            for line in [script.get("hook"), *(i["narration"] for i in script.get("items", [])),
                         script.get("outro")]:
                if line:
                    st.write(line)
            for fact in item.manifest.get("facts", []):
                st.caption(f"{fact['verdict'].upper()}: {fact['claim']} {fact['url']}")
            for source in item.manifest.get("footage", []):
                st.caption(f"{source['by']}: {source['url']}")
        left, right, _ = st.columns([1, 1, 2])
        if review.status == publish.APPROVED:
            if left.button("Upload as private", key=f"u{key}", type="primary",
                           disabled=not publish.is_signed_in()):
                item.save()
                attempt(send, item)
                st.rerun()
        elif left.button("Approve", key=f"a{key}", type="primary", disabled=bool(item.problems)):
            attempt(approve, item)
            st.rerun()
        other = publish.WAITING if review.status == publish.REJECTED else publish.REJECTED
        if right.button("Reject" if other == publish.REJECTED else "Bring back", key=f"r{key}",
                        disabled=locked):
            attempt(move, item, other)
            st.rerun()


def main() -> None:
    st.title("Osho Content Lab")
    sidebar()
    kind, text = st.session_state.pop("message", (None, ""))
    if kind:
        getattr(st, kind)(text)
    videos = publish.finished_videos()
    statuses = [publish.WAITING, publish.APPROVED, publish.UPLOADED, publish.REJECTED]
    groups = {s: [v for v in videos if v.review.status == s] for s in statuses}
    chosen = st.segmented_control("Show", statuses, default=publish.WAITING, label_visibility="collapsed",
                                  format_func=lambda s: f"{s.title()} ({len(groups[s])})", key="show")
    shown = groups[chosen or publish.WAITING]
    if not shown:
        st.info("Nothing here.")
    for item in shown:
        card(item)
        st.divider()


try:
    main()
except StudioError as problem:
    st.error(str(problem))
