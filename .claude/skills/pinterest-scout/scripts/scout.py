#!/usr/bin/env python3
"""Find public Pinterest boards for a topic, score them, and either recommend boards or collect pins.

Everything here reads public pages and Pinterest's public embed-widget feed through curl (so the
session proxy is used). Nothing logs in, and Pinterest's internal search API is not used.

    scout.py harvest "<topic>" --seed <url> [--seed <url> ...] --out DIR [--follow 3]
        Seeds are Pinterest "ideas" pages and pin pages found with web search, board links and
        pin.it links. Ideas pages list related boards, top pins and related topics; up to --follow
        related topics that share words with the topic are opened too. Writes DIR/candidates.json.

    scout.py boards --out DIR [--max 24] [--include-mine]
        Fetches every candidate board's newest pins (at most 50) through the widget feed, scores the
        boards, and writes DIR/boards.json, DIR/overview-N.jpg (one row per board) and
        DIR/board-<code>-N.jpg (every pin, labelled with its code and save count). Boards the ledger
        marks rejected are left out; liked boards and owners rank higher.

    scout.py collect --out DIR --picks picks.txt [--to-images PREFIX]
        picks.txt has one line per pin: "<code> <short-name> [kind]" (codes come from the sheets,
        e.g. B03-07 or T-12). Downloads each pick at its largest size, flags soft sources and
        near-duplicates (within the picks and against images/ already in the repo), and writes
        DIR/collection/, DIR/collection.json and DIR/collection-N.jpg. With --to-images, copies
        the keepers into images/<PREFIX>-<short-name>.jpg (GIF pins into clips/), after checking the
        prefix is not used in images/ on any branch.

    scout.py page --out DIR --shortlist shortlist.txt [--mode links|collection]
        shortlist.txt has one line per board to recommend: "<board code> <why it fits>". Saves the
        search to finds/<date>-<topic>.json, marks the boards "suggested" in the ledger, and builds
        DIR/page/ (index.html with every saved search, plus one preview strip per new board) to
        publish to the Board finds page.

    scout.py mark <board url or code> liked|used|rejected|suggested "<why>" [--topic T] [--out DIR]
        Records the user's verdict on a board in ledger.json so later searches learn from it.
"""
import argparse
import concurrent.futures as cf
import datetime as dt
import html
import json
import os
import re
import shutil
import statistics
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFont

SKILL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.path.dirname(os.path.dirname(os.path.dirname(SKILL)))
LEDGER = os.path.join(SKILL, "ledger.json")
FINDS = os.path.join(SKILL, "finds")
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
WIDGET_UA = "Mozilla/5.0 (compatible; board-fetch)"
STOP = {"a", "an", "and", "the", "of", "for", "in", "on", "to", "with", "aesthetic", "aesthetics", "board",
        "pinterest", "mood", "moodboard", "ideas", "inspo", "vibe", "vibes", "core", "my", "me"}


# ---------------------------------------------------------------- small helpers
def curl(url, binary=False, ua=UA, timeout=60):
    r = subprocess.run(["curl", "-sS", "-L", "--max-time", str(timeout), "-A", ua, url], capture_output=True)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.decode(errors="replace").strip()[:200])
    return r.stdout if binary else r.stdout.decode(errors="replace")


def words(text):
    return {w for w in re.findall(r"[a-z0-9]+", (text or "").lower()) if w not in STOP and len(w) > 1}


def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:48] or "topic"


def load_json(path, default):
    return json.load(open(path)) if os.path.exists(path) else default


def save_json(path, obj):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    json.dump(obj, open(path, "w"), indent=1, ensure_ascii=False)


def ledger():
    led = load_json(LEDGER, {})
    led.setdefault("me", "kholthaus8")
    led.setdefault("boards", {})
    return led


def font(size):
    for f in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"):
        if os.path.exists(f):
            return ImageFont.truetype(f, size)
    return ImageFont.load_default()


def size_url(url, size):
    """i.pinimg.com/<size>/aa/bb/cc/hash.jpg with another size."""
    return re.sub(r"pinimg\.com/[^/]+/", f"pinimg.com/{size}/", url, count=1)


def board_key(url):
    m = re.search(r"pinterest\.[a-z.]+(/[^/?#]+/[^/?#]+/)", url)
    path = m.group(1) if m else url
    if not path.startswith("/"):
        path = "/" + path
    return path if path.endswith("/") else path + "/"


def page_data(raw):
    """The JSON blobs a public Pinterest page is rendered from."""
    out = []
    for sid in ("__PWS_INITIAL_PROPS__", "__PWS_DATA__"):
        m = re.search(r'<script[^>]*id="%s"[^>]*>(.*?)</script>' % sid, raw, re.S)
        if m:
            try:
                out.append(json.loads(m.group(1)))
            except ValueError:
                pass
    return out


def walk(o, fn, key=""):
    if isinstance(o, dict):
        fn(o, key)
        for k, v in o.items():
            walk(v, fn, k)
    elif isinstance(o, list):
        for v in o:
            walk(v, fn, key)


# ---------------------------------------------------------------- harvest
def read_ideas(url, cand, topic_words):
    raw = curl(url)
    title = re.search(r"<title>(.*?)</title>", raw, re.S)
    title = html.unescape(title.group(1)).split("|")[0].strip() if title else url
    n_boards = n_pins = 0

    def grab(o, key):
        nonlocal n_boards, n_pins
        u = o.get("url")
        if isinstance(u, str) and re.fullmatch(r"/[^/]+/[^/]+/", u) and o.get("name") and "pin_count" in o \
                and not u.startswith(("/ideas/", "/pin/", "/search/")):
            b = cand["boards"].setdefault(u, dict(url=u, name=html.unescape(o.get("name") or ""), owner=u.split("/")[1],
                                                  pin_count=o.get("pin_count"), found_via=[]))
            b["updated"] = o.get("board_order_modified_at") or b.get("updated")
            if title not in b["found_via"]:
                b["found_via"].append(title)
            n_boards += 1
        if o.get("type") == "pin" and isinstance(o.get("images"), dict) and o.get("id"):
            ims = o["images"]
            best = ims.get("orig") or ims.get("736x") or {}
            if best.get("url") and o["id"] not in cand["top_pins"]:
                cand["top_pins"][o["id"]] = dict(id=o["id"], url=best["url"], width=best.get("width"),
                                                 height=best.get("height"), dominant=o.get("dominant_color"),
                                                 video=bool(o.get("videos")), from_ideas=title)
                n_pins += 1

    for blob in page_data(raw):
        walk(blob, grab)
    related = sorted(set(re.findall(r"/ideas/[a-z0-9-]+/\d+/", raw)))
    for r in related:
        full = "https://www.pinterest.com" + r
        if full not in cand["ideas_seen"] and full not in cand["related"]:
            cand["related"].append(full)
    print(f"  ideas  {title}: {n_boards} boards, {n_pins} top pins, {len(related)} related topics")


def read_pin(url, cand):
    raw = curl(url)
    m = re.search(r'content="https://www\.pinterest\.[a-z.]+(/[^/"]+/[^/"]+/)"[^>]*name="pinterestapp:pinboard"', raw) \
        or re.search(r'name="pinterestapp:pinboard"[^>]*content="https://www\.pinterest\.[a-z.]+(/[^/"]+/[^/"]+/)"', raw)
    if m:
        u = m.group(1)
        b = cand["boards"].setdefault(u, dict(url=u, name="", owner=u.split("/")[1], pin_count=None, found_via=[]))
        b["found_via"].append("pin " + url)
        print(f"  pin    {url} -> board {u}")
    else:
        print(f"  pin    {url}: no board found on the page")


def cmd_harvest(a):
    os.makedirs(a.out, exist_ok=True)
    path = os.path.join(a.out, "candidates.json")
    cand = load_json(path, dict(topic=a.topic, seeds=[], ideas_seen=[], related=[], boards={}, top_pins={}))
    tw = words(a.topic)
    for s in a.seed:
        s = s.strip()
        cand["seeds"].append(s)
        try:
            if "pin.it/" in s:
                s = subprocess.run(["curl", "-sS", "-L", "-o", "/dev/null", "-w", "%{url_effective}", "-A", UA, s],
                                   capture_output=True, text=True).stdout.strip()
            if "/ideas/" in s:
                cand["ideas_seen"].append(s)
                read_ideas(s, cand, tw)
            elif "/pin/" in s:
                read_pin(s, cand)
            else:
                u = board_key(s)
                cand["boards"].setdefault(u, dict(url=u, name="", owner=u.split("/")[1], pin_count=None, found_via=["seed"]))
                print(f"  board  {u}")
        except Exception as e:
            print(f"  skip   {s}: {e}")
    # widen with the related topics that share the most words with the topic
    ranked = sorted(cand["related"], key=lambda r: -len(tw & words(r.split("/ideas/")[1].split("/")[0])))
    for r in ranked[:a.follow]:
        if len(tw & words(r.split("/ideas/")[1].split("/")[0])) == 0:
            break
        cand["related"].remove(r)
        cand["ideas_seen"].append(r)
        try:
            read_ideas(r, cand, tw)
        except Exception as e:
            print(f"  skip   {r}: {e}")
    cand["related"] = [r for r in cand["related"] if r not in cand["ideas_seen"]]
    ranked = [r for r in ranked if r not in cand["ideas_seen"]]
    save_json(path, cand)
    print(f"{len(cand['boards'])} candidate boards, {len(cand['top_pins'])} top pins -> {path}")
    if cand["related"]:
        print("Related topics not opened (add with --seed if they fit):")
        for r in ranked[:8]:
            print("  ", r)


# ---------------------------------------------------------------- boards
def widget(user, board):
    raw = curl(f"https://api.pinterest.com/v3/pidgets/boards/{user}/{board}/pins/", ua=WIDGET_UA)
    data = json.loads(raw).get("data") or {}
    pins = []
    for p in data.get("pins") or []:
        ims = p.get("images") or {}
        im = ims.get("564x") or next(iter(ims.values()), {})
        if not im.get("url"):
            continue
        emb = p.get("embed") or {}
        stats = (p.get("aggregated_pin_data") or {}).get("aggregated_stats") or {}
        creator = (p.get("native_creator") or {}).get("username")
        pins.append(dict(id=p.get("id"), url=im["url"], w=im.get("width"), h=im.get("height"),
                         saves=stats.get("saves") or 0, video=bool(p.get("is_video")),
                         gif=emb.get("src") if emb.get("type") == "gif" else None,
                         dominant=p.get("dominant_color"), domain=p.get("domain") or "",
                         creator=creator, description=html.unescape(p.get("description") or "").strip()[:200]))
    b = data.get("board") or {}
    return pins, dict(name=html.unescape(b.get("name") or ""), description=html.unescape(b.get("description") or ""),
                      pin_count=b.get("pin_count"), followers=b.get("follower_count"))


def hue_spread(colors):
    """0 = one tight palette, 1 = every colour going. From the pins' dominant colours."""
    import colorsys
    pts = []
    for c in colors:
        if c and re.fullmatch(r"#[0-9a-fA-F]{6}", c):
            r, g, b = (int(c[i:i + 2], 16) / 255 for i in (1, 3, 5))
            h, l, s = colorsys.rgb_to_hls(r, g, b)
            pts.append((h, l, s))
    if len(pts) < 4:
        return None
    ls = statistics.pstdev(p[1] for p in pts)
    ss = statistics.pstdev(p[2] for p in pts)
    return round(min(1.0, (ls + ss) * 2.2), 2)


def thumbs(urls, folder):
    os.makedirs(folder, exist_ok=True)

    def one(u):
        dst = os.path.join(folder, re.sub(r"[^a-z0-9]", "", u.split("/")[-1].lower())[:40] + ".jpg")
        if not os.path.exists(dst):
            try:
                open(dst, "wb").write(curl(size_url(u, "236x"), binary=True, timeout=30))
                Image.open(dst).verify()
            except Exception:
                if os.path.exists(dst):
                    os.remove(dst)
                return u, None
        return u, dst

    with cf.ThreadPoolExecutor(8) as ex:
        return dict(ex.map(one, urls))


def contact(entries, out_prefix, title, cols=5, cell=300):
    """entries: (thumb path, label). Writes out_prefix-N.jpg, 20 per sheet."""
    f, ft = font(17), font(22)
    files = []
    for s in range(0, len(entries), cols * 4):
        chunk = entries[s:s + cols * 4]
        rows = -(-len(chunk) // cols)
        sheet = Image.new("RGB", (cols * cell, rows * cell + 40), "#202020")
        d = ImageDraw.Draw(sheet)
        d.text((10, 8), title[:110], fill="#ffffff", font=ft)
        for i, (path, label) in enumerate(chunk):
            x0, y0 = (i % cols) * cell, (i // cols) * cell + 40
            if path:
                im = Image.open(path).convert("RGB")
                im.thumbnail((cell - 10, cell - 10))
                x, y = x0 + (cell - im.width) // 2, y0 + (cell - im.height) // 2
                sheet.paste(im, (x, y))
            else:
                x, y = x0 + 5, y0 + 5
            tw = d.textlength(label, font=f)
            d.rectangle([x, y, x + tw + 10, y + 24], fill="#000000")
            d.text((x + 5, y + 2), label, fill="#ffffff", font=f)
        fn = f"{out_prefix}-{s // (cols * 4) + 1}.jpg"
        sheet.save(fn, quality=86)
        files.append(fn)
    return files


def short(n):
    n = n or 0
    return f"{n / 1000:.1f}k" if n >= 1000 else str(int(round(n)))


def cmd_boards(a):
    cand = load_json(os.path.join(a.out, "candidates.json"), None)
    if not cand:
        sys.exit("Run harvest first.")
    led = ledger()
    tw = words(cand["topic"])
    liked_owners = {v.get("owner") for v in led["boards"].values() if v.get("verdict") in ("liked", "used")}
    rejected_owners = {v.get("owner") for v in led["boards"].values() if v.get("verdict") == "rejected" and v.get("owner_too")}
    pool, mine, skipped = [], [], []
    for u, b in cand["boards"].items():
        v = led["boards"].get(u, {})
        if b["owner"].lower() == led["me"].lower():
            mine.append(u)
            if not a.include_mine:
                continue
        if v.get("verdict") == "rejected" or b["owner"] in rejected_owners:
            skipped.append(f"{u} (rejected before: {v.get('why') or 'owner rejected'})")
            continue
        pre = len(tw & words(b["name"])) / max(1, len(tw)) + min(b.get("pin_count") or 0, 300) / 600
        if any(v == "seed" or v.startswith("pin ") for v in b.get("found_via", [])):
            pre += 10  # a board named directly (a seed, or the board of a seed pin) is always read
        pool.append((pre, u))
    pool = [u for _, u in sorted(pool, reverse=True)[:a.max]]
    print(f"Reading {len(pool)} boards through the widget feed...")

    def fetch(u):
        user, board = u.strip("/").split("/")[:2]
        try:
            return u, widget(user, board), None
        except Exception as e:
            return u, None, str(e)

    rows = []
    with cf.ThreadPoolExecutor(6) as ex:
        for u, res, err in ex.map(fetch, pool):
            if not res or not res[0]:
                skipped.append(f"{u} (no pins in the feed: {err or 'secret, empty or blocked'})")
                continue
            pins, meta = res
            b = cand["boards"][u]
            b.update({k: v for k, v in meta.items() if v not in (None, "")})
            text = " ".join([b["name"], b.get("description", "")])
            pin_text = " ".join(p["description"] for p in pins)
            rel = min(1.0, len(tw & words(text)) / max(1, len(tw)) + 0.5 * len(tw & words(pin_text)) / max(1, len(tw)))
            saves = [p["saves"] for p in pins]
            med = statistics.median(saves) if saves else 0
            vid = sum(p["video"] for p in pins) / len(pins)
            spread = hue_spread([p["dominant"] for p in pins])
            import math
            pop = min(1.0, math.log10(1 + med) / 4)
            size = min(len(pins), 50) / 50
            score = 0.45 * rel + 0.25 * pop + 0.15 * size + 0.15 * (1 - vid)
            note = []
            v = led["boards"].get(u, {})
            if v.get("verdict") in ("liked", "used"):
                score += 0.15
                note.append(f"you {v['verdict']} this board before")
            elif b["owner"] in liked_owners:
                score += 0.1
                note.append("you liked another board by this owner")
            if v.get("verdict") == "suggested" and cand["topic"].lower() in [t.lower() for t in v.get("topics", [])]:
                score -= 0.1
                note.append("already suggested for this topic")
            if u in mine:
                note.append("your own board")
            rows.append(dict(url=u, link="https://www.pinterest.com" + u, name=b["name"], owner=b["owner"],
                             description=b.get("description", ""), pin_count=b.get("pin_count"), followers=b.get("followers"),
                             fetched=len(pins), median_saves=med, video_share=round(vid, 2), palette_spread=spread,
                             relevance=round(rel, 2), score=round(score, 3), updated=b.get("updated"),
                             found_via=b.get("found_via", []), notes=note, pins=pins))
    rows.sort(key=lambda r: -r["score"])
    for i, r in enumerate(rows):
        r["code"] = f"B{i + 1:02d}"
    # top pins from the ideas pages are a pool of their own
    tops = list(cand["top_pins"].values())
    for i, p in enumerate(tops):
        p["code"] = f"T-{i + 1:02d}"

    print("Downloading thumbnails...")
    tdir = os.path.join(a.out, "thumbs")
    th = thumbs([p["url"] for r in rows for p in r["pins"]] + [p["url"] for p in tops], tdir)
    for f in os.listdir(a.out):
        if re.match(r"(overview|board-B\d+|top-pins)-\d+\.jpg$", f):
            os.remove(os.path.join(a.out, f))
    # one sheet per board, every pin labelled
    for r in rows:
        ents = []
        for j, p in enumerate(r["pins"]):
            p["code"] = f"{r['code']}-{j + 1:02d}"
            tag = " VID" if p["video"] else " GIF" if p["gif"] else ""
            ents.append((th.get(p["url"]), f"{j + 1:02d} s{short(p['saves'])}{tag}"))
        r["sheets"] = contact(ents, os.path.join(a.out, f"board-{r['code']}"),
                              f"{r['code']} {r['name']}  ({r['owner']}, {r['pin_count']} pins, median saves {short(r['median_saves'])})")
    if tops:
        contact([(th.get(p["url"]), f"{p['code'][2:]} {p.get('width')}x{p.get('height')}") for p in tops],
                os.path.join(a.out, "top-pins"), "T: top pins from the ideas pages (largest size on offer)")
    # overview: one row per board, eight pins each, no cropping
    f, ft = font(18), font(15)
    per, rh, W = 6, 230, 1500
    for s in range(0, len(rows), per):
        chunk = rows[s:s + per]
        sheet = Image.new("RGB", (W, rh * len(chunk)), "#1b1b1b")
        d = ImageDraw.Draw(sheet)
        for i, r in enumerate(chunk):
            y = i * rh
            d.text((10, y + 6), f"{r['code']}  {r['name'][:60]}", fill="#ffffff", font=f)
            d.text((10, y + 30), f"{r['owner']} · {r['pin_count']} pins · med saves {short(r['median_saves'])} · rel {r['relevance']} · score {r['score']}"
                   + (f" · {'; '.join(r['notes'])}" if r["notes"] else ""), fill="#cfcfcf", font=ft)
            x = 10
            for p in r["pins"][:9]:
                t = th.get(p["url"])
                if not t:
                    continue
                im = Image.open(t).convert("RGB")
                im.thumbnail((400, rh - 62))
                if x + im.width > W - 10:
                    break
                sheet.paste(im, (x, y + 56))
                x += im.width + 6
        sheet.save(os.path.join(a.out, f"overview-{s // per + 1}.jpg"), quality=86)

    save_json(os.path.join(a.out, "boards.json"), dict(topic=cand["topic"], boards=rows, top_pins=tops, mine=mine, skipped=skipped))
    print(f"\n{'code':5} {'score':>5} {'rel':>4} {'pins':>5} {'medsave':>7}  board")
    for r in rows:
        print(f"{r['code']:5} {r['score']:5.2f} {r['relevance']:4.2f} {str(r['pin_count']):>5} {short(r['median_saves']):>7}  {r['name'][:44]}  {r['link']}"
              + (f"  [{'; '.join(r['notes'])}]" if r["notes"] else ""))
    if mine:
        print(f"Your own boards that came up (left out unless --include-mine): {', '.join(mine)}")
    for s in skipped:
        print("  left out:", s)
    print(f"\nLook at {a.out}/overview-*.jpg first, then the board-*.jpg sheets of the boards worth a closer look"
          + (" and top-pins-*.jpg." if tops else "."))


# ---------------------------------------------------------------- collect
def dhash(path, n=8):
    im = Image.open(path).convert("L").resize((n + 1, n))
    px = list(im.tobytes())
    return sum(1 << i for i in range(n * n) if px[(i // n) * (n + 1) + i % n] > px[(i // n) * (n + 1) + i % n + 1])


def download_best(url, dst):
    for size in ("originals", "736x", None):
        u = size_url(url, size) if size else url
        try:
            blob = curl(u, binary=True)
            tmp = dst + ".part"
            open(tmp, "wb").write(blob)
            im = Image.open(tmp)
            im.load()
            im.convert("RGB").save(dst, quality=95)
            os.remove(tmp)
            return im.size
        except Exception:
            if os.path.exists(dst + ".part"):
                os.remove(dst + ".part")
    return None


def prefix_taken(prefix):
    taken = [f for f in os.listdir(os.path.join(REPO, "images")) if f.startswith(prefix + "-")]
    try:
        refs = subprocess.run(["git", "-C", REPO, "for-each-ref", "--format=%(refname:short)", "refs/remotes/origin"],
                              capture_output=True, text=True).stdout.split()
        for ref in refs:
            names = subprocess.run(["git", "-C", REPO, "ls-tree", "-r", "--name-only", ref, "images/"],
                                   capture_output=True, text=True).stdout.split()
            taken += [f"{ref}:{n}" for n in names if os.path.basename(n).startswith(prefix + "-")]
    except Exception:
        pass
    return taken


def cmd_collect(a):
    data = load_json(os.path.join(a.out, "boards.json"), None)
    if not data:
        sys.exit("Run boards first.")
    by_code = {}
    for r in data["boards"]:
        for p in r["pins"]:
            by_code[p["code"]] = (p, r)
    for p in data["top_pins"]:
        by_code[p["code"]] = (p, None)
    picks = []
    for line in open(a.picks):
        line = line.split("#")[0].strip()
        if not line:
            continue
        parts = line.split()
        code = parts[0].upper()
        if code not in by_code:
            print(f"  unknown code {code}, skipped")
            continue
        picks.append(dict(code=code, name=slug(parts[1]) if len(parts) > 1 else code.lower(),
                          kind=parts[2] if len(parts) > 2 else ""))
    if a.to_images:
        taken = prefix_taken(a.to_images)
        if taken:
            sys.exit(f"Prefix '{a.to_images}' is already used ({len(taken)} files, e.g. {taken[0]}). Pick another.")
    names = [p["name"] for p in picks]
    dupes = {n for n in names if names.count(n) > 1}
    if dupes:
        sys.exit(f"Short names used twice in the picks: {', '.join(sorted(dupes))}")

    cdir = os.path.join(a.out, "collection")
    os.makedirs(cdir, exist_ok=True)

    def get(pk):
        p, r = by_code[pk["code"]]
        dst = os.path.join(cdir, pk["name"] + ".jpg")
        size = download_best(p["url"], dst)
        gif = None
        if size and p.get("gif"):
            try:
                gif = os.path.join(cdir, pk["name"] + ".gif")
                open(gif, "wb").write(curl(p["gif"], binary=True))
            except Exception:
                gif = None
        return pk, p, r, dst, size, gif

    with cf.ThreadPoolExecutor(6) as ex:
        got = list(ex.map(get, picks))

    print("Checking for near-duplicates against images/ ...")
    existing = {}
    idir = os.path.join(REPO, "images")
    for fn in os.listdir(idir):
        if fn.lower().endswith((".jpg", ".jpeg", ".png", ".webp")):
            try:
                existing[fn] = dhash(os.path.join(idir, fn))
            except Exception:
                pass
    items, ents = [], []
    for pk, p, r, dst, size, gif in got:
        if not size:
            print(f"  {pk['code']}: download failed, skipped")
            continue
        h = dhash(dst)
        flags = []
        if min(size) <= 500:
            flags.append("SOFT")
        elif min(size) < 736:
            flags.append("small")
        if p.get("video") and not gif:
            flags.append("video pin: still only")
        near = [fn for fn, eh in existing.items() if bin(h ^ eh).count("1") <= 6]
        if near:
            flags.append("already in images/: " + ", ".join(near[:2]))
        for it in items:
            if bin(h ^ it["_hash"]).count("1") <= 6:
                flags.append("near-duplicate of " + it["name"])
        w, hh = size
        it = dict(code=pk["code"], name=pk["name"], kind=pk["kind"], file=os.path.relpath(dst, a.out), gif=gif and os.path.relpath(gif, a.out),
                  width=w, height=hh, shape="tall" if hh > w * 1.1 else "wide" if w > hh * 1.1 else "square",
                  pin_id=p.get("id"), pin_link=f"https://www.pinterest.com/pin/{p.get('id')}/" if p.get("id") else None,
                  board=r["link"] if r else None, board_name=r["name"] if r else p.get("from_ideas"),
                  saves=p.get("saves"), source=p.get("domain", ""), creator=p.get("creator"), flags=flags, _hash=h)
        items.append(it)
        ents.append((dst, f"{pk['name'][:22]} {w}x{hh}" + (" " + flags[0] if flags else "")))
    contact(ents, os.path.join(a.out, "collection"), f"collection: {data['topic']} ({len(items)} photos)", cols=5, cell=320)
    for it in items:
        it.pop("_hash")
    if a.to_images:
        for it in items:
            src = os.path.join(a.out, it["file"])
            dst = os.path.join(idir, f"{a.to_images}-{it['name']}.jpg")
            im = Image.open(src)
            if max(im.size) > 2400:
                im.thumbnail((2400, 2400))
            im.convert("RGB").save(dst, quality=93)
            it["image"] = os.path.relpath(dst, REPO)
            if it["gif"]:
                cd = os.path.join(REPO, "clips")
                os.makedirs(cd, exist_ok=True)
                shutil.copy(os.path.join(a.out, it["gif"]), os.path.join(cd, f"{a.to_images}-{it['name']}.gif"))
                it["clip"] = f"clips/{a.to_images}-{it['name']}.gif"
    save_json(os.path.join(a.out, "collection.json"), dict(topic=data["topic"], prefix=a.to_images, items=items))
    for it in items:
        print(f"  {it['code']:8} {it['name']:28} {it['width']}x{it['height']} {it['shape']:6} {it['kind']:10} {'; '.join(it['flags'])}")
    print(f"{len(items)} photos -> {a.out}/collection/ ; sheet {a.out}/collection-1.jpg"
          + (f" ; copied to images/{a.to_images}-*.jpg" if a.to_images else ""))


# ---------------------------------------------------------------- page
PAGE_HEAD = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Board finds</title>
<meta name="claude:search" content="A running list of public Pinterest boards found for TikTok mood-board edits, newest search first. Each card shows a strip of the board's photos, its size and save counts, why it fits the topic, and a link to open it in Pinterest. Like a scouting report or a curated link list.">
<link rel="preconnect" href="https://fonts.googleapis.com"><link href="https://fonts.googleapis.com/css2?family=Instrument+Serif&family=Inter:wght@400;600&display=swap" rel="stylesheet">
<style>
:root{color-scheme:light dark;--bg:light-dark(#ffffff,#16090e);--ink:light-dark(#1d1416,#f3ece9);--deep:#570B28;--soft:light-dark(#f3eef0,#26131a);--line:light-dark(#e6dde0,#3a2229);--acc:light-dark(#3d5b75,#a9c1d4)}
:root[data-theme=light]{color-scheme:light}:root[data-theme=dark]{color-scheme:dark}
*{box-sizing:border-box;min-width:0}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.55 Inter,system-ui,sans-serif;overflow-x:clip}
header{background:var(--deep);color:#fff;padding:40px 16px 28px}
header div,main{max-width:1240px;margin:0 auto}
h1{font:400 clamp(36px,6vw,52px)/1.05 "Instrument Serif",Georgia,serif;margin:0 0 8px}
header p{margin:0;max-width:62ch;opacity:.88}
nav{display:flex;gap:8px;flex-wrap:wrap;margin-top:18px}
nav a{color:#fff;border:1px solid #ffffff55;border-radius:99px;padding:6px 12px;text-decoration:none;font-size:14px}
main{padding:8px 16px 48px}
section{padding-top:32px}
h2{font:400 clamp(30px,4.5vw,40px)/1.05 "Instrument Serif",Georgia,serif;margin:0}
.meta{color:color-mix(in srgb,var(--ink) 65%,transparent);font-size:14px;margin:6px 0 18px}
.grid{display:grid;gap:16px;grid-template-columns:repeat(auto-fill,minmax(min(100%,340px),1fr))}
.card{background:var(--soft);border:1px solid var(--line);border-radius:14px;overflow:hidden;display:flex;flex-direction:column}
.card img{width:100%;height:auto;display:block;background:#1b1b1b}
.body{padding:14px 16px 16px;display:flex;flex-direction:column;gap:6px;flex:1}
.body h3{margin:0;font-size:18px;line-height:1.25}
.stats{font-size:14px;color:color-mix(in srgb,var(--ink) 70%,transparent)}
.why{margin:2px 0 8px;font-size:15px}
.body a{margin-top:auto;align-self:flex-start;background:var(--deep);color:#fff;text-decoration:none;border-radius:99px;padding:10px 16px;font-weight:600;font-size:15px;min-height:44px;display:inline-flex;align-items:center}
.rank{color:var(--acc);font-weight:600}
</style></head><body>
"""


def strip(r, folder):
    """A row of the board's first photos at one height, none cropped."""
    os.makedirs(folder, exist_ok=True)
    th = thumbs([p["url"] for p in r["pins"][:8]], os.path.join(folder, "..", "..", "thumbs"))
    ims = [Image.open(t).convert("RGB") for t in th.values() if t]
    H, gap, W = 300, 6, 900
    row, x = [], 0
    for im in ims:
        im = im.resize((max(1, round(im.width * H / im.height)), H))
        if x + im.width > W and row:
            break
        row.append(im)
        x += im.width + gap
    total = sum(i.width for i in row) + gap * (len(row) - 1)
    canvas = Image.new("RGB", (W, H), "#1b1b1b")  # every strip the same size, so cards line up
    x = max(0, (W - total) // 2)
    for im in row:
        canvas.paste(im, (x, 0))
        x += im.width + gap
    fn = re.sub(r"[^a-z0-9]+", "-", r["url"].strip("/").lower()) + ".jpg"
    canvas.save(os.path.join(folder, fn), quality=82)
    return "m/" + fn


def esc(s):
    return html.escape(str(s or ""), quote=True)


def cmd_page(a):
    data = load_json(os.path.join(a.out, "boards.json"), None)
    if not data:
        sys.exit("Run boards first.")
    by = {r["code"]: r for r in data["boards"]}
    pdir = os.path.join(a.out, "page")
    mdir = os.path.join(pdir, "m")
    picks = []
    for line in open(a.shortlist):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        code, _, why = line.partition(" ")
        r = by.get(code.upper())
        if not r:
            print(f"  unknown board code {code}, skipped")
            continue
        picks.append(dict(code=r["code"], url=r["url"], link=r["link"], name=r["name"], owner=r["owner"],
                          pin_count=r["pin_count"], median_saves=r["median_saves"], why=why.strip(), strip=strip(r, mdir)))
    today = dt.date.today().isoformat()
    cand = load_json(os.path.join(a.out, "candidates.json"), {})
    find = dict(topic=data["topic"], date=today, mode=a.mode, seeds=cand.get("seeds", []), boards=picks)
    coll = load_json(os.path.join(a.out, "collection.json"), None)
    if coll:
        find["collection"] = [dict(image=i.get("image") or i["file"], pin=i["pin_link"], board=i["board"], kind=i["kind"])
                              for i in coll["items"]]
    fpath = os.path.join(FINDS, f"{today}-{slug(data['topic'])}.json")
    save_json(fpath, find)
    led = ledger()
    for p in picks:
        v = led["boards"].setdefault(p["url"], dict(owner=p["owner"], name=p["name"], verdict="suggested", topics=[]))
        v.setdefault("topics", [])
        if data["topic"] not in v["topics"]:
            v["topics"].append(data["topic"])
        v["last_seen"] = today
    save_json(LEDGER, led)

    finds = sorted((load_json(os.path.join(FINDS, f), {}) for f in os.listdir(FINDS) if f.endswith(".json")),
                   key=lambda f: f.get("date", ""), reverse=True)
    out = [PAGE_HEAD, '<header><div><h1>Board finds</h1><p>Public Pinterest boards worth saving from, picked for each edit idea. '
           'Open a board, save the pins you like to your own board, then send that board for an edit.</p><nav>']
    out += [f'<a href="#{esc(slug(f["topic"]) + "-" + f["date"])}">{esc(f["topic"])}</a>' for f in finds]
    out.append("</nav></div></header><main>")
    for f in finds:
        out.append(f'<section id="{esc(slug(f["topic"]) + "-" + f["date"])}"><h2>{esc(f["topic"])}</h2>'
                   f'<p class="meta">{esc(f["date"])} · {len(f["boards"])} boards</p><div class="grid">')
        for i, b in enumerate(f["boards"]):
            out.append(f'<article class="card"><img src="{esc(b["strip"])}" alt="First photos on the board {esc(b["name"])}" loading="lazy">'
                       f'<div class="body"><h3><span class="rank">{i + 1}.</span> {esc(b["name"])}</h3>'
                       f'<div class="stats">{esc(b["owner"])} · {esc(b["pin_count"])} pins · median {esc(short(b["median_saves"]))} saves a pin</div>'
                       f'<p class="why">{esc(b["why"])}</p><a href="{esc(b["link"])}">Open on Pinterest</a></div></article>')
        out.append("</div></section>")
    out.append("</main></body></html>")
    os.makedirs(pdir, exist_ok=True)
    open(os.path.join(pdir, "index.html"), "w").write("".join(out))
    new = [os.path.join(pdir, p["strip"]) for p in picks]
    print(f"Saved {fpath}\nPage: {pdir}/index.html with {len(finds)} searches; new strips:")
    for n in new:
        print("  ", n)


# ---------------------------------------------------------------- mark
def cmd_mark(a):
    led = ledger()
    url = a.board
    if re.fullmatch(r"B\d+", url.upper()) and a.out:
        rows = {r["code"]: r for r in load_json(os.path.join(a.out, "boards.json"), {}).get("boards", [])}
        url = rows[url.upper()]["url"]
    url = board_key(url)
    v = led["boards"].setdefault(url, dict(owner=url.split("/")[1], topics=[]))
    v.update(verdict=a.verdict, why=a.why, date=dt.date.today().isoformat())
    if a.owner_too:
        v["owner_too"] = True
    if a.topic and a.topic not in v.setdefault("topics", []):
        v["topics"].append(a.topic)
    save_json(LEDGER, led)
    print(f"{url}: {a.verdict} ({a.why})")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    h = sp.add_parser("harvest")
    h.add_argument("topic")
    h.add_argument("--seed", action="append", default=[])
    h.add_argument("--out", required=True)
    h.add_argument("--follow", type=int, default=3)
    b = sp.add_parser("boards")
    b.add_argument("--out", required=True)
    b.add_argument("--max", type=int, default=24)
    b.add_argument("--include-mine", action="store_true")
    c = sp.add_parser("collect")
    c.add_argument("--out", required=True)
    c.add_argument("--picks", required=True)
    c.add_argument("--to-images", metavar="PREFIX")
    p = sp.add_parser("page")
    p.add_argument("--out", required=True)
    p.add_argument("--shortlist", required=True)
    p.add_argument("--mode", default="links", choices=["links", "collection"])
    m = sp.add_parser("mark")
    m.add_argument("board")
    m.add_argument("verdict", choices=["liked", "used", "rejected", "suggested"])
    m.add_argument("why")
    m.add_argument("--topic")
    m.add_argument("--out")
    m.add_argument("--owner-too", action="store_true", help="with rejected: skip every board by this owner")
    a = ap.parse_args()
    dict(harvest=cmd_harvest, boards=cmd_boards, collect=cmd_collect, page=cmd_page, mark=cmd_mark)[a.cmd](a)


if __name__ == "__main__":
    main()
