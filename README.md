# Osho Content Lab

Makes YouTube Shorts: animal comedy, funny-clip videos and factual countdowns. It writes
the script, records the voice, finds footage, and renders a captioned 1080x1920 video.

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

| Format | Command |
|---|---|
| Animal joke ranking | `python make_video.py --format jokes "how they'd do as your landlord"` |
| Animal monologue | `python make_video.py --format monologue goose` |
| Funny clips with music | `python make_video.py --format clips "Animals With No Plan"` |
| Factual countdown | `python make_video.py "deadliest roads in the world"` |

Leave out the premise or the animal and the comedy formats pick their own.

**Read the script before you render it.** The writer is hit and miss, and gets facts wrong.
`--script-only` saves a draft to edit; comedy drafts include the unused jokes to swap in.

```bash
python make_video.py --format jokes --script-only
python make_video.py --script output/drafts/the-title.json
```

### Fact checking

Factual countdowns are checked against Wikipedia before they render. Every claim needs a quote
that really is in the article, with matching figures. Lines that fail are rewritten from the
article and checked again; a script you wrote yourself is checked but never reworded. If
anything is still unproven, the tool saves a draft instead of rendering.

"Unsupported" means the articles it read don't settle a claim, not that it's false. If you
have checked it yourself, add `--unproven-ok`, then tick "I checked the doubts below
myself" in the dashboard. The same goes for items whose footage may show something else. The checker can't judge the order of the ranking, and Wikipedia can be wrong.

### The funny clip library

These videos use your own library, because stock sites have almost no funny moments. Only
add clips you filmed or have permission to use; the tool won't take one without that record.

```bash
python clips.py add dog.mov --by "Sam" --permission "Sam said yes by text, 3 Jan" \
    --start 2 --end 7 --rating 4 --caption "He has done this every day since March"
python clips.py list
```

A video takes the best unused clips, about 28 seconds in total, and ends on the best one.
Write a joke caption for each: YouTube doesn't pay for compilations that add nothing.
The library lives in `clips/`, which git ignores, so back it up yourself.

Each video gets a folder in `output/` with the video, its script if it has one, a
`description.txt` with the credits to paste into YouTube, and a manifest of the footage used.

## Publish

```bash
streamlit run dashboard.py
```

Watch each video, fix its title and description, approve it, then upload it. Uploads always
go up as **private**: you make them public yourself in YouTube Studio. The limit is one a day
(`MAX_UPLOADS_PER_DAY` in `studio/config.py`). An interrupted upload resumes instead of
posting twice.

### Connect YouTube (once)

1. In the [Google Cloud console](https://console.cloud.google.com), create or pick a project
   and enable **YouTube Data API v3**.
2. Set up the consent screen under **Google Auth Platform**, with audience **External**.
3. Under **Clients**, create one of type **Desktop app**. Download its JSON and save it in this
   folder as `client_secret.json`. Git ignores it; never share it.
4. Under **Audience**, choose **Publish app** so it's "In production". In "Testing", Google
   ends your sign-in every 7 days. If the button is greyed out, add yourself as a test user
   and sign in again weekly.
5. In the dashboard, choose **Sign in to YouTube**. Google may warn that the app isn't verified;
   it's your own app, so continue. Check that the sidebar names the right channel.

## How it works

`make_video.py` runs `studio/`:

| File | Job |
|---|---|
| `script.py` | The script format; writes factual ones with an LLM and rejects bad ones |
| `facts.py` | Checks countdowns against Wikipedia and repairs what's wrong |
| `comedy.py` | Finds clips first, drafts several jokes for each, keeps the best |
| `clips.py` | The funny clip library and the videos cut from it |
| `voice.py` | Narration with a timestamp for every word |
| `footage.py` | Finds Pexels clips; an LLM keeps only those whose description fits the subject |
| `pipeline.py` | Sets all timing from the narration, cuts and renders |
| `captions.py` | Title, ranking list, reveal cards, word-by-word captions |
| `audio.py` | Mixes voice, ducked music and reveal sounds |
| `publish.py` | Approvals, Google sign-in and private uploads; `dashboard.py` is its screen |
| `check.py` | Inspects the finished file for frozen or black picture, silence, wrong length |
| `demo.py` | Offline stand-ins for the voice and footage |

### Which AI writes what

Every text model on Groq's API was compared in December 2026 on this tool's own prompts,
with the writing scored blind by one reader from two samples of each kind:

| Model | Comedy | Factual | Picking footage | Used for |
|---|---|---|---|---|
| `qwen/qwen3.8-27b` | 7.5/10 | 2.5/10 | 5 of 5 | Comedy |
| `openai/gpt-oss-120b` | 4.8 | 5.5 | 5 of 5 | Factual scripts, picking footage |
| `openai/gpt-oss-20b` | 2.8 | 1.5 | 5 of 5 | |

`gpt-oss-120b` on high reasoning and `gpt-oss-safeguard-20b` ran out of room under the free
limits and returned no scripts. `allam-2-7b` ignored the instructions. Every model invented
facts, so none can be trusted on factual scripts without a check. To try another, set
`COMEDY_MODEL` or `LLM_MODEL` in `.env`.

Run the tests with `pytest`. They render real videos, so they take about a minute.

Groq's free tier is slow for comedy: expect to wait a minute or two for a script.
A fact check takes a few minutes, and the free tier covers roughly three or four checked
countdowns a day (100 requests per model).

## Roadmap

1. ~~Clean up~~ done
2. ~~Video maker~~ done, and run against the live Groq, Pexels and Edge TTS services
3. Formats, in this order:
   - ~~Animal joke rankings, animal monologues, funny clip library~~ built
   - ~~Factual countdowns, with facts checked against Wikipedia~~ built
   - Maybe later: fake nature documentaries, quizzes with on-screen timers
4. Publishing: dashboard and private uploads built and tested against a stand-in for YouTube;
   still to do: a first real upload
5. Experiments on the RankRiot channel: planned below, not built
6. Automation: the experiment cycle, run on a schedule

### Experiment plan (RankRiot)

**Goal:** find what makes people stay. **Starting point:** the first version posted 34 videos
in January 2026, minutes apart, many of them repeats. As last recorded they had 539 views in
total, a median of 0 and a best of 186.

Claude runs the channel through this app's own commands: make, check, post, read stats. It
never edits the channel any other way.

**One cycle**
1. Write down one question, two versions (A and B), and what result would settle it, before posting.
2. Make 5 videos of each that differ only in that one thing. Post one a day, alternating A and B,
   at the same time of day.
3. Read each video's stats when it is exactly 7 days old, so older videos get no head start.
4. Compare, then record the result even if it's a failure or a tie.
5. Change the app, or how it's used, to match. The winner becomes A in the next cycle.

**What counts**
- Main measure: share of views that go past the first seconds (`engagedViews / views`), then
  average percentage watched. Raw views on a small channel are mostly luck.
- B wins only if it beats A on the main measure by at least 10%, with under a 10% chance of a
  gap that big by luck (a permutation test), and isn't clearly worse on percentage watched.
  Otherwise it's a tie, and the simpler version stays.
- A video with under 50 views says too little to use. If most of a cycle is like that, the
  finding is "not enough reach", not a winner.

**First questions, in order**
1. Joke rankings or animal monologues?
2. Start with the hook line, or straight on the first joke?
3. About 20 seconds or about 35?
4. Which premises work: jobs, homes or relationships?

**Limits:** at most one post a day. Every video is watched frame by frame and its script read
first; anything doubtful isn't posted. No clips without permission, no unproven facts, no
bought or faked engagement, nothing deleted from the channel. Posting stops, and the owner is
told, on any strike, copyright claim or YouTube warning, or after two cycles without progress.

`old/` holds the first version's code for the later phases. It doesn't run.
