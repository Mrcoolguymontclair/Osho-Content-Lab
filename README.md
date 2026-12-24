# Osho Content Lab

Makes narrated countdown videos for YouTube Shorts. Give it a topic; it writes the
script, records the voice, finds footage, and renders a captioned 1080x1920 video.

## Setup

You need Python 3.9+ and ffmpeg (`brew install ffmpeg` or `apt install ffmpeg`).

```bash
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
python make_video.py --demo
```

The demo needs no keys. It uses a fake voice and test patterns to prove the install works.

For real videos, copy `.env.example` to `.env` and add your free
[Groq](https://console.groq.com/keys) and [Pexels](https://www.pexels.com/api/) keys.
An existing `.streamlit/secrets.toml` works too.

## Use

```bash
python make_video.py "deadliest roads in the world"
```

Better: write the script first, check its facts, edit it, then render it.

```bash
python make_video.py "deadliest roads in the world" --script-only
python make_video.py --script output/drafts/the-title.json
```

Each video gets a folder in `output/` with the video, its script, and a manifest
listing the footage used and who filmed it.

## How it works

`make_video.py` runs `studio/`:

| File | Job |
|---|---|
| `script.py` | Writes the script with an LLM; rejects and retries bad ones |
| `voice.py` | Narration with a timestamp for every word |
| `footage.py` | Finds Pexels clips; an LLM keeps only those whose description fits the subject |
| `pipeline.py` | Sets all timing from the narration, cuts and renders |
| `captions.py` | Title, ranking list, reveal cards, word-by-word captions |
| `audio.py` | Mixes voice, ducked music and reveal sounds |
| `check.py` | Inspects the finished file for frozen or black picture, silence, wrong length |
| `demo.py` | Offline stand-ins for the voice and footage |

Run the tests with `pytest`. They render real videos, so they take about a minute.

## Roadmap

1. ~~Clean up~~ done
2. ~~Video maker~~ done, and run against the live Groq, Pexels and Edge TTS services
3. Content: pick a niche, check facts against sources, check footage by looking at it
4. Publishing: approve videos in a dashboard, upload as private first, about one a day
5. Learning from real YouTube retention data
6. Automation, once the videos are good

**Idea to explore:** a funnier genre that could be easier to automate, because it
doesn't depend on facts being accurate. Example: https://www.youtube.com/shorts/bsVvbcmulj8

Uploading is not connected yet. `old/` holds the first version's code for it.
