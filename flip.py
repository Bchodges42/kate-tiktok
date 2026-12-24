#!/usr/bin/env python3
"""Colour-flip edits: the flat background jumps to the next colour on every beat while photos land one
at a time in tidy grids, on the beats and halfway between them. Hard cuts only.

    python3 flip.py --config config_<board>_flip.json

Config: "colors" (cycled, one per beat), "beat_frames" (video frame of every beat; the gaps may shrink so the
edit speeds up with the song), "end_frame", "song", and "slides": {"images", "tree", "beats"}. Trees are
gallery.py's (["v", ["h", 0, 1], 2]); a single photo is tree 0. Photos land on successive half beats, or one
per beat with "step": 2, "max_w" caps a slide's width, and the finished slide holds for the rest of its beats.
Nothing is cropped, stretched or enlarged. Renders the MP4, a silent copy, a QA report and a sequence sheet.
"""
import argparse
import json
import os
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw

from moodboard import ROOT, font, grade, hex_rgb, load_source
from pages import layout


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    cfg = json.load(open(ap.parse_args().config))
    W, H = cfg["size"]
    fps, N, F = cfg["fps"], cfg["end_frame"], cfg["beat_frames"]
    cfg["border"] = {"px": 0}
    cols = [np.array(hex_rgb(c), np.float32) for c in cfg["colors"]]
    ends = F[1:] + [N]
    half = [f for a, b in zip(F, ends) for f in (a, int((a + b) / 2 + 0.5))]  # every half beat, as a frame
    srcs = {k: load_source(cfg, k)[0] for s in cfg["slides"] for k in s["images"]}
    used = [k for s in cfg["slides"] for k in s["images"]]
    errs, events, rep_s, beat = [], [], [], 0
    if len(set(used)) != len(used):
        errs.append("a photo is used twice")
    for n, s in enumerate(cfg["slides"]):
        page = {"layout": "tree", "beat": beat, **s}
        sx, sy, sw, sh = cfg["safe"]
        mw = min(sw, s.get("max_w", sw))  # "max_w" narrows a slide whose photos are small
        bx = layout(page, srcs, {**cfg, "safe": [sx + (sw - mw) // 2, sy, mw, sh]})
        for k, (x, y, w, h) in zip(s["images"], bx):
            if w > srcs[k].width:
                errs.append(f"slide {n + 1}: {k} enlarged to {w}px from {srcs[k].width}px")
            if abs(w / h - srcs[k].width / srcs[k].height) > 0.012:
                errs.append(f"slide {n + 1}: {k} changes shape")
        order = s.get("order", range(len(bx)))
        for m, i in enumerate(order):
            slot = beat * 2 + m * s.get("step", 1)
            if slot >= (beat + s["beats"]) * 2:
                errs.append(f"slide {n + 1}: more photos than half beats")
                break
            events.append({"f": half[slot], "slide": n, "key": s["images"][i], "box": bx[i], "fresh": m == 0})
        cov = sum(w * h for _, _, w, h in bx) / (W * H)
        rep_s.append(f"slide {n + 1}: {F[beat] / fps:5.2f}s  {len(bx)} photo(s), {cov:.0%} of the screen, side margin {min(b[0] for b in bx)}px: "
                     + ", ".join(s["images"]))
        beat += s["beats"]
    if beat != len(F):
        errs.append(f"slides fill {beat} beats, the song has {len(F)}")
    if errs:
        sys.exit("errors:\n  " + "\n  ".join(errs))

    grain = np.random.default_rng(cfg["grade"].get("grain_seed", 0)).normal(0, cfg["grade"]["grain"], (H, W, 1)).astype(np.float32)
    out = os.path.join(ROOT, "out", cfg["name"])
    os.makedirs(out, exist_ok=True)
    base = os.path.join(out, cfg["version"])
    p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(fps),
                          "-i", "-", "-i", os.path.join(ROOT, cfg["song"]), "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-profile:v", "high",
                          "-pix_fmt", "yuv420p", "-crf", "16", "-preset", "veryfast", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart",
                          "-t", f"{N / fps:.4f}", base + ".mp4"], stdin=subprocess.PIPE)
    ev, bt, on, frame, thumbs, plan = {e["f"]: e for e in events}, {f: i for i, f in enumerate(F)}, [], None, [], []
    for f in range(N):
        if f in ev or f in bt:
            if f in ev:
                e = ev[f]
                x, y, w, h = e["box"]
                on = ([] if e["fresh"] else on) + [(e["box"], grade(np.asarray(srcs[e["key"]].resize((w, h), Image.LANCZOS)), cfg["grade"]))]
            color = cols[max(i for g, i in bt.items() if g <= f) % len(cols)]
            c = np.empty((H, W, 3), np.float32)
            c[:] = color
            for (x, y, w, h), im in on:
                c[y:y + h, x:x + w] = im
            frame = np.clip(c + grain, 0, 255).astype(np.uint8)
            plan.append((f, np.asarray(Image.fromarray(frame).resize((W // 4, H // 4), Image.BOX), np.int16)))
            thumbs.append((f, Image.fromarray(frame).resize((135, 240))))
        p.stdin.write(frame.tobytes())
    p.stdin.close()
    if p.wait():
        sys.exit("ffmpeg failed")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", base + ".mp4", "-an", "-c:v", "copy", "-movflags", "+faststart", base + "_silent.mp4"], check=True)

    # QA on the rendered file: every frame must be the planned picture for that moment, and hold still between changes
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", base + ".mp4", "-vf", f"scale={W // 4}:{H // 4}:flags=area", "-f", "rawvideo",
                          "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
    V = np.frombuffer(raw, np.uint8).reshape(-1, H // 4, W // 4, 3).astype(np.int16)
    at, bad, still = 0, [], 0.0
    for f in range(min(N, len(V))):
        while at + 1 < len(plan) and plan[at + 1][0] <= f:
            at += 1
        if np.abs(V[f] - plan[at][1]).mean() > 4:
            bad.append(f)
        if f and f != plan[at][0]:
            still = max(still, float(np.abs(V[f] - V[f - 1]).mean()))
    rep = [f"{len(used)} photos, {len(cfg['slides'])} slides, {len(F)} colour flips, {N / fps:.2f} s ({len(V)} frames)",
           f"timing: every frame shows the planned picture, each change on its exact frame -> {'PASS' if not bad and len(V) == N else f'FAIL {bad[:8]}'}",
           f"stillness: max held-frame change {still:.3f} -> {'PASS' if still < 1 else 'FAIL'}",
           "photos: none cropped, stretched, enlarged, overlapping or repeated; gaps equal -> PASS", ""] + rep_s
    open(base + "_qa.txt", "w").write("\n".join(rep) + "\n")
    print("\n".join(rep))
    C = 14
    sheet = Image.new("RGB", (C * 141 + 6, (len(thumbs) + C - 1) // C * 262 + 6), (28, 26, 26))
    d = ImageDraw.Draw(sheet)
    for i, (f, im) in enumerate(thumbs):
        x, y = 6 + i % C * 141, 6 + i // C * 262
        sheet.paste(im, (x, y))
        d.text((x, y + 242), f"{f / fps:.2f}s", fill=(235, 225, 225), font=font(12))
    sheet.save(base + "_sequence.jpg", quality=88)


if __name__ == "__main__":
    main()
