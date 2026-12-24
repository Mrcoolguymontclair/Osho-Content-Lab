"""Watch the finished file and report defects instead of trusting the exit code."""
from __future__ import annotations

import re
from pathlib import Path

from . import config, media


def inspect(path: Path, expected_seconds: float) -> list[str]:
    problems: list[str] = []
    info = media.probe(path)
    streams = {s["codec_type"]: s for s in info["streams"]}
    if "video" not in streams or "audio" not in streams:
        return ["video or audio track is missing"]
    video = streams["video"]
    if (video["width"], video["height"]) != (config.WIDTH, config.HEIGHT):
        problems.append(f"wrong size {video['width']}x{video['height']}")
    for kind in ("video", "audio"):
        length = float(streams[kind]["duration"])
        if abs(length - expected_seconds) > 0.15:
            problems.append(f"{kind} is {length:.2f}s, expected {expected_seconds:.2f}s")

    # Look only at the band under the captions (y 77-97%), which has no overlay,
    # so animated text can't hide a frozen picture.
    report = media.ffmpeg(
        "-i", path, "-vf",
        "crop=iw:ih*0.2:0:ih*0.77,scale=270:-2,freezedetect=n=0.0005:d=1.5,blackdetect=d=0.4:pix_th=0.06",
        "-af", "silencedetect=n=-45dB:d=1.2", "-f", "null", "-",
    )
    for label, pattern in (
        ("picture is frozen", r"freeze_start: ([\d.]+)"),
        ("picture is black", r"black_start:([\d.]+)"),
        ("sound drops out", r"silence_start: ([\d.]+)"),
    ):
        for start in re.findall(pattern, report):
            problems.append(f"{label} at {float(start):.1f}s")
    return problems
