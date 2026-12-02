#!/usr/bin/env python3
"""Rank scenes from a show's scene sheet by character, mood and look.

usage: desk find SHOW [CHARACTER|any] [MOOD ...] [--look TAG ...] [-n 25]
  e.g. desk find myshow tony angry       desk find myshow any --look night rain
"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import paths
SYN = {
 "optimistic": {"hope": 1, "happy": .6, "proud": .5, "laugh": .4}, "hopeful": {"hope": 1, "happy": .5},
 "happy": {"happy": 1, "laugh": .8, "funny": .4, "hope": .4}, "laughing": {"laugh": 1, "happy": .6, "funny": .5},
 "funny": {"funny": 1, "laugh": .8}, "sexy": {"sexy": 1, "flirt": .8, "happy": .2}, "flirty": {"flirt": 1, "sexy": .7},
 "romantic": {"love": 1, "tender": .7, "flirt": .5}, "love": {"love": 1, "tender": .6}, "tender": {"tender": 1, "love": .6},
 "proud": {"proud": 1, "cocky": .5, "happy": .3}, "confident": {"cocky": 1, "proud": .7}, "cocky": {"cocky": 1, "proud": .5},
 "angry": {"angry": 1, "violent": .5, "defiant": .3}, "violent": {"violent": 1, "angry": .5},
 "menacing": {"menace": 1, "cold": .6, "violent": .4}, "cold": {"cold": 1, "menace": .5},
 "sad": {"sad": 1, "grief": .9, "cry": .9}, "crying": {"cry": 1, "sad": .6, "grief": .6}, "grieving": {"grief": 1, "sad": .8, "cry": .7},
 "scared": {"scared": 1, "anxious": .6}, "anxious": {"anxious": 1, "scared": .6}, "betrayed": {"betrayed": 1, "angry": .4, "sad": .4},
 "guilty": {"guilt": 1, "shame": .7}, "reflective": {"reflect": 1, "sad": .3, "brooding": .8}, "brooding": {"brooding": 1, "reflect": .8, "sad": .4},
 "heroic": {"heroic": 1, "proud": .4, "defiant": .4}, "defiant": {"defiant": 1, "angry": .3}, "high": {"high": 1}, "shocked": {"shock": 1},
}

def rank(m, who, moods, looks):
    want = {}
    for w in moods:
        for k, v in SYN.get(w, {w: 1}).items(): want[k] = max(want.get(k, 0), v)
    out = []
    for s in m["scenes"]:
        pool = [who] if who else list(s["moods"])
        best = 0
        for w in pool:
            md = s["moods"].get(w)
            if md is None:
                if who and who in s["chars"] and not want: best = max(best, .1)
                continue
            best = max(best, sum(v * md.get(k, 0) / 3 for k, v in want.items()) if want else .4)
        if looks:
            hit = len(set(looks) & set(s.get("look", [])))
            if not hit: continue
            best = (best or .3) * (1 + .5 * hit)
        if best > 0: out.append((best * (0.55 + 0.09 * s["rating"]), s))
    return sorted(out, key=lambda x: -x[0])

def main():
    a = sys.argv[1:]; n = 25; looks = []
    if "-n" in a: i = a.index("-n"); n = int(a[i + 1]); del a[i:i + 2]
    if "--look" in a: i = a.index("--look"); looks = a[i + 1:]; a = a[:i]
    if not a: sys.exit(__doc__)
    if not os.path.exists(paths.master_path(a[0])): sys.exit(f"no scene sheet for {a[0]} yet")
    m = json.load(open(paths.master_path(a[0])))
    who = None
    if len(a) > 1 and a[1] != "any":
        q = a[1].lower().replace(" ", "")
        who = next((c["id"] for c in m["cast"] if c["id"] == q), None) or \
              next((c["id"] for c in m["cast"] if q in c["name"].lower().replace(" ", "").replace(".", "")), q)
    for sc, s in rank(m, who, [x.lower() for x in a[2:]], looks)[:n]:
        t = s["time"] or 0
        conf = "" if s["conf"] == 2 else "?" if s["conf"] == 1 else "??"
        md = "+".join(f"{k}{v}" for k, v in s["moods"].get(who, {}).items()) if who else ""
        print(f"{sc:4.2f} {s['ep']} ≈{t // 60}:{t % 60:02d}{conf:2} ★{s['rating']} {s['what']} [{md}] {{{' '.join(s.get('look', []))}}} · {s['title']}")

main()
