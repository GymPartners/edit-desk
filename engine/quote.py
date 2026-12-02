#!/usr/bin/env python3
"""Build a vertical "wise words" quote clip WITH the original dialogue audio (format v2).

usage: .venv/bin/python quote.py QUOTE.json OUT.mp4 [--sheet]

Layout (1080x1920, black): a red series tag and a bold hook line at the top, the full 4:3
picture (sharp, never cropped to vertical) in the middle, the episode credit under it, and
typewriter captions under that, typing on word by word as each word is spoken. Everything
sits inside the TikTok / Reels safe zone.

QUOTE.json:
{
  "code": "ab01e10",
  "segments": [[957.5, 972.8]],            # episode stretches, joined with hard cuts
  "hook": "the line everyone\\nremembers",
  "series": "wise words · 01",
  "credit": "character · episode title (1992)",
  "emph": ["vengeance.", ["kill", 880.0]], # words drawn in red; [word, from_episode_time]
  "punch": [[970.9, 1.15]],                # zoom snaps in to 1.15x at that episode time
  "fix": {"knight.": "night."},            # whole-word transcript corrections (lowercase)
  "drop": ["uh", [959.4, 960.4]],          # words to leave out: a word, or an episode-time range
  "words": "episode"                       # optional: force the episode transcript (punctuation)
}
Words come from the most accurate transcript available: a cache/transcripts/clips/ window
(transcribe_clip.py, large model) that covers the segments, else the episode transcript.
--sheet also writes review/qc-<name>.jpg: a frame at every caption page plus the waveform
with each word's start marked, to check caption sync by eye.
"""
import glob, json, os, re, subprocess, sys
from PIL import ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import paths
CACHE = paths.CACHE
FONTS = paths.FONTS
TYPE = os.path.join(FONTS, "CourierPrime-Bold.ttf")
TYPE_REG = os.path.join(FONTS, "CourierPrime-Regular.ttf")
HOOK = os.path.join(FONTS, "Montserrat-ExtraBold.ttf")
W, H, FPS = 1080, 1920, 25
PW, PH = 1080, 810                 # the 4:3 picture
PIC_Y = 420                        # picture spans y 420..1230
SERIES_Y, HOOK_Y, CREDIT_Y, CAP_Y = 208, 322, 1268, 1410   # vertical centres
HOOK_SIZE, HOOK_LH = 58, 74
CAP_SIZE, CAP_LH, MAXCH = 58, 76, 24
LEAD = 0.06                        # show each word a hair before it's heard
RED, CREAM, GREY = "0xE5262D", "0xF3EFE6", "0x8C877E"
OVERLAP = 0.15                     # audio crossfade where segments join


def esc(t):
    # drawtext text= escaping (inside single quotes in the filter graph)
    return (t.replace("\\", "\\\\").replace("'", "’").replace(":", "\\:")
             .replace("%", "\\%").replace(",", "\\,"))


pillarboxed, norm = paths.pillarboxed, paths.norm  # shared with the other tools


def run(cmd, **kw):
    return subprocess.run(cmd, check=True, **kw)


def load_words(q, segs):
    """segs: [(code, a, b, x)]. Words come from the most accurate transcript covering each segment."""
    cache, srcs = {}, set()

    def rows_for(code, a, b):
        clips = [] if q.get("words") == "episode" else \
            sorted(glob.glob(os.path.join(CACHE, "transcripts", "clips", code + "_*.json")))
        for path in clips:
            lo, hi = (float(x) for x in os.path.basename(path)[len(code) + 1:-5].split("_"))
            if lo <= a and hi >= b:
                srcs.add(os.path.basename(path))
                return json.load(open(path))
        if code not in cache:
            cache[code] = [w for r in json.load(open(os.path.join(CACHE, "transcripts", code + ".json")))
                           for w in r["words"]]
        srcs.add(code + ".json (episode)")
        return cache[code]
    fix = q.get("fix", {})
    drop = {d for d in q.get("drop", []) if isinstance(d, str)}
    drop_ranges = [d for d in q.get("drop", []) if not isinstance(d, str)]
    words, off = [], 0.0
    for code, a, b, _x in segs:
        for w in rows_for(code, a, b):
            # a word belongs to the segment if most of it is heard there (whisper often
            # starts a word early, before a cut, so don't test the start alone)
            if w["end"] > a + 0.15 and w["start"] < b - 0.1 and (w["start"] + w["end"]) / 2 > a - 0.1:
                t = w["word"].strip().lower()
                t = fix.get(t, t)
                for lo, hi, a_, b_ in q.get("fix_at", []):  # fixes for one occurrence: [from, to, word, new]
                    if lo <= w["start"] <= hi and t == a_:
                        t = b_
                if t and q.get("censor"):  # soften swears in the on-screen text (audio untouched)
                    t = re.sub(r"fuck", "f*ck", t)
                    t = re.sub(r"shit", "sh*t", t)
                if t:
                    hide = t in drop or any(lo <= w["start"] <= hi for lo, hi in drop_ranges)
                    words.append({"word": t, "ep": w["start"], "hide": hide, "seg": off,
                                  "start": off + max(0.0, w["start"] - a), "end": off + min(b, w["end"]) - a})
        off += b - a
    return words, ", ".join(sorted(srcs))


def speech_db(wav):
    """Speech-band level of the clip audio in dB, one value per 10ms."""
    import numpy as np
    pcm = subprocess.run(["ffmpeg", "-v", "error", "-i", wav, "-af", "highpass=f=250,lowpass=f=3800",
                          "-ac", "1", "-ar", "16000", "-f", "s16le", "-"], capture_output=True, check=True).stdout
    x = np.frombuffer(pcm, np.int16).astype(np.float32) / 32768
    n = len(x) // 160
    return 10 * np.log10(np.maximum(1e-10, (x[:n * 160].reshape(n, 160) ** 2).mean(axis=1)))


def check_edges(segs, srcs):
    """Whisper often ends a word too early (shouted lines, words held over music, a pause
    before the key word), so a segment cut at its transcript time can clip the key word.
    This looks at the real speech-band level around every cut and prints a WARNING with a
    50 ms level graph when loud sound sits right on the cut (0.15 s before to 0.25 s after
    a start, 0.1 s either side of an end; a next line starting
    0.15 s+ after the cut is fine). It does not move cuts: the next line
    can start a few tenths later (another speaker), so fix flagged cuts by hand, ending at
    the first dip after the word. Returns the number of warnings."""
    import numpy as np

    def env(src, t0, t1):
        pcm = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{max(0, t0):.3f}", "-t", f"{t1 - t0:.3f}", "-i", src,
                              "-map", "0:a:0", "-af", "highpass=f=250,lowpass=f=3800", "-ac", "1", "-ar", "16000",
                              "-f", "s16le", "-"], capture_output=True, check=True).stdout
        x = np.frombuffer(pcm, np.int16).astype(np.float32) / 32768
        n = len(x) // 800
        return 20 * np.log10(np.sqrt((x[:n * 800].reshape(n, 800) ** 2).mean(axis=1)) + 1e-6)

    warns = 0
    for (code, a, b, _x), src in zip(segs, srcs):
        peak = np.percentile(env(src, a, b), 90)
        for kind, t, lo, hi in (("start", a, 0.1, 0.1), ("end", b, 0.1, 0.1)):
            e = env(src, t - 1.0, t + 1.0)              # 20 x 50 ms each side
            zone = e[int((1.0 - lo) / 0.05):int((1.0 + hi) / 0.05)]
            if zone.max() > peak - 8:
                warns += 1
                bar = "".join("#" if v > peak - 8 else "+" if v > peak - 16 else "." for v in e)
                print(f"  WARNING {kind} of {code} {a:.2f}-{b:.2f} sits on speech: {bar[:20]}|{bar[20:]}"
                      f"  (# = speech, | = cut, 50 ms per mark)")
    return warns


def snap_onsets(words, wav):
    """Whisper often starts a word early (it soaks up the pause, music or the previous word's
    tail before it). For each word that follows a pause, find the quietest point near its start
    and move the start to where the voice then comes in: the first 10ms frame within 10dB of the
    word's loudest point and 6dB above that quiet point."""
    import numpy as np
    db = speech_db(wav)
    n = len(db)
    for i, w in enumerate(words):
        gap = w["start"] - (words[i - 1]["end"] if i else -1)
        if gap < 0.12:
            continue
        a = int(w["start"] * 100)
        lim = min(n, a + 100, max(a + 6, int(w["end"] * 100)))
        if lim - a < 6:
            continue
        seg = db[a:lim]
        m = int(np.argmin(seg[:max(2, int(len(seg) * 0.7))]))
        after = seg[m:]
        thr = max(seg[m] + 6, after.max() - 10)
        k = np.nonzero(after >= thr)[0]
        if len(k) and m + k[0] > 3:
            new = min(w["end"] - 0.05, w["start"] + (m + k[0]) / 100)
            print(f"      snap {w['word']!r}: {w['start']:.2f} -> {new:.2f}")
            w["start"] = new


def force_align(words, wav):
    """Pin every word to the audio with CTC forced alignment (wav2vec2 via torchaudio): the
    transcript is known, so this only has to find where each letter is heard (~20ms)."""
    import numpy as np, torch, torchaudio
    from torchaudio.pipelines import WAV2VEC2_ASR_BASE_960H as B
    pcm = subprocess.run(["ffmpeg", "-v", "error", "-i", wav, "-ac", "1", "-ar", str(B.sample_rate),
                          "-f", "s16le", "-"], capture_output=True, check=True).stdout
    wave = torch.from_numpy(np.frombuffer(pcm, np.int16).astype(np.float32) / 32768).unsqueeze(0)
    model = B.get_model().eval()
    with torch.inference_mode():
        em, _ = model(wave)
    em = torch.log_softmax(em, dim=-1)
    ids = {c: i for i, c in enumerate(B.get_labels())}
    norm = [re.sub(r"[^A-Z']", "", w["word"].upper()) for w in words]
    keep = [i for i, t in enumerate(norm) if t]
    targets = []
    for k, i in enumerate(keep):
        if k:
            targets.append(ids["|"])
        targets += [ids[c] for c in norm[i]]
    ali, scores = torchaudio.functional.forced_align(em, torch.tensor([targets], dtype=torch.int32), blank=0)
    spans = torchaudio.functional.merge_tokens(ali[0], scores[0].exp())
    sec = wave.size(1) / em.size(1) / B.sample_rate
    letters = [sp for sp in spans if sp.token != ids["|"]]
    pos = 0
    for i in keep:
        n = len(norm[i])
        ws = letters[pos:pos + n]
        pos += n
        old = words[i]["start"]
        words[i]["start"], words[i]["end"] = ws[0].start * sec, ws[-1].end * sec
        if abs(words[i]["start"] - old) > 0.15 and not words[i]["hide"]:
            print(f"      align {words[i]['word']!r}: {old:.2f} -> {words[i]['start']:.2f}")


def apply_sync(words, q, out_t):
    """Manual fixes: "sync": [[episode time near the word's start, true episode start], ...]."""
    for near, true in q.get("sync", []):
        w = min(words, key=lambda w: abs(w["ep"] - near))
        w["start"] = out_t(true)
        print(f"      sync {w['word']!r} -> {w['start']:.2f}")


# words a line or page shouldn't end on (they belong with what follows)
WEAK = set("a an the to of in into on onto with for and or but nor too my your his her its our their "
           "i you we they he she it that this these those some not no so as at by from is are was were "
           "be i'll i'm i've you're it's there's what's".split())


def badness(w):
    """Cost of breaking a line/page after word w: 0 after punctuation, 2 after a weak word."""
    t = w["word"]
    if re.search(r"[,.!?…;:]$", t):
        return 0
    return 2 if t in WEAK else 1


def line_len(ws):
    return len(" ".join(w["word"] for w in ws))


def lines_for(ws):
    """One line if it fits, else the most balanced two-line split (None if it can't fit)."""
    if line_len(ws) <= MAXCH:
        return [ws]
    best = None
    for k in range(1, len(ws)):
        l1, l2 = line_len(ws[:k]), line_len(ws[k:])
        if l1 <= MAXCH and l2 <= MAXCH:
            score = abs(l1 - l2) + 6 * badness(ws[k - 1])
            if best is None or score < best[0]:
                best = (score, k)
    return None if best is None else [ws[:best[1]], ws[best[1]:]]


def pages(words):
    """Caption pages: one per sentence (or pause), long sentences split evenly, ≤2 lines each."""
    sents, cur = [], []
    for i, w in enumerate(words):
        cur.append(w)
        nxt = words[i + 1] if i + 1 < len(words) else None
        if not nxt or re.search(r"[.!?…][\"”’]?$", w["word"]) or nxt["start"] - w["end"] > 0.6 \
                or nxt.get("seg") != w.get("seg"):  # never run captions across a cut between scenes
            sents.append(cur)
            cur = []
    out = []
    for s in sents:
        n = len(s)
        # DP over split points: fewest pages, then fewest breaks in mid-clause (break at commas
        # where possible), then the most even page lengths
        best = [None] * (n + 1)
        best[0] = (0, 0, 0, [])
        for i in range(1, n + 1):
            for j in range(i):
                if best[j] is None or lines_for(s[j:i]) is None:
                    continue
                mid = badness(s[i - 1]) if i < n else 0
                cost = (best[j][0] + 1, best[j][1] + mid, max(best[j][2], line_len(s[j:i])))
                if best[i] is None or cost < best[i][:3]:
                    best[i] = (*cost, best[j][3] + [(j, i)])
        out += [s[j:i] for j, i in best[n][3]]
    return out


def is_emph(w, emph):
    for e in emph:
        word, after = (e, -1) if isinstance(e, str) else e
        if w["word"] == word and w["ep"] >= after:
            return True
    return False


def spaced(t):
    return "   ".join(" ".join(part.upper()) for part in t.split(" "))


def main(qpath, out, sheet=False):
    q = json.load(open(qpath))
    # segments: [a, b] from q["code"], or [code, a, b] / [code, a, b, x] to mix episodes
    segs = []
    for sg in q["segments"]:
        if isinstance(sg[0], str):
            segs.append((sg[0].lower(), sg[1], sg[2], sg[3] if len(sg) > 3 else q.get("x", 0.5)))
        else:
            segs.append((q["code"].lower(), sg[0], sg[1], q.get("x", 0.5)))
    srcs = [os.path.join(CACHE, c + ".mkv") for c, *_ in segs]
    check_edges(segs, srcs)
    lens = [b - a for _c, a, b, _x in segs]
    dur = sum(lens)
    heard, wsrc = load_words(q, segs)            # every word in the audio (aligned together)
    words = [w for w in heard if not w["hide"]]  # the ones shown as captions
    pgs = pages(words)
    emph = q.get("emph", [])
    global RED
    RED = q.get("accent", RED)

    def out_t(ep):  # episode time -> output time
        off = 0.0
        for (_c, a, b, _x), L in zip(segs, lens):
            if a - 0.5 <= ep <= b + 0.5:
                return off + ep - a
            off += L
        raise ValueError(ep)

    tmp = os.path.join(CACHE, "quote-tmp")
    os.makedirs(tmp, exist_ok=True)
    name = os.path.splitext(os.path.basename(out))[0]

    # ---- audio: join segments (crossfaded), clean up, then 2-pass loudness to -14 LUFS
    ins = []
    for k, (_c, a, b, _x) in enumerate(segs):
        extra = OVERLAP if k < len(segs) - 1 else 0
        ins += ["-ss", f"{a:.3f}", "-t", f"{b - a + extra:.3f}", "-i", srcs[k]]
    g = ";".join(f"[{k}:a:0]aresample=48000,aformat=channel_layouts=stereo[s{k}]" for k in range(len(segs)))
    last = "s0"
    for k in range(1, len(segs)):
        g += f";[{last}][s{k}]acrossfade=d={OVERLAP}:c1=tri:c2=tri[j{k}]"
        last = f"j{k}"
    mutes = "".join(f",volume=enable='between(t\\,{a_:.3f}\\,{b_:.3f})':volume=0" for a_, b_ in q.get("mute_out", []))
    g += f";[{last}]atrim=duration={dur:.3f}{mutes}[aout]"
    raw = os.path.join(tmp, name + "-raw.wav")      # untouched join: used to time the captions
    run(["ffmpeg", "-v", "error", "-y", *ins, "-filter_complex", g, "-map", "[aout]", "-c:a", "pcm_s16le", raw])
    try:
        force_align(heard, raw)
    except ImportError:
        snap_onsets(words, raw)
    apply_sync(words, q, out_t)
    wav = os.path.join(tmp, name + ".wav")
    run(["ffmpeg", "-v", "error", "-y", "-i", raw, "-af",
         "highpass=f=60,acompressor=threshold=-22dB:ratio=2.5:attack=8:release=160:makeup=2",
         "-c:a", "pcm_s16le", wav])
    meas = subprocess.run(["ffmpeg", "-v", "info", "-i", wav, "-af", "loudnorm=I=-14:TP=-1.0:LRA=9:print_format=json",
                           "-f", "null", "-"], capture_output=True, text=True).stderr
    m = json.loads(meas[meas.rindex("{"):meas.rindex("}") + 1])
    af = (f"loudnorm=I=-14:TP=-1.0:LRA=9:measured_I={m['input_i']}:measured_TP={m['input_tp']}:"
          f"measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true,"
          f"afade=t=in:d=0.03,afade=t=out:st={dur - 0.25:.3f}:d=0.25")

    # ---- picture: 4:3 frame, slow push-in + punch zooms, light grade and grain, on black
    ins = []
    for k, (_c, a, b, _x) in enumerate(segs):
        ins += ["-ss", f"{a:.3f}", "-t", f"{b - a + 0.2:.3f}", "-i", srcs[k]]
    vg = ";".join(f"[{k}:v:0]{norm(srcs[k], segs[k][3])}fps={FPS},trim=duration={L:.3f},setpts=PTS-STARTPTS[v{k}]"
                  for k, L in enumerate(lens))
    vg += ";" + "".join(f"[v{k}]" for k in range(len(segs))) + f"concat=n={len(segs)}:v=1:a=0[vc]"
    # zoom(t) = slow drift * punch level (each punch eases to its level over 0.16s and holds)
    levels = sorted([(out_t(ep), z) for ep, z in q.get("punch", [])] + [tuple(p) for p in q.get("punch_out", [])])
    P = "1"
    for i, (t0, z) in enumerate(levels):
        zp = levels[i - 1][1] if i > 0 else 1.0
        P = f"if(lt(t\\,{t0:.3f})\\,{P}\\,if(lt(t\\,{t0 + 0.16:.3f})\\,{zp}+({z}-{zp})*(t-{t0:.3f})/0.16\\,{z}))"
    Z = f"((1+0.035*t/{dur:.3f})*{P})"
    vg += (f";[vc]scale=w='trunc({PW}*{Z}/2)*2':h='trunc({PH}*{Z}/2)*2':eval=frame:flags=lanczos,"
           f"crop={PW}:{PH}:x='(iw-{PW})/2':y='(ih-{PH})/2',setsar=1,"
           f"eq=contrast=1.05:saturation=1.08,unsharp=5:5:0.45,noise=alls=3:allf=t,"
           f"pad={W}:{H}:0:{PIC_Y}:color=black")

    # ---- text
    # every drawtext is placed by its baseline, so words drawn separately share one line
    def dt(font, size, color, text, x, base, extra=""):
        return (f",drawtext=fontfile={font}:fontsize={size}:fontcolor={color}:text='{esc(text)}':"
                f"x={x}:y={base:.0f}:y_align=baseline{extra}")

    def xh(font, size, ch="x"):  # height of a lowercase x (or capital) above the baseline
        return -ImageFont.truetype(font, size).getbbox(ch, anchor="ls")[1]

    if q.get("series"):
        vg += dt(TYPE, 28, RED, spaced(q["series"]), "(w-text_w)/2", SERIES_Y + xh(TYPE, 28, "H") / 2)
    hook_lines = q.get("hook", "").split("\n") if q.get("hook") else []
    hf = ImageFont.truetype(HOOK, HOOK_SIZE)
    hsize = min([HOOK_SIZE] + [int(HOOK_SIZE * 960 / hf.getlength(l)) for l in hook_lines])
    for i, line in enumerate(hook_lines):
        y = HOOK_Y + (i - (len(hook_lines) - 1) / 2) * HOOK_LH
        vg += dt(HOOK, hsize, "white", line, "(w-text_w)/2", y + xh(HOOK, hsize) / 2)
    if q.get("credits"):  # one credit per segment (montages); repeats of the same text run on as one span
        spans, off = [], 0.0
        for text, L in zip(q["credits"], lens):
            if spans and spans[-1][0] == text:
                spans[-1][2] = off + L
            else:
                spans.append([text, off, off + L])
            off += L
        for text, t0, t1 in spans:
            if text:
                vg += dt(TYPE_REG, 28, GREY, text, "(w-text_w)/2", CREDIT_Y + xh(TYPE_REG, 28) / 2,
                         f":enable='between(t\\,{t0:.3f}\\,{t1:.3f})'")
    elif q.get("credit"):
        vg += dt(TYPE_REG, 28, GREY, q["credit"], "(w-text_w)/2", CREDIT_Y + xh(TYPE_REG, 28) / 2)

    cf = ImageFont.truetype(TYPE, CAP_SIZE)
    cap_xh = xh(TYPE, CAP_SIZE)
    for pi, pg in enumerate(pgs):
        p_start = max(0.0, pg[0]["start"] - LEAD)
        if pi + 1 < len(pgs):
            p_end = min(pgs[pi + 1][0]["start"] - LEAD, pg[-1]["end"] + 1.2)
        else:
            p_end = dur
        lines = lines_for(pg)
        for li, ln in enumerate(lines):
            text = " ".join(w["word"] for w in ln)
            x0 = (W - cf.getlength(text)) / 2
            yc = CAP_Y + (li - (len(lines) - 1) / 2) * CAP_LH
            for wi, w in enumerate(ln):
                x = x0 + cf.getlength(" ".join(v["word"] for v in ln[:wi]) + (" " if wi else ""))
                t0 = max(p_start, w["start"] - LEAD)
                alpha = f"if(lt(t\\,{t0 + 0.07:.3f})\\,(t-{t0:.3f})/0.07\\,1)"
                vg += dt(TYPE, CAP_SIZE, RED if is_emph(w, emph) else CREAM, w["word"], f"{x:.0f}",
                         yc + cap_xh / 2,
                         f":alpha='{alpha}':enable='between(t\\,{t0:.3f}\\,{p_end:.3f})'")
    vg += ",format=yuv420p[vout]"

    na = len(segs)
    run(["ffmpeg", "-v", os.environ.get("FFLOG", "error"), "-y", *ins, "-i", wav,
         "-filter_complex", vg + f";[{na}:a]{af}[aout]", "-map", "[vout]", "-map", "[aout]",
         "-c:v", "libx264", "-preset", "slow", "-crf", "17", "-profile:v", "high", "-r", str(FPS),
         "-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-t", f"{dur:.3f}", "-map_chapters", "-1", "-map_metadata", "-1", "-dn", "-movflags", "+faststart", out])
    print(f"{out}  {dur:.1f}s  words from {wsrc}")
    for pg in pgs:
        print(f"   {pg[0]['start']:5.2f}  " + " / ".join(" ".join(w["word"] for w in ln) for ln in lines_for(pg)))
    if sheet:
        qc(out, pgs, words, dur, name)


def qc(out, pgs, words, dur, name):
    """Frames at each caption page, plus a sync chart: the speech-band level of the final
    audio (white), each caption word's appearance (red) and each page change (yellow)."""
    import numpy as np
    from PIL import Image, ImageDraw
    rev = paths.REVIEW
    times = [min(dur - 0.05, p[-1]["start"] + 0.25) for p in pgs]
    sel = "+".join(f"eq(n\\,{int(t * FPS)})" for t in times)
    run(["ffmpeg", "-v", "error", "-y", "-i", out, "-vf", f"select='{sel}',scale=270:480,tile={len(times)}x1",
         "-frames:v", "1", os.path.join(rev, f"qc-{name}-frames.jpg")])
    db = speech_db(os.path.join(CACHE, "quote-tmp", name + "-raw.wav"))
    px = 120  # pixels per second
    img = Image.new("RGB", (int(dur * px) + 20, 260), "black")
    d = ImageDraw.Draw(img)
    lo, hi = float(np.percentile(db, 2)), float(db.max())
    pts = [(10 + i * px / 100, 240 - max(0, min(200, (v - lo) * 200 / (hi - lo)))) for i, v in enumerate(db)]
    d.line(pts, fill="white", width=1)
    for p in pgs:
        x = 10 + max(0, p[0]["start"] - LEAD) * px
        d.line([(x, 0), (x, 30)], fill="yellow", width=3)
    for w in words:
        x = 10 + max(0, w["start"] - LEAD) * px
        d.line([(x, 30), (x, 240)], fill=(255, 40, 40), width=1)
        d.text((x + 2, 32 + (hash(w["word"]) % 4) * 11), w["word"], fill=(255, 120, 120))
    for t in range(int(dur) + 1):
        d.text((10 + t * px, 245), f"{t}s", fill="gray")
    img.save(os.path.join(rev, f"qc-{name}-sync.png"))


def main_music(q, out):
    """Silent beat-cut edit in the same framed layout (for music added in the app).
    q: {"bpm", "shots": [{"code", "start", "beats", "zoom"?, "speed"?}], "hook", "series",
        "credit", "accent", "lines": [{"t", "d", "text"}]}   (lines = timed text under the picture)"""
    beat = 60.0 / q["bpm"]
    accent = q.get("accent", RED)
    ins, chains, total = [], [], 0.0
    for k, sh in enumerate(q["shots"]):
        src = os.path.join(CACHE, sh["code"].lower() + ".mkv")
        d = sh["beats"] * beat
        sp = sh.get("speed", 1.0)
        ins += ["-ss", f"{sh['start']:.3f}", "-t", f"{d * sp + 0.3:.3f}", "-i", src]
        z = sh.get("zoom", 1.0)
        Z = f"(1+({z}-1)*t/{d:.3f})"
        chains.append(f"[{k}:v:0]{norm(src, sh.get('x', 0.5))}setpts=(PTS-STARTPTS)/{sp},fps={FPS},"
                      f"scale=w='trunc({PW}*{Z}/2)*2':h='trunc({PH}*{Z}/2)*2':eval=frame:flags=lanczos,"
                      f"crop={PW}:{PH}:x='(iw-{PW})/2':y='(ih-{PH})/2',setsar=1,"
                      f"trim=duration={d:.3f},setpts=PTS-STARTPTS[v{k}]")
        total += d
    vg = ";".join(chains) + ";" + "".join(f"[v{k}]" for k in range(len(chains))) + \
        f"concat=n={len(chains)}:v=1:a=0,eq=contrast=1.06:saturation=1.1,unsharp=5:5:0.7," \
        f"noise=alls=4:allf=t,pad={W}:{H}:0:{PIC_Y}:color=black"
    keep = q.get("audio", False)   # "audio": true keeps each shot's own sound (hard cuts, short fades)
    if keep:
        ach = "".join(f"[{k}:a:0]aresample=48000,aformat=channel_layouts=stereo,"
                      f"atempo={sh.get('speed', 1.0)},atrim=duration={sh['beats'] * beat:.3f},asetpts=PTS-STARTPTS,"
                      f"afade=t=in:d=0.04,afade=t=out:st={sh['beats'] * beat - 0.06:.3f}:d=0.06[a{k}];"
                      for k, sh in enumerate(q["shots"]))
        ach += "".join(f"[a{k}]" for k in range(len(q["shots"]))) + \
            f"concat=n={len(q['shots'])}:v=0:a=1,loudnorm=I=-16:TP=-1.5[aout];"

    def dt(font, size, color, text, x, base, extra=""):
        return (f",drawtext=fontfile={font}:fontsize={size}:fontcolor={color}:text='{esc(text)}':"
                f"x={x}:y={base:.0f}:y_align=baseline{extra}")

    def xh(font, size, ch="x"):
        return -ImageFont.truetype(font, size).getbbox(ch, anchor="ls")[1]

    if q.get("series"):
        vg += dt(TYPE, 28, accent, spaced(q["series"]), "(w-text_w)/2", SERIES_Y + xh(TYPE, 28, "H") / 2)
    hook_lines = q["hook"].split("\n") if q.get("hook") else []
    hf = ImageFont.truetype(HOOK, HOOK_SIZE)
    hsize = min([HOOK_SIZE] + [int(HOOK_SIZE * 960 / hf.getlength(l)) for l in hook_lines])
    for i, line in enumerate(hook_lines):
        y = HOOK_Y + (i - (len(hook_lines) - 1) / 2) * HOOK_LH
        vg += dt(HOOK, hsize, "white", line, "(w-text_w)/2", y + xh(HOOK, hsize) / 2)
    if q.get("credit"):
        vg += dt(TYPE_REG, 28, GREY, q["credit"], "(w-text_w)/2", CREDIT_Y + xh(TYPE_REG, 28) / 2)
    for ln in q.get("lines", []):
        rows = ln["text"].split("\n")
        a, b = ln["t"], ln["t"] + ln["d"]
        alpha = f"if(lt(t\\,{a + 0.3:.2f})\\,(t-{a:.2f})/0.3\\,if(gt(t\\,{b - 0.3:.2f})\\,({b:.2f}-t)/0.3\\,1))"
        for i, r in enumerate(rows):
            yc = CAP_Y + (i - (len(rows) - 1) / 2) * CAP_LH
            vg += dt(TYPE, CAP_SIZE, ln.get("color", CREAM), r, "(w-text_w)/2", yc + xh(TYPE, CAP_SIZE) / 2,
                     f":alpha='{alpha}':enable='between(t\\,{a:.2f}\\,{b:.2f})'")
    vg += ",format=yuv420p[vout]"
    if keep:
        vg = ach + vg
    amap = ["-map", "[aout]", "-c:a", "aac", "-b:a", "192k", "-ar", "48000"] if keep else ["-an"]
    run(["ffmpeg", "-v", os.environ.get("FFLOG", "error"), "-y", *ins, "-filter_complex", vg, "-map", "[vout]",
         *amap, "-c:v", "libx264", "-preset", "slow", "-crf", "17", "-profile:v", "high", "-r", str(FPS),
         "-t", f"{total:.3f}", "-map_chapters", "-1", "-map_metadata", "-1", "-dn", "-movflags", "+faststart", out])
    print(f"{out}  {total:.1f}s ({'with sound' if keep else 'silent'})")
    print("    shot starts: " + " ".join(f"{sum(s['beats'] for s in q['shots'][:k]) * beat:.1f}"
                                         for k in range(len(q["shots"]))))


if __name__ == "__main__":
    if "shots" in json.load(open(sys.argv[1])):
        main_music(json.load(open(sys.argv[1])), sys.argv[2])
    else:
        main(sys.argv[1], sys.argv[2], "--sheet" in sys.argv)
