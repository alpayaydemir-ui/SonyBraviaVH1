#!/bin/sh
# fonts.sh DIR: the repo's OFL fonts (assets/fonts) plus a fonts.css for the renderer page.
H=$(cd "$(dirname "$0")" && pwd); D=$1; mkdir -p "$D"; : > "$D/fonts.css"
for f in archivoblack/ArchivoBlack-Regular.ttf:ArchivoBlack russoone/RussoOne-Regular.ttf:RussoOne chakrapetch/ChakraPetch-Bold.ttf:ChakraPetch \
         'lexendmega/LexendMega[wght].ttf:LexendMega' 'orbitron/Orbitron[wght].ttf:Orbitron' 'spacegrotesk/SpaceGrotesk[wght].ttf:SpaceGrotesk'; do
  name=${f##*:}; cp "$H/../../assets/fonts/${f%:*}" "$D/$name.ttf"
  echo "@font-face{font-family:'$name';src:url('$name.ttf');font-weight:100 900}" >> "$D/fonts.css"
done
