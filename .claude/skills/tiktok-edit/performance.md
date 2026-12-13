# What performs on this account

How the posted videos actually did, so topics, lengths and styles are chosen from evidence, not only from taste. `taste.md` is what the user likes; this file is what viewers respond to. When the two disagree, taste wins for the look and this file wins for the topic and length, and say so in the report.

## Refresh the numbers

Do this at the start of any session that plans new edits or scouts topics, if the stats below are more than a few days old.

1. Metricool connector, `getBrandSettings`: take the brand `id` of the TikTok brand. Never write the id, the handle or the owner's email into the repo: it is public.
2. `getAnalyticsDataByMetrics` with that `brandId`, `from` 2026-11-01, `to` today, and these metrics in this order: `TKPO02 TKPO03 TKPO05 TKPO06 TKPO07 TKPO08 TKPO09 TKPO10 TKPO11 TKPO13 TKPO15 TKPO23`.
3. Save the result exactly as returned to `<scratchpad>/metricool-<date>.json`, then:

```
python3 .claude/skills/tiktok-edit/scripts/perf.py ingest <scratchpad>/metricool-<date>.json
```

4. It lists the posts that still need tags, with their captions. Write a `tags.tsv` (`id<TAB>kind<TAB>niche[<TAB>edit config]`) and run `perf.py tag tags.tsv`. The niche is what a fan would search ("mamma mia young donna and bill"), not the caption. Add the edit config only when you know the video came from it (the user said so, or it was posted right after an edit with the same length and subject); never guess.
5. `perf.py report` rewrites the numbers section below. Then reread "What the numbers say" and change any line the new numbers no longer support, with the date.

Views come in over days: judge a video after 48 hours, and a pattern only across 4 or more videos. A song or a trending sound can carry a video whatever the edit looks like, so a single hit says more about its topic and sound than about its layout.

## What the numbers say

As of 2026-12-13, from 88 videos with data.

- **A specific, nameable subject beats a general vibe.** Film and TV (6 hits in 11 videos) and places or events (4 in 6) lead; generic aesthetic boards (3 in 20) and seasons (3 in 12) trail. The biggest videos each had one subject a fan would search for: Rio carnival, Mamma Mia's young Donna and Bill, Dolly Parton's best-known song, New Girl's Schmidt. When choosing a topic yourself, pick a film, character, artist, place or event first, and frame a colour or mood board around one of those.
- **Mamma Mia is the account's proven niche.** Four Mamma Mia videos average about 38k views. A series (each character, each song, each island) is the safest bet for growth.
- **Bold colour works when it is a whole world.** "Colormaxxing" rainbow (91k) and colormaxxing disco (10k) did well. The two-colour combo boards from late November (pink and brown, burgundy and green, purple and green) have no data in Metricool yet, so they cannot be compared until it arrives.
- **11 to 18 seconds did best.** Videos up to 10 s had the lowest median views (480) and like rate (13.5%); 11 to 18 s had the highest (about 815 views, 15 to 18% likes). Aim for 12 to 18 s unless the song's phrase is shorter.
- **Timely beats seasonal.** Generic Christmas and fall boards were among the weakest; a specific seasonal angle (Mele Kalikimaka, pink Christmas) did 7 to 15k. Give a season a specific hook.
- **Not reported yet:** watch time, full-watch rate and saves, which only a TikTok Business account linked in Metricool provides. Twenty posts from late November show no views in Metricool, which looks like missing data, not zero views.

## Numbers

<!-- stats:start -->

Numbers as of 2026-12-13: 88 videos posted 2026-11-08 to 2026-12-11 with data (20 more show no data in Metricool yet). Median views 637; median like rate 15.7%. Like rate is likes per view, the best engagement measure available until watch time is reported.

### By kind of topic

| Kind | Videos | Median views | Median like rate | Hits (2x median or more) | Best |
| --- | ---: | ---: | ---: | ---: | --- |
| celebrity | 2 | 4.2k | 22.0% | 1 | trixie and katya (7.9k) |
| place | 6 | 3.5k | 18.3% | 4 | rio carnival (135.8k) |
| film-tv | 11 | 1.5k | 21.5% | 6 | mamma mia young donna and bill (89.0k) |
| music | 13 | 768 | 16.3% | 5 | dolly parton (favourite song) (19.2k) |
| nostalgia | 4 | 714 | 15.5% | 1 | 2015-16 nostalgia (kesha) (1.5k) |
| lifestyle | 12 | 685 | 19.9% | 4 | couple (me and bae) (14.9k) |
| aesthetic | 20 | 556 | 14.3% | 3 | disco ball party (2.3k) |
| outfit-colour | 8 | 528 | 16.5% | 3 | colormaxxing rainbow unicorn (91.3k) |
| season | 12 | 484 | 14.3% | 3 | mele kalikimaka hawaiian christmas (14.7k) |

### By length

| Length | Videos | Median views | Median like rate |
| --- | ---: | ---: | ---: |
| up to 10 s | 16 | 480 | 13.5% |
| 11 to 14 s | 26 | 812 | 14.9% |
| 15 to 18 s | 30 | 820 | 18.4% |
| 19 s or more | 15 | 545 | 15.0% |

### Top 12

| Posted | Niche | Kind | Length | Views | Like rate | Shares |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| 2026-12-05 | rio carnival | place | 15 s | 135.8k | 20.1% | 879 |
| 2026-11-15 | colormaxxing rainbow unicorn | outfit-colour | 11 s | 91.3k | 26.6% | 1.1k |
| 2026-12-06 | mamma mia young donna and bill | film-tv | 16 s | 89.0k | 24.7% | 626 |
| 2026-11-22 | mamma mia (why did it have to be me) | film-tv | 15 s | 41.0k | 22.1% | 393 |
| 2026-12-06 | mamma mia (meryl streep) | film-tv | 25 s | 19.9k | 24.2% | 110 |
| 2026-11-17 | dolly parton (favourite song) | music | 16 s | 19.2k | 20.1% | 69 |
| 2026-11-09 | couple (me and bae) | lifestyle | 15 s | 14.9k | 21.8% | 354 |
| 2026-12-09 | mele kalikimaka hawaiian christmas | season | 17 s | 14.7k | 21.7% | 168 |
| 2026-12-05 | sza normal girl outfits | music | 11 s | 13.9k | 22.0% | 22 |
| 2026-11-15 | wedding (tiramisu over cake) | lifestyle | 21 s | 11.7k | 31.1% | 96 |
| 2026-11-21 | colormaxxing | outfit-colour | 12 s | 10.5k | 17.5% | 32 |
| 2026-12-03 | new girl schmidt | film-tv | 17 s | 10.0k | 21.5% | 122 |

<!-- stats:end -->
