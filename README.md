# Edit Desk

Make short fan edits of TV shows you own, by asking for them.

Point Edit Desk at a folder of episodes. It finds them, transcribes them with
[Whisper](https://github.com/SYSTRAN/faster-whisper), and has Claude write a **scene sheet**: every
scene with its characters, moods, a star rating and visual tags. Then you pick a character, a mood
and a song in the web page, and Claude Code finds the shots, checks them frame by frame, cuts a 9:16
edit to the beat, and writes the caption. You get a notification when it's ready.

- Runs on your own computer or home server. Your video files are only read, never changed or uploaded.
- Silent beat-cut music edits (you add the song in Instagram, TikTok or CapCut) or dialogue edits with
  typewriter captions.
- "Shortlist first": it shows you the shots it found, you tick the ones you want, then it builds.
- Optional: phone notifications (ntfy or Home Assistant) and saving to Nextcloud or any WebDAV share.

> Use it with video you have the right to use. The repo has no footage, scripts or scene sheets:
> it builds everything from your own files.

## What you need

- A computer that can stay on while it works (Linux, macOS, or Windows with Docker). Whisper runs on the
  CPU; a 22-minute episode takes a few minutes on a modern machine.
- **Claude Code** with a Claude subscription (Pro or Max) or an Anthropic API key. Each edit is one
  Claude Code run of about 10 to 40 minutes, and each episode in the scene sheet is a short run.
- Episodes as video files (mkv, mp4 ...). Names like `Show - S01E05 - Title.mkv`, `Show.S01E05.mkv`,
  `1x05 Title.mkv` or `Season 1/05 Title.mkv` work. Files with no number are added as extras.

## Set up with Docker (easiest)

```bash
git clone https://github.com/GymPartners/edit-desk.git
cd edit-desk
cp .env.example .env
mkdir data
```

Open `.env` and set two things:

1. `MEDIA_DIR=` the folder on your computer that holds your shows, e.g. `/mnt/media/tv`.
2. `CLAUDE_CODE_OAUTH_TOKEN=` a Claude token. Install Claude Code anywhere
   (`npm install -g @anthropic-ai/claude-code`), run `claude setup-token`, and paste what it prints.
   Or set `ANTHROPIC_API_KEY=` instead.

Then:

```bash
docker compose up -d --build
```

Open **http://localhost:4013** (or the computer's IP from your phone).

## Set up without Docker (Linux or macOS)

Install Python 3.9+, ffmpeg and Node.js 18+, then Claude Code, and sign in once:

```bash
npm install -g @anthropic-ai/claude-code
claude          # sign in, then type /exit
```

Then:

```bash
git clone https://github.com/GymPartners/edit-desk.git
cd edit-desk
./setup.sh      # checks the tools, makes the Python venv and .env
./run.sh        # starts the web page and the worker
```

Open **http://localhost:4013**. To keep it running in the background on Linux, use
`./setup.sh --service` (a systemd user service) instead of `./run.sh`.

Set `MEDIA_ROOT=` in `.env` to the folder the Browse button should start in (default: your home folder).

## Use it

1. **Add a show.** Type its name, click **Browse** and pick the folder with its episodes, choose a style,
   and click **Add and start**. The progress bar shows the steps: finding episodes, Whisper, then the
   scene sheet one episode at a time. You can ask for edits as soon as the first episodes are in the sheet.
2. **Ask for an edit.** Pick a character, one or more moods, maybe a look (night, rain ...), a song (or
   leave it blank and it picks one) and a length. The list on the right shows the best matching scenes
   from the sheet; tick any you definitely want.
3. **Wait for it.** It shows up under Requests with the video, where to start the song so the cuts land
   on the beat, and a caption to copy. Download it and add the music in your app.

Edits always come before indexing, so a big show indexing in the background never holds up an edit.

### Styles

| style | looks like |
|---|---|
| framed | the whole picture in the middle of a 9:16 frame, hook text above, credit and lines below |
| vertical | a full-screen 9:16 crop that follows the action |
| letterbox | a cinematic 2.35:1 band with glow and grain |

## Settings (`.env`)

| setting | what it does |
|---|---|
| `DESK_PORT` | web page port (default 4013) |
| `DESK_PASSWORD` | ask for a password in the browser (set this if the port is reachable by others) |
| `DESK_URL` | the address you open the desk on; notifications link to it |
| `MEDIA_ROOT` / `MEDIA_DIR` | where the Browse button starts / the folder Docker mounts at `/media` |
| `EDIT_DESK_COPY=1` | copy episodes into `data/cache` instead of linking (slow network drives) |
| `WHISPER` / `WHISPER_CLIP` | Whisper models for whole episodes (default `small.en`) and short clips (`large-v3`) |
| `NOTIFY` | `none`, `ntfy` (+ `NTFY_URL`) or `ha` (+ `HA_URL`, `HA_TOKEN`, `HA_NOTIFY`) |
| `WEBDAV_URL`, `WEBDAV_USER`, `WEBDAV_PASS` | save finished edits to Nextcloud or any WebDAV share |
| `CLAUDE_MODEL` | pick a Claude model for the runs |
| `GEMINI_BIN` | also offer the Gemini CLI as a builder in the form |
| `STRIP_DASHES` | `1` (default) swaps em and en dashes in captions for plain punctuation |

**Phone notifications with ntfy:** install the ntfy app, subscribe to a long random topic name, then set
`NOTIFY=ntfy` and `NTFY_URL=https://ntfy.sh/<that-topic>`.

## Make it yours

- **Caption and text style:** edit the "House style" section in [`AGENT.md`](AGENT.md).
  That file is the full set of instructions Claude follows for each edit.
- **Scene sheet rules:** [`SHEET_BUILDER.md`](SHEET_BUILDER.md). Each episode's sheet is a plain
  text file in `data/shows/<show>/sheet/<code>.txt`; you can fix lines by hand, then run
  `bin/desk build_master <show>`.
- **Accent colour, upload folder, style per show:** `data/shows.json`.

## How it works

```
app/server.py      web page + JSON API (Python standard library only)
app/worker.py      the job loop: edit requests first, then show indexing one step at a time
app/index.html     the page
engine/            the video tools Claude uses (all ffmpeg):
  quote.py           framed layout, music or dialogue with typewriter captions
  build.py           vertical 9:16 crop edits
  letterbox.py       2.35:1 cinematic edits
  window.py          split a stretch of an episode into exact shots, with a contact sheet
  mosaic.py          whole-episode overview images
  transcribe*.py     Whisper transcripts with word timings
  guides/            scan (find episodes), find (search the sheet), says (search dialogue),
                     used_shots (keep footage fresh), build_master (sheet -> master.json)
  tools/             cut_level, verify_audio, hitsheet
bin/desk           runs any engine tool: `bin/desk find myshow tony sad`
AGENT.md           what Claude does for an edit
SHEET_BUILDER.md   what Claude does for one episode of the scene sheet
data/              everything you make (not in git): cache, transcripts, sheets, edits, requests
```

Each edit request is a folder in `data/requests/<id>/` with `request.json`, `result.json` and
`log.txt` (the full Claude output), so you can see what it did and why.

## Troubleshooting

- **"No agent found"**: Claude Code isn't on the PATH, or (Docker) the token isn't set in `.env`.
- **Docker: permission denied in /data**: make the `data` folder yourself before the first
  `docker compose up` (`mkdir data`), or set `UID=` in `.env` to your user id (`id -u`).
- **A show says "needs a look"**: the folder had no video files, or a step failed. The error is on the
  show's panel; the full log is `data/shows/<show>/index.log`. Click **Try again**.
- **An episode was skipped**: Whisper or the sheet failed twice on it. See `index.log`. Fix it and click
  **Try again** on the show.
- **An edit failed**: open `data/requests/<id>/log.txt`.

## Licence

MIT. The fonts in `engine/fonts` (Courier Prime, Montserrat) are under the SIL Open Font License.
