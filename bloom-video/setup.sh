#!/usr/bin/env bash
# One-time setup for bloom-video: tools, then the brand files from the bloomseville repo.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "1/3 tools"
for t in ffmpeg ffprobe node python3; do command -v "$t" >/dev/null || { echo "  missing: $t (install it first)"; exit 1; }; done
python3 -c "import numpy" 2>/dev/null || pip install --quiet numpy
python3 -c "import faster_whisper" 2>/dev/null || pip install --quiet faster-whisper
node -e "require('playwright')" 2>/dev/null || { echo "  installing playwright"; npm install --prefix "$HERE" --no-save playwright >/dev/null && npx --prefix "$HERE" playwright install chromium; }
echo "  ffmpeg, node, python, numpy, faster-whisper, playwright: ok"

echo "2/3 brand files"
# The fonts and logos are the website's own files in aaannaaayla/bloomseville. They are copied here
# (not committed: brand/ is in .gitignore) so videos always use exactly what the site uses.
BLOOM="${BLOOM_REPO:-}"
for c in "$BLOOM" "$HERE/../../bloomseville" "$HOME/bloomseville" "/home/user/bloomseville"; do
  [[ -n "$c" && -d "$c/website/site/assets/fonts" ]] && { BLOOM="$(cd "$c" && pwd)"; break; }
done
if [[ -z "$BLOOM" || ! -d "$BLOOM/website/site/assets/fonts" ]]; then
  echo "  Could not find the bloomseville repo. Clone it next to this repo, or run: BLOOM_REPO=/path/to/bloomseville bv setup"
  exit 1
fi
mkdir -p "$HERE/brand/fonts" "$HERE/brand/img"
cp "$BLOOM"/website/site/assets/fonts/{Lora-latin-wght,Lora-Italic-latin-wght,Poppins-Regular,Poppins-SemiBold}.woff2 "$HERE/brand/fonts/"
cp "$BLOOM"/website/site/assets/img/logo-{blue,white}.png "$HERE/brand/img/"
[[ -d "$BLOOM/website/site/assets/img/photos" ]] && ln -sfn "$BLOOM/website/site/assets/img/photos" "$HERE/brand/photos"
echo "  copied from $BLOOM"

echo "3/3 transcription model (first time only, about 500 MB)"
python3 -I -c "from faster_whisper import WhisperModel; WhisperModel('small.en', device='cpu', compute_type='int8')" 2>/dev/null && echo "  small.en: ok"
echo "Ready. Start a piece with: bv new <slug>"
