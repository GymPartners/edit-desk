#!/usr/bin/env python3
"""Contact sheet of single frames.  usage: desk hitsheet OUT.jpg CODE:SECONDS [CODE:SECONDS ...]"""
import os, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import paths
out = sys.argv[1]
items = [a.split(":") for a in sys.argv[2:]]
tmp = os.path.join(paths.TMP, "hits"); os.makedirs(tmp, exist_ok=True); files = []
for i, (c, t) in enumerate(items):
    f = f"{tmp}/{i:02d}.jpg"
    subprocess.run(["ffmpeg", "-v", "error", "-ss", str(t), "-i", paths.src(c), "-frames:v", "1", "-vf",
                    f"scale=320:240,setsar=1,drawtext=text='{c} {t}':x=4:y=4:fontsize=18:fontcolor=yellow:box=1:boxcolor=black",
                    "-strict", "-1", "-y", f])
    files.append(f)
n = len(files); cols = 6
args = sum([["-i", f] for f in files], [])
lay = "|".join(f"{(i % cols) * 320}_{(i // cols) * 240}" for i in range(n))
subprocess.run(["ffmpeg", "-v", "error", *args, "-filter_complex", f"xstack=inputs={n}:layout={lay}:fill=black",
                "-frames:v", "1", "-strict", "-1", "-y", out])
print(out)
