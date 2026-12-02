# Scene sheet builder: one episode

You are running headless to add ONE episode to a show's scene sheet. The Edit Desk uses the sheet
to find scenes by character, mood and look. Your working folder is the Edit Desk data folder. Tools
run as `desk <tool>`. The show, the episode code and its title are in the prompt.

## Inputs
- `cache/transcripts/<code>.txt`: the timed dialogue ("m:ss.s  line"), made by Whisper.
- `cache/<code>.mkv`: the episode. `desk mosaic <code> 6` makes contact sheets in `review/` with a
  frame every 6 s and its time. Look at them: they show who is on screen and what the scenes look like.
- `shows/<show>/cast.txt`: character ids so far ("id | Display Name"). Reuse these ids.
- If you can look things up on the web, a synopsis of the episode helps you name the characters.
  This is optional.

## Output 1: `shows/<show>/sheet/<code>.txt`
One line per scene, 8 to 25 scenes per episode, in time order:
```
code | m:ss | characters | place | what happens | moods | rating | look
```
- `m:ss`: when the scene starts, from the transcript or the mosaic.
- `characters`: comma-separated lowercase ids (one word, e.g. `tony`, `drfreeze`).
- `place`: a few words.
- `what happens`: one plain sentence, under 15 words.
- `moods`: per character, `id:mood+mood`, with intensity 1 to 3 as a suffix (default 2), joined by `;`.
  Use these moods: hope happy laugh funny sexy flirt love tender proud cocky angry violent menace
  cold sad cry grief scared anxious betrayed guilt shame reflect brooding heroic defiant high shock.
  e.g. `tony:angry3+violent;chris:scared`
- `rating`: 1 to 5, how good the scene is for a short fan edit (strong faces, emotion, motion, iconic
  moments = 5; talking heads in a corridor = 1 or 2).
- `look`: space-separated visual tags you can see, e.g. night rain rooftop skyline fight chase car
  explosion fire snow water sunset silhouette close-up crowd city-street interior. Keep tags short and
  reuse the same words across episodes.

Skip the opening titles and the end credits.

## Output 2: `shows/<show>/cast.txt`
Add a line for every new character id you used: `id | Display Name`. Do not change existing lines.

## Rules
- Only write the two files above (and scratch files in `tmp/` or `review/`).
- Never use em dashes or en dashes.
- When you are done, print one line: the number of scenes you wrote.
