#!/usr/bin/env python3
"""Make sure episodes are in data/cache/<code>.mkv (links them again from the show folder if needed).
usage: desk fetch_ep CODE [CODE ...]"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import paths
from scan import link

shows = paths.load_shows()
for code in [c.lower() for c in sys.argv[1:]]:
    show = paths.show_for_code(code, shows)
    ep = next((e for e in paths.episodes(show) if e["code"] == code), None) if show else None
    if not ep: sys.exit(f"{code}: not a known episode (run: desk scan SHOW)")
    if not os.path.exists(ep["file"]): sys.exit(f"{code}: file has gone: {ep['file']}")
    link(ep["file"], paths.src(code)); print(code, "ready", ep["title"])
