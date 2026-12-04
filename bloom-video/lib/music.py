#!/usr/bin/env python3
"""Music made from scratch for each piece, in the mood the owner names, with instruments that suit
Seville, Spain (nylon guitar, plucks, piano, glockenspiel). Never a generic synth bed.

The arrangement follows the script through the scene's BV.music({...}) cues:
  bare  -> guitar alone, soft (under the hook)
  quiet -> guitar and a soft bass (where the voice turns serious)
  full  -> guitar, bass, glockenspiel or piano line, light shaker (in the gaps)
and it ends on a chord that rings out at endChord (the logo or the final dissolve).

  music.py <piece>   reads out/cues.json, writes out/music.wav (stereo)
"""
import json, sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from synth import SR, nylon, glock, piano, bass, shaker, reverb, place, midi  # noqa: E402
from voice import write_wav  # noqa: E402

# chord = (semitones above the key root, 'M' or 'm')
MOODS = {
    # IPREM: "a bit more cute, a bit more upbeat, not too much"
    "cute": dict(root=62, bpm=104, prog=[(0, "M"), (7, "M"), (9, "m"), (5, "M")], lead="glock", shaker=True, swing=0.0),
    # flowers: "nostalgic" -> Andalusian cadence, slower, piano line
    "nostalgic": dict(root=57, bpm=80, prog=[(0, "m"), (-2, "M"), (-4, "M"), (-5, "M")], lead="piano", shaker=False, swing=0.0, end=(0, "m")),
    # warm and gentle, for family life and founder pieces
    "warm": dict(root=55, bpm=90, prog=[(0, "M"), (9, "m"), (2, "m"), (7, "M")], lead="piano", shaker=False, swing=0.08),
    # brighter, for client stories and good news
    "bright": dict(root=60, bpm=112, prog=[(0, "M"), (5, "M"), (9, "m"), (7, "M")], lead="glock", shaker=True, swing=0.06),
}
LEVEL = {"bare": dict(gtr=.55, bass=0, lead=0, shk=0, pat="half"),
         "quiet": dict(gtr=.48, bass=.35, lead=0, shk=0, pat="eighths"),
         "full": dict(gtr=.6, bass=.5, lead=.32, shk=.12, pat="eighths")}


def chord_notes(root, off, q):
    r = root + off
    third = 4 if q == "M" else 3
    return [r - 12, r - 5, r, r + third, r + 7, r + 12]  # bass, low 5th, root, 3rd, 5th, octave (guitar voicing)


def energy_at(sections, t):
    e = "bare"
    for s in sections:
        if t >= s["t"]:
            e = s["energy"]
    return e


def compose(cues, seed=11):
    m = cues.get("music") or {}
    mood = MOODS.get(m.get("mood", "cute"), MOODS["cute"])
    dur = float(cues["duration"])
    end_t = float(m.get("endChord", max(0.0, dur - 2.2)))
    sections = sorted(m.get("sections", [{"t": 0, "energy": "bare"}]), key=lambda s: s["t"])
    rng = np.random.default_rng(seed)
    beat = 60 / mood["bpm"]
    bar = beat * 4
    tail = 4.0
    L = int((dur + tail) * SR)
    gtr, bas, lead, shk = (np.zeros(L) for _ in range(4))
    pan_g = rng.uniform(-.25, -.1)

    nb = int(np.ceil(end_t / bar))
    motif = rng.integers(0, 4, size=8)  # a small repeating figure for the lead line
    for b in range(nb):
        t_bar = b * bar
        off, q = mood["prog"][b % len(mood["prog"])]
        notes = chord_notes(mood["root"], off, q)
        e = LEVEL[energy_at(sections, t_bar)]
        # fingerpicked guitar pattern
        if e["pat"] == "half":
            steps = [(0, notes[1]), (2, notes[3]), (4, notes[2]), (6, notes[4])]
        else:
            order = [1, 3, 4, 5, 2, 4, 3, 4]
            steps = [(k, notes[order[k]]) for k in range(8)]
        for k, n in steps:
            t = t_bar + k * beat / 2 + (mood["swing"] * beat / 2 if k % 2 else 0) + rng.normal(0, .004)
            if t >= end_t - .05:
                continue
            v = e["gtr"] * (1 if k == 0 else .72) * rng.uniform(.85, 1)
            place(gtr, nylon(midi(n), 2.2, v, .5 + .1 * rng.random(), rng), t)
        if e["bass"] and t_bar < end_t - .1:
            place(bas, bass(midi(notes[0] - 12 if notes[0] > 45 else notes[0]), 1.6, e["bass"]), t_bar)
            if t_bar + 2 * beat < end_t - .1:
                place(bas, bass(midi(notes[1] - 12 if notes[1] > 50 else notes[1]), 1.2, e["bass"] * .7), t_bar + 2 * beat)
        if e["lead"]:
            tones = [notes[2] + 24, notes[3] + 24, notes[4] + 24, notes[5] + 24] if mood["lead"] == "glock" else [notes[2] + 12, notes[3] + 12, notes[4] + 12, notes[5] + 12]
            for k in range(4):
                if (b + k) % 3 == 2:
                    continue  # leave space: the line is sparse
                t = t_bar + k * beat + (beat / 2 if k == 3 else 0)
                if t >= end_t - .1:
                    continue
                n = tones[int(motif[(b * 4 + k) % 8])]
                f = glock if mood["lead"] == "glock" else piano
                place(lead, f(midi(n), 2.0, e["lead"] * rng.uniform(.8, 1), rng), t)
        if e["shk"] and mood["shaker"]:
            for k in range(8):
                t = t_bar + k * beat / 2
                if t < end_t - .1:
                    place(shk, shaker(e["shk"] * (1 if k % 2 else .6), rng), t)

    # the closing chord rings out
    eoff, eq = mood.get("end", (0, "M"))
    final = chord_notes(mood["root"], eoff, eq)
    for i, n in enumerate(final):
        place(gtr, nylon(midi(n), tail + 2, .55, .55, rng), end_t + i * .028)
    place(lead, (glock if mood["lead"] == "glock" else piano)(midi(final[2] + 24 if mood["lead"] == "glock" else final[2] + 12), tail + 1, .3, rng), end_t + .2)
    if any(LEVEL[s["energy"]]["bass"] for s in sections):
        place(bas, bass(midi(final[0] - 12 if final[0] > 45 else final[0]), 3.5, .4), end_t)

    gtr, lead = reverb(gtr, 1.4, .16), reverb(lead, 2.0, .28)
    left = gtr * (1 - pan_g) * .5 + lead * .42 + bas * .5 + shk * .55
    right = gtr * (1 + pan_g) * .5 + lead * .58 + bas * .5 + shk * .45
    st = np.stack([left, right], 1)
    st = st[: int((dur + .05) * SR)]
    # a short fade at the very end so nothing clicks
    nf = int(.4 * SR)
    st[-nf:] *= np.linspace(1, 0, nf)[:, None]
    return st / (np.max(np.abs(st)) + 1e-9) * .7


def main():
    piece = Path(sys.argv[1]).resolve()
    cues = json.loads((piece / "out" / "cues.json").read_text())
    st = compose(cues)
    write_wav(piece / "out" / "music.wav", st.astype(np.float32))
    m = cues.get("music") or {}
    print(f"music: {m.get('mood', 'cute')}, {len(st)/SR:.1f}s -> out/music.wav")


if __name__ == "__main__":
    main()
