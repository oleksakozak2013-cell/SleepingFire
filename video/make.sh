#!/bin/sh
# Render both explainer videos and put web copies on the site:
#   sh video/make.sh   (from the sleeping-fire folder; ~20-40 min, run in the background)
# Output: site/web/media/sf_<lang>.mp4 (<= 6 MB) + sf_<lang>.jpg poster, then rebuilds the site.
set -e
cd "$(dirname "$0")/.."
mkdir -p site/web/media
for L in en uk; do
  node video/render.js video/spec.$L.json --workers=4
  cp video/tmp/sf_$L/final.mp4 site/web/media/sf_$L.mp4
  ffmpeg -v error -y -ss 30 -i site/web/media/sf_$L.mp4 -frames:v 1 -q:v 4 site/web/media/sf_$L.jpg
  ls -la site/web/media/sf_$L.mp4
done
python build_site.py
echo VIDEO_DONE
