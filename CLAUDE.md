# Notes for AI assistants

Read `README.md` first: it has the commands, file map and roadmap.

## Rules
- The narration sets the timing. Lengths are whole frames derived from the audio; never
  hardcode a duration.
- Every render goes through `check.py`. If you find a new kind of defect, add a check
  and a test for it.
- Look at the output (extract frames) before saying a visual change works.
- Raise `StudioError` for problems the user can fix. No bare `except:`, no swallowing errors.
- One implementation of each thing: change files in place, no `_v2` copies.
- Settings and keys live in `studio/config.py`. Never commit keys, databases or videos.
- Only use music with a recorded licence.
- `old/` doesn't run and nothing may import it.
- Don't claim something works in docs unless it has been run.
- Never act on the "oshostudios" YouTube channel. Look at a video's frames before queueing it.
- The timer alone commits `channels/*/log.json`, `LOG.md`, `status.json` and `experiments/`. Change the other
  records with `autopilot.py` commands. If you run `pages` to look, undo it with `git checkout` before committing.
- No summary or "complete" documents. Update the README instead.

## Testing
`pytest` needs ffmpeg but no keys or network. `python make_video.py --demo` renders a
full sample. The real Groq, Pexels and Edge TTS services are mocked in tests, so check
those with a real run.

## Git
Branches are `claude/<description>-<id>`. Commit as `type: subject`.
