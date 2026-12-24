#!/usr/bin/env python3
"""Lengthen a song clip for flip.py by replaying part of it, joining on beats where the music matches itself.

    python3 extend_song.py --config <flip config> --joins 29:18,31:25 --out audio/<name>.wav

"29:18" plays up to beat 29, then carries on from beat 18. The exact join is lined up on the waveform (within
70 ms) and crossfaded. Prints the new beat_frames and end_frame to put in the config.
"""
import argparse
import json
import subprocess
import wave

import numpy as np

ap = argparse.ArgumentParser()
ap.add_argument("--config", required=True)
ap.add_argument("--joins", required=True)
ap.add_argument("--out", required=True)
o = ap.parse_args()
cfg = json.load(open(o.config))
F, fps, sr = cfg["beat_frames"], cfg["fps"], 44100
raw = subprocess.run(["ffmpeg", "-v", "error", "-i", cfg["song"], "-ac", "2", "-ar", str(sr), "-f", "f32le", "-"], capture_output=True, check=True).stdout
a = np.frombuffer(raw, np.float32).reshape(-1, 2)
m, X, W = a.mean(1), int(0.05 * sr), int(0.12 * sr)  # 100 ms crossfade, compared over 240 ms
out, src, off, first, beats = [], 0, 0.0, 0, []
fade = np.sin(np.linspace(0, np.pi / 2, 2 * X))[:, None]
joins = [tuple(map(int, j.split(":"))) for j in o.joins.split(",")]
for j, i in joins:
    tj, ti = int(F[j] / fps * sr), int(F[i] / fps * sr)
    ref = m[ti - W:ti + W]
    best = max((float(ref @ (s := m[tj + d - W:tj + d + W]) / (np.linalg.norm(ref) * np.linalg.norm(s))), d) for d in range(-int(0.07 * sr), int(0.07 * sr), 4))
    cut = tj + best[1]
    print(f"beat {j} -> {i}: waveform match {best[0]:.2f}, moved {best[1] / sr * 1000:+.0f} ms")
    beats += [off + F[k] / fps for k in range(first, j)]
    piece = a[src:cut + X].copy()
    if out:
        piece[:2 * X] *= fade
    piece[-2 * X:] *= fade[::-1]
    out.append(piece)
    off += (cut - ti) / sr
    src, first = ti - X, i
piece = a[src:].copy()
piece[:2 * X] *= fade
out.append(piece)
beats += [off + F[k] / fps for k in range(first, len(F))]
y = out[0]
for q in out[1:]:
    y = np.vstack([y[:-2 * X], y[-2 * X:] + q[:2 * X], q[2 * X:]])
with wave.open(o.out, "wb") as w:
    w.setnchannels(2); w.setsampwidth(2); w.setframerate(sr)
    w.writeframes((np.clip(y, -1, 1) * 32767).astype("<i2").tobytes())
print(json.dumps({"beat_frames": [round(t * fps) for t in beats], "end_frame": round((off + cfg["end_frame"] / fps) * fps), "song_seconds": round(len(y) / sr, 2)}))
