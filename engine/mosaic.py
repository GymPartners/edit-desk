#!/usr/bin/env python3
"""Whole-episode overview: one small timestamped frame every N seconds.

usage: mosaic.py CODE [step_seconds=3] [start=60] [end=episode_end-75]
Writes data/review/mosaic-<code>-<part>.jpg (15 columns x 20 rows per image).
"""
import os, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import paths

code = sys.argv[1].lower()
step = float(sys.argv[2]) if len(sys.argv) > 2 else 3
src = paths.src(code)
dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", src],
                           capture_output=True, text=True).stdout.strip())
start = float(sys.argv[3]) if len(sys.argv) > 3 else 60
end = float(sys.argv[4]) if len(sys.argv) > 4 else dur - 75
bars = paths.norm(src)
cols, rows = 15, 20
per = cols * rows
part, t0 = 1, start
while t0 < end:
    span = min(per * step, end - t0)
    out = os.path.join(paths.REVIEW, f"mosaic-{code}-{part}.jpg")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{t0}", "-t", f"{span}", "-i", src, "-an", "-sn", "-vf",
                    f"{bars}fps=1/{step},scale=128:96,format=yuv444p,"
                    f"drawtext=text='%{{pts\\:hms\\:{t0}}}':x=2:y=2:fontsize=11:fontcolor=yellow:box=1:boxcolor=black@0.7,"
                    f"tile={cols}x{rows},format=yuvj420p", "-frames:v", "1", out], check=True)
    print(out)
    t0 += span
    part += 1
