#!/usr/bin/env python3
"""Cinematic letterboxed vertical edit: a 2.35:1 picture band on black 1080x1920,
with highlight glow (bloom), cool grade, grain, vignette, slow push-ins and beat-timed dissolves.

usage: letterbox.py EDIT.json OUT.mp4

EDIT.json:
{"bpm": 57, "aspect": 2.35, "dissolve": 0.5,
 "grade": {"sat": 0.8, "purple": 0.06, "glow": 0.65},
 "hook": {"text": "i never meant to cause you any sorrow.", "t": 0, "d": 6},
 "credit": "the city · show name (1992)",
 "shots": [{"code": "ab01e05", "start": 842.7, "beats": 4, "y": 0.5, "zoom": 1.08, "speed": 1.0}]}
y = vertical focus 0..1 of the band inside the 4:3 frame; zoom = push-in at the end of the shot.
"""
import json, os, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import paths
FONT = os.path.join(paths.FONTS, "CourierPrime-Regular.ttf")
W, H = 1080, 1920


def probe(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                          "-of", "csv=p=0", path], capture_output=True, text=True).stdout.strip().split(",")
    return int(out[0]), int(out[1])


def main(spec_path, out):
    e = json.load(open(spec_path))
    bpm, asp = e["bpm"], e.get("aspect", 2.35)
    bs = 60 / bpm
    dz = e.get("dissolve", 0.5)
    g = e.get("grade", {})
    BH = int(round(W / asp / 2)) * 2
    tmp = tempfile.mkdtemp(prefix="lbx-", dir=paths.TMP)
    segs, durs = [], []
    shots = e["shots"]
    for i, s in enumerate(shots):
        src = paths.src(s["code"])
        sw, sh = probe(src)
        last = i == len(shots) - 1
        dur = s["beats"] * bs + (0 if last else dz)
        sp = s.get("speed", 1.0)
        pre = paths.norm(src)
        z = s.get("zoom", 1.06)
        y = s.get("y", 0.5)
        n = max(1, int(dur * 24))
        # 4:3 frame -> band of aspect asp (full width), focus y; then zoompan push-in to z
        vf = (f"{pre}setpts=PTS/{sp},scale=2160:-2,crop=iw:iw/{asp}:0:(ih-iw/{asp})*{y},fps=24,"
              f"zoompan=z='1+({z}-1)*on/{n}':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':d=1:s={W}x{BH}:fps=24,"
              f"split[a][b];[b]curves=all='0/0 0.55/0 1/1',gblur=sigma=22[gl];"
              f"[a][gl]blend=all_mode=screen:all_opacity={g.get('glow', 0.6)},"
              f"eq=saturation={g.get('sat', 0.8)}:contrast=1.06:brightness=-0.02,"
              f"colorbalance=rs={g.get('purple', 0.05)}:bs={g.get('purple', 0.05) * 1.6}:gs={-g.get('purple', 0.05) * 0.6}:"
              f"rm=0.0:bm=0.02,vignette=PI/5,noise=alls=7:allf=t,format=yuv420p")
        seg = os.path.join(tmp, f"{i:02d}.mp4")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(s["start"]), "-t", str(dur * sp + 0.2), "-i", src,
                        "-filter_complex", vf, "-t", f"{dur:.3f}", "-an", "-c:v", "libx264", "-crf", "16", "-preset", "fast", seg],
                       check=True)
        segs.append(seg); durs.append(dur)
        print(f"shot {i:2d} {s['code']} {s['start']:.2f} {dur:.2f}s", flush=True)
    # chain dissolves centred on the beat
    inputs, fc, prev, t = [], [], "0:v", 0.0
    for i, seg in enumerate(segs):
        inputs += ["-i", seg]
    for i in range(1, len(segs)):
        t += shots[i - 1]["beats"] * bs
        off = t - dz / 2 if i > 1 else t - dz / 2
        lab = f"x{i}"
        fc.append(f"[{prev}][{i}:v]xfade=transition=fade:duration={dz}:offset={off:.3f}[{lab}]")
        prev = lab
    total = sum(sh_["beats"] for sh_ in shots) * bs
    hook, credit = e.get("hook"), e.get("credit", "")
    y0 = (H - BH) // 2
    txt = ""
    if hook:
        ht = hook["text"].replace("'", "’").replace(":", r"\:")
        a, d = hook.get("t", 0), hook.get("d", 6)
        txt += (f",drawtext=fontfile={FONT}:text='{ht}':fontsize=40:fontcolor=white@0.85:x=(w-tw)/2:y={y0 + BH + 60}:"
                f"alpha='if(lt(t,{a}+0.6),(t-{a})/0.6,if(gt(t,{a}+{d}-1),max(0,({a}+{d}-t)),1))':enable='between(t,{a},{a}+{d})'")
    if credit:
        ct = credit.replace("'", "’").replace(":", r"\:")
        txt += f",drawtext=fontfile={FONT}:text='{ct}':fontsize=26:fontcolor=white@0.45:x=(w-tw)/2:y={y0 - 70}"
    fc.append(f"[{prev}]pad={W}:{H}:0:{y0}:black{txt},format=yuv420p[v]")
    subprocess.run(["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", ";".join(fc), "-map", "[v]",
                    "-t", f"{total:.3f}", "-r", "24", "-c:v", "libx264", "-crf", "18", "-preset", "slow",
                    "-map_chapters", "-1", "-map_metadata", "-1", "-dn", "-movflags", "+faststart", "-an", out], check=True)
    print(out, f"{total:.1f}s")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
