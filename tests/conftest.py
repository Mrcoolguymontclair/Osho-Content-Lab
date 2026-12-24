import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from studio import config  # noqa: E402


@pytest.fixture(autouse=True)
def sandbox(monkeypatch, tmp_path):
    """No test touches real keys, output, cache or music, or waits on a retry."""
    monkeypatch.setattr(config, "OUTPUT_DIR", tmp_path / "output")
    monkeypatch.setattr(config, "CACHE_DIR", tmp_path / "cache")
    monkeypatch.setattr(config, "CHANNELS_DIR", tmp_path / "channels")
    monkeypatch.setattr(config, "TOKENS_DIR", tmp_path / "tokens")
    monkeypatch.setattr(config, "CLIPS_DIR", tmp_path / "clips")
    monkeypatch.setattr(config, "MUSIC_DIR", tmp_path / "music")
    monkeypatch.setattr(config, "_file_values", lambda: {})
    monkeypatch.setenv("GROQ_API_KEY", "test")
    monkeypatch.setenv("PEXELS_API_KEY", "test")
    monkeypatch.setattr("time.sleep", lambda seconds: None)
