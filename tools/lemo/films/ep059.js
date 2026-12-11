// ep059 Advent Day 19 "Kwanzaa: Seven Principles" — Lemo 28 Risograph Print.
// Three translucent spot inks (red, green, black: the kinara's own colours) printed one
// plate at a time on warm paper and multiplied; halftone tints, pinholes, and plates that
// never quite line up (fixed offsets per shot, a kick on accents). Flat shapes, no outlines.
(() => {
  const { W, H, TAU, clamp, lerp, seg, eo, eio } = L;
  const PAPER = '#F4EEE2', INK = { green: '#00A95C', red: '#FF4C3B', black: '#1d1b1a' };
  const ORDER = ['green', 'red', 'black'];
  let plates = {}, tmp, tx, grain, S, dotPat = {};

  function setupPlates() {
    for (const k of ORDER) { const c = L.canvas(W, H); plates[k] = { c, x: c.getContext('2d') }; }
    tmp = L.canvas(W, H); tx = tmp.getContext('2d');
    grain = L.canvas(W + 64, H + 64); const gx = grain.getContext('2d'), r = L.rng(9);
    for (let i = 0; i < 60000; i++) { gx.fillStyle = `rgba(0,0,0,${.25 + r() * .6})`; gx.fillRect(r() * (W + 64), r() * (H + 64), 1 + r() * 2.2, 1 + r() * 2.2); }
    for (let i = 0; i < 40; i++) { gx.fillStyle = 'rgba(0,0,0,.08)'; gx.fillRect(0, r() * (H + 64), W + 64, 2 + r() * 6); } // feed streaks
  }
  // halftone tint on a plate: dots on the plate's own screen angle
  const ANG = { green: 15, red: 75, black: 45 };
  function tint(k, amt) {
    const key = k + amt; if (dotPat[key]) return dotPat[key];
    const c = L.canvas(18, 18), x = c.getContext('2d'); x.fillStyle = '#000'; x.beginPath(); x.arc(9, 9, 9 * Math.sqrt(amt) * .95, 0, TAU); x.fill();
    const p = plates[k].x.createPattern(c, 'repeat'); p.setTransform(new DOMMatrix().rotate(ANG[k])); return (dotPat[key] = p);
  }
  const P = k => plates[k].x;
  function fillOn(k, build, amt = 1) { const x = P(k); build(x); x.fillStyle = amt >= 1 ? '#000' : tint(k, amt); x.fill(); }
  function text(k, s, x, y, size, font = 'Bric', weight = '800', align = 'center') {
    const c = P(k); L.font(c, size, font, weight); c.fillStyle = '#000'; c.textAlign = align; c.textBaseline = 'middle'; c.fillText(s, x, y);
  }
  function print(g, t, sceneIdx, kickAt) {
    g.fillStyle = PAPER; g.fillRect(0, 0, W, H);
    const boil = Math.floor(t * 12);
    ORDER.forEach((k, i) => {
      // registration: fixed per shot, a decaying kick on an accent
      let ox = (L.hash(sceneIdx * 7 + i, 1) - .5) * 6, oy = (L.hash(sceneIdx * 7 + i, 2) - .5) * 6;
      for (const ka of kickAt) { const d = t - ka; if (d > 0 && d < .4) { const e = Math.exp(-d * 12) * Math.cos(d * 40); ox += e * 11 * (i - 1); oy += e * 7 * (1 - i); } }
      tx.globalCompositeOperation = 'source-over'; tx.clearRect(0, 0, W, H); tx.drawImage(plates[k].c, 0, 0);
      tx.globalCompositeOperation = 'source-in'; tx.fillStyle = INK[k]; tx.fillRect(0, 0, W, H);
      tx.globalCompositeOperation = 'destination-out'; tx.globalAlpha = .55;
      const gxo = (L.hash(boil % 3 === 0 ? boil : boil - boil % 3, i) * 64) | 0; tx.drawImage(grain, -gxo, -((gxo * 7) % 64));
      tx.globalAlpha = 1;
      g.globalCompositeOperation = 'multiply'; g.drawImage(tmp, ox, oy); g.globalCompositeOperation = 'source-over';
    });
  }

  // --- motifs ------------------------------------------------------------------------------
  function candle(x, base, h, ink, lit, t) {
    fillOn(ink, c => { c.beginPath(); c.rect(x - 26, base - h, 52, h); });
    if (lit > 0) { // flame: red plate solid + green tint core makes a warm dark centre
      const fl = 1 + .08 * Math.sin(t * 13 + x), s = lit;
      const flame = c => { c.beginPath(); c.moveTo(x, base - h - 90 * s * fl); c.quadraticCurveTo(x + 30 * s, base - h - 30 * s, x, base - h - 6); c.quadraticCurveTo(x - 30 * s, base - h - 30 * s, x, base - h - 90 * s * fl); };
      fillOn('red', flame, .6); fillOn('black', c => { c.beginPath(); c.rect(x - 2, base - h - 18, 4, 14); });
    }
  }
  function kinara(t, show, lit) {
    const base = 1060;
    // the holder (black plate), a stepped wooden bar
    fillOn('black', c => { c.beginPath(); c.rect(170, base, 740, 56); c.rect(490, base + 56, 100, 120); c.rect(380, base + 176, 320, 40); });
    fillOn('green', c => { c.beginPath(); c.rect(170, base + 10, 740, 30); }, .35);
    const xs = [230, 330, 430, 540, 650, 750, 850], inks = ['red', 'red', 'red', 'black', 'green', 'green', 'green'];
    xs.forEach((x, i) => { const s = show(i); if (s > 0) candle(x, base, 250 * eo(s) + (i === 3 ? 30 : 0), inks[i], lit(i), t); });
  }
  function tiles(n, y, size, gap, ink, show, labels) {
    const w = n * size + (n - 1) * gap, x0 = 500 - w / 2;
    for (let i = 0; i < n; i++) { const s = show(i); if (s <= 0) continue; fillOn(ink, c => { c.beginPath(); c.rect(x0 + i * (size + gap), y, size, size * eo(s)); }); }
    if (labels) labels.forEach(([i, s]) => text('black', s, x0 + i * (size + gap) + size / 2, y + size + 40, 34, 'Jost', '700'));
  }
  function dots(n, y, r, ink, show) {
    const step = 120, x0 = 500 - (n - 1) * step / 2;
    for (let i = 0; i < n; i++) { const s = show(i); if (s > 0) fillOn(ink, c => { c.beginPath(); c.arc(x0 + i * step, y, r * eo(s), 0, TAU); }, i % 2 ? .55 : 1); }
  }

  // --- shots ---------------------------------------------------------------------------------
  const shots = {
    hook(t, lt) {
      text('red', '1966', 506, 560, 300); text('black', '1966', 500, 552, 300);   // the riso double-hit
      tiles(7, 820, 96, 16, 'green', i => seg(lt, .8 + i * .2, 1.1 + i * .2));
      text('black', 'A SEVEN-DAY HOLIDAY', 500, 1040, 58, 'Bric', '800');
      if (lt > 5.2) text('red', '?', 500, 1210, 170);
    },
    dates(t, lt) {
      text('green', 'KWANZAA', 506, 400, 170); text('black', 'KWANZAA', 500, 394, 170);
      tiles(7, 640, 104, 12, 'red', i => seg(lt, .4 + i * .18, .7 + i * .18), [[0, 'DEC 26'], [6, 'JAN 1']]);
      fillOn('green', c => { c.beginPath(); c.rect(80, 900, 840, 330); }, .15);
      text('black', 'African and African', 500, 1010, 60, 'Jost', '700'); text('black', 'American culture', 500, 1090, 60, 'Jost', '700');
    },
    founder(t, lt) {
      // an open book: printed in two inks, overprinting into a dark spine
      fillOn('green', c => { c.beginPath(); c.moveTo(500, 560); c.lineTo(180, 520); c.lineTo(180, 840); c.lineTo(500, 880); c.closePath(); });
      fillOn('red', c => { c.beginPath(); c.moveTo(500, 560); c.lineTo(820, 520); c.lineTo(820, 840); c.lineTo(500, 880); c.closePath(); });
      fillOn('black', c => { c.beginPath(); c.rect(492, 556, 16, 328); });
      text('black', 'CREATED BY', 500, 400, 56, 'Jost', '700');
      text('black', 'Dr. Maulana Karenga', 500, 1010, 76, 'Bric', '800');
      text('red', 'scholar · 1966', 500, 1100, 52, 'Jost', '700');
    },
    fruits(t, lt) {
      text('red', 'FIRST FRUITS', 506, 400, 120); text('black', 'FIRST FRUITS', 500, 394, 120);
      // a woven mat and a harvest of round fruit (overprints: red on green = deep brown)
      fillOn('green', c => { c.beginPath(); c.rect(140, 1000, 720, 120); }, .5);
      for (let i = 0; i < 9; i++) fillOn('black', c => { c.beginPath(); c.rect(140 + i * 80, 1000, 40, 120); }, .3);
      const fr = [[300, 900, 90, 'red'], [470, 880, 110, 'green'], [640, 905, 85, 'red'], [390, 790, 70, 'green'], [560, 770, 80, 'red'], [480, 690, 60, 'green']];
      fr.forEach(([x, y, r, k], i) => { const s = eo(seg(lt, .3 + i * .18, .6 + i * .18)); if (s > 0) { fillOn(k, c => { c.beginPath(); c.arc(x, y, r * s, 0, TAU); }); if (i % 2) fillOn('red', c => { c.beginPath(); c.arc(x - r * .3, y - r * .3, r * .3 * s, 0, TAU); }, .45); } });
      text('black', 'harvest celebrations across Africa', 500, 1220, 44, 'Jost', '700');
    },
    principles(t, lt) {
      text('black', 'SEVEN PRINCIPLES', 500, 420, 104);
      dots(7, 760, 48, 'green', i => seg(lt, .3 + i * .15, .6 + i * .15));
      if (lt > 2.2) text('red', 'UNITY', 140, 880, 50, 'Jost', '700', 'center');
      if (lt > 3.6) text('red', 'FAITH', 860, 880, 50, 'Jost', '700', 'center');
      fillOn('red', c => { c.beginPath(); c.rect(140, 790 + 0, 720 * eio(seg(lt, 2.4, 3.6)), 10); }, .6);
    },
    kinara(t, lt) {
      text('black', 'THE KINARA', 500, 380, 110);
      const T = S.T;
      kinara(t, i => i === 3 ? seg(t, T.black, T.black + .4) : i < 3 ? seg(t, T.red + (2 - i) * .15, T.red + .4 + (2 - i) * .15) : seg(t, T.green + (i - 4) * .15, T.green + .4 + (i - 4) * .15), () => 0);
    },
    seven(t, lt) {
      tiles(7, 360, 80, 16, 'red', () => 1);
      dots(7, 560, 38, 'green', () => 1);
      kinara(t, () => 1, i => eo(seg(lt, .2 + i * .12, .5 + i * .12)));
    },
  };

  function caption(t) {
    const c = L.caption(t, S.chunks); if (!c) return;
    const x = P('black'); L.font(x, 52, 'Jost', '700');
    const words = c.chunk.words.map(w => w.w), s = words.join(' '), tw = x.measureText(s).width;
    // a paper-white knockout strip: clear every plate there, text on the black plate
    for (const k of ORDER) { P(k).save(); P(k).globalCompositeOperation = 'destination-out'; P(k).fillRect(500 - tw / 2 - 34, 1370, tw + 68, 96); P(k).restore(); }
    x.textAlign = 'left'; x.textBaseline = 'middle'; let xx = 500 - tw / 2;
    words.forEach((w, i) => { const k = i === c.active ? 'red' : 'black', p = P(k); L.font(p, 52, 'Jost', '700'); p.textAlign = 'left'; p.textBaseline = 'middle'; p.fillStyle = '#000'; p.fillText(w, xx, 1420); xx += x.measureText(w + ' ').width; });
  }
  function corner() {
    fillOn('red', c => { c.beginPath(); c.arc(64, 96, 12, 0, TAU); });
    text('black', 'OmniFacts', 88, 98, 38, 'Bric', '800', 'left');
    const b = `DAY ${L.D.day}/24`; fillOn('green', c => { c.beginPath(); c.rect(W - 270, 64, 220, 64); });
    text('black', b, W - 160, 98, 36, 'Jost', '700');
  }
  function endCard(t, lt) {
    text('red', 'FOLLOW', 506, 620, 190); text('black', 'FOLLOW', 500, 612, 190);
    text('green', 'OMNIFACTS', 506, 810, 150); text('black', 'OMNIFACTS', 500, 804, 150);
    text('black', 'for more!', 500, 960, 70, 'Jost', '700');
    if (lt > .4) { fillOn('red', c => { c.beginPath(); c.rect(300, 1080, 400, 120); }); text('black', '+ FOLLOW', 500, 1142, 64, 'Jost', '700'); }
  }

  L.film({
    fonts: [['Bric', 'bricolage.ttf', { weight: '200 800' }], ['Jost', 'jost.ttf', { weight: '100 900' }]],
    setup() {
      setupPlates();
      const T = L.T;
      S = {
        chunks: L.chunks(3, 20),
        T: { black: T('one black'), red: T('three red'), green: T('three green') },
        scenes: [
          { at: 0, p: 'hook' }, { at: T('Kwanzaa runs') - .1, p: 'dates' }, { at: T('It was created') - .1, p: 'founder' },
          { at: T('Kwanzaa means') - .1, p: 'fruits' }, { at: T('It honors') - .1, p: 'principles' },
          { at: T('The candle holder') - .1, p: 'kinara' }, { at: T('Seven days') - .1, p: 'seven' },
        ],
      };
      S.kicks = [T('1966'), T('Kwanzaa runs'), T('Kwanzaa means'), T('one black'), T('Seven days'), T('seven candles')];
    },
    draw(g, t) {
      for (const k of ORDER) { const x = P(k); x.setTransform(1, 0, 0, 1, 0, 0); x.globalCompositeOperation = 'source-over'; x.globalAlpha = 1; x.clearRect(0, 0, W, H); }
      let idx = 99;
      if (t >= L.D.outro - .1) endCard(t, t - L.D.outro + .1);
      else { const { s, i, lt } = L.scene(t, S.scenes); idx = i; shots[s.p](t, lt); caption(t); }
      corner();
      print(g, t, idx, S.kicks);
    },
  });
})();
