#!/usr/bin/env bash
# Kitaplıkları ve ücretsiz varlıkları indirir (depoya girmez, .gitignore). Tekrar çalıştırmak güvenli. ~1 dk.
#   bash kur.sh              karakter + şehir + emoji + yazı tipi + derinlik modeli
#   bash kur.sh 1f602 1f525  ek hareketli emoji (Unicode kodu; https://googlefonts.github.io/noto-emoji-animation/)
set -euo pipefail
cd "$(dirname "$0")"; mkdir -p varlik/emoji paket
emoji() { [ -s "varlik/emoji/$1.json" ] || curl -sSfL -o "varlik/emoji/$1.json" "https://fonts.gstatic.com/s/e/notoemoji/latest/$1/lottie.json"; }
for e in "$@"; do emoji "$e"; done; [ $# -gt 0 ] && exit 0
[ -d node_modules/three ] || npm install --silent --no-audit --no-fund
[ -s paket/d3-geo.js ] || { for p in d3-geo topojson-client; do echo "export * from \"$p\";" > paket/_g.js; npx --yes esbuild@0.25.0 paket/_g.js --bundle --format=esm --minify --outfile="paket/$p.js" --log-level=error; done; rm -f paket/_g.js; }
cek() { # depo commit altklasör hedef
  [ -d "varlik/$4" ] && return; local t; t="$(mktemp -d)"
  git -C "$t" init -q; git -C "$t" remote add origin "https://github.com/$1"; git -C "$t" config core.sparseCheckout true; echo "$3/" > "$t/.git/info/sparse-checkout"
  git -C "$t" fetch -q --depth 1 --filter=blob:none origin "$2"; git -C "$t" checkout -q FETCH_HEAD; cp -r "$t/$3" "varlik/$4"; }
cek KayKit-Game-Assets/KayKit-Character-Pack-Adventures-1.0 672074b73ba276876a19e8816ecdc5241817ab47 addons/kaykit_character_pack_adventures/Characters/gltf karakter
cek KayKit-Game-Assets/KayKit-City-Builder-Bits-1.0 63976910ca04d16f0fc531b9c614244be8128713 addons/kaykit_city_builder_bits/Assets/gltf sehir
for e in 1f602 1f631 1f914 1f525 1f389 1f440; do emoji "$e"; done
[ -s varlik/yazi.ttf ] || curl -sSfL -o varlik/yazi.ttf https://raw.githubusercontent.com/google/fonts/main/ofl/bebasneue/BebasNeue-Regular.ttf
[ -s varlik/depth.onnx ] || curl -sSfL -o varlik/depth.onnx https://huggingface.co/onnx-community/depth-anything-v2-small/resolve/main/onnx/model.onnx
python3 -c "import onnxruntime" 2>/dev/null || pip install -q onnxruntime
echo "hazır"
