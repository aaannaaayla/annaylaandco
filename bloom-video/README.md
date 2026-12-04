# How we make videos for Bloom Seville

`bloom-video` turns a script and a phone voice memo into a finished reel: motion graphics timed to the
voice, captions, music made for the piece, sound effects, the mix, the cover, the upload file, and the
checks.

The rules it follows are the owner's, written down in two places. When a rule changes, it changes there
first:

- **Notion → Bloom Seville → Marketing and content**: *Strategy* (voice, pillars, the grid, reels) and
  *Production* (the workflow stages and the reel checklist). Each piece has its own page in the
  Content Calendar with the hook, storyboard, script in cuts and recording brief.
- **`aaannaaayla/bloomseville` → `CLAUDE.md`**: the detailed design and sound rules (hooks, safe zone,
  motion graphics, sound, fonts, covers).

## The workflow, start to finish

| Notion stage | What happens | Command |
| --- | --- | --- |
| Outlined, Storyboard | One insight, the hook stack, the scenes. Plan what moves, what is read and what is heard in the first second | |
| Drafting | Script in cuts on the Notion page; copy it into `script.txt` | `bv new <slug>` |
| Drafting | Build the scene before the voice exists, timed from the script at a natural pace | `bv animatic <slug>`, then `bv render` + `bv sound` for a first watch |
| Recording | Alya, Ninia or Neyje records a phone voice memo (see the recording brief) | |
| Editing | Clean, transcribe, remove retakes and long pauses; scenes and captions re-time themselves to the real voice | `bv voice <slug> memo.m4a` |
| Editing | Frames, music and effects, mix, cover, upload file, checks | `bv all <slug>` |
| Ready | Upload file goes in the shared Drive and in *Final file*; the 3:4 cover goes in *Cover* | |

## Setup (once per machine)

```bash
git clone https://github.com/aaannaaayla/bloomseville ../bloomseville   # fonts and logos come from the website
```

```bash
bloom-video/bv setup
```

It checks ffmpeg, node and python, installs `faster-whisper` and Playwright if they are missing, copies
Lora, Poppins and the two logos from the website into `bloom-video/brand/`, and downloads the
transcription model. `brand/` is not committed: the website files are the source of truth.

## Making a piece

```bash
bloom-video/bv new ipad-school-tour
```

That creates `bloom-video/pieces/ipad-school-tour/` with:

- `script.txt`: the script in cuts. One cut per paragraph, `/` for a breath, `**bold**` to lean on.
- `scene.html`: the motion graphics (see *How a scene works* below).
- `cover.html`: the 9:16 cover, with its 3:4 grid crop.

Then:

```bash
bloom-video/bv animatic ipad-school-tour        # timings from the script, before anyone records
```

```bash
bloom-video/bv still ipad-school-tour 2.5 --safe   # look at one moment, with the safe zone drawn
```

```bash
bloom-video/bv voice ipad-school-tour ~/Downloads/memo.m4a   # once the voice memo arrives
```

```bash
bloom-video/bv all ipad-school-tour             # render, sound, cover, export, check
```

Everything lands in `pieces/<slug>/out/`:

| File | What it is |
| --- | --- |
| `<slug>-upload-1080p60-cover.mp4` | The upload: 1080x1920, 60fps, H.264 High, AAC 256k, cover as the first two frames |
| `<slug>-review.mp4` | 30fps, smaller, for watching through and sending for review |
| `cover-3x4.jpg` | The grid cover for the Content Calendar's *Cover* field |
| `check-safezone.jpg` | Frames with the playback safe zone in red and the grid crop dashed |
| `check-cover.jpg` | The cover with its text box, and at grid size |
| `transcript.txt` | What was said, phrase by phrase with times and word numbers |

Open `scene.html` in Chrome to scrub through it live (space plays, the bar at the bottom scrubs; it plays
`out/mix.wav` once there is one).

## The voice

Recording brief, as on each Notion page: a small quiet room with soft furnishings, fans and air
conditioning off, phone voice memo a hand's width from the mouth. Read once, then say it naturally. On a
mistake, pause and restart that cut from the top. Record the whole thing two or three times. Send the file
as it is.

`bv voice` then:

1. Cleans it: highpass, gentle denoise, soft gate, light compression.
2. Transcribes it word by word (Whisper `small.en`, prompted with the script so names like IPREM and
   Bloom Seville come out right) into `out/transcript.txt`.
3. Writes `edit.json`. A restarted cut is found by its opening words, and the last take is kept.
4. Cuts the audio: drops the retakes, shortens long pauses (0.30 s inside a cut, 0.55 s between cuts),
   and writes the new word timings.

Review `transcript.txt` against `edit.json`. Add or change `drop` ranges for any slip the script
matcher missed, and use `fix` to correct a misheard word by its number (`"fix": {"12": "IPREM"}`).
Then run `bv cut <slug>`. Scripts are a guide and people paraphrase. If a scene cues on a phrase that was
not said, the render stops and names the phrase. Change the cue to what was actually said.

## How a scene works

`scene.html` is one world of panels, each on its own ground colour, with a camera that travels between
them. Every position is a function of time, so any frame can be rendered exactly. Timing comes from the
voice:

```js
const T = { school: BV.at('school place'), fit: BV.at('fit together'), logo: BV.at('bloom seville') };
BV.panel('p1', 0, 0, '#FFE1EC');                               // light pink
BV.panel('p2', 1080, 0, '#4A4DF0');                            // soft blue
BV.camera([{ t: 0, panel: 'p1' }, { t: T.fit - .05, panel: 'p2', d: .85 }]);  // travel, never cut
BV.hook({ html: 'School places<span class="sub">in Seville, Spain</span>', until: BV.endOf('and it is') });
BV.sfx('stamp', T.school);                                     // a distinct sound on every action
BV.music({ mood: 'warm', sections: [{ t: 0, energy: 'bare' }, { t: 6, energy: 'full' }], endChord: T.logo });
BV.onFrame(t => BV.tf(el, { y: BV.tw(t, T.school, .3, -400, 0, 'drop') }));
BV.start();
```

The engine (`runtime/engine.js`) does the rest:

- **Captions** come from the voice: Poppins 60px, two to four words, sentence case, phrase by phrase.
  They start once the hook title lifts, sit at y 1330 inside the safe zone, and are ink on light grounds
  and white with a faint outline on dark ones. A line never ends on a small word, and "Seville, Spain"
  always stays together.
- **The hook title** is Lora 110px, inside x 90 to 930. It lands in the first frames and lifts away when
  the hook ends.
- **The camera** always drifts slowly, so nothing ever holds still.
- **The safe-zone overlay** (`?safe=1`) shows the playback safe zone: everything that must be read sits
  inside y 280 to 1440 and x 90 to 990, and left of x 900 below y 800.

The template piece in `template/` shows the patterns: a letter that drops in on frame one, a stamp on
the key word, jigsaw pieces that lock together, a pencil ticking a list, a paper plane, and a close where
the sun rises and the logo lands.

## Sound

Everything is synthesised for the piece. There are no stock tracks or samples.

- **Music** (`lib/music.py`): nylon guitar fingerpicking, bass, and a glockenspiel or piano line, in a
  mood: `cute` (IPREM: "a bit more cute, a bit more upbeat, not too much"), `nostalgic` (Andalusian
  cadence), `warm`, `bright`. The arrangement follows the scene's sections: `bare` under the hook,
  `quiet` where the voice turns serious, `full` in the gaps. It ends on a chord that rings out on the logo.
- **Sound effects** (`lib/sfx.py`): stamp, paper, pop, ding, whoosh, swoosh, tick, coins, tear, click,
  chime, thud. Each one sounds different. Run `bv sfx-demo` to hear them all.
- **Mix** (`lib/mix.py`): the music is EQ'd out of the voice's range (-8 dB at 2.5 kHz, -6 dB at
  4.5 kHz, lowpass at 6.5 kHz). A sidechain keyed on the voice ducks it (attack 40 ms, release 600 ms),
  and the effects are ducked too. The gap is measured during the spoken words and the music level is
  corrected until it sits 17 dB under. The mix is finished at -16 LUFS with true peak under -1.5 dB, then
  measured again and reported.

## Before calling it done

`bv check` makes the contact sheets and flags the obvious problems. A person still watches the review file
start to finish with sound, and goes through the Notion reel checklist:

- [ ] Opens on a face for talking-head and voice-over reels (animated explainers need none)
- [ ] Something moves in the first frame; the hook stack is in the Content Calendar's Hooks field
- [ ] Every word, the logo and the subject sit clear of the red in `check-safezone.jpg`
- [ ] The cover reads at grid size, its ground differs from its neighbours, and the logo is blue on light
      grounds and white on dark
- [ ] Privacy: no children's faces, names, addresses, plates or school logos
- [ ] House rules: Seville, Spain; no promises on places or timing; no exclamation marks, no emoji
- [ ] Facts checked (figures, years)

## Files

```
bloom-video/
  bv                 the command
  setup.sh           tools + brand files
  runtime/           engine.js (scenes, camera, captions, cues), brand.css (fonts, palette)
  lib/               voice.py, music.py, sfx.py, synth.py, mix.py, render.mjs, finish.py
  template/          the starting piece: script.txt, scene.html, cover.html
  pieces/<slug>/     one folder per video (out/ and recordings are not committed)
```
