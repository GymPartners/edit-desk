#!/usr/bin/env python3
"""Build a silent vertical fan edit from a shot list.

usage: build.py EDIT.json OUT.mp4

EDIT.json:
{
  "bpm": 113,               # the song's tempo; shot lengths are in beats
  "grade": "clean",         # clean (full colour, slight punch) | moody (cool, lifted) | none
  "speed": 1.0,             # default playback speed for every shot (<1 = slow-mo)
  "fade_in": false,         # fade up from black at the start (off: hook starts on frame 1)
  "fade_out": false,        # fade to black at the end (off: hard cut so the edit loops)
  "text": [                 # optional on-screen lines, timed in seconds on the output
    {"t": 0, "d": 2.5, "text": "he never got to be himself.", "y": 0.72, "size": 58, "font": "courier"}
  ],
  "shots": [
    {"code": "ab01e02", "start": 55.7, "beats": 4,
     "x": 0.5,              # horizontal focus 0..1 across the 4:3 frame
     "pan": 0.15,           # optional: drift the crop across the shot (+ right / - left)
     "zoom": 1.06,          # optional: push-in factor over the shot
     "punch": 1.15,         # optional: snap in from this zoom to 1.0 over the first 0.25s (beat hit)
     "speed": 0.8,          # optional: per-shot speed
     "in": "cut"}           # transition INTO this shot: cut (default) | dissolve | flash (white) | black
  ]
}
Shots come from data/cache/<code>.mkv (pillarbox bars are cut off, widescreen is cut to 4:3) and are
reframed to 1080x1920. No audio track is written; the song is added in the app.
"""
import json, os, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import paths
CACHE = paths.CACHE
FONTS = {"courier": os.path.join(paths.FONTS, "CourierPrime-Bold.ttf"),
         "sans": os.path.join(paths.FONTS, "Montserrat.ttf")}
W, H, FPS = 1080, 1920, 25
# transition into a shot -> (xfade transition name, seconds); a 1-frame fade is a hard cut
TRANS = {"cut": ("fade", 0.04), "dissolve": ("fade", 0.5), "flash": ("fadewhite", 0.24),
         "black": ("fadeblack", 0.4)}
GRADES = {
    "clean": ",eq=contrast=1.08:saturation=1.12:gamma=1.02,unsharp=5:5:0.6",
    "moody": (",eq=contrast=1.05:saturation=0.9:gamma=1.10:brightness=0.02"
              ",colorbalance=bs=0.05:bm=0.02,vignette=PI/6,noise=alls=3:allf=t"),
    "none": "",
}


def src_width(path):
    return int(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                               "stream=width", "-of", "csv=p=0", path],
                              capture_output=True, text=True).stdout.strip())


def main(edit_path, out):
    edit = json.load(open(edit_path))
    beat = 60.0 / edit.get("bpm", 56.5)
    look = GRADES[edit.get("grade", "clean")]
    shots = edit["shots"]
    trans = [TRANS[s.get("in", "cut")] for s in shots]
    inputs, chains, durs = [], [], []

    for i, s in enumerate(shots):
        path = os.path.join(CACHE, s["code"].lower() + ".mkv")
        # each shot also covers the overlap of the transition into the next one
        dur = s["beats"] * beat + (trans[i + 1][1] if i < len(shots) - 1 else 0)
        durs.append(dur)
        sp = s.get("speed", edit.get("speed", 1.0))
        inputs += ["-ss", f"{s['start']:.3f}", "-t", f"{dur * sp + 0.2:.3f}", "-i", path]
        # every source becomes the same 1436x1080 4:3 canvas first (bars cut, widescreen cropped)
        pre = paths.norm(path) \
            + f"setpts=(PTS-STARTPTS)/{sp},"
        # 9:16 window of the 1436x1080 4:3 frame is 608x1080; it drifts horizontally (pan)
        x0 = s.get("x", 0.5)
        x1 = min(1.0, max(0.0, x0 + s.get("pan", 0.0)))
        T = f"(t/{dur:.3f})"
        crop = f"crop=608:1080:x='(1436-608)*(({x0})+(({x1})-({x0}))*{T})':y=0,scale={W}:{H}:flags=lanczos"
        # zoom = slow push-in times a fast punch that settles in 0.25s; ffmpeg crop
        # can't animate its size, so rescale per frame and crop the centre
        z1, zp = s.get("zoom", 1.0), s.get("punch", 1.0)
        if z1 != 1.0 or zp != 1.0:
            Z = f"((1+({z1}-1)*{T})*(1+({zp}-1)*max(0\\,1-t/0.25)))"
            crop += (f",scale=w='trunc({W}*{Z}/2)*2':h='trunc({H}*{Z}/2)*2':eval=frame:flags=lanczos"
                     f",crop={W}:{H}:x='(iw-{W})/2':y='(ih-{H})/2'")
        chains.append(f"[{i}:v]{pre}fps={FPS},{crop},setsar=1{look},format=yuv420p,"
                      f"trim=duration={dur:.3f},setpts=PTS-STARTPTS,fps={FPS}"
                      # a few spare frames so frame rounding never leaves a shot short of its
                      # transition (xfade silently ends the whole video if an input runs out)
                      + (",tpad=stop_mode=clone:stop_duration=0.2" if i < len(shots) - 1 else "") + f"[v{i}]")

    graph = ";".join(chains)
    last, offset = "v0", 0.0
    for i in range(1, len(durs)):
        name, td = trans[i]
        offset += durs[i - 1] - td
        graph += f";[{last}][v{i}]xfade=transition={name}:duration={td}:offset={offset:.3f}[x{i}]"
        last = f"x{i}"
    total = offset + durs[-1]

    post = []
    if edit.get("fade_in"):
        post.append("fade=t=in:st=0:d=0.5")
    if edit.get("fade_out"):
        post.append(f"fade=t=out:st={total - 0.8:.3f}:d=0.8")
    tdir = os.path.join(CACHE, "text")
    os.makedirs(tdir, exist_ok=True)
    # one drawtext per line so every line is centred on its own
    lines = []
    for tx in edit.get("text", []):
        parts = tx["text"].split("\n")
        lh = tx.get("size", 58) * 1.3 / H
        for j, part in enumerate(parts):
            lines.append({**tx, "text": part, "y": tx.get("y", 0.72) + (j - (len(parts) - 1) / 2) * lh})
    for k, tx in enumerate(lines):
        tf = os.path.join(tdir, f"{os.path.basename(out)}.{k}.txt")
        open(tf, "w").write(tx["text"])
        a, d = tx["t"], tx["d"]
        # a line that opens the edit is fully visible on frame 1 (it is the hook)
        fin = f"lt(t\\,{a}+0.15)\\,(t-{a})/0.15\\," if a > 0 else ""
        alpha = f"if({fin}gt(t\\,{a + d}-0.2)\\,({a + d}-t)/0.2\\,1)" if not fin else \
                f"if({fin}if(gt(t\\,{a + d}-0.2)\\,({a + d}-t)/0.2\\,1))"
        post.append(f"drawtext=fontfile={FONTS[tx.get('font', 'courier')]}:textfile={tf}:"
                    f"fontsize={tx.get('size', 58)}:fontcolor=white:alpha='{alpha}':"
                    f"shadowcolor=black@0.85:shadowx=3:shadowy=3:borderw=2:bordercolor=black@0.5:"
                    f"line_spacing=12:x=(w-text_w)/2:y=h*{tx.get('y', 0.72)}-text_h/2:"
                    f"enable='between(t\\,{a}\\,{a + d})'")
    graph += f";[{last}]{','.join(post) if post else 'null'}[out]"

    subprocess.run(["ffmpeg", "-v", os.environ.get("FFLOG", "error"), "-y", *inputs, "-filter_complex", graph,
                    "-map", "[out]", "-an", "-c:v", "libx264", "-preset", "medium", "-crf", "20",
                    "-maxrate", "16M", "-bufsize", "32M",
                    "-pix_fmt", "yuv420p", "-map_chapters", "-1", "-map_metadata", "-1", "-dn", "-movflags", "+faststart", out], check=True)
    print(f"{out}  {total:.1f}s")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
