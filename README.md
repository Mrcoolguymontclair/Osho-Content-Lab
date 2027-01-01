# Osho Content Lab

Makes YouTube Shorts: animal comedy, funny-clip videos and factual countdowns. It writes
the script, records the voice, finds footage, and renders a captioned 1080x1920 video.

## Goal

Give the app a channel and a rough idea of what it's about. It works out what that audience likes,
makes videos people choose to watch, posts them, learns from the results and keeps getting better.
It runs for months without help, and it can do the same for the next channel.

The app is the product; RankRiot is where it is proven. It is for the owner's channels only for
now, so work goes into the videos rather than accounts or a polished interface.

| # | It can... | True when... | On 25 December 2026 |
|---|---|---|---|
| 1 | Make good videos alone | 9 in 10 are good enough to post with no edits | Far off: most of the queue was edited by hand |
| 2 | Come up with its own ideas | It fills a week of posts, and they do as well as ideas picked by hand | Partly: it writes scripts, but most ideas are chosen for it |
| 3 | Catch its own mistakes | No broken, wrong or repeated video goes out in 100 posts | Good checks, but every video is still looked at |
| 4 | Run itself | It goes 30 days with no help from a person or Claude | Built, nothing posted yet |
| 5 | Learn from results | Each month's videos beat the last month's, and it can show why | Tests are scored automatically; what to change is decided for it |
| 6 | Grow a channel | Views and subscribers rise 3 months in a row | Not proven |
| 7 | Do it again | A second channel on a different topic grows too, with no new code | Not tried |
| 8 | Stay safe and cheap | No YouTube strikes, only licensed footage and music, close to $0 a month | On free services so far |

Work on 1 first, then 5, then 7, which is the real proof: one channel growing could be luck. The
targets are first guesses. It never copies other people's videos, buys views, posts spam or makes
up facts.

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
| Mock nature documentary, timed quiz, captions with no voice | `python make_video.py --script my-script.json` |

The last three have no writer yet: the app makes them from a script you write. Their `"format"` is `documentary`,
`quiz` or `captions`; `tests/test_formats.py` has an example of each. A quiz's facts are checked like a countdown's.
A writer gets built for the ones that do well.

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
| `comedy.py` | Finds clips first, shows the writer every approved joke and drafts five per animal; a second model picks, badly, so check `unused_drafts` |
| `clips.py` | The funny clip library and the videos cut from it |
| `voice.py` | Narration with a timestamp for every word |
| `footage.py` | Finds Pexels clips; an LLM keeps only those whose description fits the subject |
| `pipeline.py` | Sets all timing from the narration, cuts and renders |
| `captions.py` | Title, ranking list, reveal cards, word-by-word captions |
| `audio.py` | Mixes voice, ducked music and reveal sounds |
| `autopilot.py` | Runs a channel: queue, experiments, posting, stats |
| `numbers.py` | Keeps every number YouTube gives |
| `pages.py` | Turns a channel's records into `LOG.md` and a page per experiment |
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
   - ~~Mock nature documentaries, timed quizzes, captions over clips~~ built, but not their writers
4. Publishing: RankRiot's timer uploads for real. The dashboard's private uploads are only tested
   against a stand-in for YouTube
5. Run RankRiot: experiments and daily app improvements. running since 25 December 2026
6. Automation: part of step 5

### Running a channel

`channels/<name>/` holds `plan.json` (status, experiments), `queue/` (reviewed scripts waiting
to post) and `log.json` (what was posted, by which version of the app, its views over time and its
stats). `reviews.json` records what the app got wrong in videos that were rejected or edited,
`changes.json` every app change with the evidence for it, and `sessions.json` the work done and
how long it took.

`numbers/` keeps everything YouTube says about the videos, for good (`studio/numbers.py`):

| File | What | How often | Can YouTube give it again later? |
|---|---|---|---|
| `readings-<month>.jsonl` | Views, likes and comments of every video, and the channel's totals | Every hour for a video's first 3 days, then daily | No |
| `videos/<post id>.json` | Each day's views, minutes, likes, shares, subscribers won and lost; where people leave; where they came from; countries; subscribed or not | When 3, 14, 28 and 90 days of its life are finished | Yes |
| `channel.json` | Viewers' ages, devices, countries and sources for the whole channel | Monthly | Yes |
| `reach/<date>-<id>.csv` | How often covers were shown and clicked, as YouTube sends it | Daily | Only for 60 days |

Dates in the stats are YouTube's, which run on Pacific time. The stats that decide an experiment are saved once,
only after YouTube has published the last day they cover, with their dates beside them. Comments are deleted 30
days after a video goes up, and no names are ever kept.

**To read it, start at [`LOG.md`](channels/rankriot/LOG.md).** It has the totals and one line per
experiment, linking to a page for each: question, prediction, videos, result, decision, app change
and next question. The timer rebuilds these pages from the files above on every run, so don't edit
them. [The live dashboard](https://mrcoolguymontclair.github.io/Osho-Content-Lab/) (`docs/index.html`) shows the same data: it reads `status.json`, which the timer
also writes on every run. `autopilot.py` works on the files, and
`.github/workflows/autopilot.yml` tries every hour from 13:17 to 23:17 UTC and posts at most four a day,
at least 2h45m apart. Overnight it only reads the numbers. `clock.yml` starts it: a job that waits an hour, starts the
autopilot, then starts its own next hour. The wait is a 60 minute timer on the repository's `clock`
environment (Settings → Environments). GitHub's own schedule, often hours late, is only the backup.
**Run workflow** on the Autopilot page of Actions does the same by hand.
The dashboard also reads the views from YouTube when you open it and every 5 minutes, with a key saved in your browser. The page is public, so never
put a key in the file.

```bash
python make_video.py --format monologue "pigeon"        # make it, then watch it
python autopilot.py rankriot look output/<folder>       # one picture of its frames
python autopilot.py rankriot approve output/<folder>    # or: reject ... --why "..."
python autopilot.py rankriot add output/<folder> --experiment e001 --arm b
python autopilot.py rankriot add output/<folder>        # no experiment: goes to the reserve
python autopilot.py rankriot covers                     # every queued cover, in output/covers.jpg
python autopilot.py rankriot report
python autopilot.py rankriot pause                      # and `run` to start; push to take effect
```

`add` transcribes the video and refuses it if under 90% of the script can be heard.

**Connecting a channel** (once, in any browser)
1. In [Google Cloud](https://console.cloud.google.com), signed in with any Google account, make
   a project (it doesn't have to be the channel's account). Enable **YouTube Data API v3** and **YouTube Analytics API**.
2. Set up the sign-in screen as **External**, then publish it to **In production**. Left in
   testing, the connection dies after 7 days.
3. Create an OAuth client of type **Web application** with the redirect address
   `https://developers.google.com/oauthplayground`. Download its JSON file.
4. Open the [OAuth Playground](https://developers.google.com/oauthplayground). Under the gear,
   tick **Use your own OAuth credentials** and paste the client's ID and secret. In step 1 enter
   `https://www.googleapis.com/auth/youtube https://www.googleapis.com/auth/yt-analytics.readonly`,
   authorize **as the channel's account**, and pick the right channel. In step 2 press **Exchange** and copy the refresh token.
5. In the repository's Settings → Secrets and variables → Actions, add `YOUTUBE_CLIENT` (the
   whole JSON file), `YOUTUBE_TOKEN_RANKRIOT` (the refresh token) and `PEXELS_API_KEY`.

The next push to `plan.json` checks the connection and makes the next video without posting it. Nothing posts until its
status is `running`.

### RankRiot plan

Claude runs the RankRiot channel through this app to reach the [goal](#goal). Claude picks ideas,
fixes jokes and approves videos today; each week should need less of that. Each experiment should
teach the app something it can use on any channel.
It has posted for real since 25 December 2026: posts, covers, the banner and view counts all work on
YouTube. Who stayed and how much they watched can be read too, shown on an old video; no new
video's numbers are out yet.

**Old videos:** `hide_old` in `plan.json` sets videos from before a date to private, never deletes
them, and lists each one with its views in `log.json`. It hides nothing if it finds more than `most`.

**Starting point,** read from YouTube on 25 December 2026: the first version left 247 public videos,
posted from 29 December 2025 to 21 January 2026, many of them repeats. 6,034 views in total, a median
of 1, a best of 969.

**Who does what**
- `autopilot.yml` on GitHub Actions posts, reads stats, runs the checks and sends the backup report, on a timer.
  It needs no Claude and no personal computer.
- A daily scheduled Claude session reads results, improves the app, and refills the queue. It
  makes each video, looks at its frames, and queues only the good ones, as scripts with their
  exact clips. GitHub renders the video again from the script just before posting.

**One cycle**

| Step | Time |
|---|---|
| Write, render and review 24 videos (12 of A, 12 of B) | about 2-4 hours, over several sessions |
| Post them, 4 a day, alternating | 6 days |
| Let the last ones collect views | 2 days |
| Wait for YouTube to publish the stats | about 2-3 days, to be measured |
| Compare, record, change the app | about 1 hour |

A result takes about 11 days, but cycles overlap: a new one starts every 6 days. What one
teaches reaches the videos about two cycles later.

**Improving the app**
- Every session logs what got in the way: jokes thrown out and why, edits by hand, wrong
  footage, false alarms, slow steps.
- The worst one is fixed, with a test, before new videos are made. At least one a cycle.
- Tracked in `LOG.md`: share of scripts usable without edits, minutes of work per posted video, and
  videos rejected after passing every check. All three should improve. The last two are counted from
  26 December 2026.
- Every edit or rejection names the app's main fault (`--fault`) and says what was wrong.
- A change that could affect viewers starts with a new experiment, never in the middle of one.
- First up: a better share of usable jokes (number 1 in the goal).

**Each experiment's record:** the row of the goal table it serves, a prediction, and what each outcome would change, are written before its
videos can be queued, and can't be changed once one is up. When the result is in, `decide` records
what it taught, the app change and the next question. Until then no new experiment can be filled.

**Deciding a winner** (fixed before posting)
- Main measure: share of views that go past the first seconds (`engagedViews / views`), each
  video over its own first 2 days. Then average percentage watched. Tests of what comes later in a video, such
  as its ending, are judged the other way round (`--measure watched`).
- B wins by beating A by at least 10%, with under a 10% chance of luck (permutation test on the averages), and
  not being clearly worse on percentage watched. Otherwise it's a tie.
- Videos with under 50 views don't count. Fewer than 8 left on a side means "not enough reach".
- Each side gets 12 videos, and nothing is decided before all 24 are in. It was 6 until 27 December 2026,
  changed before any experiment had results.

**Choosing what to test:** every idea is scored before it can become a test: `idea "<question>" --goal --gain
--chance --days --why`. Score = how much it could help (1-5) x the chance that it helps (%) / the days it adds. The
best score goes next, or the session says why not. The list is on the dashboard and in `LOG.md`. The numbers are
guesses, written down so they can be compared, and checked against results later.

**Kinds of video before details:** a different kind of video could multiply views, while a title or an ending
adds to one. So while the best kind isn't known, tests of details wait: `wait e002 --experiment e004` holds
e002's videos back until e004 is decided. The reserve posts before them.

**Rounds** compare several kinds at once: `round e004 --sides "..." "..." "..."`, 8 videos of each, taking turns.
Sides are ranked by the share who stay x the share they watch; a side where half the videos or more have under 50 views
isn't scored. 8 each only shows big differences, so a round proves nothing alone: its best two meet in a
normal test. Longer videos are harder to finish, so seconds watched and views are shown beside the score.

**Two tests on the same videos:** `pair e003 --experiment e002` tests a second question on videos the first
one already needs. It is only allowed when the two are judged on different numbers (`--measure stayed` or
`watched`), and before either has a video up. Each side of one is split evenly over the sides and posting times
of the other, and the page shows all four groups, in case one change only works with the other. No more than two at once.

**Is 12 a side enough?** `LOG.md` works it out from how much our own videos vary, as soon as one side
has stats on 4 of them. No test is stopped early because one side looks ahead: early leads are often luck.

**Built in before the first post** (from measuring our own videos)
- Joke rankings said the title and "Number five" aloud, so the first joke started 4.8 seconds in.
  Now only the animal's name is spoken, it starts at 0.8 seconds, and the title on screen carries the premise.
- They have 3 animals, not 5, so they run about 17 seconds instead of 36, close to monologues (19), and the first experiment is fairer.
- Each video opens on its first clip's liveliest moment.
- No more than 3 queued or recent titles may start with the same two words.

**Covers:** each video gets a cover: a sharp frame of its liveliest moment with the title in big
letters. YouTube shows it in search, on the channel page and on the home page, not to people swiping
through Shorts. It is set after YouTube finishes processing the video, and retried for 2 days. When
the words hide the animal, add `"cover": {"up": 250}` to its queue file to slide the picture up
(`"item": 1` picks the second animal instead).

**Chasing hits:** a video with 3 times the usual first-day views (and at least 100) is a hit once
there are 5 others to compare it to. The report names it, a session makes 3 more like it within 2
days (`add --follows <id>`), and they may take one post in four. The rest stay on experiments.

**Two kinds of test:** posting tests ask viewers, and mostly serve goals 2, 5 and 6. Goals 1 and 3 need tests
of the app itself.

**App tests** put the old version of the writer against the new one: `experiment e003 --old <commit> --new <commit>`.
Side A's scripts come from the old version, side B's from the new:
`git worktree add ../old <commit>`, then `make_video.py --script-only` in there. Neither side may be edited
by hand, so the page also shows how many drafts of each side passed as written. Both sides are rendered
by the current app, so this tests writing, not looks or sound.

**Weekly audit:** every Sunday the session asks what could fail silently, what could mislead the
experiments and what could hurt the channel, tests each one for real, and fixes or lists it here.

Known risks, 27 December 2026:
- **Tests can still miss things.** In a simulation with a guessed medium spread, 12 videos a side found a real
  20% gain 82% of the time (58% with 6), but a 10% gain only a third of the time. A tie means "not proven",
  not "no difference". `LOG.md` replaces the guess with real numbers once they are in.
- **YouTube won't pay for videos that look mass-produced from a template,** and calls AI-made ones out by
  name. One voice, one layout and 4 posts a day is close to that. It matters once the channel could earn.
- **No comments yet.** They are read on every run with a public-data key (secret `YOUTUBE_API_KEY`); the first 4
  videos had none on 27 December 2026. Nothing acts on them alone.
- **The queue needs Claude.** No video has passed without edits, so posting stops once the queue is empty.
- **The goal has no numbers for growth,** so nothing says when to drop a format.

**If Claude is unavailable**
- A reserve of 28 reviewed videos is kept. When the queue is empty, posting continues from it.
- After 3 days without Claude, posting drops to 1 a day. The reserve then lasts about 19 days.
- Unreviewed videos are never posted. When the reserve is empty, posting waits.

**Reports:** a weekly email with what was posted, results, app changes and problems. GitHub
opens an issue with the numbers if Claude hasn't sent one.

**When something breaks:** reads that hit a fault at Google are tried again for about a minute and a half. If two runs
in a row fail, the second opens a GitHub issue called "RankRiot has a problem" assigned to the
owner, which GitHub emails, and closes it when a run works again. **Run workflow** with "Fail on purpose"
tests it. Every plan change also reads an old video's stats, so a broken permission shows up early.

**What Claude may change:** the owner has given it full control of every channel on the project's
Google account, new channels included, **except "oshostudios", which nothing may touch**. The
code refuses any channel whose name or handle starts with that. YouTube lets apps change a
channel's description, keywords, banner and playlists. Names, profile pictures and new channels
can only be done on YouTube's own site, signed in. `brand.json` and `banner.jpg` in the channel's
folder hold its look; the timer puts them up when they change.

**Limits:** 4 posts a day until an experiment shows more is better. No clips without permission,
no unproven facts, no faked engagement, nothing deleted from the channel, no channel but
RankRiot. Posting pauses, with an email, if YouTube removes or rejects a video.

`old/` holds the first version's code for the later phases. It doesn't run.
