#!/usr/bin/env python3
"""Transcribe episodes with word timings (faster-whisper, CPU).

usage: desk transcribe CODE [CODE ...] [--force]   (skips episodes already done)
Writes data/cache/transcripts/<code>.json ([{start, end, text, words:[{start,end,word}]}])
and a readable data/cache/transcripts/<code>.txt ("m:ss.s  line").
"""
import json, os, subprocess, sys, time
import numpy as np
from faster_whisper import WhisperModel

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import paths
OUT = paths.TRANSCRIPTS
model = WhisperModel(os.environ.get("WHISPER", "small.en"), device="cpu", compute_type="int8", cpu_threads=int(os.environ.get("WHISPER_THREADS", os.cpu_count() or 4)))

for code in [a for a in sys.argv[1:] if not a.startswith("--")]:
    code = code.lower()
    src = paths.src(code)
    if os.path.exists(os.path.join(OUT, code + ".json")) and "--force" not in sys.argv:
        print(code, "done already", flush=True); continue
    t0 = time.time()
    # decode with ffmpeg ourselves (the bundled PyAV can't open files with this faster-whisper)
    pcm = subprocess.run(["ffmpeg", "-v", "error", "-i", src, "-map", "0:a:0", "-ac", "1", "-ar", "16000",
                          "-f", "s16le", "-"], capture_output=True, check=True).stdout
    audio = np.frombuffer(pcm, np.int16).astype(np.float32) / 32768
    segs, _ = model.transcribe(audio, language="en", word_timestamps=True, vad_filter=True, beam_size=5)
    rows = []
    for s in segs:
        rows.append({"start": round(s.start, 2), "end": round(s.end, 2), "text": s.text.strip(),
                     "words": [{"start": round(w.start, 2), "end": round(w.end, 2), "word": w.word} for w in s.words]})
    json.dump(rows, open(os.path.join(OUT, code + ".json"), "w"), indent=0)
    with open(os.path.join(OUT, code + ".txt"), "w") as f:
        for r in rows:
            m, sec = divmod(r["start"], 60)
            f.write(f"{int(m)}:{sec:04.1f}  {r['text']}\n")
    print(f"{code}: {len(rows)} lines in {time.time() - t0:.0f}s", flush=True)
