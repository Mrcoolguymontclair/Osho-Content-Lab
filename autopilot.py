#!/usr/bin/env python3
"""Run a channel: queue reviewed videos, post them, read their stats.

    python autopilot.py rankriot look output/<folder>             # makes sheet.jpg of its frames
    python autopilot.py rankriot approve output/<folder> [--edited]
    python autopilot.py rankriot reject output/<folder> --why "crowds, not one animal"
    python autopilot.py rankriot add output/<folder> --experiment e001 --arm a
    python autopilot.py rankriot add output/<folder>              # into the reserve
    python autopilot.py rankriot add output/<folder> --follows e001-01-1-a   # more like a hit
    python autopilot.py rankriot covers                           # every queued video's cover, as one picture
    python autopilot.py rankriot note "what changed in the app" --why "the numbers behind it"
    python autopilot.py rankriot report
    python autopilot.py rankriot session                          # "someone was here", rebuilds LOG.md

The timer in .github/workflows/autopilot.yml runs these:

    python autopilot.py rankriot check                            # sign in, post nothing
    python autopilot.py rankriot rehearse                         # make the next video, post nothing
    python autopilot.py rankriot tick                             # check, measure, post one
"""
from __future__ import annotations

import argparse
import logging
import os
import sys
from pathlib import Path

from studio import autopilot, media, publish
from studio.config import StudioError


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("channel")
    parser.add_argument("command", choices=(
        "look", "approve", "reject", "add", "note", "report", "session", "run", "pause", "covers", "check", "rehearse", "tick"))
    parser.add_argument("folder", nargs="?", type=Path, help="a video's folder, or the text of a note")
    parser.add_argument("--experiment", default="")
    parser.add_argument("--arm", default="", choices=("a", "b"))
    parser.add_argument("--follows", default="", help="the id of the hit this is a follow-up to")
    parser.add_argument("--why", default="", help="what was wrong, or had to be edited")
    parser.add_argument("--edited", action="store_true", help="the script needed changes by hand")
    parser.add_argument("--vouched", action="store_true", help="approve: I looked, and the doubts are wrong")
    args = parser.parse_args()
    if args.command in ("look", "approve", "reject", "add") and not args.folder:
        parser.error("name the video's folder")
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    try:
        channel = autopilot.Channel(args.channel)
        if args.command == "look":
            print(media.sheet(args.folder / "video.mp4", args.folder / "sheet.jpg"))
        elif args.command in ("approve", "reject"):
            status = publish.APPROVED if args.command == "approve" else publish.REJECTED
            autopilot.judge(channel, args.folder, status, args.why, args.edited, args.vouched)
            print(status.capitalize())
        elif args.command == "add":
            print(f"Queued as {autopilot.add(channel, args.folder, args.experiment, args.arm, args.follows)}")
        elif args.command == "note":
            autopilot.note(channel, str(args.folder or ""), args.why, args.experiment)
            print("Noted")
        elif args.command == "report":
            print(autopilot.summary(channel))
        elif args.command in ("session", "run", "pause"):
            channel.plan["last_session"] = autopilot.now().isoformat(timespec="seconds")
            if args.command == "run":  # whatever stopped posting has been looked at
                channel.plan["resumed_at"] = channel.plan["last_session"]
            if args.command != "session":
                channel.plan["status"] = "running" if args.command == "run" else "paused"
            channel.save_plan()
            (channel.folder / "LOG.md").write_text(autopilot.logbook(channel), encoding="utf-8")
            print(f"{channel.plan['name']} is {channel.plan['status']}")
        elif args.command == "covers":
            print(autopilot.covers(channel))
        elif args.command == "rehearse":
            print(autopilot.rehearse(channel))
        else:
            print("\n".join(autopilot.tick(channel, post=args.command == "tick")))
        return 0
    except StudioError as error:
        print(f"Error: {error}", file=sys.stderr)
        if os.environ.get("GITHUB_ACTIONS"):  # shown on the run's page, without opening its log
            print("::error::" + str(error).replace("%", "%25").replace("\n", "%0A"))
        return 1


if __name__ == "__main__":
    sys.exit(main())
