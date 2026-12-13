---
name: pinterest-scout
description: Find public Pinterest boards and pins for any topic, check they are high quality and on topic, then either recommend the best boards (with links, on the Board finds page) or curate a photo collection for an edit. Use when the user names a topic instead of giving a board ("find me boards for après ski", "look on Pinterest for Mamma Mia pics"), asks for more photos than their board has, or asks for an edit made entirely by Claude ("you pick the topic and the pictures").
---

# Pinterest scout

Turn a topic into either a shortlist of public boards the user can save from, or a curated set of photos ready for the `tiktok-edit` skill. It reads public pages only: web search results, Pinterest "ideas" pages, pin pages and the public board feed. It never logs in.

Read before starting:

- `CLAUDE.md` at the repo root: the photo rules (whole photos, no repeats, never identify a person from a face) apply to anything collected here.
- `.claude/skills/tiktok-edit/taste.md`: the look this account likes. Pick boards that already look like it.
- `.claude/skills/tiktok-edit/performance.md`: what viewers respond to. Refresh it first (its first section says how) when choosing a topic yourself.
- `notes.md` in this folder: what has worked and failed when searching. Add to it.
- `ledger.json` in this folder is read by the script: boards the user liked, used or rejected, and boards already suggested.

## 1. The brief

| Item | From the user, or the default |
| --- | --- |
| Topic | Their words. If they say "you choose", see section 6. |
| Mode | **links**: recommend boards. **collection**: pick the photos. **edit**: pick the photos and make the edit. Default: links when they ask to "find boards", collection when they ask for photos or an edit. |
| Vibe | Palette, era, mood, if they gave one. Otherwise let the best boards decide, then keep to one world. |
| Count | Links: 4 to 8 boards. Collection: the edit's photo count (12 to 28) plus about half again to choose from. |
| Anchors | People, items or scenes that must be in it. |

## 2. Search

Write 3 to 5 phrases a fan would type: the topic, the topic plus "aesthetic", and one or two angles (outfits, party, vintage, a place, a character). Search each with WebSearch, `mode: standard`, `allowed_domains: ["pinterest.com"]`.

Keep these URLs from the results:

- `pinterest.com/ideas/<topic>/<number>/`: the best seeds. Each lists about 10 related boards, 20 to 40 top pins at full size, and 20+ related topics.
- `pinterest.com/<user>/<board>/`: boards, read directly.
- `pinterest.com/pin/<id>/`: the script finds the board each pin was saved to.

Do not call Pinterest's internal search API (`/resource/...SearchResource`): the permission system blocks it as unauthorized access. Pinterest's pin-info widget refuses requests too. Everything below works without either.

## 3. Harvest and score

```
S=<scratchpad>/scout-<topic-slug>
python3 .claude/skills/pinterest-scout/scripts/scout.py harvest "<topic>" --out $S --seed <url> --seed <url> ...
python3 .claude/skills/pinterest-scout/scripts/scout.py boards --out $S
```

`harvest` also opens up to 3 related ideas pages that share words with the topic, and lists other related topics worth adding with `--seed`. Run it again with more seeds to grow the pool; it adds to what is there.

`boards` reads each board's newest 50 pins through the public feed and writes:

- `overview-N.jpg`: one row per board with its first photos, size, median saves per pin and score.
- `board-Bnn-N.jpg`: every pin on a board, labelled with its number and save count (`s1.2k`); `VID` and `GIF` mark moving pins.
- `top-pins-N.jpg`: the top pins from the ideas pages, coded `T-nn`. These are often the largest files and make strong first frames.

The score ranks by text relevance, saves, size and few videos. It cannot see the photos. **Look at every overview sheet yourself and judge each board by eye**, then open the sheets of the 6 to 10 best. A good board for an edit is:

- **Photos, not graphics.** Leave out boards of illustrations, posters, text quotes, invitations, menus, product grids, screenshots and collages of other photos.
- **On topic.** Boards named after the topic are often party planning (food, décor, signs). Keep them only if that is the ask.
- **One world.** A palette and era that hang together, so photos from it sit side by side.
- **Big and clean.** Few soft or tiny pins, no creator watermarks, no app chrome.
- **Deep enough.** At least 15 usable pins, or a small board where every pin is strong.

Your own boards (the user's account, `kholthaus8`) are listed but left out: they are what the user already has.

## 4a. Links mode: the Board finds page

Write `$S/shortlist.txt`, one board per line, best first: `<code> <why>`. The why is one or two plain sentences: what is on the board, its palette, how it would work in an edit, and any caveat ("skip the four collage pins at the end"). Then:

```
python3 .claude/skills/pinterest-scout/scripts/scout.py page --out $S --shortlist $S/shortlist.txt
```

It saves the search to `finds/<date>-<topic>.json`, marks the boards as suggested in the ledger, and builds `$S/page/`: `index.html` with every search so far (newest first) and a preview strip `m/<board>.jpg` for each new board.

Publish to the Board finds page, https://claude.ai/artifact/1myQPRKgSudv3CdegY99UZ (slug `06477c50-1617-4cdc-8786-fe95986ef52e`): `get_artifact` for the version and read value, then `publish_files` with that slug and `base_version`, naming `index.html` and each new `m/*.jpg` the command printed (patch mode keeps the earlier strips). Pass `shared_live` if the read value is not `owner`.

## 4b. Collection mode

Pick from the board sheets and the top pins with the same eye as `tiktok-edit` step 2: one tight world, no two near-identical photos, a mix of kinds (portrait, outfit, place, object, detail) and shapes, higher save counts when two photos are equally good. Pick about half again as many as the edit needs. Write `$S/picks.txt`, one per line: `<code> <short-name> <kind>`, for example `B09-05 fair-isle-snow-angel outfit`.

```
python3 .claude/skills/pinterest-scout/scripts/scout.py collect --out $S --picks $S/picks.txt
```

It downloads each pick at the largest size on offer, writes `collection-N.jpg`, and flags `SOFT` (shorter side 500 px or less: leave out), `small` (under 736 px: fine for a photo among several, not as a full-screen hero), near-duplicates within the picks, and photos already used in an earlier edit (`already in images/`). Look at the collection sheet, cut to the final set, and run it again with only the keepers and a new prefix:

```
python3 .claude/skills/pinterest-scout/scripts/scout.py collect --out $S --picks $S/picks.txt --to-images <prefix>
```

That copies the keepers into `images/<prefix>-<short-name>.jpg` (GIF pins into `clips/`). It refuses a prefix already used in `images/` on any branch. Then run `page --mode collection` with a shortlist of the boards the photos came from, so `finds/` records where every photo came from (pin link and board), and hand over to `tiktok-edit` from its step 2, item 4 (tagging). In the edit config, name the source as the scout search and list leftovers under `not_used`.

## 5. Learn from the user

When the user reacts to boards or photos:

- `scout.py mark <board url or code> liked|used|rejected "<why>" [--topic T] [--out $S]`. Use `--owner-too` with `rejected` when every board by that person should be skipped (watermarks, reposted collages). Liked and used boards, and other boards by the same owner, rank higher next time; rejected ones are left out.
- A lesson about searching (a phrase that worked, a kind of board to avoid) goes in `notes.md`, one line, with the date.
- A lesson about the look goes in `.claude/skills/tiktok-edit/taste.md`.

Commit `ledger.json`, `finds/`, `notes.md` and any new photos, and push to the session's branch. **Learnings only reach later sessions once they are on `main`**: new sessions start from it. At the end of the work, ask the user whether to merge the branch into `main`.

## 6. When the user says "you choose"

1. Refresh `performance.md` (Metricool) and read "What the numbers say".
2. Check today's date for anything close: a holiday, a film or series release, a tour, a trend the user mentioned. A topic tied to a moment beats a generic one.
3. Leave out niches already posted in the last few weeks (`niche` in `performance/posts.json`, topics in `finds/`), unless the numbers say a series is working (then make the next part).
4. Offer three topics in one line each with the reason ("Mamma Mia, Sophie's wedding dress: the account's proven niche, part 5 of a series"), and go with the first unless the user picks another. If they said to go ahead without asking, pick the first and say why in the report.

Then run sections 2 to 4b, and `tiktok-edit` for the edit. With no song from the user, build on a steady grid at a tempo that suits the topic and name a matching TikTok sound in the post kit.

## Limits to say out loud

- The public board feed gives the newest 50 pins of a board. If a board has more, say the older pins were not seen.
- Ideas pages and web search change from day to day, so the same search can return different boards.
- Never identify a person from their face. For a named person, use pins whose board name or description says who it is, and say when that is a guess.
- Photos belong to whoever pinned or made them. Keep the pin link for each one (the `finds/` file does) and skip any photo with a creator's watermark.
