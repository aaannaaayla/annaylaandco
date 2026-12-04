#!/usr/bin/env python3
"""Finish: cover crops, the upload and review files, and the checks the owner should never have to ask for.

  finish.py cover  <piece>   out/cover-9x16.png -> out/cover-3x4.jpg (the grid crop, y 240-1680)
  finish.py export <piece>   <slug>-upload-1080p60-cover.mp4 (H.264 High, 60fps, AAC 256k, cover as the first two frames)
                             <slug>-review.mp4 (30fps, smaller, for watching through)
  finish.py check  <piece>   check-safezone.jpg, check-cover.jpg, first-frame and file checks
"""
import json, subprocess, sys
from pathlib import Path

HERE = Path(__file__).parent


def ff(*args):
    r = subprocess.run(["ffmpeg", "-v", "error", "-y", *map(str, args)], capture_output=True, text=True)
    if r.returncode:
        sys.exit("ffmpeg failed:\n" + r.stderr[-2500:])


def probe(f):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(f)], capture_output=True, text=True)
    return json.loads(r.stdout)


def cover(piece):
    out = piece / "out"
    ff("-i", out / "cover-9x16.png", "-vf", "crop=1080:1440:0:240", "-q:v", "2", out / "cover-3x4.jpg")
    print("cover: out/cover-3x4.jpg (1080x1440, the grid crop)")


def export(piece):
    out, slug = piece / "out", piece.name
    cues = json.loads((out / "cues.json").read_text())
    dur = float(cues["duration"])
    lead = 2 / 60
    up = out / f"{slug}-upload-1080p60-cover.mp4"
    ff("-loop", "1", "-framerate", "60", "-i", out / "cover-9x16.png", "-i", out / "video.mp4", "-i", out / "mix.wav",
       "-filter_complex",
       "[0:v]scale=1080:1920,format=yuv420p,trim=end_frame=2,setpts=PTS-STARTPTS[c];"
       "[1:v]fps=60,format=yuv420p,setpts=PTS-STARTPTS[v];[c][v]concat=n=2:v=1:a=0[vv];"
       "[2:a]adelay=33|33,apad[aa]",
       "-map", "[vv]", "-map", "[aa]", "-t", f"{dur + lead:.4f}",
       "-c:v", "libx264", "-profile:v", "high", "-level", "4.2", "-preset", "slow", "-crf", "16", "-pix_fmt", "yuv420p",
       "-r", "60", "-g", "120", "-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-movflags", "+faststart", up)
    rv = out / f"{slug}-review.mp4"
    ff("-i", out / "video.mp4", "-i", out / "mix.wav", "-map", "0:v", "-map", "1:a", "-t", f"{dur:.4f}", "-vf", "fps=30",
       "-c:v", "libx264", "-preset", "medium", "-crf", "22", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k",
       "-movflags", "+faststart", rv)
    for f in (up, rv):
        p = probe(f); v = next(s for s in p["streams"] if s["codec_type"] == "video")
        a = next(s for s in p["streams"] if s["codec_type"] == "audio")
        print(f"export: {f.name}  {v['width']}x{v['height']} {v['r_frame_rate']}fps {v['codec_name']} {v.get('profile','')}, "
              f"{a['codec_name']} {int(a.get('bit_rate', 0))//1000}k, {float(p['format']['duration']):.2f}s, "
              f"{int(p['format']['size'])/1e6:.1f} MB")


def check(piece):
    out = piece / "out"
    cues = json.loads((out / "cues.json").read_text())
    dur = float(cues["duration"])
    caps = [c["s"] + .35 for c in cues.get("captions", [])]
    step = max(1, len(caps) // 14)
    times = sorted({round(t, 2) for t in [0.1] + caps[::step][:14] + [dur - .3] if 0 <= t < dur})[:16]
    for f in out.glob("safe_*.png"):
        f.unlink()
    subprocess.run(["node", str(HERE / "render.mjs"), str(piece), "stills", ",".join(map(str, times)), "--safe", "--prefix", "safe"], check=True)
    n = len(times); cols = 4; rows = (n + cols - 1) // cols
    ff("-framerate", "1", "-pattern_type", "glob", "-i", str(out / "safe_*.png"),
       "-vf", f"scale=270:480,drawtext=text='%{{n}}':x=8:y=8:fontsize=18:fontcolor=black:box=1:boxcolor=white@.7,tile={cols}x{rows}:padding=4:color=white",
       "-frames:v", "1", "-q:v", "3", out / "check-safezone.jpg")
    print(f"check: out/check-safezone.jpg ({n} frames with the playback safe zone in red and the grid crop dashed). "
          "Every word, the logo and the main subject must sit clear of the red.")

    # first-frame hook: something must move or land at once
    subprocess.run(["node", str(HERE / "render.mjs"), str(piece), "stills", "0,0.3", "--prefix", "first"], check=True, capture_output=True)
    a, b = sorted(out.glob("first_*.png"))[:2]
    r = subprocess.run(["ffmpeg", "-v", "info", "-i", str(a), "-i", str(b), "-lavfi", "ssim", "-f", "null", "-"], capture_output=True, text=True)
    ssim = float(r.stderr.split("All:")[-1].split()[0]) if "All:" in r.stderr else 1.0
    print(f"check: first 0.3 s {'moves' if ssim < .985 else 'is STATIC: the first second needs a hook that moves'} (similarity {ssim:.3f})")
    for f in out.glob("first_*.png"):
        f.unlink()

    if (out / "cover-3x4.jpg").exists():
        ff("-i", out / "cover-3x4.jpg", "-filter_complex",
           "[0:v]format=rgb24,split=2[a][b];[a]drawbox=x=150:y=200:w=780:h=1040:color=red@.8:t=4[big];"
           "[b]scale=270:360[th];[big][th]overlay=W-w-20:H-h-20:shortest=1:format=rgb",
           "-frames:v", "1", "-q:v", "3", out / "check-cover.jpg")
        print("check: out/check-cover.jpg (keep every word and the logo inside the red box; bottom right is grid size)")

    for f in out.glob("*-upload-1080p60-cover.mp4"):
        p = probe(f); v = next(s for s in p["streams"] if s["codec_type"] == "video")
        good = v["width"] == 1080 and v["height"] == 1920 and v["r_frame_rate"] == "60/1" and v.get("profile") == "High"
        print(f"check: {f.name} {'meets the upload spec' if good else 'does NOT meet the upload spec'}")


def main():
    cmd, piece = sys.argv[1], Path(sys.argv[2]).resolve()
    {"cover": cover, "export": export, "check": check}[cmd](piece)


if __name__ == "__main__":
    main()
