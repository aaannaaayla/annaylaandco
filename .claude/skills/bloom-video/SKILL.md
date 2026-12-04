---
name: bloom-video
description: Make a Bloom Seville reel or animated explainer the way we always do. Script to voice memo to motion graphics, captions, music, sound effects, mix, cover and upload file, with the house checks. Use when asked to make, edit, re-cut or finish a Bloom Seville video, or to process a voice memo for one.
---

# Making a Bloom Seville video

The toolkit is `bloom-video/` in this repo. Read `bloom-video/README.md` first. It covers the process,
the commands and the files.

## Before touching anything

1. Find the piece's page in Notion (Bloom Seville → Marketing and content → Content Calendar). Read its
   Hook, Hooks, Storyboard, Script in cuts, Recording brief and Notes. That page is the brief.
2. Read the rules that apply to every video:
   - Notion *Strategy* and *Production* pages (Marketing and content).
   - `bloomseville/CLAUDE.md`, the sections on social posts, the grid, hooks, reels and captions,
     sound, and fonts. If the bloomseville repo is not in this session, attach it (it is also where
     `bv setup` gets the fonts and logos).
3. Run `bloom-video/bv setup` if `bloom-video/brand/` is missing.

## Making it

1. `bv new <slug>` and paste the script in cuts into `script.txt`.
2. Write `scene.html` from the storyboard, starting from the template's patterns:
   - One world with a camera that travels; each scene on its own ground (light and dark alternating;
     bright blue `#0000FF` never a ground).
   - Every beat of the voice has an action, shown with objects, never labels. Something moves in
     the first frame. Use the whole frame; nothing sits half under the title or a caption.
   - Every cue comes from the voice (`BV.at('phrase')`), never a hard-coded second.
   - A distinct `BV.sfx` on every action, and `BV.music` with the mood the owner named plus bare, quiet
     and full sections.
3. `bv animatic <slug>`, then `bv still <slug> <t> --safe` at each beat and look at the frames. Fix
   anything over the safe zone, any overlap, any empty frame.
4. When the voice memo arrives: `bv voice <slug> <memo>`. Read `out/transcript.txt` against
   `edit.json`: confirm the retake drops, add any the matcher missed, fix misheard words with `fix`, then
   `bv cut <slug>`. If a cue phrase was paraphrased, change the cue to what was said.
5. `bv all <slug>`. Look at `check-safezone.jpg` and `check-cover.jpg` yourself and read the mix line
   (17 dB gap, -16 LUFS, true peak under -1.5). Fix and rerun until every check is clean.
6. Make the cover from `cover.html`. It is a drawn scene, never text only. The service is the biggest
   word, and the logo is blue on light grounds and white on dark. Pick the ground against its grid
   neighbours.

## Handing it over

Upload `<slug>-upload-1080p60-cover.mp4` to the shared Drive and link it in the Notion page's *Final
file*. Attach `cover-3x4.jpg` to *Cover*. Write the storyboard as built into the page, and leave
*Privacy checked* and *Facts checked* for a person to tick. Send `<slug>-review.mp4` for review.
Never publish or schedule anything without the owner's go-ahead.
