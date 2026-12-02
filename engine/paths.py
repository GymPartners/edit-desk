"""Shared paths and show config for the engine and the app.

Everything you make lives under DATA (default: ./data next to this repo, or $EDIT_DESK_DATA):
  cache/<code>.mkv          episodes (symlinks or copies), cache/transcripts/ whisper output
  shows/<show>/             episodes.json, sheet/<code>.txt, master.json (the scene sheet)
  out/<show>/<slug>.mp4     finished edits (+ the edit JSON next to each one)
  requests/<id>/            Edit Desk requests and results
  review/, tmp/             contact sheets, QC frames and scratch files
"""
import contextlib, fcntl, json, os, re

ENGINE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(ENGINE)


def _load_env(path):
    """KEY=value lines from .env go into the environment (real environment variables win)."""
    if not os.path.exists(path): return
    for line in open(path):
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


_load_env(os.path.join(ROOT, ".env"))
DATA = os.path.abspath(os.path.expanduser(os.environ.get("EDIT_DESK_DATA") or os.path.join(ROOT, "data")))
CACHE = os.path.join(DATA, "cache")
TRANSCRIPTS = os.path.join(CACHE, "transcripts")
SHOWS_DIR = os.path.join(DATA, "shows")
OUT = os.path.join(DATA, "out")
REQ = os.path.join(DATA, "requests")
REVIEW = os.path.join(DATA, "review")
TMP = os.path.join(DATA, "tmp")
FONTS = os.path.join(ENGINE, "fonts")
SHOWS_FILE = os.path.join(DATA, "shows.json")  # written by the Edit Desk "Add a show" form

for _d in (CACHE, TRANSCRIPTS, SHOWS_DIR, OUT, REQ, REVIEW, TMP):
    os.makedirs(_d, exist_ok=True)


def load_shows():
    """data/shows.json: {"id": {"name", "prefix", "media", "accent", "layout", "upload_folder", "looks", "state"}}."""
    if not os.path.exists(SHOWS_FILE):
        return {}
    shows = json.load(open(SHOWS_FILE))
    for k, s in shows.items():
        s.setdefault("name", k.title())
        s.setdefault("prefix", k[:2])
        s.setdefault("accent", "#d99a3e")
        s.setdefault("layout", "framed")
        s.setdefault("upload_folder", f"Edit Desk/{s['name']}")
        s.setdefault("looks", [])
    return shows


def save_shows(shows):
    tmp = SHOWS_FILE + ".tmp"
    json.dump(shows, open(tmp, "w"), indent=1)
    os.replace(tmp, SHOWS_FILE)


@contextlib.contextmanager
def shows_locked():
    """Read, change and save shows.json while holding a lock (the app and the worker both write it)."""
    with open(SHOWS_FILE + ".lock", "w") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        shows = json.load(open(SHOWS_FILE)) if os.path.exists(SHOWS_FILE) else {}
        yield shows
        save_shows(shows)


def show_dir(show):
    d = os.path.join(SHOWS_DIR, show)
    os.makedirs(os.path.join(d, "sheet"), exist_ok=True)
    return d


def episodes(show):
    p = os.path.join(SHOWS_DIR, show, "episodes.json")
    return json.load(open(p)) if os.path.exists(p) else []


def show_for_code(code, shows=None):
    """The show id whose prefix matches an episode code like ab01e05 (longest prefix wins)."""
    shows = shows or load_shows()
    m = re.fullmatch(r"([a-z]+)(\d\d)e(\d\d)", code.lower())
    if not m:
        return None
    for k, s in sorted(shows.items(), key=lambda kv: -len(kv[1]["prefix"])):
        if s["prefix"] == m[1]:
            return k
    return None


def master_path(show):
    return os.path.join(SHOWS_DIR, show, "master.json")


def src(code):
    """The cached episode file for a code (see guides/fetch_ep.py)."""
    return os.path.join(CACHE, code.lower() + ".mkv")


_PILLAR, _SIZE = {}, {}


def size(path):
    if path not in _SIZE:
        import subprocess
        out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                              "-of", "csv=p=0", path], capture_output=True, text=True).stdout.strip()
        _SIZE[path] = tuple(int(v) for v in out.split("\n")[0].split(",")[:2])
    return _SIZE[path]


def pillarboxed(path):
    """True if a 16:9 file is really a 4:3 picture with black side bars (common for older cartoons)."""
    if path not in _PILLAR:
        import subprocess
        log = subprocess.run(["ffmpeg", "-v", "info", "-ss", "300", "-t", "8", "-i", path, "-vf",
                              "cropdetect=limit=24:round=2:reset=0", "-an", "-f", "null", "-"],
                             capture_output=True, text=True).stderr
        w, _ = size(path)
        m = re.findall(r"crop=(\d+):", log)
        _PILLAR[path] = bool(m) and int(m[-1]) < w * 0.83
    return _PILLAR[path]


def norm(path, x=0.5):
    """ffmpeg filter (with a trailing comma) that turns any source into a 1436x1080 4:3 picture:
    pillarboxed 16:9 has its bars cut off, true widescreen is cropped to 4:3 around horizontal
    focus x (0..1), and 4:3 sources (DVD rips) are scaled up."""
    w, h = size(path)
    if w / h > 1.6 and pillarboxed(path):
        return f"crop=trunc(ih*4/3/2)*2:ih:(iw-ih*4/3)/2:0,scale=1436:1080:flags=lanczos,setsar=1,"
    if w / h > 1.6:
        return f"crop=trunc(ih*4/3/2)*2:ih:(iw-ih*4/3)*{x}:0,scale=1436:1080:flags=lanczos,setsar=1,"
    return "scale=1436:1080:flags=lanczos,setsar=1,"
