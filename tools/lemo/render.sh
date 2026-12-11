#!/bin/sh
# Render a prepared work folder (prep.py) and put our existing narration track under it.
#   sh tools/lemo/render.sh WORK AUDIO_SOURCE.mp4 OUT.mp4      (advent: audio copied as is)
#   sh tools/lemo/render.sh WORK - OUT.mp4 [CRF] [WxH]           (clip: silent footage)
# Needs a Lemo-Opuscar clone (MIT code; render tools only) in $LEMO (default /tmp/opuscar-src)
# with `npm install` done: git clone --depth 1 https://github.com/lemomo-ai/lemo-opuscar $LEMO
set -eu
WORK=$1; AUDIO=$2; OUT=$3; CRF=${4:-20}; SIZE=${5:-1080x1920}
LEMO=${LEMO:-/tmp/opuscar-src}
(cd "$LEMO" && node core/render/video.mjs "$WORK" --fps 30 --size 1080x1920 --workers 4 --out "$WORK/silent.mp4")
VF="scale=${SIZE%x*}:${SIZE#*x}:flags=lanczos:out_range=tv,format=yuv420p"
COLOR="-colorspace bt709 -color_primaries bt709 -color_trc bt709 -color_range tv"
if [ "$AUDIO" = "-" ]; then
  ffmpeg -v error -y -i "$WORK/silent.mp4" -vf "$VF" -c:v libx264 -preset slow -crf "$CRF" \
    $COLOR -an -movflags +faststart "$OUT"
else
  # the narration/music track of the existing video, unchanged (already -14 LUFS, <= -1 dBTP)
  ffmpeg -v error -y -i "$WORK/silent.mp4" -i "$AUDIO" -map 0:v -map 1:a -vf "$VF" \
    -c:v libx264 -preset medium -crf "$CRF" $COLOR -c:a copy -shortest -movflags +faststart "$OUT"
fi
rm -f "$WORK/silent.mp4"
ffprobe -v error -show_entries format=duration,size -of csv=p=0 "$OUT"
