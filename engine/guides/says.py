#!/usr/bin/env python3
"""Find who-said-what across a show's timed transcripts (data/cache/transcripts/<code>.txt).

usage: desk says SHOW "phrase or regex" [-C N]      -C N = also print N lines either side (default 1)
Prints  code  title  m:ss  line   (episode times, ready for window / quote).
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import paths
if len(sys.argv) < 3: sys.exit(__doc__)
show, pat = sys.argv[1], sys.argv[2]
ctx = int(sys.argv[sys.argv.index("-C") + 1]) if "-C" in sys.argv else 1
rx = re.compile(pat, re.I); n = 0
for e in paths.episodes(show):
    f = os.path.join(paths.TRANSCRIPTS, e["code"] + ".txt")
    if not os.path.exists(f): continue
    n += 1
    lines = open(f).read().splitlines()
    for i, l in enumerate(lines):
        if rx.search(l):
            print(f"-- {e['code']}  {e['title']}")
            for j in range(max(0, i - ctx), min(len(lines), i + ctx + 1)):
                print(("  > " if j == i else "    ") + lines[j])
print(f"({n} transcribed episodes searched)", file=sys.stderr)
