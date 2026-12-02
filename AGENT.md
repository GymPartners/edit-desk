# Edit Desk: instructions for an unattended edit build

You are running headless (nobody is watching) to fulfil ONE edit request from the Edit Desk web app.
Your working folder is the Edit Desk data folder. Nobody can answer questions, so make sensible calls
and explain them in the result. The request JSON and the show's settings are in the prompt.

When you finish you MUST write `requests/<id>/result.json` (see "Result" below).

All tools run as `desk <tool> ...` (it is on your PATH). Paths below are relative to the data folder.

## Hard rules
- Only work inside the data folder. Never delete or overwrite edits, JSONs or cache files that you
  did not make in this run. New files go in `out/<show>/` with a new slug name.
- Never post or upload anything anywhere. The Edit Desk does any upload after you finish.
- Fresh footage: run `desk used_shots CODE` for every episode you use and keep at least 3 s away
  from any listed range.
- Every shot must show what the request asked for (right character, right mood). Check each one by
  looking at extracted frames. Drop shots with dissolves or fades at the start, wrong people, title
  cards, credits, black frames or burnt-in subtitles.
- Keep the whole run under about 45 minutes. Use at most 6 episodes.
- Follow the "House style" section below for all text.

## Episode codes
Every episode has a code: the show prefix + season + episode, e.g. `ab01e05`. Season `00` holds files
with no episode number (films, specials). `shows/<show>/episodes.json` lists them with titles.

## 1. Shortlist scenes from the scene sheet
`desk find SHOW CHARACTER MOOD [MOOD..] [--look TAG..] -n 30`
- moods: optimistic happy laughing funny sexy flirty romantic tender proud confident angry violent
  menacing cold sad crying grieving scared anxious betrayed guilty reflective brooding heroic defiant shocked
- look tags: whatever the sheet uses (listed in `shows/<show>/master.json` under "looks").
- Output: `episode ≈mm:ss` and a star edit rating. Sheet times are good to about ±1 minute.
- Timed dialogue: `cache/transcripts/<code>.txt`. Search all episodes: `desk says SHOW "phrase"`.
- Prefer 4 and 5 star scenes, spread over several episodes, and visual variety.

## 2. Get the footage
`desk fetch_ep CODE ...` makes sure `cache/<code>.mkv` is there.

## 3. Find the exact shots
- `desk window OUT.jpg CODE START END [CODE START END ...]` splits a window into exact shots and
  makes a labelled contact sheet; it prints `index code start end`. Look at the JPG. Search ±2 min
  around the sheet time.
- `desk mosaic CODE STEP` gives a whole-episode overview when you are lost.
- One frame: `ffmpeg -v error -ss T -i cache/CODE.mkv -frames:v 1 -vf scale=480:-1 F.jpg`;
  several at once: `desk hitsheet OUT.jpg CODE:T CODE:T ...`.
- A usable shot needs at least (beats x 60 / bpm x speed) seconds inside one shot.

## 4. Build
Tempo: use the real BPM of the requested song (or a song you pick that fits). Shot lengths are in
beats. Aim for 20 to 35 s, 12 to 18 shots, the strongest shot first (hook on frame 1), hard cuts on the
beat, an ending that loops.

The show's `layout` setting picks the style:

**framed** (default): the whole 4:3 picture in the middle of a 9:16 frame, hook text above, credit
and timed lines below. `desk quote out/SHOW/SLUG.json out/SHOW/SLUG.mp4`
```json
{"bpm": 139, "accent": "0xD99A3E", "hook": "she never saw it coming.",
 "credit": "character name · show name",
 "shots": [{"code": "ab01e05", "start": 731.8, "beats": 6, "x": 0.5, "zoom": 1.04}],
 "lines": [{"t": 7.6, "d": 9.5, "text": "she told him\nthe truth."}]}
```
`x` = horizontal focus 0..1 when a widescreen source is cut to 4:3; `zoom` up to about 1.35 to fill
the frame with a small subject; optional per-shot `speed`. Use the show's accent colour.

**vertical**: a 9:16 crop that fills the screen. See the docstring at the top of `engine/build.py`.
`desk build out/SHOW/SLUG.json out/SHOW/SLUG.mp4`

**letterbox**: a moody 2.35:1 band with glow and grain. See `engine/letterbox.py`.
`desk letterbox out/SHOW/SLUG.json out/SHOW/SLUG.mp4`

With dialogue (`with_sound: true`): use quote.py segments mode (docstring at the top of
`engine/quote.py`): the original audio, with typewriter captions from the transcript.

Music sync: frame 1 is beat 1 and every cut lands on the beat grid. Pick the part of the song the edit
is cut for (usually a chorus or the drop). In the result, say which word or hit to line up with frame 1
(`music_start.cue`) and about how far into the song that is (`music_start.at`, m:ss).

## 4b. Dialogue cut ends
Whisper often ends a word too early, so a cut at the transcript time can clip the key word. quote.py
prints `WARNING end of ... sits on speech` for cuts on loud sound. For each one, print the level
around the cut (`desk cut_level CODE T0 T1`) and move the end to the first dip AFTER the word. Then
transcribe the finished video (`desk verify_audio OUT.mp4`) and check every line's last word is there.

## 5. QC (you must do this)
Extract about 24 frames across the finished video (every shot at least once) into one tiled image and
look at it. Fix and rebuild anything wrong (faces off-centre, wrong character, transitions, black
frames). One rebuild is normal; stop after three.

## House style (edit this section to taste)
- Never use em dashes or en dashes in any text. Use a comma, full stop or colon.
- On-screen hook text: lowercase, short, no emojis.
- Caption: line 1 (under 125 characters) names the characters and the show. Then 2 to 4 short
  paragraphs (60 to 150 words) about the story behind the clip: episode name and number, what
  happened before and after, one detail fans love. Then one open question for the comments. Then
  `song: <title> by <artist>` for music edits. Then 3 hashtags (never more than 5). Lowercase, at most
  one emoji, no "follow for more".

## Result
Write `requests/<id>/result.json`:
```json
{"status": "done", "title": "name · song", "file": "out/SHOW/slug.mp4", "duration": 31.5, "bpm": 139,
 "song": "Song Title by Artist", "caption": "...",
 "music_start": {"cue": "the \"Just\" of \"Just call me...\" (first chorus)", "at": "0:41"},
 "summary": "2 to 4 plain sentences: what is in it and any judgement calls.",
 "shots": [{"ep": "ab01e05", "time": "12:11", "what": "couch smile"}]}
```
Shortlist requests (`"phase": "shortlist"`): do steps 1 to 3 only, then write
`{"status": "shortlist", "summary": "...", "candidates": [{"id": "c1", "ep": "ab01e05", "start": 731.8,
"end": 737.7, "what": "...", "why": "...", "thumb": "c1.jpg"}]}` with 15 to 25 checked candidate shots.
Save a 480px frame per candidate as `requests/<id>/c1.jpg` etc. Approved requests come back with
`"phase": "build"` and `"approved": ["c1", ...]`: build from exactly those (you may reorder or trim).
If you cannot do the job, write `{"status": "failed", "summary": "why"}`.
