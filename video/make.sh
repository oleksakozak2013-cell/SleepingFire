#!/bin/sh
# Render both explainer videos and put web copies on the site:
#   sh video/make.sh   (from the sleeping-fire folder; ~20-40 min, run in the background)
# Output: frontend/media/sf_<lang>.mp4 (<= 6 MB) + sf_<lang>.jpg poster, then rebuilds the site.
set -e
cd "$(dirname "$0")/.."
mkdir -p frontend/media
for L in en uk; do
  node video/render.js video/spec.$L.json --workers=4
  cp video/tmp/sf_$L/final.mp4 frontend/media/sf_$L.mp4
  ffmpeg -v error -y -ss 30 -i frontend/media/sf_$L.mp4 -frames:v 1 -q:v 4 frontend/media/sf_$L.jpg
  ls -la frontend/media/sf_$L.mp4
done
PYTHONPATH=backend python -m sleeping_fire site
echo VIDEO_DONE
