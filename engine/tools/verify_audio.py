#!/usr/bin/env python3
"""Transcribe a finished video, to check no word is clipped.  usage: desk verify_audio OUT.mp4"""
import os, subprocess, sys
import numpy as np
from faster_whisper import WhisperModel
pcm = subprocess.run(["ffmpeg", "-v", "error", "-i", sys.argv[1], "-ac", "1", "-ar", "16000", "-f", "s16le", "-"],
                     capture_output=True).stdout
a = np.frombuffer(pcm, np.int16).astype(np.float32) / 32768
m = WhisperModel(os.environ.get("WHISPER_CLIP", "large-v3"), device="cpu", compute_type="int8",
                 cpu_threads=int(os.environ.get("WHISPER_THREADS", os.cpu_count() or 4)))
segs, _ = m.transcribe(a, language="en", word_timestamps=True, beam_size=5, condition_on_previous_text=False)
for s in segs:
    print(f"{s.start:6.2f}-{s.end:6.2f} {s.text.strip()}")
