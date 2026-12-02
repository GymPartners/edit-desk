#!/usr/bin/env python3
"""Accurate word-timed transcript of short episode windows (for quote captions).

usage: desk transcribe_clip CODE:START:END [CODE:START:END ...]
Uses the big model (WHISPER_CLIP env, default large-v3) on just that window and writes
cache/transcripts/clips/<code>_<start>_<end>.json = [{start, end, word}] in episode seconds.
"""
import json, os, subprocess, sys
import numpy as np
from faster_whisper import WhisperModel

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import paths
OUT = os.path.join(paths.TRANSCRIPTS, "clips")
os.makedirs(OUT, exist_ok=True)
name = os.environ.get("WHISPER_CLIP", "large-v3")
model = WhisperModel(name, device="cpu", compute_type="int8", cpu_threads=int(os.environ.get("WHISPER_THREADS", os.cpu_count() or 4)))

for spec in sys.argv[1:]:
    code, a, b = spec.split(":")
    a, b = float(a), float(b)
    pcm = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{a}", "-t", f"{b - a}", "-i",
                          paths.src(code), "-map", "0:a:0", "-ac", "1",
                          "-ar", "16000", "-f", "s16le", "-"], capture_output=True, check=True).stdout
    audio = np.frombuffer(pcm, np.int16).astype(np.float32) / 32768
    segs, _ = model.transcribe(audio, language="en", word_timestamps=True, beam_size=5,
                               condition_on_previous_text=False, vad_filter=False)
    words = [{"start": round(a + w.start, 2), "end": round(a + w.end, 2), "word": w.word.strip()}
             for s in segs for w in s.words]
    path = os.path.join(OUT, f"{code.lower()}_{a:g}_{b:g}.json")
    json.dump(words, open(path, "w"), indent=0)
    print(spec, "|", " ".join(w["word"] for w in words), flush=True)
