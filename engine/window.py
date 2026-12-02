#!/usr/bin/env python3
"""Split a time window of an episode into exact shots and make a labelled strip.

usage: window.py OUT.jpg CODE START END [CODE START END ...]   (times as m:ss or seconds)
Uses a sensitive scene-change test (works on dark-to-dark cuts the batch pass misses).
Each tile = middle frame of one sub-shot, labelled "CODE mm:ss.s-mm:ss.s".
"""
import os, re, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import paths

def secs(t):
    if ":" in t:
        m, s = t.split(":")
        return int(m) * 60 + float(s)
    return float(t)

def fmt(t):
    m, s = divmod(t, 60)
    return f"{int(m)}\\:{s:04.1f}"

out, args = sys.argv[1], sys.argv[2:]
tiles, rows = [], []
for k in range(0, len(args), 3):
    code, a, b = args[k].lower(), secs(args[k + 1]), secs(args[k + 2])
    src = paths.src(code)
    bars = paths.norm(src)
    log = subprocess.run(["ffmpeg", "-v", "info", "-ss", str(a), "-t", str(b - a), "-i", src, "-an", "-sn",
                          "-vf", bars + "scale=240:180,select='gt(scene,0.06)',showinfo",
                          "-f", "null", "-"], capture_output=True, text=True).stderr
    cuts = [a] + [a + float(x) for x in re.findall(r"pts_time:([\d.]+)", log)] + [b]
    cuts = sorted(set(round(c, 2) for c in cuts))
    for s, e in zip(cuts, cuts[1:]):
        if e - s < 0.6:
            continue
        mid = (s + e) / 2
        i = len(tiles)
        os.makedirs(os.path.join(paths.TMP, "tiles"), exist_ok=True)
        t = os.path.join(paths.TMP, "tiles", f"win{i:03d}.jpg")
        label = f"{code.upper()} {fmt(s)}-{fmt(e)} ({e - s:.1f}s)"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{mid:.2f}", "-i", src, "-frames:v", "1", "-vf",
                        f"{bars}scale=400:300,format=yuv444p,drawtext=text='{label}':x=6:y=6:"
                        "fontsize=18:fontcolor=yellow:box=1:boxcolor=black@0.65,format=yuvj420p", t], check=True)
        tiles.append(t)
        rows.append((code, round(s, 2), round(e, 2)))

cols = 4
inp = sum((["-i", t] for t in tiles), [])
layout = "|".join(f"{(k % cols) * 400}_{(k // cols) * 300}" for k in range(len(tiles)))
subprocess.run(["ffmpeg", "-v", "error", "-y", *inp, "-filter_complex",
                f"xstack=inputs={len(tiles)}:layout={layout}:fill=black", "-frames:v", "1", out], check=True)
for i, r in enumerate(rows):
    print(i, *r)
