# What this account likes and rejects

Collected from feedback on earlier edits. A direction given for the current edit wins over anything here. Add a line when the user gives new feedback that will apply to later edits.

## The look to aim for

Chic, calm, Pinterest mood board. It should look like a person with taste laid real photos out by hand, then timed them to music. Not animated, not decorated for its own sake, not a slideshow template.

## Liked

- **Whole photos, centred, as big as the screen allows.** Spacing may be tight if it makes photos bigger.
- **Thin borders.** White or cream, a few pixels.
- **Cream and off-white backgrounds** (`#F4ECDA`, `#F7F4EE`), and deep or dusty colours pulled from the board (`#570B28` burgundy, `#93ABBE` dusty blue, slate blue).
- **Overlapping styles**: a centred tilted stack, or a scattered pile, with thin borders and a soft shadow. A cover is never smaller than what it covers.
- **Realistic polaroid frames** with a gentle film look and a blank bottom edge.
- **The dusty blue page with white line doodles** and a stitched border, as a background for polaroid piles.
- **One photo at a time, blending** into the next on a cream background.
- **Gallery builds**: photos arriving one at a time into a spaced arrangement. Tall photos sit side by side and fill left to right or right to left; wide photos stack and fill top to bottom or bottom to top. Equal spacing throughout.
- **Arrangements that use the photos' shapes cleverly.** A plain grid repeated twice reads as "too simple and repetitive".
- **Following the music closely**: on the beat, then onto a held vocal or the melody when it comes in. Picking up speed when the song does.
- **A brisk pace with few pauses.** "Less pauses in between pics."
- **Starting and ending on a single centred photo** in overlapping styles.
- **Several versions per board** in clearly different styles or backgrounds.

## Rejected

- **Text baked into the edit.** A serif title was "ugly, the opposite of chic". Handwritten captions on polaroids were "not trendy". No titles, captions or labels in the artwork unless asked. Hook text is added in TikTok when posting, not rendered here.
- **Anything that feels animated.** Photos dropping, sliding or settling into place; wipes (a soft pale-blue wipe was "awful"); drifting snow. Photos appear in place and stay put.
- **Jarring transitions.** A quick blend on every fast beat strobes. Smooth means a slower pace, an eased blend of about 0.5 s or a soft in-place fade of about 0.25 s, each finishing on the beat.
- **Cropped or half-shown photos**, photos running off the screen, a photo split across two spaces.
- **A photo appearing small and then growing**, or a new photo smaller than the one it covers.
- **Off-centre or lopsided placement**, uneven gaps, big empty patches.
- **White edges showing inside a photo's frame.** Crop a junk white print border off so the border is only the one the edit draws.
- **Thick borders.**
- **One photo dwarfing the others on the opening slide.** Keep opening sizes similar.
- **A blank background between slides** in full-screen and collage styles. Go straight to the next slide unless a clear is part of the design.
- **Two photos of the same kind next to each other** (two dresses, two party scenes, two seascapes).
- **Repeated photos**, unless a loop or second pass is asked for.
- **Previews that have to be downloaded to play.** They must play in the viewing page on a phone.

## How the user gives direction

- The account belongs to Kate (she/her).
- Sharp hard cuts between photos are the default; no blending of one photo into the next unless she asks for it (Dec 2026).
- Her favourite so far (Dec 2026): the gallery build with sharp cuts and at most 4 photos a slide, on cream. Use it as the starting point for a new board unless she asks for something else. Four photos cover less of the screen (about 64-70%) than six; say so.
- Only high-quality photos: leave soft, small or blurry pins out rather than squeezing them into a grid.
- A pasted handoff prompt or another edit's brief is not a rulebook. Where it contradicts the repo, follow the repo; take only what fits the current edit.

- They often name a background hex, a style ("overlapping", "one at a time", "blending"), a pace ("faster", "slow it down a little") and one or two anchors ("McKenna Grace first", "keep the mockingbird dress in the middle").
- "You have creative freedom" still means: photos centred, borders thin, rules kept.
- They react to results quickly and bluntly. Take the reaction literally, change exactly what was named, and keep what they said was good.
- When they ask for a swap, replace the photo with one from the same board.
- They have asked for longer edits several times. Make what they ask, tell them once what length costs in watch time, and include a short cut of the same edit alongside it.
- GIFs on a board should play, not freeze. `fetch_board.py` saves stills only; look in the board feed's `embed` for `type: gif`, download the original `.gif` into `images/` and gallery.py plays it.
- Size: Kate found ~300 px photos too small and does not want the whole screen filled. Blocks nearly as wide as the screen, about 60 px left at the sides.
- Backgrounds should be pretty but simple: light pink for ballet; she turned down a blue-to-pink ombré.
- Length: at least 18 seconds. Fill it with more photos from the board, not just longer holds.
- Format Kate sent as a reference (Dec 2026): background flips through 4 flat colours on every beat, photos landing between flips in tidy grids, big singles or moving clips in between, speeding up with the song. That is `flip.py`; take the four colours from the board.
- Colour flips: Kate asked for pastels over saturated colours on the beach board; start with pastels that match the photos.
- Bigger alternative to a colour flip: flip.py with a single colour, safe [60,80,960,1760], gap 24, max 4 photos a slide (config_funk_big_photos.json). Aim for about 21 s.
