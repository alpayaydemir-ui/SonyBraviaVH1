#!/bin/sh
# build.sh EP: timeline -> mix -> stage -> loudness (-14 LUFS, TP -2) -> render 1080x1920@30 -> H.264/AAC
# -> $TOP5_WORK/out/EP/video.mp4 + thumbnail.jpg. Needs the narration (top5.py vo EP), the photos
# (fetch.py), a lemo-opuscar clone for its renderer ($OPUSCAR, MIT code, used from a temp folder,
# never copied here) and $TOP5_FONTS (fonts.css + the OFL fonts of assets/fonts, see fonts.sh).
set -e
H=$(cd "$(dirname "$0")" && pwd); EP=$1; PY=${PY:-python3}
WORK=${TOP5_WORK:-$H/../../out/top5}; OPUSCAR=${OPUSCAR:-/tmp/opuscar-src/lemo-opuscar}
B=$WORK/build/$EP; OUT=$WORK/out/$EP; mkdir -p $B $OUT
$PY $H/top5.py timeline $EP
$PY $H/top5.py mix $EP
$PY $H/top5.py stage $EP ${TOP5_FONTS:?set TOP5_FONTS}
J=$(ffmpeg -hide_banner -nostats -i $B/mix.wav -af loudnorm=I=-14:TP=-2.0:LRA=11:print_format=json -f null - 2>&1 | sed -n '/^{/,/^}/p')
g() { echo "$J" | $PY -c "import json,sys;print(json.load(sys.stdin)['$1'])"; }
ffmpeg -v error -y -i $B/mix.wav -af "loudnorm=I=-14:TP=-2.0:LRA=11:measured_I=$(g input_i):measured_TP=$(g input_tp):measured_LRA=$(g input_lra):measured_thresh=$(g input_thresh):offset=$(g target_offset):linear=true,aresample=48000,alimiter=limit=0.631:attack=1:release=50:level=false" -c:a pcm_s16le $B/mix_norm.wav
(cd $OPUSCAR && node core/render/video.mjs $WORK/web/$EP --fps 30 --workers ${WK:-3} --size 1080x1920 --out $B/video30.mp4 | tail -1)
ffmpeg -v error -y -i $B/video30.mp4 -i $B/mix_norm.wav -map 0:v -map 1:a -c:v libx264 -preset medium -crf 20 -tune animation -pix_fmt yuv420p -r 30 \
  -c:a aac -b:a 192k -ar 48000 -movflags +faststart -shortest $OUT/video.mp4
ffmpeg -v error -y -ss 1.0 -i $OUT/video.mp4 -frames:v 1 -q:v 3 $OUT/thumbnail.jpg
rm -f $B/video30.mp4
ls -la $OUT/video.mp4
