#!/usr/bin/env python3
"""Run a channel: queue reviewed videos, post them, read their stats.

    python autopilot.py rankriot approve output/<folder>          # after watching it
    python autopilot.py rankriot add output/<folder> --experiment e001 --arm a
    python autopilot.py rankriot add output/<folder>              # into the reserve
    python autopilot.py rankriot report
    python autopilot.py rankriot session                          # "someone was here today"

The timer in .github/workflows/autopilot.yml runs these:

    python autopilot.py rankriot check                            # sign in, post nothing
    python autopilot.py rankriot tick                             # check, measure, post one
"""
from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from studio import autopilot, publish
from studio.config import StudioError


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("channel")
    parser.add_argument("command", choices=(
        "approve", "add", "report", "session", "run", "pause", "check", "tick"))
    parser.add_argument("folder", nargs="?", type=Path)
    parser.add_argument("--experiment", default="")
    parser.add_argument("--arm", default="", choices=("a", "b"))
    args = parser.parse_args()
    if args.command in ("approve", "add") and not args.folder:
        parser.error("name the video's folder")
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    try:
        channel = autopilot.Channel(args.channel)
        if args.command == "approve":
            publish.decide(publish.load(args.folder), publish.APPROVED)
            print("Approved")
        elif args.command == "add":
            print(f"Queued as {autopilot.add(channel, args.folder, args.experiment, args.arm)}")
        elif args.command == "report":
            print(autopilot.summary(channel))
        elif args.command in ("session", "run", "pause"):
            channel.plan["last_session"] = autopilot.now().isoformat(timespec="seconds")
            if args.command == "run":  # whatever stopped posting has been looked at
                channel.plan["resumed_at"] = channel.plan["last_session"]
            if args.command != "session":
                channel.plan["status"] = "running" if args.command == "run" else "paused"
            channel.save_plan()
            print(f"{channel.plan['name']} is {channel.plan['status']}")
        else:
            print("\n".join(autopilot.tick(channel, post=args.command == "tick")))
        return 0
    except StudioError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
