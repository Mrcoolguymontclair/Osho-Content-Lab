#!/usr/bin/env python3
"""Run a channel: queue reviewed videos, post them, read their stats.

    python autopilot.py rankriot look output/<folder>             # makes sheet.jpg of its frames
    python autopilot.py rankriot approve output/<folder>
    python autopilot.py rankriot approve output/<folder> --edited --fault joke --why "two of the three jokes had no ending"
    python autopilot.py rankriot reject output/<folder> --fault clip --why "crowds, not one animal"
    python autopilot.py rankriot idea "Do ...?" --goal 6 --gain 3 --chance 40 --days 6 --why "..."   # best score goes next
    python autopilot.py rankriot experiment e003 --goal 5 --question "..." --a "..." --b "..." --predict "what I expect and why" --if-a "..." --if-b "..." --if-tie "..." [--measure watched]
    python autopilot.py rankriot pair e003 --experiment e002      # test e003 on e002's videos too
    python autopilot.py rankriot round e004 --goal 5 --question "..." --sides "joke ranking" "timed quiz" "..." --predict "..." --then "the best two meet, 12 each" [--each 8]
    python autopilot.py rankriot wait e002 --experiment e004      # e002's videos only post once e004 is decided
    python autopilot.py rankriot add output/<folder> --experiment e001 --arm a
    python autopilot.py rankriot add output/<folder>              # into the reserve
    python autopilot.py rankriot add output/<folder> --follows e001-01-1-a   # more like a hit
    python autopilot.py rankriot covers                           # every queued video's cover, as one picture
    python autopilot.py rankriot note "what changed in the app" --why "the numbers behind it"
    python autopilot.py rankriot decide e001 --learned "..." --change "what changed in the app" --next e003 [--commit <id>]
    python autopilot.py rankriot report
    python autopilot.py rankriot session --minutes 25 --did "made 12 videos"   # also says "someone was here"

The timer in .github/workflows/autopilot.yml runs these:

    python autopilot.py rankriot check                            # sign in, post nothing
    python autopilot.py rankriot rehearse                         # make the next video, post nothing
    python autopilot.py rankriot read                             # read every number, post nothing
    python autopilot.py rankriot tick                             # check, measure, post one
    python autopilot.py rankriot pages                            # rebuild LOG.md and experiments/
"""
from __future__ import annotations

import argparse
import logging
import os
import sys
from pathlib import Path

from studio import autopilot, media, pages, publish
from studio.config import StudioError


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("channel")
    parser.add_argument("command", choices=(
        "look", "approve", "reject", "add", "idea", "experiment", "pair", "round", "wait", "decide", "note", "report", "session", "run", "pause", "covers",
        "pages", "check", "rehearse", "read", "tick"))
    parser.add_argument("folder", nargs="?", type=Path, help="a video's folder, an experiment, or the text of a note")
    parser.add_argument("--experiment", default="")
    parser.add_argument("--arm", default="", choices=tuple("abcdefgh"))
    parser.add_argument("--replaces", default="", help="add: the id of the queued video it takes the place of")
    parser.add_argument("--follows", default="", help="the id of the hit this is a follow-up to")
    parser.add_argument("--why", default="", help="what was wrong, or had to be edited")
    parser.add_argument("--edited", action="store_true", help="the script needed changes by hand")
    parser.add_argument("--vouched", action="store_true", help="approve: I looked, and the doubts are wrong")
    parser.add_argument("--fault", default="", choices=autopilot.FAULTS, help="the main thing the app got wrong")
    for name, meaning in (
            ("question", "experiment: what it asks"), ("a", "experiment: what side A is"), ("b", "experiment: what side B is"),
            ("predict", "experiment: what you expect, and why"), ("if-a", "experiment: what changes in the app if A wins"),
            ("if-b", "the same for B"), ("if-tie", "the same for a tie"), ("learned", "decide: what it taught"),
            ("change", "decide: what changed in the app"), ("next", "decide: the next question, or its experiment"),
            ("old", "experiment: to test the app itself, the commit of the version before"),
            ("new", "and the commit of the version after"),
            ("commit", "decide: the commit with that change"), ("did", "session: what was done")):
        parser.add_argument(f"--{name}", default="", help=meaning)
    parser.add_argument("--sides", nargs="+", default=[], help="round: the kinds of video, one after another")
    parser.add_argument("--each", type=int, default=0, help=f"round: videos of each kind (default {autopilot.ROUND_SIDE})")
    parser.add_argument("--then", default="", help="round: what happens to the best ones")
    parser.add_argument("--goal", type=int, default=0, help="experiment: the row of the README's goal table it serves")
    parser.add_argument("--measure", default="", choices=autopilot.MEASURES, help="experiment: the number that decides it")
    parser.add_argument("--gain", type=int, default=0, help="idea: how much it could help, 1 to 5")
    parser.add_argument("--chance", type=int, default=0, help="idea: percent chance that it helps")
    parser.add_argument("--days", type=float, default=0, help="idea: how many days it would add")
    parser.add_argument("--minutes", type=int, default=0, help="session: how long it took")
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
            autopilot.judge(channel, args.folder, status, args.why, args.edited, args.vouched, args.fault,
                            args.experiment, args.arm)
            print(status.capitalize())
        elif args.command == "add":
            print(f"Queued as {autopilot.add(channel, args.folder, args.experiment, args.arm, args.follows, args.replaces)}")
        elif args.command == "experiment":
            autopilot.experiment(channel, str(args.folder or ""), args.predict, args.if_a, args.if_b, args.if_tie,
                                 args.question, args.a, args.b, args.goal,
                                 args.old, args.new, args.measure)
            print("Saved")
        elif args.command == "round":
            autopilot.format_round(channel, str(args.folder or ""), args.question, args.sides, args.goal,
                                   args.predict, args.then, args.each)
            print("Saved")
        elif args.command == "wait":
            autopilot.wait(channel, str(args.folder or ""), args.experiment)
            print("Waiting")
        elif args.command == "idea":
            autopilot.idea(channel, str(args.folder or ""), args.goal, args.gain, args.chance, args.days, args.why)
            print("Scored")
        elif args.command == "pair":
            again = autopilot.pair(channel, str(args.folder or ""), args.experiment)
            print("Paired. Make these again as side B, then `add <folder> --replaces <id>`: " + (", ".join(again) or "none"))
        elif args.command == "decide":
            autopilot.decide(channel, str(args.folder or ""), args.learned, args.change, args.next, args.commit)
            print("Decided")
        elif args.command == "pages":
            print("\n".join(pages.build(channel)))
        elif args.command == "session":
            autopilot.session(channel, args.did, args.minutes)
            print("Recorded")
        elif args.command == "note":
            autopilot.note(channel, str(args.folder or ""), args.why, args.experiment)
            print("Noted")
        elif args.command == "report":
            print(pages.summary(channel))
        elif args.command in ("run", "pause"):
            channel.plan["last_session"] = autopilot.now().isoformat(timespec="seconds")
            if args.command == "run":  # whatever stopped posting has been looked at
                channel.plan["resumed_at"] = channel.plan["last_session"]
            channel.plan["status"] = "running" if args.command == "run" else "paused"
            channel.save_plan()
            print(f"{channel.plan['name']} is {channel.plan['status']}")
        elif args.command == "covers":
            print(autopilot.covers(channel))
        elif args.command == "rehearse":
            print(autopilot.rehearse(channel))
        else:
            print("\n".join(autopilot.tick(channel, post=args.command == "tick", read=args.command != "check")))
        return 0
    except StudioError as error:
        print(f"Error: {error}", file=sys.stderr)
        if os.environ.get("GITHUB_ACTIONS"):  # shown on the run's page, without opening its log
            print("::error::" + str(error).replace("%", "%25").replace("\n", "%0A"))
        return 1


if __name__ == "__main__":
    sys.exit(main())
