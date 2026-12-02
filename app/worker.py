#!/usr/bin/env python3
"""Edit Desk worker. One job at a time, edit requests first:
  1. queued edit requests (data/requests/<id>/request.json): a headless Claude Code (or Gemini CLI) run
     that follows AGENT.md, then an optional WebDAV upload and a phone notification;
  2. otherwise one step of indexing a new show: scan its folder, Whisper-transcribe one episode, or
     have the agent write one episode's scene sheet (SHEET_BUILDER.md). So a show you add becomes
     usable bit by bit, and edits never wait behind hours of indexing.
"""
import base64, datetime, json, os, re, shutil, subprocess, sys, time, urllib.error, urllib.parse, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "engine")); sys.path.insert(0, os.path.join(ROOT, "engine", "guides"))
import paths  # noqa: E402  (also loads .env)

REQ = paths.REQ
DESK = os.environ.get("DESK_URL", "http://localhost:4013").rstrip("/")
TIMEOUT = int(os.environ.get("EDIT_TIMEOUT_MIN", 75)) * 60
SHEET_TIMEOUT = 25 * 60
PY = os.path.join(ROOT, ".venv", "bin", "python")
PY = PY if os.path.exists(PY) else sys.executable


def log(*a): print(datetime.datetime.now().strftime("%H:%M:%S"), *a, flush=True)


# ---------- agents ----------
def agents():
    """Agents whose command line tool is installed: {"claude": path, "gemini": path}."""
    out = {}
    for name, var in (("claude", "CLAUDE_BIN"), ("gemini", "GEMINI_BIN")):
        p = os.environ.get(var) or shutil.which(name)
        if p and os.path.exists(p): out[name] = p
    return out


def agent_cmd(agent, prompt):
    avail = agents()
    if agent not in avail: agent = next(iter(avail), None)
    if not agent: raise RuntimeError("No agent found. Install Claude Code (npm i -g @anthropic-ai/claude-code) and sign in.")
    if agent == "gemini":
        return agent, [avail[agent], "-p", prompt, "--yolo"]
    cmd = [avail[agent], "-p", prompt, "--permission-mode", "bypassPermissions", "--output-format", "text"]
    if os.environ.get("CLAUDE_MODEL"): cmd += ["--model", os.environ["CLAUDE_MODEL"]]
    return agent, cmd


def run_agent(agent, prompt, logfile, timeout):
    agent, cmd = agent_cmd(agent, prompt)
    env = dict(os.environ, EDIT_DESK_DATA=paths.DATA,
               PATH=os.path.join(ROOT, "bin") + ":" + os.path.dirname(cmd[0]) + ":" + os.environ.get("PATH", "/usr/bin:/bin"))
    with open(logfile, "a") as lf:
        lf.write(f"\n===== {datetime.datetime.now().isoformat(timespec='seconds')} agent={agent}\n"); lf.flush()
        try:
            code = subprocess.run(cmd, cwd=paths.DATA, env=env, stdin=subprocess.DEVNULL, stdout=lf,
                                  stderr=subprocess.STDOUT, timeout=timeout).returncode
        except subprocess.TimeoutExpired:
            code = "timeout"
    return agent, code


# ---------- notifications and upload ----------
def post(url, data, headers, timeout=20):
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as r: return r.status


def notify(title, message):
    """NOTIFY=ntfy (NTFY_URL), ha (HA_URL, HA_TOKEN, HA_NOTIFY) or none."""
    kind = os.environ.get("NOTIFY", "none").lower()
    try:
        if kind == "ntfy" and os.environ.get("NTFY_URL"):
            h = {"Title": title.encode("ascii", "ignore").decode()[:200], "Click": DESK, "Tags": "clapper"}
            if os.environ.get("NTFY_TOKEN"): h["Authorization"] = "Bearer " + os.environ["NTFY_TOKEN"]
            post(os.environ["NTFY_URL"], message[:3500].encode(), h)
        elif kind == "ha" and os.environ.get("HA_URL") and os.environ.get("HA_TOKEN") and os.environ.get("HA_NOTIFY"):
            body = json.dumps({"title": title[:120], "message": message[:1500],
                               "data": {"clickAction": DESK, "url": DESK, "tag": "edit-desk"}}).encode()
            post(f"{os.environ['HA_URL'].rstrip('/')}/api/services/notify/{os.environ['HA_NOTIFY']}", body,
                 {"Authorization": "Bearer " + os.environ["HA_TOKEN"], "Content-Type": "application/json"})
    except Exception as e:
        log("notify failed:", e)


def upload(local, folder):
    """Put a finished edit on a WebDAV share (Nextcloud etc.) if WEBDAV_URL is set. Returns 'folder/name' or ''."""
    base = os.environ.get("WEBDAV_URL", "").rstrip("/")
    if not base or not os.path.exists(local): return ""
    auth = "Basic " + base64.b64encode(f"{os.environ.get('WEBDAV_USER', '')}:{os.environ.get('WEBDAV_PASS', '')}".encode()).decode()
    parts = [p for p in folder.split("/") if p]
    for i in range(1, len(parts) + 1):  # make each folder (405 = already there)
        try:
            urllib.request.urlopen(urllib.request.Request(base + "/" + "/".join(urllib.parse.quote(p) for p in parts[:i]),
                                                          method="MKCOL", headers={"Authorization": auth}), timeout=30)
        except urllib.error.HTTPError as e:
            if e.code not in (405, 409): log("MKCOL", e.code)
        except Exception as e:
            log("MKCOL", e); return ""
    name = os.path.basename(local)
    url = base + "/" + "/".join(urllib.parse.quote(p) for p in parts + [name])
    try:
        with open(local, "rb") as fh:
            req = urllib.request.Request(url, data=fh.read(), method="PUT", headers={"Authorization": auth, "Content-Type": "video/mp4"})
            urllib.request.urlopen(req, timeout=600)
        return "/".join(parts + [name])
    except Exception as e:
        log("upload failed:", e); return ""


def undash(v):
    """Swap em and en dashes for plain punctuation in every string (STRIP_DASHES=0 turns this off)."""
    if isinstance(v, str):
        return re.sub(r"\s*[—–]\s*", lambda m: ", " if m.group(0).strip() != m.group(0) else "-", v).replace(", ,", ",")
    if isinstance(v, list): return [undash(x) for x in v]
    if isinstance(v, dict): return {k: undash(x) for k, x in v.items()}
    return v


# ---------- edit requests ----------
def save(r):
    tmp = f"{REQ}/{r['id']}/request.json.tmp"
    json.dump(r, open(tmp, "w"), indent=1); os.replace(tmp, f"{REQ}/{r['id']}/request.json")


def next_request():
    for d in sorted(os.listdir(REQ)):
        p = f"{REQ}/{d}/request.json"
        if os.path.exists(p):
            try: r = json.load(open(p))
            except Exception: continue
            if r.get("status") == "queued": return r
    return None


def prompt_for(r, show):
    req = {k: v for k, v in r.items() if k not in ("status", "created", "started", "finished")}
    s = {k: show.get(k) for k in ("name", "prefix", "accent", "layout")}
    return (f"Read {ROOT}/AGENT.md first and follow it exactly. You are fulfilling Edit Desk request {r['id']} "
            f"(phase: {r.get('phase', 'build')}). Write your result to requests/{r['id']}/result.json as described there.\n"
            f"Show id: {r['show']}. Show settings: {json.dumps(s)}\nRequest:\n{json.dumps(req, indent=1)}\n\n"
            "Notes: 'character' is a sheet character id (empty = any). 'moods'/'looks' are filters for desk find. "
            "'must_include' lists scene ids the user ticked: include them. 'song' empty = choose a fitting, popular "
            "song and use its real BPM. 'length' is the target seconds. 'with_sound' true = keep the original dialogue "
            "(quote segments mode) instead of a silent music edit. If phase is build and 'approved' is present, use "
            "exactly those shortlist candidates from result-shortlist.json in the request folder.")


def run_request(r):
    d = f"{REQ}/{r['id']}"
    show = paths.load_shows().get(r["show"], {})
    if r.get("phase") == "build" and os.path.exists(f"{d}/result.json"):
        os.replace(f"{d}/result.json", f"{d}/result-shortlist.json")
    r.update(status="running", started=time.time()); save(r)
    log("edit start", r["id"], r["show"], r.get("character"), r.get("moods"), r.get("phase"))
    try:
        agent, code = run_agent(r.get("agent", "claude"), prompt_for(r, show), f"{d}/log.txt", TIMEOUT)
    except RuntimeError as e:
        code = str(e)
    res = {}
    if os.path.exists(f"{d}/result.json"):
        try: res = json.load(open(f"{d}/result.json"))
        except Exception as e: res = {"status": "failed", "summary": f"result.json unreadable: {e}"}
    else:
        res = {"status": "failed", "summary": f"The build stopped without a result ({code}). See log.txt in the request folder."}
    if not isinstance(res, dict): res = {"status": "failed", "summary": "result.json was not an object"}
    if os.environ.get("STRIP_DASHES", "1") != "0": res = undash(res)
    if res.get("status") == "done" and res.get("file"):
        where = upload(os.path.join(paths.DATA, res["file"]), show.get("upload_folder", "Edit Desk"))
        if where: res["uploaded"] = where
    json.dump(res, open(f"{d}/result.json", "w"), indent=1)
    r = json.load(open(f"{d}/request.json"))
    r.update(status={"done": "done", "shortlist": "shortlist"}.get(res.get("status"), "failed"), finished=time.time()); save(r)
    log("edit end", r["id"], r["status"], code)
    who = r.get("character") or "any"
    if r["status"] == "done":
        notify(f"Edit ready: {res.get('title') or who}",
               (f"Saved to {res['uploaded']}\n\n" if res.get("uploaded") else "")
               + f"Song: {res.get('song', '')} ({res.get('bpm', '?')} bpm)\n\n{res.get('summary', '')}\n\n{DESK}")
    elif r["status"] == "shortlist":
        notify(f"Shortlist ready: {who}", f"{len(res.get('candidates', []))} shots to pick from.\n\n{DESK}")
    else:
        notify(f"Edit failed: {who}", f"{res.get('summary', '')}\n\n{DESK}")


# ---------- show indexing ----------
def set_show(sid, **kw):
    with paths.shows_locked() as shows:
        if sid in shows: shows[sid].update(kw)


def mark_skip(sid, code, why):
    log("skip", code, why)
    with paths.shows_locked() as shows:
        s = shows.get(sid)
        if s is not None: s["skipped"] = sorted(set(s.get("skipped", [])) | {code})


def index_step():
    """Do one indexing step for the first show that needs one. Returns True if it did something."""
    from scan import scan
    from build_master import build
    for sid, s in paths.load_shows().items():
        st = s.get("status", "new")
        if st in ("ready", "error", "paused"): continue
        logf = os.path.join(paths.show_dir(sid), "index.log")
        try:
            if st in ("new", "scanning") or not paths.episodes(sid):
                set_show(sid, status="scanning", step="Looking for episodes", error="")
                eps = scan(sid)
                if not eps:
                    set_show(sid, status="error", step="", error=f"No video files found in {s['media']}")
                else:
                    set_show(sid, status="indexing", total=len(eps))
                return True
            eps = paths.episodes(sid)
            skip = set(s.get("skipped", []))
            todo = [e for e in eps if e["code"] not in skip
                    and not os.path.exists(os.path.join(paths.TRANSCRIPTS, e["code"] + ".json"))]
            if todo:
                e = todo[0]; n = len(eps) - len(todo) + 1
                set_show(sid, step=f"Whisper: transcribing {e['code']} ({n} of {len(eps)})")
                log("whisper", e["code"])
                with open(logf, "a") as lf:
                    p = subprocess.run([PY, os.path.join(ROOT, "engine", "transcribe.py"), e["code"]], stdout=lf,
                                       stderr=subprocess.STDOUT, cwd=paths.DATA)
                if p.returncode != 0: mark_skip(sid, e["code"], "transcribe failed")
                set_show(sid, transcribed=n)
                return True
            sheet = os.path.join(paths.show_dir(sid), "sheet")
            todo = [e for e in eps if e["code"] not in skip and not os.path.exists(os.path.join(sheet, e["code"] + ".txt"))]
            if todo:
                e = todo[0]; n = len(eps) - len(todo) + 1
                set_show(sid, step=f"Scene sheet: {e['code']} ({n} of {len(eps)})")
                log("sheet", e["code"])
                prompt = (f"Read {ROOT}/SHEET_BUILDER.md first and follow it exactly. Show id: {sid}. Show name: "
                          f"{s['name']}. Episode: {e['code']}, title from the file name: \"{e['title']}\".")
                _, code = run_agent(os.environ.get("SHEET_AGENT", "claude"), prompt, logf, SHEET_TIMEOUT)
                if os.path.exists(os.path.join(sheet, e["code"] + ".txt")):
                    set_show(sid, scenes=build(sid), sheeted=n)
                else:
                    tries = dict(s.get("tries", {})); tries[e["code"]] = tries.get(e["code"], 0) + 1
                    set_show(sid, tries=tries)
                    if tries[e["code"]] >= 2: mark_skip(sid, e["code"], f"sheet failed ({code})")
                return True
            set_show(sid, status="ready", step="", scenes=build(sid), sheeted=len(eps))
            notify(f"{s['name']} is ready", f"The scene sheet is built. You can ask for edits now.\n\n{DESK}")
            return True
        except Exception as ex:
            log("index error", sid, type(ex).__name__, ex)
            set_show(sid, status="error", step="", error=f"{type(ex).__name__}: {ex}")
            return True
    return False


if __name__ == "__main__":
    for dd in os.listdir(REQ):  # anything left 'running' after a crash goes back in the queue
        p = f"{REQ}/{dd}/request.json"
        if os.path.exists(p):
            try: rr = json.load(open(p))
            except Exception: continue
            if rr.get("status") == "running": rr["status"] = "queued"; save(rr)
    log("worker up; agents:", ", ".join(agents()) or "NONE (install Claude Code)", "| data:", paths.DATA)
    while True:
        try:
            r = next_request()
            if r: run_request(r); continue
            if index_step(): continue
            time.sleep(5)
        except Exception as e:  # never let one bad job kill the loop
            log("worker loop error", type(e).__name__, e); time.sleep(30)
