#!/usr/bin/env python3
"""Find a show's episodes in its media folder and link them into the cache.

usage: desk scan SHOW
Looks through the show's folder (and subfolders) for video files. Episode numbers come from the
file name: S01E05, s1e5, 1x05 or "Season 1/05 ...". Files with no number (films, specials) are
numbered in name order as season 0. Writes data/shows/SHOW/episodes.json and links every file
to data/cache/<code>.mkv (copies it instead when EDIT_DESK_COPY=1, for slow network drives).
"""
import json, os, re, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import paths

VIDEO = (".mkv", ".mp4", ".m4v", ".avi", ".mov", ".webm", ".ts", ".wmv", ".mpg", ".mpeg")
PATTERNS = [r"[Ss](\d{1,2})[ ._-]?[Ee](\d{1,3})", r"\b(\d{1,2})x(\d{2,3})\b"]


def duration(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                         capture_output=True, text=True).stdout.strip()
    try: return round(float(out))
    except ValueError: return 0


def title_from(name, m):
    t = os.path.splitext(name)[0]
    t = t[m.end():] if m else t
    t = re.sub(r"\[[^\]]*\]|\{[^}]*\}", " ", t)  # [480p] {tvdb-123}
    t = re.sub(r"[._]", " ", t)
    t = re.sub(r"\b(1080p|720p|480p|2160p|x26[45]|h ?26[45]|hevc|bluray|web[- ]?dl|webrip|dvdrip|aac|ac3|10bit)\b.*", "", t, flags=re.I)
    return re.sub(r"\s+", " ", re.sub(r"^[\s\-–\[(]+|[\s\-–\[(]+$", "", t)) or os.path.splitext(name)[0]


def scan(show):
    shows = paths.load_shows()
    if show not in shows: sys.exit(f"unknown show {show}")
    s = shows[show]; root = s["media"]
    if not os.path.isdir(root): sys.exit(f"folder not found: {root}")
    files = []
    for d, _, fs in os.walk(root, followlinks=True):
        files += [os.path.join(d, f) for f in fs if f.lower().endswith(VIDEO) and not f.startswith(".")
                  and "sample" not in f.lower()]
    eps, loose = {}, []
    for f in sorted(files):
        name = os.path.basename(f); m = None
        for p in PATTERNS:
            m = re.search(p, name)
            if m: break
        if not m:
            sm = re.search(r"season[ ._-]?(\d{1,2})", f, re.I); em = re.match(r"(\d{1,3})\b", name)
            if sm and em:
                se, ep = int(sm[1]), int(em[1])
            else:
                loose.append(f); continue
        else:
            se, ep = int(m[1]), int(m[2])
        code = f"{s['prefix']}{se:02d}e{ep:02d}"
        if code not in eps:
            eps[code] = {"code": code, "s": se, "e": ep, "title": title_from(name, m), "file": f}
    for i, f in enumerate(loose, 1):
        code = f"{s['prefix']}00e{i:02d}"
        eps[code] = {"code": code, "s": 0, "e": i, "title": title_from(os.path.basename(f), None), "file": f}
    out = []
    for code in sorted(eps):
        e = eps[code]
        link(e["file"], paths.src(code))
        e["d"] = duration(paths.src(code))
        out.append(e)
    json.dump(out, open(os.path.join(paths.show_dir(show), "episodes.json"), "w"), indent=1)
    print(f"{show}: {len(out)} episodes ({len(loose)} without numbers) in {root}")
    return out


def link(src, dst):
    if os.path.lexists(dst):
        if os.path.islink(dst) and os.readlink(dst) == src: return
        if not os.path.islink(dst) and os.path.getsize(dst) == os.path.getsize(src): return
        os.remove(dst)
    if os.environ.get("EDIT_DESK_COPY") == "1":
        import shutil
        shutil.copyfile(src, dst + ".part"); os.replace(dst + ".part", dst)
    else:
        os.symlink(src, dst)


if __name__ == "__main__":
    if len(sys.argv) != 2: sys.exit(__doc__)
    scan(sys.argv[1])
