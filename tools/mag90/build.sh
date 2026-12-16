#!/bin/sh
# build.sh EP: timeline -> mix -> stage -> loudness (-14 LUFS, TP -2) -> render 1080x1920@30 -> H.264/AAC
# -> $MAG90_WORK/out/EP/video.mp4. Needs: the narration (mag90.py vo EP), a lemo-opuscar clone for its
# renderer ($OPUSCAR, MIT code, used from /tmp, never copied here) and a fonts folder ($MAG90_FONTS:
# Bungee, Titan One, Baloo 2, VT323 from github.com/google/fonts + fonts.css, see research note).
set -e
H=$(cd "$(dirname "$0")" && pwd); EP=$1; PY=${PY:-python3}
WORK=${MAG90_WORK:-$H/../../out/mag90}; OPUSCAR=${OPUSCAR:-/tmp/opuscar-src/lemo-opuscar}
B=$WORK/build/$EP; OUT=$WORK/out/$EP; mkdir -p $B $OUT
$PY $H/mag90.py timeline $EP
$PY $H/mag90.py mix $EP
$PY $H/mag90.py stage $EP ${MAG90_FONTS:?set MAG90_FONTS}
J=$(ffmpeg -hide_banner -nostats -i $B/mix.wav -af loudnorm=I=-14:TP=-2.0:LRA=11:print_format=json -f null - 2>&1 | sed -n '/^{/,/^}/p')
g() { echo "$J" | $PY -c "import json,sys;print(json.load(sys.stdin)['$1'])"; }
ffmpeg -v error -y -i $B/mix.wav -af "loudnorm=I=-14:TP=-2.0:LRA=11:measured_I=$(g input_i):measured_TP=$(g input_tp):measured_LRA=$(g input_lra):measured_thresh=$(g input_thresh):offset=$(g target_offset):linear=true,aresample=48000,alimiter=limit=0.631:attack=1:release=50:level=false" -c:a pcm_s16le $B/mix_norm.wav
(cd $OPUSCAR && node core/render/video.mjs $WORK/web/$EP --fps 30 --workers ${WK:-3} --size 1080x1920 --out $B/video30.mp4 | tail -1)
ffmpeg -v error -y -i $B/video30.mp4 -i $B/mix_norm.wav -map 0:v -map 1:a -c:v libx264 -preset slow -crf 18 -tune animation -pix_fmt yuv420p -r 30 \
  -c:a aac -b:a 192k -ar 48000 -movflags +faststart -shortest $OUT/video.mp4
ls -la $OUT/video.mp4
