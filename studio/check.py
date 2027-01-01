"""Watch the finished file and report defects instead of trusting the exit code."""
from __future__ import annotations

import re
from pathlib import Path

from . import config, media


def _find(report: str, patterns: dict[str, str]) -> list[str]:
    return [
        f"{label} at {float(start):.1f}s"
        for label, pattern in patterns.items() for start in re.findall(pattern, report)
    ]


def picture(*source: object, cwd: Path | None = None) -> list[str]:
    """Check the footage before text is drawn on it, given ffmpeg input arguments.

    Afterwards, moving captions would hide a frozen picture, and looking only
    between them mistakes a lit subject on a dark background for a black screen.
    """
    report = media.ffmpeg(
        *source, "-an", "-vf",
        "scale=270:-2,freezedetect=n=0.0001:d=1.5,blackdetect=d=0.4:pix_th=0.04",
        "-f", "null", "-", cwd=cwd,
    )
    # Black once only edges are kept: a plain wall, say, before the subject comes in
    edges = media.ffmpeg(
        *source, "-an", "-vf",
        "fps=5,scale=270:-2,edgedetect=low=0.04:high=0.08,blackdetect=d=0.8:pix_th=0.1:pic_th=0.999",
        "-f", "null", "-", cwd=cwd,
    )
    return _find(edges, {"picture is empty": r"black_start:([\d.]+)"}) + _find(report, {
        "picture is frozen": r"freeze_start: ([\d.]+)",
        "picture is black": r"black_start:([\d.]+)",
    })


def inspect(path: Path, expected_seconds: float) -> list[str]:
    """Check the finished file's streams, lengths and sound."""
    problems: list[str] = []
    streams = {s["codec_type"]: s for s in media.probe(path)["streams"]}
    if "video" not in streams or "audio" not in streams:
        return ["video or audio track is missing"]
    video = streams["video"]
    if (video["width"], video["height"]) != (config.WIDTH, config.HEIGHT):
        problems.append(f"wrong size {video['width']}x{video['height']}")
    for kind in ("video", "audio"):
        length = float(streams[kind]["duration"])
        if abs(length - expected_seconds) > 0.15:
            problems.append(f"{kind} is {length:.2f}s, expected {expected_seconds:.2f}s")
    report = media.ffmpeg("-i", path, "-vn", "-af", "silencedetect=n=-45dB:d=1.2", "-f", "null", "-")
    return problems + _find(report, {"sound drops out": r"silence_start: ([\d.]+)"})
