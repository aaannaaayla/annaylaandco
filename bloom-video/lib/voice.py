#!/usr/bin/env python3
"""Voice: clean the voice memo, transcribe it word by word, take out retakes and long pauses,
and write the word timings every scene, caption, sound effect and music cue is cut to.

  voice.py animatic <piece>          timings from script.txt before anyone records (for the storyboard)
  voice.py ingest   <piece> <memo>   clean + transcribe + suggest edit.json + apply it
  voice.py cut      <piece>          re-apply edit.json after reviewing out/transcript.txt

Outputs in <piece>/out/: voice_clean.wav, transcript.json/.txt, voice.wav (edited), words.json, words.js
"""
import json, re, subprocess, sys, unicodedata
from pathlib import Path

import numpy as np

SR = 48000


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        sys.exit(f"command failed: {' '.join(map(str, cmd))}\n{r.stderr[-2000:]}")
    return r


def read_audio(path, sr=SR):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype=np.float32).copy()


def write_wav(path, x, sr=SR):
    x = np.asarray(x, dtype=np.float32)
    ch = 1 if x.ndim == 1 else x.shape[1]
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(sr), "-ac", str(ch), "-i", "-",
                          "-c:a", "pcm_s24le", str(path)], stdin=subprocess.PIPE)
    p.communicate(x.tobytes())


def norm(w):
    w = unicodedata.normalize("NFC", w.lower())
    return re.sub(r"[^\w']+", "", w)


def script_text(piece):
    """script.txt: one cut per paragraph, '/' marks a breath, **bold** = lean on it. Lines starting with # are notes."""
    f = piece / "script.txt"
    if not f.exists():
        return []
    cuts = []
    for para in re.split(r"\n\s*\n", f.read_text()):
        lines = [l for l in para.strip().splitlines() if l.strip() and not l.strip().startswith("#")]
        if lines:
            cuts.append(re.sub(r"\*\*|__", "", " ".join(l.strip().lstrip(">").strip() for l in lines)))
    return cuts


def save_words(piece, words, source):
    out = piece / "out"
    out.mkdir(exist_ok=True)
    data = {"source": source, "duration": round(words[-1]["e"], 3) if words else 0, "words": words}
    (out / "words.json").write_text(json.dumps(data, ensure_ascii=False, indent=1))
    (out / "words.js").write_text("window.BV_WORDS = " + json.dumps(data, ensure_ascii=False) + ";\n")
    print(f"words: {len(words)} words, voice ends at {data['duration']:.2f}s -> {out/'words.js'}")


# ---------------------------------------------------------------- animatic
def animatic(piece, wps=2.55):
    """Timings from the script at an easy speaking pace, so the scene can be built before the voice exists."""
    cuts = script_text(piece)
    if not cuts:
        sys.exit("No script.txt in the piece. Write the script first (one cut per paragraph, / for breaths).")
    t, words = 0.35, []
    for cut in cuts:
        for part in cut.split("/"):
            for w in part.split():
                d = max(0.16, 0.11 + 0.045 * len(norm(w)))  # longer words take longer
                d *= 2.55 / wps
                words.append({"w": w, "s": round(t, 3), "e": round(t + d, 3)})
                t += d + 0.03
            t += 0.22  # a breath
        words[-1]["cut"] = True
        t += 0.45  # end of a cut
    save_words(piece, words, "animatic")


# ---------------------------------------------------------------- ingest
def clean(memo, dst):
    # highpass, gentle denoise and a soft gate (never chop word tails)
    run(["ffmpeg", "-v", "error", "-y", "-i", str(memo), "-ac", "1", "-ar", str(SR), "-af",
         "highpass=f=80,afftdn=nf=-28:nr=10,agate=threshold=0.012:ratio=1.6:attack=8:release=260,"
         "acompressor=threshold=0.12:ratio=2.2:attack=12:release=180:makeup=1.5",
         "-c:a", "pcm_s24le", str(dst)])


def transcribe(piece, wav, model_name):
    from faster_whisper import WhisperModel
    cuts = script_text(piece)
    prompt = " ".join(c.replace("/", "") for c in cuts)[:800] or None  # helps with names like IPREM, Bloom Seville
    model = WhisperModel(model_name, device="cpu", compute_type="int8")
    audio = read_audio(wav, 16000)  # decoded with ffmpeg, so no extra audio library is needed
    segs, info = model.transcribe(audio, language="en", word_timestamps=True, initial_prompt=prompt,
                                  vad_filter=False, condition_on_previous_text=False)
    words = []
    for s in segs:
        for w in s.words:
            words.append({"w": w.word.strip(), "s": round(w.start, 3), "e": round(w.end, 3), "p": round(w.probability, 3)})
    return words


def write_transcript(piece, words):
    out = piece / "out"
    (out / "transcript.json").write_text(json.dumps(words, ensure_ascii=False, indent=1))
    # readable: one line per phrase, a new line at every pause over 0.4 s, with the index of the first word
    lines, cur = [], []
    for i, w in enumerate(words):
        if cur and (w["s"] - words[i - 1]["e"] > 0.4):
            lines.append(cur); cur = []
        cur.append(i)
    if cur:
        lines.append(cur)
    txt = []
    for ln in lines:
        a, b = words[ln[0]], words[ln[-1]]
        low = [words[i]["w"] for i in ln if words[i].get("p", 1) < 0.5]
        txt.append(f"[{a['s']:7.2f} - {b['e']:7.2f}]  #{ln[0]:<4} " + " ".join(words[i]["w"] for i in ln)
                   + (f"    (unsure: {', '.join(low)})" if low else ""))
    (out / "transcript.txt").write_text("\n".join(txt) + "\n")


def suggest_edit(piece, words):
    """Retakes: the speaker pauses and restarts a cut from the top, so the LAST time a cut's opening words
    appear is the take we keep; everything from an earlier start of that cut up to the last start goes."""
    cuts = script_text(piece)
    seq = [norm(w["w"]) for w in words]
    drops = []
    for cut in cuts:
        head = [norm(w) for w in cut.replace("/", " ").split()][:4]
        head = [h for h in head if h]
        if len(head) < 2:
            continue
        hits = []
        for i in range(len(seq) - len(head) + 1):
            if sum(seq[i + j] == head[j] for j in range(len(head))) >= max(2, len(head) - 1) and seq[i] == head[0]:
                if not hits or i - hits[-1] > len(head):
                    hits.append(i)
        if len(hits) > 1:
            drops.append({"from": words[hits[0]]["s"] - 0.05, "to": words[hits[-1]]["s"] - 0.05,
                          "why": f"retake of the cut starting \"{' '.join(head)}\" (kept the last take)"})
    # merge overlapping drops
    drops.sort(key=lambda d: d["from"])
    merged = []
    for d in drops:
        if merged and d["from"] <= merged[-1]["to"]:
            merged[-1]["to"] = max(merged[-1]["to"], d["to"]); merged[-1]["why"] += "; " + d["why"]
        else:
            merged.append(d)
    edit = {
        "_help": "Times are in the ORIGINAL recording (out/transcript.txt). 'drop' removes ranges (retakes, slips). "
                 "'trim_start'/'trim_end' cut silence or chatter before the first and after the last kept word. "
                 "'fix' corrects misheard words by number (#N in transcript.txt) so captions are right. "
                 "Pauses longer than max_gap are shortened to gap; the end of a script cut keeps cut_gap.",
        "drop": [{k: (round(v, 3) if isinstance(v, float) else v) for k, v in d.items()} for d in merged],
        "fix": {"_example": "word number -> correct word, e.g. \"0\": \"So\""}, "max_gap": 0.42, "gap": 0.30, "cut_gap": 0.55, "pad_before": 0.06, "pad_after": 0.14,
    }
    (piece / "edit.json").write_text(json.dumps(edit, ensure_ascii=False, indent=1))
    print(f"edit.json: {len(merged)} suggested drop(s). Review against out/transcript.txt, then `bv cut`.")


# ---------------------------------------------------------------- cut
def cut(piece):
    out = piece / "out"
    words = json.loads((out / "transcript.json").read_text())
    edit = json.loads((piece / "edit.json").read_text())
    # 'fix' corrects what the transcriber misheard, by word number (#) from out/transcript.txt: {"0": "So"}
    for k, v in edit.get("fix", {}).items():
        if not k.startswith("_"):
            words[int(k)]["w"] = v
    x = read_audio(out / "voice_clean.wav")
    drops = [(d["from"], d["to"]) for d in edit.get("drop", [])]
    kept = [w for w in words if not any(a <= (w["s"] + w["e"]) / 2 < b for a, b in drops)]
    if "trim_start" in edit:
        kept = [w for w in kept if w["s"] >= edit["trim_start"]]
    if "trim_end" in edit:
        kept = [w for w in kept if w["e"] <= edit["trim_end"]]
    if not kept:
        sys.exit("Every word was dropped. Check edit.json.")

    # cut-ends from the script: the last word of each script paragraph gets a longer pause after it
    cut_ends = set()
    cuts = script_text(piece)
    if cuts:
        tails = [[norm(w) for w in c.replace("/", " ").split()][-2:] for c in cuts]
        for i in range(1, len(kept)):
            for tl in tails:
                if len(tl) == 2 and norm(kept[i - 1]["w"]) == tl[0] and norm(kept[i]["w"]) == tl[1]:
                    cut_ends.add(i)

    pb, pa = edit["pad_before"], edit["pad_after"]
    # build source segments word by word, joining words that sit close together
    segs = []
    for i, w in enumerate(kept):
        a, b = max(0, w["s"] - pb), w["e"] + pa
        if segs and a - segs[-1][1] < edit["max_gap"] and not any(segs[-1][1] <= d0 < a or segs[-1][1] < d1 <= a for d0, d1 in drops):
            segs[-1][1] = b; segs[-1][2].append(i)
        else:
            segs.append([a, b, [i]])
    fade = int(0.012 * SR)
    pieces, t_out, new_words = [], 0.0, []
    for k, (a, b, idx) in enumerate(segs):
        if k:
            last = segs[k - 1][2][-1]
            g = edit["cut_gap"] if last in cut_ends else edit["gap"]
            orig_gap = a - segs[k - 1][1]
            g = min(g, max(0.0, orig_gap)) if orig_gap < g else g
            pieces.append(np.zeros(int(g * SR), np.float32)); t_out += g
        seg = x[int(a * SR):int(b * SR)].copy()
        if len(seg) > 2 * fade:
            seg[:fade] *= np.linspace(0, 1, fade); seg[-fade:] *= np.linspace(1, 0, fade)
        for i in idx:
            w = kept[i]
            nw = {"w": w["w"], "s": round(t_out + (w["s"] - a), 3), "e": round(t_out + (w["e"] - a), 3)}
            if (i + 1) in cut_ends or i == len(kept) - 1:
                nw["cut"] = True
            new_words.append(nw)
        pieces.append(seg); t_out += len(seg) / SR
    y = np.concatenate([np.zeros(int(0.15 * SR), np.float32)] + pieces + [np.zeros(int(0.3 * SR), np.float32)])
    for w in new_words:
        w["s"] = round(w["s"] + 0.15, 3); w["e"] = round(w["e"] + 0.15, 3)
    write_wav(out / "voice.wav", y)
    before = words[-1]["e"] - words[0]["s"]
    print(f"cut: {len(words) - len(kept)} word(s) dropped, {before:.1f}s of speech -> {len(y)/SR:.1f}s voice.wav")
    save_words(piece, new_words, "voice")


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    cmd, piece = sys.argv[1], Path(sys.argv[2]).resolve()
    (piece / "out").mkdir(exist_ok=True)
    if cmd == "animatic":
        animatic(piece)
    elif cmd == "ingest":
        memo = Path(sys.argv[3]).resolve()
        model = sys.argv[4] if len(sys.argv) > 4 else "small.en"
        clean(memo, piece / "out" / "voice_clean.wav")
        print("transcribing (" + model + ")...")
        words = transcribe(piece, piece / "out" / "voice_clean.wav", model)
        write_transcript(piece, words)
        print(f"transcript: {len(words)} words -> out/transcript.txt")
        if not (piece / "edit.json").exists():
            suggest_edit(piece, words)
        cut(piece)
    elif cmd == "cut":
        cut(piece)
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
