#!/usr/bin/env python3
"""Speech level every 50 ms around a cut, to find the dip after a word.  usage: desk cut_level CODE T0 T1"""
import os, subprocess, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import paths
code, t0, t1 = sys.argv[1], float(sys.argv[2]), float(sys.argv[3])
b = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(t0), "-t", str(t1 - t0), "-i", paths.src(code), "-map", "0:a:0",
                    "-af", "highpass=f=250,lowpass=f=3800", "-ac", "1", "-ar", "16000", "-f", "s16le", "-"],
                   capture_output=True).stdout
x = np.frombuffer(b, np.int16).astype(np.float32) / 32768
for i in range(len(x) // 800):
    v = 20 * np.log10(np.sqrt(np.mean(x[i * 800:(i + 1) * 800] ** 2)) + 1e-6)
    print(f"{t0 + i * 0.05:8.2f} {v:6.1f} " + "#" * int(max(0, v + 50)))
