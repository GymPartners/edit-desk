#!/usr/bin/env python3
"""Build data/shows/SHOW/master.json (the scene sheet the Edit Desk and find use) from sheet/*.txt.

usage: desk build_master SHOW

sheet/<code>.txt, one scene per line (written by the sheet builder, see SHEET_BUILDER.md):
  code | m:ss | characters | place | what happens | moods | rating 1-5 | look tags
  moods: char:mood+mood with intensity 1-3 as a suffix (default 2), e.g. tony:angry3+violent;chris:hope
cast.txt (optional): "id | Display Name" lines.
"""
import glob, json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import paths


def parse_moods(s):
    out = {}
    for part in s.split(";"):
        if ":" not in part: continue
        who, ms = part.split(":", 1)
        d = {}
        for m in ms.split("+"):
            mm = re.match(r"\s*([a-z-]+)(\d)?\s*$", m.strip().lower())
            if mm: d[mm[1]] = int(mm[2] or 2)
        out.setdefault(who.strip().lower(), {}).update(d)
    return out


def secs(t):
    t = t.strip()
    if not t: return None
    try:
        if ":" in t:
            p = [float(x) for x in t.split(":")]
            return round(p[0] * 3600 + p[1] * 60 + p[2]) if len(p) == 3 else round(p[0] * 60 + p[1])
        return round(float(t))
    except ValueError:
        return None


def build(show):
    gd = paths.show_dir(show)
    titles = {e["code"]: e["title"] for e in paths.episodes(show)}
    names = {}
    if os.path.exists(f"{gd}/cast.txt"):
        for l in open(f"{gd}/cast.txt"):
            if "|" in l:
                k, v = (x.strip() for x in l.split("|", 1)); names[k.lower()] = v
    per = {}
    for f in sorted(glob.glob(f"{gd}/sheet/*.txt")):
        for r in open(f, errors="replace"):
            if r.strip() and "|" in r and not r.lstrip().startswith("#"):
                per.setdefault(r.split("|")[0].strip().lower(), []).append(r.rstrip("\n"))
    scenes = []
    for code in sorted(per):
        for k, r in enumerate(per[code]):
            p = [x.strip() for x in r.split("|")] + [""] * 8
            _, t, chars, place, what, moods, rating, look = p[:8]
            tm = secs(t)
            try: rating = max(1, min(5, int(rating)))
            except ValueError: rating = 3
            scenes.append({"id": f"{code}-{k + 1:02d}", "ep": code, "title": titles.get(code, ""),
                           "chars": [c.strip().lower() for c in chars.split(",") if c.strip()], "place": place,
                           "what": what, "moods": parse_moods(moods), "rating": rating, "look": look.lower().split(),
                           "time": tm, "conf": 2 if tm is not None else 0})
    idx = {}
    for s in scenes:
        for c in set(s["chars"]) | set(s["moods"]): idx[c] = idx.get(c, 0) + 1
    cast = sorted(({"id": c, "name": names.get(c, c.replace("-", " ").title()), "scenes": n} for c, n in idx.items()),
                  key=lambda x: -x["scenes"])
    looks = sorted({l for s in scenes for l in s["look"]})
    json.dump({"cast": cast, "scenes": scenes, "looks": looks}, open(f"{gd}/master.json", "w"), indent=0)
    print(show, len(scenes), "scenes;", ", ".join(f"{c['name']} {c['scenes']}" for c in cast[:8]))
    return len(scenes)


if __name__ == "__main__":
    if len(sys.argv) != 2: sys.exit(__doc__)
    build(sys.argv[1])
