"""Thin ffmpeg helpers."""
from __future__ import annotations

import json
import shutil
import subprocess
import wave
from pathlib import Path

import numpy as np

from .config import SAMPLE_RATE, StudioError


def sheet(video: Path, out: Path) -> Path:
    """One picture with a frame from every second, for a quick look."""
    ffmpeg("-i", video, "-vf", "fps=1,scale=216:-1,tile=10x5", "-frames:v", 1, "-update", 1, out)
    return out


def ffmpeg(*args: object, cwd: Path | None = None, timeout: int = 600) -> str:
    """Run ffmpeg, returning its log. Raises with the useful end of the log."""
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        raise StudioError("ffmpeg/ffprobe not found. Install ffmpeg first.")
    command = ["ffmpeg", "-hide_banner", "-nostdin", "-y", *map(str, args)]
    result = subprocess.run(
        command, cwd=cwd, timeout=timeout, capture_output=True, text=True, errors="replace"
    )
    if result.returncode:
        raise StudioError(f"ffmpeg failed: {result.stderr[-900:]}")
    return result.stderr


def liveliest(path: Path, latest: float, seconds: float = 1.5) -> float:
    """When, up to `latest`, the subject moves most over the next `seconds`.

    Movement in part of the picture counts; the whole picture moving is only the camera.
    """
    rate, size, block = 5, 80, 10
    latest = min(latest, 20.0)  # reading a whole long clip takes too long
    result = subprocess.run(
        ["ffmpeg", "-v", "error", "-nostdin", "-t", f"{latest + seconds:.2f}", "-i", str(path), "-an", "-vf",
         f"fps={rate},scale={size}:{size},format=gray", "-f", "rawvideo", "-"], capture_output=True, timeout=300)
    if result.returncode:
        raise StudioError(f"Can't read {path}: {result.stderr[-300:]!r}")
    frames = np.frombuffer(result.stdout, np.uint8).reshape(-1, size, size).astype(float)
    window = round(rate * seconds)
    if latest <= 0 or len(frames) <= window + 1:
        return 0.0
    change = np.abs(np.diff(frames, axis=0)).reshape(-1, size // block, block, size // block, block).mean((2, 4))
    flat = change.reshape(len(change), -1)
    alive = np.percentile(flat, 90, axis=1) - np.median(flat, axis=1)
    totals = np.convolve(alive, np.ones(window), "valid")[:int(latest * rate) + 1]
    return float(np.argmax(totals)) / rate


def pictures(path: Path, start: float, seconds: float, rate: int, look: str) -> bytes:
    """Frames of a stretch of video as JPEGs, one after another."""
    result = subprocess.run(
        ["ffmpeg", "-v", "error", "-nostdin", "-ss", f"{start:.2f}", "-t", f"{seconds:.2f}", "-i", str(path), "-an",
         "-vf", f"fps={rate},{look}", "-c:v", "mjpeg", "-q:v", "2", "-f", "image2pipe", "-"],
        capture_output=True, timeout=300)
    if result.returncode:
        raise StudioError(f"Can't read {path}: {result.stderr[-300:]!r}")
    return result.stdout


def probe(path: Path) -> dict:
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)],
        capture_output=True, text=True, timeout=60,
    )
    if result.returncode:
        raise StudioError(f"Unreadable media file {path}: {result.stderr[-300:]}")
    return json.loads(result.stdout)


def duration(path: Path) -> float:
    return float(probe(path)["format"]["duration"])


def read_audio(path: Path, channels: int = 1) -> np.ndarray:
    """Decode any audio file to float32, shape (samples, channels)."""
    result = subprocess.run(
        ["ffmpeg", "-v", "error", "-nostdin", "-i", str(path), "-vn", "-f", "f32le",
         "-ac", str(channels), "-ar", str(SAMPLE_RATE), "-"],
        capture_output=True, timeout=300,
    )
    if result.returncode or not result.stdout:
        raise StudioError(f"Can't decode audio {path}: {result.stderr[-300:]!r}")
    return np.frombuffer(result.stdout, dtype=np.float32).reshape(-1, channels)


def write_wav(path: Path, samples: np.ndarray) -> None:
    data = (np.clip(samples, -1, 1) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as out:
        out.setnchannels(samples.shape[1])
        out.setsampwidth(2)
        out.setframerate(SAMPLE_RATE)
        out.writeframes(data.tobytes())
