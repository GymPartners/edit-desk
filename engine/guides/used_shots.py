#!/usr/bin/env python3
"""List footage already used in earlier edits, so new edits stay fresh.
usage: desk used_shots [CODE ...]   -> 'code start-end  file' for every shot in data/out/*/*.json"""
import glob, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import paths
want = {c.lower() for c in sys.argv[1:]}
for f in sorted(glob.glob(os.path.join(paths.OUT, "*", "*.json"))):
    try: d = json.load(open(f))
    except Exception: continue
    if not isinstance(d, dict): continue
    bpm = d.get("bpm") or 100
    rel = os.path.relpath(f, paths.DATA)
    for s in d.get("shots", []):
        if "code" in s and (not want or s["code"] in want):
            dur = s.get("beats", 4) * 60 / bpm * s.get("speed", 1)
            print(f"{s['code']} {s['start']:.1f}-{s['start'] + dur:.1f}  {rel}")
    code = d.get("code")
    for seg in d.get("segments", []):
        c, a, b = (seg[0], seg[1], seg[2]) if len(seg) >= 3 else (code, seg[0], seg[1])
        if c and (not want or c in want): print(f"{c} {a}-{b}  {rel}")
