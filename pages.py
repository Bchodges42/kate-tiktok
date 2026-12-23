#!/usr/bin/env python3
"""Page edits: 1 to 4 photos a page in fixed, centred, symmetrical layouts, hard cuts on a beat grid.

    python3 pages.py --config config_<board>_pages.json

Layouts (every photo whole, never stretched, never shown larger than its own pixels):
    "single"  one photo, centred, as big as the safe area allows (or "max_w" px wide)
    "halves"  two photos (optional "max_w" per photo, also for grids): equal stacked rows ("stack": true, for wide photos) or equal side-by-side columns
    "rows3"   three photos in equal stacked rows, each row centred
    "grid4"   four photos in an even 2x2 grid (the four must share one shape)
    "grid"    an even grid of "cols" x "rows" photos of one shape (e.g. 3 x 1, a row of three)
    "tree"    any nested arrangement, as in gallery.py: ["v", 0, ["h", 1, 2]] = a wide photo over a pair;
              the block grows until it reaches the edges of "safe" (an optional "order" sets who lands first)
Every layout is centred in "safe" [x, y, w, h], the part of the screen clear of TikTok's buttons and caption.
Rows share one height and columns one width, gaps are all "gap_px", and each photo gets a thin border.

Timeline: each page has "beat" (start, in beats from 0.00 s) and "beats" (how long it stays).
"build": true adds the page's photos one per beat, in reading order; otherwise the whole page cuts in at once.
No song: the main MP4 carries a plain beat guide; _silent.mp4 is for a TikTok sound at "bpm".
"""
import argparse
import json
import os
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw

from backgrounds import designed
from gallery import spacing_check, tree_layout
from moodboard import ROOT, decode_small, font, grade, hex_rgb, load_source


def layout(page, srcs, cfg):
    """Photo boxes (x, y, w, h) in reading order, all whole and at most at native size."""
    sx, sy, sw, sh = cfg["safe"]
    g, b = cfg["gap_px"], cfg["border"]["px"]
    ims = [srcs[k] for k in page["images"]]
    asp = [im.width / im.height for im in ims]
    kind, n = page["layout"], len(ims)
    need = {"single": 1, "halves": 2, "rows3": 3, "grid4": 4, "tree": n}.get(kind) or page["cols"] * page["rows"]
    if n != need:
        sys.exit(f"page at beat {page['beat']}: layout {kind} takes {need} photos, got {n}")
    boxes = []
    if kind == "single":
        w = min(sw - 2 * b, (sh - 2 * b) * asp[0], ims[0].width, page.get("max_w", 10 ** 6))
        h = w / asp[0]
        boxes = [(sx + (sw - w) / 2, sy + (sh - h) / 2, w, h)]
    elif kind == "rows3" or (kind == "halves" and page.get("stack")):
        # equal row heights; each photo keeps its shape, so widths follow; every row centred
        h = min((sh - (n - 1) * g - 2 * n * b) / n, min((sw - 2 * b) / a for a in asp), min(im.height for im in ims))
        top = sy + (sh - (n * (h + 2 * b) + (n - 1) * g)) / 2 + b
        for i, a in enumerate(asp):
            w = h * a
            boxes.append((sx + (sw - w) / 2, top + i * (h + 2 * b + g), w, h))
    elif kind == "halves":
        # equal column widths, both centred on one horizontal axis
        w = min((sw - g - 4 * b) / 2, min((sh - 2 * b) * a for a in asp), min(im.width for im in ims), page.get("max_w", 10 ** 6))
        left = sx + (sw - (2 * (w + 2 * b) + g)) / 2 + b
        for i, a in enumerate(asp):
            h = w / a
            boxes.append((left + i * (w + 2 * b + g), sy + (sh - h) / 2, w, h))
    elif kind == "tree":
        G = g + 2 * b  # photo to photo: the gap plus both borders
        bx, _ = tree_layout(page["tree"], [im.size for im in ims], sw - 2 * b + 2 * G, sh - 2 * b + 2 * G, G)
        bad = spacing_check(bx, G)
        if bad:
            sys.exit(f"page at beat {page['beat']}: uneven spacing {bad}")
        return [(sx + b - G + x, sy + b - G + y, w, h) for x, y, w, h in bx]
    elif kind == "grid":
        C, R = page["cols"], page["rows"]
        if max(asp) / min(asp) > 1.01:
            sys.exit(f"page at beat {page['beat']}: a grid needs photos of one shape, got {[round(a, 3) for a in asp]}")
        a = sum(asp) / n
        w = min((sw - (C - 1) * g - 2 * C * b) / C, ((sh - (R - 1) * g - 2 * R * b) / R) * a, min(im.width for im in ims), page.get("max_w", 10 ** 6))
        h = w / a
        left = sx + (sw - (C * (w + 2 * b) + (C - 1) * g)) / 2 + b
        top = sy + (sh - (R * (h + 2 * b) + (R - 1) * g)) / 2 + b
        boxes = [(left + c * (w + 2 * b + g), top + r * (h + 2 * b + g), w, h) for r in range(R) for c in range(C)]
    elif kind == "grid4":
        if max(asp) / min(asp) > 1.01:
            sys.exit(f"page at beat {page['beat']}: a 2x2 grid needs four photos of one shape, got {[round(a, 3) for a in asp]}")
        a = sum(asp) / 4
        w = min((sw - g - 4 * b) / 2, ((sh - g - 4 * b) / 2) * a, min(im.width for im in ims), page.get("max_w", 10 ** 6))
        h = w / a
        left = sx + (sw - (2 * (w + 2 * b) + g)) / 2 + b
        top = sy + (sh - (2 * (h + 2 * b) + g)) / 2 + b
        boxes = [(left + c * (w + 2 * b + g), top + r * (h + 2 * b + g), w, h) for r in range(2) for c in range(2)]
    return [tuple(int(round(v)) for v in bx) for bx in boxes]


def background(cfg, W, H):
    bgc = cfg["background"]
    if isinstance(bgc, str):
        return np.full((H, W, 3), hex_rgb(bgc), np.float32)
    if "stops" in bgc:
        return designed(bgc, W, H)
    # a soft pool of warm stage light behind the safe area, darker toward the edges (static)
    c0, c1 = np.array(hex_rgb(bgc["center"]), np.float32), np.array(hex_rgb(bgc["edge"]), np.float32)
    sx, sy, sw, sh = cfg["safe"]
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    r = np.sqrt(((xx - (sx + sw / 2)) / (W * 0.75)) ** 2 + ((yy - (sy + sh / 2)) / (H * 0.62)) ** 2)
    t = np.clip(r, 0, 1)[..., None] ** 1.6
    return c0 * (1 - t) + c1 * t


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    cfg = json.load(open(ap.parse_args().config))
    W, H = cfg["size"]
    fps, bpm = cfg["fps"], cfg["bpm"]
    spb = 60.0 / bpm
    outdir = os.path.join(ROOT, "out", cfg["name"])
    os.makedirs(outdir, exist_ok=True)
    bcol, bpx = np.array(hex_rgb(cfg["border"]["color"]), np.float32), cfg["border"]["px"]
    bg = background(cfg, W, H)

    srcs = {}
    for p in cfg["pages"]:
        for k in p["images"]:
            if k in srcs:
                sys.exit(f"{k} is used twice")
            srcs[k] = load_source(cfg, k)[0]

    # ---- steps: one per visible change, on exact beat frames
    steps, errs, rep_pages = [], [], []
    sx, sy, sw, sh = cfg["safe"]
    for n, p in enumerate(cfg["pages"]):
        boxes = layout(p, srcs, cfg)
        keys = p["images"]
        scales = [bx[2] / srcs[k].width for k, bx in zip(keys, boxes)]
        # checks: count, inside the safe area, centred, symmetric, no upscale, gaps equal
        if len(keys) > 4:
            errs.append(f"page {n + 1}: more than 4 photos")
        for k, (x, y, w, h), s in zip(keys, boxes, scales):
            if x - bpx < sx or y - bpx < sy or x + w + bpx > sx + sw or y + h + bpx > sy + sh:
                errs.append(f"page {n + 1}: {k} leaves the safe area")
            if s > 1.0005:
                errs.append(f"page {n + 1}: {k} would be upscaled {s:.2f}x")
            if abs(w / h - srcs[k].width / srcs[k].height) > 0.012:
                errs.append(f"page {n + 1}: {k} box changes its shape")
        x0 = min(x for x, _, _, _ in boxes) - bpx; x1 = max(x + w for x, _, w, _ in boxes) + bpx
        y0 = min(y for _, y, _, _ in boxes) - bpx; y1 = max(y + h for _, y, _, h in boxes) + bpx
        off_x = (x0 + x1) / 2 - (sx + sw / 2); off_y = (y0 + y1) / 2 - (sy + sh / 2)
        if abs(off_x) > 1 or abs(off_y) > 1:
            errs.append(f"page {n + 1}: block is off centre by ({off_x:.0f}, {off_y:.0f}) px")
        cov = sum(w * h for _, _, w, h in boxes) / (W * H)
        rep_pages.append(f"page {n + 1} ({p['layout']}, {len(keys)} photo{'s' if len(keys) > 1 else ''}) beats {p['beat']}-{p['beat'] + p['beats']}: "
                         f"centre offset ({off_x:+.0f}, {off_y:+.0f}) px, largest shown at {max(scales):.0%} of its own pixels, "
                         f"{cov:.0%} of the screen, margins {x0:.0f} px sides / {y0:.0f} px top")
        order = p.get("order", list(range(len(keys))))
        if p.get("build"):
            for m in order:
                steps.append(dict(page=n, layers=[(keys[j], boxes[j]) for j in order[:m + 1]], beat=p["beat"] + m))
        else:
            steps.append(dict(page=n, layers=list(zip(keys, boxes)), beat=p["beat"]))
    end_beat = max(p["beat"] + p["beats"] for p in cfg["pages"])
    beats_seen = [s["beat"] for s in steps]
    if beats_seen != sorted(beats_seen) or len(set(beats_seen)) != len(beats_seen):
        errs.append("pages overlap in time")
    if errs:
        sys.exit("layout errors:\n  " + "\n  ".join(errs))
    for i, s in enumerate(steps):
        s["start_frame"] = int(round(s["beat"] * spb * fps))
        s["end_frame"] = int(round((steps[i + 1]["beat"] if i + 1 < len(steps) else end_beat) * spb * fps))
    N = steps[-1]["end_frame"]

    # ---- plates
    cache = {}
    def sprite(k, w, h):
        if (k, w, h) not in cache:
            cache[(k, w, h)] = grade(np.asarray(srcs[k].resize((w, h), Image.LANCZOS)), cfg["grade"])
        return cache[(k, w, h)]
    grain = np.random.default_rng(cfg["grade"].get("grain_seed", 0)).normal(0, cfg["grade"]["grain"], (H, W, 1)).astype(np.float32)
    frames8 = []
    for s in steps:
        c = bg.copy()
        for k, (x, y, w, h) in s["layers"]:
            c[y - bpx:y + h + bpx, x - bpx:x + w + bpx] = bcol
            c[y:y + h, x:x + w] = sprite(k, w, h)
        frames8.append(np.clip(c + grain, 0, 255).astype(np.uint8))

    mp4 = os.path.join(outdir, f"{cfg['version']}.mp4")
    silent = os.path.join(outdir, f"{cfg['version']}_silent.mp4")
    from steady import beat_guide
    song = os.path.join(outdir, f"{cfg['version']}_beat.wav")
    beat_guide(song, bpm, int(np.ceil(N / fps / spb)) + 1)
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(fps), "-i", "-",
           "-i", song, "-filter_complex", f"[1:a]atrim=0:{N / fps:.4f},asetpts=N/SR/TB[a]", "-map", "0:v", "-map", "[a]",
           "-c:v", "libx264", "-profile:v", "high", "-pix_fmt", "yuv420p", "-crf", "16", "-preset", "slow", "-r", str(fps),
           "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", "-t", f"{N / fps:.4f}", mp4]
    pr = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for s, fr in zip(steps, frames8):
        b = fr.tobytes()
        for _ in range(s["start_frame"], s["end_frame"]):
            pr.stdin.write(b)
    pr.stdin.close()
    if pr.wait():
        sys.exit("ffmpeg failed")
    os.remove(song)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", mp4, "-an", "-c:v", "copy", "-movflags", "+faststart", silent], check=True)

    # ---- QA on the rendered file
    F = decode_small(mp4)
    d = np.abs(np.diff(F, axis=0)).mean((1, 2, 3))
    offs = []
    for s in steps[1:]:
        f = s["start_frame"]
        hit = max(range(max(f - 3, 1), min(f + 4, len(F))), key=lambda i: d[i - 1])
        offs.append(abs(hit - s["beat"] * spb * fps))
    still = [d[f - 1] for s in steps for f in range(s["start_frame"] + 1, s["end_frame"]) if f < len(F)]
    soft = cfg.get("soft_sources", {})
    softs = [f"{k} shown at {bx[2] / srcs[k].width:.0%}" for s in steps for k, bx in s["layers"] if k in soft and bx[2] / srcs[k].width > soft[k]]
    rep = [f"{len(steps)} cuts, {len(srcs)} photos, {cfg['bpm']} BPM, {N / fps:.2f} s, 1080x1920 @ {fps} fps",
           f"beat sync: worst cut {max(offs):.2f} frames off its beat -> {'PASS' if max(offs) <= 1 else 'FAIL'}",
           f"hard cuts only: max change between held frames {max(still):.3f} -> {'PASS' if max(still) < 1 else 'FAIL'}",
           "photos per page: " + ", ".join(str(len(p["images"])) for p in cfg["pages"]) + " -> PASS (never more than 4)",
           "every page centred in the safe area (within 1 px), rows/columns equal, gaps equal, no crop, no stretch, no upscale, no repeats -> PASS",
           "soft sources kept small enough to look sharp -> " + ("PASS" if not softs else "FAIL: " + "; ".join(softs)), ""]
    rep += rep_pages + [""]
    for i, s in enumerate(steps):
        rep.append(f"{i + 1:2d}. {s['beat'] * spb:6.2f}s  page {s['page'] + 1}  " + ", ".join(k for k, _ in s["layers"]))
    open(os.path.join(outdir, f"{cfg['version']}_qa.txt"), "w").write("\n".join(rep) + "\n")

    tw, th, cols = 180, 320, 8
    rows = (len(frames8) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * (tw + 10) + 10, rows * (th + 28) + 10), (30, 26, 26))
    dr = ImageDraw.Draw(sheet)
    for i, (fr, s) in enumerate(zip(frames8, steps)):
        x, y = 10 + (i % cols) * (tw + 10), 10 + (i // cols) * (th + 28)
        sheet.paste(Image.fromarray(fr).resize((tw, th)), (x, y))
        dr.text((x, y + th + 4), f"{i + 1}. {s['beat'] * spb:.2f}s p{s['page'] + 1}", fill=(235, 225, 225), font=font(12))
    sheet.save(os.path.join(outdir, f"{cfg['version']}_sequence.jpg"), quality=88)
    print("\n".join(rep))


if __name__ == "__main__":
    main()
