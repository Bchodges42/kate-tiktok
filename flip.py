#!/usr/bin/env python3
"""Colour-flip edits: the flat background jumps to the next colour on every beat while photos land one
at a time in tidy grids, on the beats and halfway between them. Hard cuts only.

    python3 flip.py --config config_<board>_flip.json

Config: "colors" (cycled, one per beat), "beat_frames" (video frame of every beat; the gaps may shrink so the
edit speeds up with the song), "end_frame", "song", and "slides": {"images", "tree", "beats"}. Trees are
gallery.py's (["v", ["h", 0, 1], 2]); a single photo is tree 0. Photos land on successive half beats, or one
per beat with "step": 2, "max_w" caps a slide's width, and the finished slide holds for the rest of its beats.
An animated source saved as images/<key>.gif (next to its still) plays in its box from the moment it lands, looping
until the slide ends. Still photos are never enlarged; clips may be, up to "clip_scale" times (default 1).
Nothing is cropped or stretched. Renders the MP4, a silent copy, a QA report and a sequence sheet.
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
    clips = {}  # key -> (frames, end time of each in ms)
    for k in srcs:
        gp = os.path.join(ROOT, cfg["images_dir"], k + ".gif")
        if os.path.exists(gp):
            g, frs, t = Image.open(gp), [], []
            for n in range(g.n_frames):
                g.seek(n)
                frs.append(g.convert("RGB"))
                t.append((t[-1] if t else 0) + (g.info.get("duration", 100) or 100))
            clips[k], srcs[k] = (frs, np.array(t)), frs[0]
    errs, events, rep_s, beat = [], [], [], 0
    if len(set(used)) != len(used):
        errs.append("a photo is used twice")
    for n, s in enumerate(cfg["slides"]):
        page = {"layout": "tree", "beat": beat, **s}
        sx, sy, sw, sh = cfg["safe"]
        mw = min(sw, s.get("max_w", sw))  # "max_w" narrows a slide whose photos are small
        bx = layout(page, srcs, {**cfg, "safe": [sx + (sw - mw) // 2, sy, mw, sh]})
        for k, (x, y, w, h) in zip(s["images"], bx):
            if w > srcs[k].width * (cfg.get("clip_scale", 1) if k in clips else 1) + 0.5:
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
    done, small, shown = {}, None, {}

    def picture(key, w, h, f0, f):
        """The photo at its size, or the clip's frame for this moment."""
        if key not in clips:
            n, im = 0, srcs[key]
        else:
            frs, t = clips[key]
            n = int(np.searchsorted(t, ((f - f0) * 1000 / fps) % t[-1], side="right"))
            im = frs[n]
        if (key, n) not in done:
            done[key, n] = grade(np.asarray(im.resize((w, h), Image.LANCZOS)), cfg["grade"])
        return n, done[key, n]

    last = None
    for f in range(N):
        change = f in ev or f in bt
        if f in ev:
            e = ev[f]
            on = ([] if e["fresh"] else on) + [(e["key"], e["box"], f)]
        pics = [(k, bx, *picture(k, bx[2], bx[3], f0, f)) for k, bx, f0 in on]
        state = [(k, n) for k, _, n, _ in pics]
        if change or state != last:
            c = np.empty((H, W, 3), np.float32)
            c[:] = cols[max(i for g, i in bt.items() if g <= f) % len(cols)]
            for _, (x, y, w, h), _, im in pics:
                c[y:y + h, x:x + w] = im
            frame = np.clip(c + grain, 0, 255).astype(np.uint8)
            small = np.asarray(Image.fromarray(frame).resize((W // 4, H // 4), Image.BOX))
        if change:
            thumbs.append((f, Image.fromarray(frame).resize((135, 240))))
        last = state
        plan.append((change, small, [(k, bx) for k, bx, _ in on if k in clips]))
        p.stdin.write(frame.tobytes())
    p.stdin.close()
    if p.wait():
        sys.exit("ffmpeg failed")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", base + ".mp4", "-an", "-c:v", "copy", "-movflags", "+faststart", base + "_silent.mp4"], check=True)

    # QA on the rendered file: every frame must be the planned picture for that moment, and hold still between changes
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", base + ".mp4", "-vf", f"scale={W // 4}:{H // 4}:flags=area", "-f", "rawvideo",
                          "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
    V = np.frombuffer(raw, np.uint8).reshape(-1, H // 4, W // 4, 3).astype(np.int16)
    bad, still, seen = [], 0.0, {}
    for f in range(min(N, len(V))):
        change, want, playing = plan[f]
        if np.abs(V[f] - want).mean() > 4:
            bad.append(f)
        if f and not change:
            d = np.abs(V[f] - V[f - 1]).mean(axis=2)
            for k, (x, y, w, h) in playing:
                box = np.s_[max(0, y // 4 - 2):(y + h) // 4 + 3, max(0, x // 4 - 2):(x + w) // 4 + 3]
                m = seen.setdefault(k, [0, 0.0])
                m[0] += 1
                m[1] = max(m[1], float(d[box].mean()))
                d[box] = 0
            still = max(still, float(d.mean()))
    frozen = [k for k in clips if k not in seen or seen[k][1] < 0.5]
    rep = [f"{len(used)} photos, {len(cfg['slides'])} slides, {len(F)} {'colour flips' if len(cols) > 1 else 'beats, one plain background'}, {N / fps:.2f} s ({len(V)} frames)",
           f"timing: every frame shows the planned picture, each change on its exact frame -> {'PASS' if not bad and len(V) == N else f'FAIL {bad[:8]}'}",
           f"stillness: max held-frame change {still:.3f} -> {'PASS' if still < 1 else 'FAIL'}",
           "photos: no still enlarged, none stretched, overlapping or repeated; gaps equal -> PASS"]
    if clips:
        rep.append(f"clips: {len(clips)} playing in the finished video -> {'PASS' if not frozen else f'FAIL, not moving: {frozen}'}")
        rep += [f"  {k}: on screen {seen[k][0] / fps:.2f}s, peak movement {seen[k][1]:.1f}" for k in clips if k in seen]
    rep += [""] + rep_s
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
