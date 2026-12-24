#!/usr/bin/env python3
"""Make one ranking Short.

    python make_video.py "deadliest roads in the world"
    python make_video.py "..." --script-only     # write the script, edit it, then:
    python make_video.py --script output/drafts/my-script.json
    python make_video.py --demo                  # no API keys, no network
"""
from __future__ import annotations

import argparse
import json
import logging
import re
import sys
from pathlib import Path

from studio import config, demo
from studio.config import StudioError
from studio.footage import PexelsFootage
from studio.pipeline import make_video, past_titles
from studio.script import load_script, write_script
from studio.voice import EdgeVoice


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("topic", nargs="?", help="what to rank")
    parser.add_argument("--script", type=Path, help="render this script file instead of writing one")
    parser.add_argument("--script-only", action="store_true", help="write the script and stop")
    parser.add_argument("--count", type=int, default=5, choices=range(3, 8), help="items (default 5)")
    parser.add_argument("--voice", default="", help="Edge voice name, e.g. en-US-AriaNeural")
    parser.add_argument("--demo", action="store_true", help="offline test with a fake voice and footage")
    parser.add_argument("--footage", type=Path, help="with --demo: folder of .mp4 files to use")
    args = parser.parse_args()
    if not (args.topic or args.script or args.demo):
        parser.error("give a topic, --script FILE or --demo")
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    try:
        if args.script:
            script = load_script(args.script)
        elif args.demo:
            script = demo.demo_script()
        else:
            script = write_script(args.topic, args.count, past_titles())
        print(f"\n{script.title}\n  {script.hook}")
        for item in script.items:
            print(f"  #{item.rank} {item.name}: {item.narration}")
        print()

        if args.script_only:
            slug = re.sub(r"[^a-z0-9]+", "-", script.title.lower()).strip("-")
            path = config.OUTPUT_DIR / "drafts" / f"{slug}.json"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(script.to_dict(), indent=2, ensure_ascii=False), encoding="utf-8")
            print(f"Saved {path}\nCheck the facts, edit it, then: python make_video.py --script {path}")
            return 0

        if args.demo:
            voice, footage = demo.DemoVoice(), demo.DemoFootage(args.footage)
        else:
            voice, footage = EdgeVoice(args.voice), PexelsFootage()
        print(f"\nDone: {make_video(script, voice, footage)}")
        return 0
    except StudioError as error:
        print(f"\nError: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
