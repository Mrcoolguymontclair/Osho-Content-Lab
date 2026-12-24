#!/usr/bin/env python3
"""Add funny clips to the library, and see what's in it.

    python clips.py add ~/Desktop/dog.mov --by "Sam" --permission "Sam said yes by text, 3 Jan" \\
        --start 2 --end 7 --rating 4 --caption "He has done this every day since March"
    python clips.py list

Then make a video from the best unused ones:

    python make_video.py --format clips "Animals With No Plan"
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from studio import clips
from studio.config import StudioError


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    new = commands.add_parser("add", help="add a clip")
    new.add_argument("file", type=Path)
    new.add_argument("--by", required=True, help="who filmed it (credited in the description)")
    new.add_argument("--permission", required=True, help="how you know you may use it")
    new.add_argument("--start", type=float, default=0.0, help="where the funny moment starts, in seconds")
    new.add_argument("--end", type=float, help="where it ends")
    new.add_argument("--rating", type=int, default=3, help="how funny, 1-5")
    new.add_argument("--caption", default="", help="your joke, shown over the clip")
    commands.add_parser("list", help="show the library")
    args = parser.parse_args()
    try:
        if args.command == "add":
            clip = clips.add(args.file, args.by, args.permission, args.start, args.end,
                             args.caption, args.rating)
            print(f"Added {clip.file}, {clip.seconds:.1f}s")
        else:
            library = clips.load()
            for clip in library:
                state = "used" if clip.used else "new"
                print(f"{clip.rating}/5  {state:4}  {clip.seconds:4.1f}s  {clip.file}  "
                      f"by {clip.by}  {clip.caption}")
            print(f"{len(library)} clips, {sum(not c.used for c in library)} unused")
        return 0
    except StudioError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
