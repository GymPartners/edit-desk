#!/usr/bin/env python3
"""Edit Desk web app: add a show (a folder of episodes), then ask for edits by character, mood and song.
The worker (worker.py) indexes shows and runs the edits. Everything is stored under the data folder."""
import base64, hmac, json, os, re, secrets, shutil, sys, time
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, unquote, parse_qs

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "engine"))
import paths  # noqa: E402  (also loads .env)
from worker import agents  # noqa: E402

REQ = paths.REQ
PASSWORD = os.environ.get("DESK_PASSWORD", "")
MEDIA_ROOT = os.path.abspath(os.path.expanduser(os.environ.get("MEDIA_ROOT") or "~"))
VIDEO = (".mkv", ".mp4", ".m4v", ".avi", ".mov", ".webm", ".ts", ".wmv", ".mpg", ".mpeg")
ACCENTS = ["#d99a3e", "#e5262d", "#e8b84a", "#4aa3e8", "#7bd36b", "#c46be8", "#e86ba8"]


def load_requests():
    out = []
    for d in sorted(os.listdir(REQ), reverse=True):
        p = f"{REQ}/{d}/request.json"
        if not os.path.exists(p): continue
        try: r = json.load(open(p))
        except Exception: continue
        rp = f"{REQ}/{d}/result.json"
        if os.path.exists(rp):
            try: r["result"] = json.load(open(rp))
            except Exception: pass
        res = r.get("result") or {}
        if isinstance(res, dict) and res.get("file"): r["cuts"] = cuts_for(res["file"])
        out.append(r)
        if len(out) >= 60: break
    return out


def cuts_for(mp4):
    """Cut times (seconds) of a music edit, from the edit JSON next to the video."""
    try:
        d = json.load(open(os.path.join(paths.DATA, mp4[:-4] + ".json"))); bpm = float(d.get("bpm") or 0)
        if not bpm or "shots" not in d: return []
        t, out = 0.0, []
        for sh in d["shots"]:
            out.append(round(t, 2)); t += float(sh.get("beats", 4)) * 60 / bpm
        return out
    except Exception:
        return []


def save(r):
    os.makedirs(f"{REQ}/{r['id']}", exist_ok=True)
    tmp = f"{REQ}/{r['id']}/request.json.tmp"
    json.dump(r, open(tmp, "w"), indent=1); os.replace(tmp, f"{REQ}/{r['id']}/request.json")


def public_shows():
    keep = ("name", "prefix", "accent", "layout", "upload_folder", "media", "status", "step", "error", "total",
            "transcribed", "sheeted", "scenes", "skipped")
    return {k: {f: v.get(f) for f in keep} for k, v in paths.load_shows().items()}


def new_show(b):
    name = re.sub(r"\s+", " ", (b.get("name") or "").strip())[:80]
    folder = os.path.abspath(os.path.expanduser((b.get("folder") or "").strip()))
    if not name: return 400, {"error": "Give the show a name."}
    if not os.path.isdir(folder): return 400, {"error": f"Folder not found: {folder}"}
    layout = b.get("layout") if b.get("layout") in ("framed", "vertical", "letterbox") else "framed"
    with paths.shows_locked() as shows:
        sid = re.sub(r"[^a-z0-9]", "", name.lower().replace("the ", "", 1))[:20] or "show"
        base, n = sid, 2
        while sid in shows: sid, n = f"{base}{n}", n + 1
        words = re.findall(r"[a-z]+", name.lower())
        words = [w for w in words if w not in ("the", "a", "an", "of", "and")] or words or ["show"]
        cand = ["".join(w[0] for w in words)[:3]] + [words[0][:k] for k in (2, 3, 4)]
        used = {s.get("prefix") for s in shows.values()}
        prefix = next((c for c in cand if len(c) >= 2 and c not in used), None)
        k = 2
        while not prefix:
            c = (words[0][:2] + "abcdefghijklmnopqrstuvwxyz"[k % 26] * (k // 26 + 1))
            prefix = c if c not in used else None; k += 1
        shows[sid] = {"name": name, "prefix": prefix, "media": folder, "layout": layout,
                      "accent": b.get("accent") if re.fullmatch(r"#[0-9a-fA-F]{6}", b.get("accent") or "") else ACCENTS[len(shows) % len(ACCENTS)],
                      "upload_folder": (b.get("upload_folder") or f"Edit Desk/{name}").strip()[:200],
                      "status": "new", "created": time.time()}
    return 200, {"id": sid, **public_shows()[sid]}


def count_videos(path, depth=2):
    """Video files in a folder and its subfolders (two levels, so a show folder with Season folders counts)."""
    n = 0
    try:
        for f in os.scandir(path):
            if f.name.startswith("."): continue
            if f.is_dir(follow_symlinks=True):
                if depth > 1: n += count_videos(f.path, depth - 1)
            elif f.name.lower().endswith(VIDEO): n += 1
    except OSError:
        pass
    return n


def browse(path):
    """Subfolders of a folder under MEDIA_ROOT, with a count of the video files in each."""
    p = os.path.abspath(os.path.expanduser(path or MEDIA_ROOT))
    if os.path.commonpath([p, MEDIA_ROOT]) != MEDIA_ROOT: p = MEDIA_ROOT
    if not os.path.isdir(p): return {"error": "not a folder", "path": p}
    dirs = []
    try:
        for e in sorted(os.scandir(p), key=lambda e: e.name.lower()):
            if e.name.startswith(".") or not e.is_dir(follow_symlinks=True): continue
            dirs.append({"name": e.name, "path": e.path, "videos": count_videos(e.path)})
    except OSError as ex:
        return {"error": str(ex), "path": p}
    here = count_videos(p)
    return {"path": p, "root": MEDIA_ROOT, "parent": os.path.dirname(p) if p != MEDIA_ROOT else None,
            "videos": here, "dirs": dirs}


class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def send(self, code, body, ctype="application/json"):
        b = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code); self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(b))); self.send_header("Cache-Control", "no-store"); self.end_headers()
        self.wfile.write(b)

    def body(self):
        n = int(self.headers.get("Content-Length") or 0)
        try: return json.loads(self.rfile.read(n) or b"{}")
        except ValueError: return {}

    def authed(self):
        if not PASSWORD: return True
        h = self.headers.get("Authorization", "")
        if h.startswith("Basic "):
            try:
                pw = base64.b64decode(h[6:]).decode().split(":", 1)[-1]
                if hmac.compare_digest(pw, PASSWORD): return True
            except Exception: pass
        self.send_response(401); self.send_header("WWW-Authenticate", 'Basic realm="Edit Desk"')
        self.send_header("Content-Length", "0"); self.end_headers()
        return False

    def do_GET(self):
        if not self.authed(): return
        u = urlparse(self.path); p = unquote(u.path)
        if p in ("/", "/index.html"):
            return self.send(200, open(f"{HERE}/index.html", "rb").read(), "text/html; charset=utf-8")
        if p == "/api/config":
            return self.send(200, {"agents": list(agents()), "upload": bool(os.environ.get("WEBDAV_URL")),
                                   "notify": os.environ.get("NOTIFY", "none"), "media_root": MEDIA_ROOT})
        if p == "/api/shows":
            return self.send(200, public_shows())
        if p == "/api/browse":
            return self.send(200, browse((parse_qs(u.query).get("path") or [""])[0]))
        m = re.match(r"/api/master/(\w+)$", p)
        if m and os.path.exists(paths.master_path(m[1])):
            return self.send(200, open(paths.master_path(m[1]), "rb").read())
        if m: return self.send(200, {"cast": [], "scenes": [], "looks": []})
        if p == "/api/requests":
            return self.send(200, load_requests())
        m = re.match(r"/files/([\w-]+)/([\w.-]+\.(?:jpg|png))$", p)
        if m and os.path.exists(f"{REQ}/{m[1]}/{m[2]}"):
            return self.send(200, open(f"{REQ}/{m[1]}/{m[2]}", "rb").read(), "image/png" if m[2].endswith("png") else "image/jpeg")
        m = re.match(r"/video/(out/\w+/[\w.-]+\.mp4)$", p)
        if m and os.path.exists(os.path.join(paths.DATA, m[1])):
            return self.stream(os.path.join(paths.DATA, m[1]), "dl" in u.query)
        self.send(404, {"error": "not found"})

    def stream(self, path, download=False):
        size = os.path.getsize(path); rng = self.headers.get("Range")
        start, end = 0, size - 1
        if rng and (mm := re.match(r"bytes=(\d*)-(\d*)", rng)):
            start = int(mm[1] or 0); end = min(int(mm[2]), size - 1) if mm[2] else size - 1
            self.send_response(206); self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        else:
            self.send_response(200)
        self.send_header("Content-Type", "video/mp4"); self.send_header("Accept-Ranges", "bytes")
        if download: self.send_header("Content-Disposition", f'attachment; filename="{os.path.basename(path)}"')
        self.send_header("Content-Length", str(end - start + 1)); self.end_headers()
        with open(path, "rb") as f:
            f.seek(start); left = end - start + 1
            while left > 0:
                chunk = f.read(min(1 << 20, left))
                if not chunk: break
                try: self.wfile.write(chunk)
                except (BrokenPipeError, ConnectionResetError): return
                left -= len(chunk)

    def do_POST(self):
        if not self.authed(): return
        p = urlparse(self.path).path
        if p == "/api/shows":
            return self.send(*new_show(self.body()))
        m = re.match(r"/api/shows/(\w+)/(retry|pause|resume|delete|rescan)$", p)
        if m:
            with paths.shows_locked() as shows:
                s = shows.get(m[1])
                if not s: return self.send(404, {"error": "No such show."})
                if m[2] == "delete":
                    del shows[m[1]]
                elif m[2] == "pause":
                    s["status"] = "paused"
                elif m[2] == "rescan":
                    s.update(status="new", error="", skipped=[], tries={})
                else:  # retry / resume: carry on from where it stopped
                    s.update(status="indexing" if os.path.exists(os.path.join(paths.SHOWS_DIR, m[1], "episodes.json")) else "new",
                             error="", **({"skipped": [], "tries": {}} if m[2] == "retry" else {}))
            if m[2] == "delete":
                shutil.rmtree(os.path.join(paths.SHOWS_DIR, m[1]), ignore_errors=True)
            return self.send(200, public_shows())
        if p == "/api/requests":
            b = self.body()
            shows = paths.load_shows()
            if b.get("show") not in shows: return self.send(400, {"error": "Pick a show."})
            if not os.path.exists(paths.master_path(b["show"])):
                return self.send(400, {"error": "That show's scene sheet isn't ready yet."})
            av = list(agents())
            r = {"id": time.strftime("%Y%m%d-%H%M%S") + "-" + secrets.token_hex(2), "created": time.time(),
                 "status": "queued", "phase": "shortlist" if b.get("shortlist_first") else "build",
                 "show": b["show"], "character": str(b.get("character") or "")[:60],
                 "moods": [str(x)[:30] for x in (b.get("moods") or [])][:12],
                 "looks": [str(x)[:30] for x in (b.get("looks") or [])][:12], "song": (b.get("song") or "").strip()[:200],
                 "length": max(5, min(180, int(b.get("length") or 30))), "with_sound": bool(b.get("with_sound")),
                 "must_include": [str(x)[:40] for x in (b.get("must_include") or [])][:30],
                 "notes": (b.get("notes") or "").strip()[:2000],
                 "agent": b.get("agent") if b.get("agent") in av else (av[0] if av else "claude")}
            save(r); return self.send(200, r)
        m = re.match(r"/api/requests/([\w-]+)/(approve|cancel|retry|posted)$", p)
        if m and os.path.exists(f"{REQ}/{m[1]}/request.json"):
            r = json.load(open(f"{REQ}/{m[1]}/request.json")); b = self.body()
            if m[2] == "approve" and r["status"] == "shortlist":
                r.update(status="queued", phase="build", approved=b.get("approved") or [], approve_notes=(b.get("notes") or "")[:1000])
            elif m[2] == "cancel" and r["status"] in ("queued", "shortlist"):
                r["status"] = "cancelled"
            elif m[2] == "posted":
                r["posted"] = bool(b.get("value"))
            elif m[2] == "retry" and r["status"] in ("failed", "cancelled"):
                r["status"] = "queued"
                if b.get("agent") in agents(): r["agent"] = b["agent"]
            else:
                return self.send(409, {"error": f"Can't {m[2]} a request that is {r['status']}."})
            save(r); return self.send(200, r)
        self.send(404, {"error": "not found"})


if __name__ == "__main__":
    host, port = os.environ.get("DESK_HOST", "0.0.0.0"), int(os.environ.get("DESK_PORT", 4013))
    print(f"Edit Desk on http://{host}:{port}  (data: {paths.DATA}, media root: {MEDIA_ROOT})", flush=True)
    ThreadingHTTPServer((host, port), H).serve_forever()
