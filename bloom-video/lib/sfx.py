#!/usr/bin/env python3
"""Sound effects on every action, each one distinct, synthesised from scratch.

  sfx.py <piece>          reads out/cues.json (BV.sfx calls in the scene), writes out/sfx.wav (stereo)
  sfx.py --demo <dir>     writes one file per effect so you can hear them

Types: stamp, paper, pop, ding, whoosh, swoosh, tick, coins, tear, click, chime, thud
"""
import json, sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from synth import SR, lowpass, highpass, bandpass, glock, reverb, place, midi  # noqa: E402
from voice import write_wav  # noqa: E402


def _t(d):
    return np.arange(int(d * SR)) / SR


def stamp(rng):
    """A rubber stamp landing: a low body thump with a pitch drop plus a dry paper clack."""
    t = _t(.35)
    f = 95 * np.exp(-t * 9) + 48
    body = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 16)
    clack = highpass(rng.standard_normal(len(t)), 1800) * np.exp(-t * 90) * .5
    return body + clack


def thud(rng):
    t = _t(.4)
    f = 70 * np.exp(-t * 6) + 40
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 11) + lowpass(rng.standard_normal(len(t)), 400) * np.exp(-t * 40) * .3


def paper(rng):
    """Sheets of paper: three or four soft crinkles."""
    out = np.zeros(int(.4 * SR))
    for k in range(rng.integers(3, 5)):
        n = int(rng.uniform(.03, .07) * SR)
        b = bandpass(rng.standard_normal(n), 1500, 7000) * np.exp(-np.arange(n) / SR * rng.uniform(40, 80))
        place(out, b * rng.uniform(.5, 1), k * rng.uniform(.04, .08))
    return out


def pop(rng):
    """A bubble pop: a quick upward pitch blip."""
    t = _t(.12)
    f = 380 + 900 * (t / .12) ** .5
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 38) * np.clip(t / .002, 0, 1)


def ding(rng):
    """A small bell: something is right."""
    t = _t(1.4)
    f0 = midi(88)
    x = sum(a * np.sin(2 * np.pi * f0 * r * t) * np.exp(-t * d) for r, a, d in ((1, 1, 3), (2.0, .4, 5), (3.01, .2, 8), (4.2, .1, 12)))
    return x * np.clip(t / .002, 0, 1)


def _sweep(rng, d, f0, f1, bw=.9):
    """Noise through a band that moves from f0 to f1 (done in short overlapping blocks)."""
    n = int(d * SR)
    noise = rng.standard_normal(n)
    out = np.zeros(n)
    blk = int(.03 * SR)
    win = np.hanning(blk * 2)
    for i in range(0, n - blk, blk):
        seg = noise[i:i + 2 * blk]
        if len(seg) < 2 * blk:
            break
        fc = f0 * (f1 / f0) ** (i / n)
        out[i:i + 2 * blk] += bandpass(seg, fc * (1 - bw / 2), fc * (1 + bw / 2)) * win
    tt = np.arange(n) / n
    return out * np.sin(np.pi * tt) ** 1.5


def whoosh(rng):
    """The camera travelling: air moving past, falling."""
    return _sweep(rng, .55, 2600, 500)


def swoosh(rng):
    """A paper plane taking off: rising."""
    return _sweep(rng, .5, 500, 3800, .7)


def tick(rng):
    """A pencil tick: two quick scratches."""
    out = np.zeros(int(.25 * SR))
    for k, (d, g) in enumerate(((.05, 1), (.09, .8))):
        n = int(d * SR)
        s = bandpass(rng.standard_normal(n), 2500, 9000) * np.sin(np.linspace(0, np.pi, n)) ** 2
        place(out, s * g, k * .07)
    return out


def coins(rng):
    """Coins dropping into a pile: small metallic pings."""
    out = np.zeros(int(.7 * SR))
    for k in range(rng.integers(4, 7)):
        f = rng.uniform(3200, 5200)
        t = _t(.25)
        ping = sum(a * np.sin(2 * np.pi * f * r * t) for r, a in ((1, 1), (1.47, .5), (2.09, .3))) * np.exp(-t * rng.uniform(18, 30))
        place(out, ping * rng.uniform(.4, 1), k * rng.uniform(.05, .11))
    return out


def tear(rng):
    """Paper tearing: crackle in a band, rising and stopping."""
    n = int(.5 * SR)
    imp = (rng.random(n) < .03) * rng.standard_normal(n)
    x = bandpass(imp + .2 * rng.standard_normal(n), 900, 5000)
    tt = np.arange(n) / n
    return x * np.clip(tt / .1, 0, 1) * np.clip((1 - tt) / .08, 0, 1)


def click(rng):
    """A jigsaw piece locking in: two dry wooden clicks."""
    out = np.zeros(int(.2 * SR))
    for k, f in enumerate((1900, 1300)):
        t = _t(.04)
        place(out, np.sin(2 * np.pi * f * t) * np.exp(-t * 160) + highpass(rng.standard_normal(len(t)), 3000) * np.exp(-t * 300) * .3, k * .045)
    return out


def chime(rng):
    """The logo: three rising glockenspiel notes."""
    out = np.zeros(int(2.0 * SR))
    for k, m in enumerate((79, 83, 86)):
        place(out, glock(midi(m), 1.6, .8 - .1 * k, rng), k * .11)
    return out


TYPES = dict(stamp=(stamp, -4), thud=(thud, -4), paper=(paper, -13), pop=(pop, -8), ding=(ding, -11), whoosh=(whoosh, -15),
             swoosh=(swoosh, -14), tick=(tick, -12), coins=(coins, -10), tear=(tear, -10), click=(click, -7), chime=(chime, -12))


def render(cues):
    dur = float(cues["duration"]) + .5
    out = np.zeros((int(dur * SR), 2))
    for c in cues.get("sfx", []):
        fn, base_db = TYPES.get(c["type"], (None, 0))
        if not fn:
            print(f"  unknown sound effect '{c['type']}', skipped. Types: {', '.join(TYPES)}")
            continue
        rng = np.random.default_rng(1000 + int(c.get("seed", 0)))
        x = fn(rng)
        x = x / (np.max(np.abs(x)) + 1e-9) * 10 ** ((base_db + c.get("gain", 0)) / 20)
        x = reverb(x, .8, .1)
        pan = rng.uniform(-.2, .2)
        place(out[:, 0], x * (1 - pan), c["t"])
        place(out[:, 1], x * (1 + pan), c["t"])
    return out[: int(float(cues["duration"]) * SR)]


def main():
    if sys.argv[1] == "--demo":
        d = Path(sys.argv[2]); d.mkdir(parents=True, exist_ok=True)
        for name, (fn, db) in TYPES.items():
            x = fn(np.random.default_rng(1)); x = x / np.max(np.abs(x)) * .7
            write_wav(d / f"{name}.wav", x.astype(np.float32))
        print(f"wrote {len(TYPES)} effects to {d}")
        return
    piece = Path(sys.argv[1]).resolve()
    cues = json.loads((piece / "out" / "cues.json").read_text())
    write_wav(piece / "out" / "sfx.wav", render(cues).astype(np.float32))
    kinds = sorted({c['type'] for c in cues.get('sfx', [])})
    print(f"sfx: {len(cues.get('sfx', []))} cues ({', '.join(kinds)}) -> out/sfx.wav")


if __name__ == "__main__":
    main()
