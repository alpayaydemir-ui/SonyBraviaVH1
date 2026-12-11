// ep010-r02 "The colossal squid, filmed alive at last" — Lemo 72 1-bit Dither (clip mode: footage
// only; the Shorts pipeline adds headline, captions, watermark and end card).
// Exactly two inks: the scene is drawn in grey at a low internal resolution (540x960), every grey
// becomes an ordered 8x8 Bayer dot pattern, and the frame is scaled up nearest-neighbour. Drawn
// edges are one-pixel rims (paper on dark masses), large pure-ink areas carry the deep sea, text is
// typed or stamped on objects in the world, and one inversion lands on "The surprise?".
(() => {
  const { W, H, TAU, clamp, lerp, seg, eo, eio } = L;
  const IW = 540, IH = 960, INK = [22, 22, 26], PAPER = [233, 230, 214];
  const BAYER = [0, 32, 8, 40, 2, 34, 10, 42, 48, 16, 56, 24, 50, 18, 58, 26, 12, 44, 4, 36, 14, 46, 6, 38, 60, 28, 52, 20, 62, 30, 54, 22, 3, 35, 11, 43, 1, 33, 9, 41, 51, 19, 59, 27, 49, 17, 57, 25, 15, 47, 7, 39, 13, 45, 5, 37, 63, 31, 55, 23, 61, 29, 53, 21];
  let src, sx, out, ox, img, S;
  const grey = v => { const c = Math.round(clamp(v) * 255); return `rgb(${c},${c},${c})`; };

  function dither(inv) {
    const d = sx.getImageData(0, 0, IW, IH).data, o = img.data;
    for (let y = 0; y < IH; y++) for (let x = 0; x < IW; x++) {
      const i = (y * IW + x) * 4, v = d[i] / 255, th = (BAYER[(y & 7) * 8 + (x & 7)] + .5) / 64;
      let on = v > th; if (inv) on = !on; const c = on ? PAPER : INK; o[i] = c[0]; o[i + 1] = c[1]; o[i + 2] = c[2]; o[i + 3] = 255;
    }
    ox.putImageData(img, 0, 0);
  }
  // ---- world objects (drawn in grey on the internal canvas; 1 unit = 1 internal px) ----
  function sea(g, t, light = 0) { const gr = g.createLinearGradient(0, 0, 0, IH); gr.addColorStop(0, grey(.16 + light)); gr.addColorStop(.35, grey(.05)); gr.addColorStop(1, grey(0)); g.fillStyle = gr; g.fillRect(0, 0, IW, IH);
    const r = L.rng(4); for (let i = 0; i < 70; i++) { const x = (r() * IW + t * 6 * (r() - .5)) % IW, y = (r() * IH - t * (4 + r() * 6) + IH * 4) % IH; g.fillStyle = grey(.35 + r() * .3); g.fillRect(x, y, 1 + (r() < .2), 1); } } // marine snow
  function cone(g, x, y, ang, len, spread, v) { // a lamp's light: a dithered falloff
    const gr = g.createRadialGradient(x, y, 4, x, y, len); gr.addColorStop(0, grey(v)); gr.addColorStop(1, grey(0));
    g.save(); g.globalCompositeOperation = 'lighter'; g.fillStyle = gr; g.beginPath(); g.moveTo(x, y); g.arc(x, y, len, ang - spread, ang + spread); g.closePath(); g.fill(); g.restore();
  }
  function rim(g, build, fill, rimV = 1) { build(); g.fillStyle = grey(fill); g.fill(); g.strokeStyle = grey(rimV); g.lineWidth = 1; g.stroke(); }
  function squid(g, x, y, s, fill, t, see = false) { // mantle, fins, head, eight arms, two long tentacles; facing up
    const sw = Math.sin(t * 2) * .08;
    rim(g, () => { g.beginPath(); g.moveTo(x, y - 150 * s); g.bezierCurveTo(x + 46 * s, y - 120 * s, x + 44 * s, y - 20 * s, x + 30 * s, y); g.lineTo(x - 30 * s, y); g.bezierCurveTo(x - 44 * s, y - 20 * s, x - 46 * s, y - 120 * s, x, y - 150 * s); }, fill, see ? 1 : .9);
    rim(g, () => { g.beginPath(); g.ellipse(x, y - 130 * s, 70 * s, 22 * s, 0, 0, TAU); }, fill * .9, see ? 1 : .8);
    rim(g, () => { g.beginPath(); g.ellipse(x, y + 14 * s, 30 * s, 20 * s, 0, 0, TAU); }, fill, see ? 1 : .9);
    g.fillStyle = grey(see ? .9 : .7); g.beginPath(); g.arc(x - 16 * s, y + 10 * s, 7 * s, 0, TAU); g.arc(x + 16 * s, y + 10 * s, 7 * s, 0, TAU); g.fill();
    for (let k = 0; k < 10; k++) {
      const long = k >= 8, a = -.5 + (k % 8) / 7 * 1 + (long ? (k === 8 ? -.15 : .15) : 0), L1 = (long ? 190 : 90) * s;
      g.strokeStyle = grey(see ? 1 : fill + .15); g.lineWidth = Math.max(1, (long ? 3 : 6) * s); g.lineCap = 'round'; g.beginPath(); g.moveTo(x + a * 28 * s, y + 26 * s);
      for (let i = 1; i <= 8; i++) { const f = i / 8; g.lineTo(x + a * (28 + 90 * f) * s + Math.sin(t * 2 + k + f * 4) * 10 * s * f + sw * 40 * s * f, y + 26 * s + f * L1); }
      g.stroke();
    }
    if (see) { g.strokeStyle = grey(.75); g.lineWidth = 1; g.beginPath(); g.moveTo(x, y - 140 * s); g.lineTo(x, y); g.stroke(); g.beginPath(); g.ellipse(x, y - 60 * s, 12 * s, 40 * s, 0, 0, TAU); g.stroke(); } // see-through: organs show
  }
  function whale(g, x, y, s) { // sperm whale, side view: a huge boxy head, narrow lower jaw, horizontal flukes
    rim(g, () => { g.beginPath(); g.moveTo(x - 240 * s, y - 60 * s); g.lineTo(x - 60 * s, y - 72 * s); g.bezierCurveTo(x + 60 * s, y - 70 * s, x + 150 * s, y - 40 * s, x + 200 * s, y - 10 * s);
      g.lineTo(x + 250 * s, y - 22 * s); g.lineTo(x + 262 * s, y - 4 * s); g.lineTo(x + 250 * s, y + 10 * s); g.lineTo(x + 200 * s, y + 2 * s);
      g.bezierCurveTo(x + 140 * s, y + 40 * s, x + 20 * s, y + 62 * s, x - 120 * s, y + 52 * s); g.lineTo(x - 230 * s, y + 30 * s); g.quadraticCurveTo(x - 250 * s, y - 10 * s, x - 240 * s, y - 60 * s); }, .1, 1);
    g.strokeStyle = grey(.8); g.lineWidth = 1; g.beginPath(); g.moveTo(x - 225 * s, y + 34 * s); g.lineTo(x - 110 * s, y + 46 * s); g.stroke(); // lower jaw
    g.fillStyle = grey(.8); g.beginPath(); g.arc(x - 90 * s, y + 4 * s, 2.5, 0, TAU); g.fill(); // eye
    rim(g, () => { g.beginPath(); g.moveTo(x - 70 * s, y + 40 * s); g.lineTo(x - 40 * s, y + 70 * s); g.lineTo(x - 30 * s, y + 46 * s); g.closePath(); }, .1, .8); // flipper
  }
  function card(g, x, y, w, h, lines, rot = -.03, v = .92) { // a typed paper record in the world
    g.save(); g.translate(x, y); g.rotate(rot); g.fillStyle = grey(v); g.fillRect(-w / 2, -h / 2, w, h); g.strokeStyle = grey(.1); g.lineWidth = 1; g.strokeRect(-w / 2 + 4, -h / 2 + 4, w - 8, h - 8);
    g.fillStyle = grey(.02); g.textAlign = 'left'; g.textBaseline = 'middle'; lines.forEach(([s, size, font], i) => { L.font(g, size, font || 'Type'); g.fillText(s, -w / 2 + 14, -h / 2 + 22 + i * (size + 8)); }); g.restore();
  }
  function stamp(g, s, x, y, size, rot = -.08) { g.save(); g.translate(x, y); g.rotate(rot); L.font(g, size, 'Stamp'); const w = g.measureText(s).width + 20; g.strokeStyle = grey(1); g.lineWidth = 3; g.strokeRect(-w / 2, -size * .62, w, size * 1.2); g.fillStyle = grey(1); g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillText(s, 0, 2); g.restore(); }
  function rov(g, x, y, t) {
    rim(g, () => { g.beginPath(); g.rect(x - 60, y - 34, 120, 68); }, .55, 1);
    g.fillStyle = grey(.2); g.fillRect(x - 60, y - 34, 120, 16); g.fillStyle = grey(1); g.fillRect(x - 50, y + 20, 14, 8); g.fillRect(x + 36, y + 20, 14, 8);
    g.strokeStyle = grey(.7); g.beginPath(); g.moveTo(x, y - 34); g.lineTo(x, 0); g.stroke(); // tether
  }

  L.film({
    fonts: [['Type', 'courierprime.ttf'], ['Stamp', 'bebas.ttf']],
    setup() {
      src = L.canvas(IW, IH); sx = src.getContext('2d', { willReadFrequently: true }); out = L.canvas(IW, IH); ox = out.getContext('2d'); img = ox.createImageData(IW, IH);
      const sg = L.D.segments, T = p => L.T(p, sg.item[0] - .1);
      S = { T: { sci: T('Scientists first'), whale: T('from remains'), most: T("It's the most"), adults: T('Adults'), lb: T('1,100'), but: T('But for'), then: T('Then, on'), filmed: T('filmed'), surprise: T('The surprise'), juv: T('It was'), cta: sg.cta[0] } };
    },
    draw(g, t) {
      const T = S.T, x = sx; x.globalCompositeOperation = 'source-over';
      let inv = false;
      if (t < T.sci) { sea(x, t, .05); cone(x, 270, 120, Math.PI / 2 + Math.sin(t) * .5, 700, .28, .45); }
      else if (t < T.most) {
        sea(x, t); whale(x, 270, 560, 1.05);
        card(x, 270, 270, 380, 120, [['SPECIMEN RECORD · 1925', 18], ['Mesonychoteuthis', 22], ['hamiltoni', 22]], -.04);
        if (t > T.whale) { x.save(); x.beginPath(); x.ellipse(250, 565, 60, 26, 0, 0, TAU); x.clip(); squid(x, 250, 560, .25, .5, t); x.restore(); stamp(x, 'FOUND IN STOMACH', 300, 720, 30); }
      } else if (t < T.but) {
        sea(x, t); const s = eo(seg(t, T.most, T.most + 1.2));
        squid(x, 300, 430, 1.05 * s + .01, .55, t);
        // scale: 23 ft bar and a 6 ft diver for comparison
        if (t > T.adults) { const k = eo(seg(t, T.adults, T.adults + 1)); x.fillStyle = grey(1); x.fillRect(470, 273, 3, 383 * k); x.fillRect(460, 273, 23, 3); if (k > .99) x.fillRect(460, 656, 23, 3); }
        if (t > T.adults + .9) { x.save(); x.translate(505, 465); x.rotate(Math.PI / 2); L.font(x, 30, 'Stamp'); x.fillStyle = grey(1); x.textAlign = 'center'; x.fillText('≈ 23 FT', 0, 0); x.restore(); }
        if (t > T.lb) stamp(x, '≈ 1,100 LB', 150, 820, 44);
      } else if (t < T.then) {
        sea(x, t); cone(x, 60, 200, .5 + Math.sin(t * .8) * .35, 600, .2, .5);
        card(x, 300, 760, 360, 110, [['LIVE SIGHTINGS', 22], ['1925 – 2024 :  0', 26]], .03);
      } else {
        // the ROV descends; its lights find a small see-through juvenile
        const d = eio(seg(t, T.then, T.filmed + .5)), ry = lerp(-60, 300, d);
        sea(x, t); cone(x, 270, ry + 30, Math.PI / 2, 640, .42, .5); rov(x, 270, ry, t);
        // the depth gauge, typed on a placard on the ROV's frame
        card(x, 140, 120, 230, 90, [['9 MAR 2025', 18], [`DEPTH ${Math.round(lerp(0, 1968, d)).toLocaleString('en-US')} FT`, 18]], 0, .85);
        if (t > T.filmed) { const k = eo(seg(t, T.filmed, T.filmed + 1)); x.globalAlpha = k; squid(x, 270, 640, .38, .35, t, true); x.globalAlpha = 1; }
        if (t > T.juv) { const k = eo(seg(t, T.juv + .6, T.juv + 1.4)); x.fillStyle = grey(1); x.fillRect(390, 600, 3, 112 * k); stamp(x, '≈ 1 FT', 440, 660, 30, -.02); stamp(x, 'JUVENILE · SEE-THROUGH', 270, 860, 30, .02); }
        inv = t > T.surprise && t < T.surprise + .1;
      }
      dither(inv);
      g.imageSmoothingEnabled = false; g.drawImage(out, 0, 0, W, H);
    },
  });
})();
