#!/usr/bin/env python3
"""Mix: the music is heard but never competes with the speaker.

- Music EQ'd out of the voice's range (-8 dB at 2.5 kHz, -6 dB at 4.5 kHz, lowpass 6.5 kHz).
- Music ducked by a sidechain keyed on the voice (attack 40 ms, release 600 ms), so it rises in the pauses.
- The gap is MEASURED during the spoken words and the music level is corrected until it sits 17 dB under.
- Sound effects ducked under the voice too.
- Finished at -16 LUFS integrated, true peak -1.5 dB (two-pass loudnorm), then verified.

  mix.py <piece>     reads out/voice.wav (optional), out/music.wav, out/sfx.wav, out/words.json; writes out/mix.wav
"""
import json, re, subprocess, sys
from pathlib import Path

import numpy as np

SR = 48000
GAP_TARGET = 17.0
EQ = "equalizer=f=2500:t=q:w=1.2:g=-8,equalizer=f=4500:t=q:w=1.2:g=-6,lowpass=f=6500"


def ff(args, capture=False):
    r = subprocess.run(["ffmpeg", "-v", "error" if not capture else "info", "-y", "-nostats", *args], capture_output=True, text=True)
    if r.returncode:
        sys.exit("ffmpeg failed:\n" + r.stderr[-2500:])
    return r.stderr


def read(path):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype=np.float32)


def speech_mask(words, n, pad=.02):
    m = np.zeros(n, bool)
    for w in words:
        m[int(max(0, w["s"] - pad) * SR):int((w["e"] + pad) * SR)] = True
    return m


def level_db(x, mask):
    # energy level over the masked samples, in 50 ms windows where the mask is set
    win = int(.05 * SR)
    k = min(len(x), len(mask)) // win
    xs, ms = x[:k * win].reshape(k, win), mask[:k * win].reshape(k, win)
    sel = ms.mean(1) > .6
    if not sel.any():
        return -120.0
    e = (xs[sel] ** 2).mean()
    return 10 * np.log10(e + 1e-12)


def duck_graph(music_db, sfx_db, has_voice):
    if not has_voice:
        return (f"[1:a]volume={music_db}dB,{EQ}[md];[2:a]volume={sfx_db}dB[sd];[md][sd]amix=inputs=2:normalize=0:duration=longest[mix]", "[md]")
    return ("[0:a]aformat=sample_rates=48000:channel_layouts=stereo,asplit=3[v][k1][k2];"
            f"[1:a]aformat=sample_rates=48000:channel_layouts=stereo,volume={music_db}dB,{EQ}[m];"
            "[m][k1]sidechaincompress=threshold=0.012:ratio=12:attack=40:release=600:knee=3:level_sc=1[md0];"
            "[md0]asplit=2[md][mdo];"
            f"[2:a]aformat=sample_rates=48000:channel_layouts=stereo,volume={sfx_db}dB[s];"
            "[s][k2]sidechaincompress=threshold=0.02:ratio=4:attack=20:release=400[sd];"
            "[v][md][sd]amix=inputs=3:normalize=0:duration=longest[mix]", "[mdo]")


def main():
    piece = Path(sys.argv[1]).resolve()
    out = piece / "out"
    cues = json.loads((out / "cues.json").read_text())
    dur = float(cues["duration"])
    voice = out / "voice.wav"
    has_voice = voice.exists()
    if not has_voice:
        print("mix: no out/voice.wav yet (animatic), mixing music and effects only")
        voice_in = ["-f", "lavfi", "-t", str(dur), "-i", "anullsrc=r=48000:cl=stereo"]
    else:
        voice_in = ["-i", str(voice)]
    ins = [*voice_in, "-i", str(out / "music.wav"), "-i", str(out / "sfx.wav")]
    words = json.loads((out / "words.json").read_text())["words"] if (out / "words.json").exists() else []

    music_db, sfx_db = -6.0, 0.0
    if has_voice:
        v = read(voice)
        mask = speech_mask(words, len(v))
        v_db = level_db(v, mask)
        for it in range(3):
            graph, mtap = duck_graph(music_db, sfx_db, True)
            ff([*ins, "-filter_complex", graph + ";[mix]anullsink", "-map", mtap, "-t", str(dur), str(out / "stem_music_ducked.wav")])
            m = read(out / "stem_music_ducked.wav")
            gap = v_db - level_db(m, mask)
            if abs(gap - GAP_TARGET) < .5:
                break
            music_db = round(music_db + (gap - GAP_TARGET), 2)
        # how deep the sidechain pulls the music down under the voice (it comes back up in the pauses)
        ff(["-i", str(out / "music.wav"), "-af", f"volume={music_db}dB,{EQ}", str(out / "stem_music_free.wav")])
        depth = level_db(read(out / "stem_music_free.wav"), mask) - level_db(m, mask)
        print(f"mix: music sits {gap:.1f} dB under the voice while speaking (target {GAP_TARGET:.0f}); "
              f"the voice ducks it {depth:.1f} dB and it rises back in the pauses")
        for f in ("stem_music_ducked.wav", "stem_music_free.wav"):
            (out / f).unlink(missing_ok=True)

    graph, _ = duck_graph(music_db, sfx_db, has_voice)
    ff([*ins, "-filter_complex", graph + (";[mdo]anullsink" if has_voice else ""), "-map", "[mix]", "-t", str(dur), "-c:a", "pcm_f32le", str(out / "premix.wav")])

    # loudness to -16 LUFS with a plain gain, then a 4x-oversampled limiter so the true peak stays under -1.5 dB.
    # Measured and corrected until it lands (the limiter only touches transients, so one or two passes do it).
    def measure(f):
        log = ff(["-i", str(f), "-af", "ebur128=peak=true", "-f", "null", "-"], capture=True)
        return float(re.findall(r"I:\s+(-?[\d.]+) LUFS", log)[-1]), float(re.findall(r"Peak:\s+(-?[\d.]+) dBFS", log)[-1])

    I, _ = measure(out / "premix.wav")
    gain = -16.0 - I
    for _ in range(3):
        ff(["-i", str(out / "premix.wav"), "-af",
            f"volume={gain:.2f}dB,aresample=192000,alimiter=limit=0.78:attack=1:release=80:level=0,aresample=48000",
            "-ar", "48000", "-c:a", "pcm_s24le", str(out / "mix.wav")])
        I, tp = measure(out / "mix.wav")
        if abs(I + 16) <= .2:
            break
        gain += -16.0 - I
    ok = abs(I + 16) <= .5 and tp <= -1.0
    print(f"mix: {I:.1f} LUFS integrated, true peak {tp:.1f} dB -> out/mix.wav {'(on target)' if ok else '(CHECK: off target)'}")
    (out / "premix.wav").unlink(missing_ok=True)


if __name__ == "__main__":
    main()
