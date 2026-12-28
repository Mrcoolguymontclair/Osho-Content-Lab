#!/usr/bin/env python3
"""Make one Short.

    python make_video.py "deadliest roads in the world"
    python make_video.py --format jokes ["how they'd do as your roommate"]
    python make_video.py --format monologue ["pigeon"]
    python make_video.py --format clips "Animals With No Plan"   # from clips.py's library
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

from studio import comedy, config, demo, facts
from studio.clips import make_clip_video
from studio.config import StudioError
from studio.footage import PexelsFootage
from studio.pipeline import make_video, past_titles
from studio.script import FACTUAL, Script, load_script, write_script
from studio.voice import EdgeVoice


def save_draft(script: Script, unused: list | None = None) -> Path:
    slug = re.sub(r"[^a-z0-9]+", "-", script.title.lower()).strip("-")
    path = config.OUTPUT_DIR / "drafts" / f"{slug}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {**script.to_dict(), "unused_drafts": unused} if unused else script.to_dict()
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    return path


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("topic", nargs="?", help="what to rank, the joke premise, the animal, or the clip video's title")
    parser.add_argument("--format", choices=("ranking", "jokes", "monologue", "clips"), default="ranking")
    parser.add_argument("--script", type=Path, help="render this script file instead of writing one")
    parser.add_argument("--script-only", action="store_true", help="write the script and stop")
    parser.add_argument("--unproven-ok", action="store_true",
                        help="render a countdown even if some facts couldn't be proven")
    parser.add_argument("--count", type=int, default=5, choices=range(3, 8), help="items (default 5)")
    parser.add_argument("--voice", default="", help="Edge voice name, e.g. en-US-AriaNeural")
    parser.add_argument("--demo", action="store_true", help="offline test with a fake voice and footage")
    parser.add_argument("--footage", type=Path, help="with --demo: folder of .mp4 files to use")
    args = parser.parse_args()
    if args.format in ("ranking", "clips") and not (args.topic or args.script or args.demo):
        parser.error("give a topic, --script FILE or --demo")
    if args.format == "clips" and (args.script or args.script_only or args.demo):
        parser.error("--format clips has no script; edit captions in clips/library.json")
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    drafts: list = []
    try:
        if args.format == "clips":
            print(f"\nDone: {make_clip_video(args.topic)}")
            return 0
        if args.script:
            script = load_script(args.script)
        elif args.demo:
            script = demo.demo_script()
        elif args.format != "ranking":
            write = comedy.write_joke_ranking if args.format == "jokes" else comedy.write_monologue
            script, drafts = write(args.topic or "", PexelsFootage(), past_titles())
        else:
            script = write_script(args.topic, args.count, past_titles())
            save_draft(script)  # so a failed fact check doesn't lose it
        if script.format in FACTUAL and not args.demo:
            facts.check_and_repair(script, rounds=0 if args.script else 2)  # never reword a person's script
        print(f"\n{script.title}\n  {script.hook}")
        for item in script.items:
            print(f"  #{item.rank} {item.name}: {item.narration}" if item.rank else f"  {item.narration} {item.reveal}")
        print(f"  {script.outro}\n" if script.outro else "")

        doubts = facts.unproven(script.facts)
        if script.facts:
            print(f"Fact check\n{facts.report(script)}\n")
        if doubts and not (args.script_only or args.unproven_ok):
            args.script_only = True
            print("Not rendering: some facts aren't proven. Fix them in the draft, or check them "
                  "yourself and add --unproven-ok.")

        if args.script_only:
            path = save_draft(script, drafts)
            print(f"Saved {path}\n{'Swap in better lines from unused_drafts' if drafts else 'Check the facts, edit it'}, then: python make_video.py --script {path}")
            return 0

        name, rate = config.FORMAT_VOICES.get(script.format, ("", ""))
        if args.demo:
            voice, footage = demo.DemoVoice(), demo.DemoFootage(args.footage)
        else:
            voice, footage = EdgeVoice(args.voice or name, rate), PexelsFootage()
        print(f"\nDone: {make_video(script, voice, footage, look=not args.demo)}")
        return 0
    except StudioError as error:
        print(f"\nError: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
