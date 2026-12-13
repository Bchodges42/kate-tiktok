#!/usr/bin/env python3
"""Keep a ledger of how each posted TikTok did, and summarise what performs.

The numbers come from the Metricool connector (Claude calls it; this script only reads the saved
result). The ledger lives in .claude/skills/tiktok-edit/performance/:

    posts.json    one entry per video id: date, length, views, likes, comments, shares, and the tags
                  Claude adds (kind, niche, and the edit config when the video came from this repo).
                  Only numbers anyone can see on the TikTok profile go here: the repo is public.
                  No captions, handle or account details.
    private.json  reach, average watch time, full-watch rate and saves, when Metricool reports them.
                  Git-ignored; it lives only in the session that pulled it.

    perf.py ingest <metricool.json>
        <metricool.json> is the getAnalyticsDataByMetrics result, saved as is, for the metrics
        TKPO02 TKPO03 TKPO05 TKPO06 TKPO07 TKPO08 TKPO09 TKPO10 TKPO11 TKPO13 TKPO15 TKPO23 in that order
        (published, url, caption, duration, views, likes, comments, shares, reach, full-watch rate,
        average watch time, saves). Updates the numbers, keeps one snapshot per day, and prints the
        posts that still need tags, with their captions, so they can be tagged.

    perf.py tag <tags.tsv>
        One line per video: <video id> TAB <kind> TAB <niche> [TAB <edit config>].
        Kinds: film-tv, music, celebrity, place, season, outfit-colour, nostalgia, lifestyle, aesthetic.

    perf.py report
        Rewrites the numbers section of performance.md (between the stats markers).
"""
import argparse
import datetime as dt
import json
import os
import re
import statistics
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIR = os.path.join(HERE, "performance")
POSTS = os.path.join(DIR, "posts.json")
PRIVATE = os.path.join(DIR, "private.json")
MD = os.path.join(HERE, "performance.md")
KINDS = ["film-tv", "music", "celebrity", "place", "season", "outfit-colour", "nostalgia", "lifestyle", "aesthetic"]
START, END = "<!-- stats:start -->", "<!-- stats:end -->"


def load(path, default):
    return json.load(open(path)) if os.path.exists(path) else default


def save(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    json.dump(obj, open(path, "w"), indent=1, ensure_ascii=False, sort_keys=True)


def num(v):
    try:
        return float(v) if v not in (None, "") else None
    except ValueError:
        return None


def ingest(a):
    raw = json.load(open(a.file))
    rows = raw.get("rows", raw) if isinstance(raw, dict) else raw
    posts, priv = load(POSTS, {}), load(PRIVATE, {})
    today = dt.date.today().isoformat()
    need = []
    for r in rows:
        r = list(r) + [None] * (12 - len(r))
        m = re.search(r"/video/(\d+)", r[1] or "")
        if not m:
            continue
        vid = m.group(1)
        p = posts.setdefault(vid, {})
        p["published"] = f"{r[0][:4]}-{r[0][4:6]}-{r[0][6:8]}" if r[0] and len(r[0]) >= 8 else r[0]
        p["length_s"] = num(r[3])
        nums = dict(views=num(r[4]), likes=num(r[5]), comments=num(r[6]), shares=num(r[7]))
        # Metricool reports 0 views for some posts it has not synced; that is missing data, not zero
        p["no_data"] = not nums["views"]
        p.update({k: v for k, v in nums.items()})
        snaps = p.setdefault("snapshots", {})
        snaps[today] = [nums["views"], nums["likes"], nums["comments"], nums["shares"]]
        extra = dict(reach=num(r[8]), full_watch_rate=num(r[9]), avg_watch_s=num(r[10]), saves=num(r[11]))
        extra = {k: v for k, v in extra.items() if v is not None}
        if extra:
            priv.setdefault(vid, {}).update(extra, as_of=today)
        if not p.get("kind"):
            need.append((vid, p["published"], (r[2] or "").strip()))
    save(POSTS, posts)
    if priv:
        save(PRIVATE, priv)
    print(f"{len(rows)} rows -> {len(posts)} posts in the ledger ({sum(1 for p in posts.values() if p.get('no_data'))} without data yet)")
    if priv:
        print(f"Private metrics for {len(priv)} posts kept in {PRIVATE} (git-ignored)")
    else:
        print("No reach, watch time or saves reported: these need a TikTok Business account linked in Metricool.")
    if need:
        print(f"\n{len(need)} posts need tags (write a tags.tsv, then run perf.py tag):")
        for vid, d, cap in need:
            print(f"{vid}\t{d}\t{cap[:120]}")


def tag(a):
    posts = load(POSTS, {})
    n = 0
    for line in open(a.file):
        line = line.rstrip("\n")
        if not line.strip() or line.startswith("#"):
            continue
        parts = line.split("\t")
        if len(parts) < 3:
            sys.exit(f"Need: id TAB kind TAB niche [TAB edit]: {line}")
        vid, kind, niche = parts[0].strip(), parts[1].strip(), parts[2].strip()
        if kind not in KINDS:
            sys.exit(f"Unknown kind '{kind}' for {vid}. Use one of: {', '.join(KINDS)}")
        if vid not in posts:
            print(f"  {vid} not in the ledger, skipped")
            continue
        posts[vid].update(kind=kind, niche=niche)
        if len(parts) > 3 and parts[3].strip():
            posts[vid]["edit"] = parts[3].strip()
        n += 1
    save(POSTS, posts)
    print(f"Tagged {n} posts.")


def med(xs):
    xs = [x for x in xs if x is not None]
    return statistics.median(xs) if xs else None


def fmt(n):
    if n is None:
        return "-"
    return f"{n / 1000:.1f}k" if n >= 1000 else f"{n:.0f}"


def pct(x):
    return "-" if x is None else f"{x * 100:.1f}%"


def report(a):
    posts = load(POSTS, {})
    priv = load(PRIVATE, {})
    live = [dict(p, id=k) for k, p in posts.items() if not p.get("no_data")]
    for p in live:
        p["like_rate"] = p["likes"] / p["views"] if p.get("views") else None
        p["share_rate"] = p["shares"] / p["views"] if p.get("views") else None
    if not live:
        sys.exit("No posts with data yet.")
    dates = sorted(p["published"] for p in live if p.get("published"))
    snap = max((d for p in posts.values() for d in p.get("snapshots", {})), default="?")
    allmed = med(p["views"] for p in live)
    out = [START, "",
           f"Numbers as of {snap}: {len(live)} videos posted {dates[0]} to {dates[-1]} with data "
           f"({sum(1 for p in posts.values() if p.get('no_data'))} more show no data in Metricool yet). "
           f"Median views {fmt(allmed)}; median like rate {pct(med(p['like_rate'] for p in live))}. "
           "Like rate is likes per view, the best engagement measure available until watch time is reported.", ""]

    out += ["### By kind of topic", "", "| Kind | Videos | Median views | Median like rate | Hits (2x median or more) | Best |",
            "| --- | ---: | ---: | ---: | ---: | --- |"]
    rows = []
    for k in KINDS:
        g = [p for p in live if p.get("kind") == k]
        if not g:
            continue
        best = max(g, key=lambda p: p["views"])
        hits = sum(1 for p in g if p["views"] >= 2 * allmed)
        rows.append((med(p["views"] for p in g), f"| {k} | {len(g)} | {fmt(med(p['views'] for p in g))} | "
                     f"{pct(med(p['like_rate'] for p in g))} | {hits} | {best.get('niche', '?')} ({fmt(best['views'])}) |"))
    out += [r for _, r in sorted(rows, key=lambda x: -x[0])]
    untagged = [p for p in live if not p.get("kind")]
    if untagged:
        out.append(f"\n{len(untagged)} videos are not tagged yet and are left out of this table.")

    out += ["", "### By length", "", "| Length | Videos | Median views | Median like rate |", "| --- | ---: | ---: | ---: |"]
    for lo, hi, label in ((0, 10, "up to 10 s"), (11, 14, "11 to 14 s"), (15, 18, "15 to 18 s"), (19, 999, "19 s or more")):
        g = [p for p in live if p.get("length_s") and lo <= p["length_s"] <= hi]
        if g:
            out.append(f"| {label} | {len(g)} | {fmt(med(p['views'] for p in g))} | {pct(med(p['like_rate'] for p in g))} |")

    out += ["", "### Top 12", "", "| Posted | Niche | Kind | Length | Views | Like rate | Shares |", "| --- | --- | --- | ---: | ---: | ---: | ---: |"]
    for p in sorted(live, key=lambda p: -p["views"])[:12]:
        out.append(f"| {p['published']} | {p.get('niche', '?')} | {p.get('kind', '?')} | {fmt(p.get('length_s'))} s | "
                   f"{fmt(p['views'])} | {pct(p['like_rate'])} | {fmt(p['shares'])} |")

    edits = [p for p in live if p.get("edit")]
    if edits:
        out += ["", "### Videos made in this repo", "", "| Edit config | Niche | Views | Like rate |", "| --- | --- | ---: | ---: |"]
        for p in sorted(edits, key=lambda p: -p["views"]):
            out.append(f"| `{p['edit']}` | {p.get('niche', '?')} | {fmt(p['views'])} | {pct(p['like_rate'])} |")
    if priv:
        have = [dict(posts.get(k, {}), **v) for k, v in priv.items()]
        out += ["", f"Watch data (from the git-ignored private.json, {len(have)} videos): median average watch "
                f"{fmt(med(p.get('avg_watch_s') for p in have))} s, median full-watch rate {fmt(med(p.get('full_watch_rate') for p in have))}%."]
    out += ["", END]
    md = open(MD).read() if os.path.exists(MD) else f"# Performance\n\n{START}\n{END}\n"
    if START not in md:
        md += f"\n{START}\n{END}\n"
    md = md[:md.index(START)] + "\n".join(out) + md[md.index(END) + len(END):]
    open(MD, "w").write(md)
    print(f"Updated {MD}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    i = sp.add_parser("ingest")
    i.add_argument("file")
    t = sp.add_parser("tag")
    t.add_argument("file")
    sp.add_parser("report")
    a = ap.parse_args()
    dict(ingest=ingest, tag=tag, report=report)[a.cmd](a)


if __name__ == "__main__":
    main()
