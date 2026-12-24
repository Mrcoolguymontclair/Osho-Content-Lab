# Music

With nothing here, each video gets an original synthesised beat, which nobody can
claim. To use your own track, put the file in this folder and list it in
`music_library.json` **with a `license`**:

```json
{"filename": "track.mp3", "license": "CC BY 4.0", "credit": "Title by Artist, link, CC BY 4.0",
 "mood": "funny"}
```

`credit` goes into the video's `description.txt`. `mood` is `funny` (comedy and clips) or
`tense` (factual countdowns); leave it out to allow both. Kevin MacLeod's tracks at
incompetech.com are free if you credit him, and suit the funny formats.

Entries without a `license` are ignored. That includes the commercial songs
already listed, which would risk copyright claims.
