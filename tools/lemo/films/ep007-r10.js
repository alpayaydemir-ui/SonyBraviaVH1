// ep007-r10 "The year America banned sliced bread" — Lemo 39 Pictogram Motion (clip mode: footage
// only; the Shorts pipeline adds headline, captions, watermark and end card).
// A beat-locked (120 BPM) story told in flat geometric pictograms built from round-capped bars,
// discs, half-discs and capsules; a square-grid core pattern of discs and half-discs in five tones
// of one hue with whole rows shifted sideways; one hue per chapter (kitchen set); pictograms arrive
// as horizontal bands sliding into register from alternating sides. No outlines, no faces.
(() => {
  const { W, H, TAU, clamp, lerp, seg, eo, eio } = L;
  const HUE = {
    tomato: ['#7A1E12', '#A8301D', '#D9472B', '#EB8366', '#F5C1AE'],
    basil: ['#1F4024', '#2F5E35', '#43814A', '#86B289', '#C5DDC5'],
    saffron: ['#7A5206', '#B07A0D', '#E3A41C', '#F0C764', '#F8E5B0'],
    aubergine: ['#2C1838', '#47285A', '#6A3E84', '#A483B8', '#D5C5E0'],
    crust: ['#4A2A14', '#7A4724', '#B06A35', '#D39A64', '#EBCDA8'],
  };
  const CREAM = '#EFE6D2', INK = '#1C1A17', CELL = 135, BEAT = .5;
  let stage, sx, S;
  const ee = x => x >= 1 ? 1 : 1 - Math.pow(2, -10 * x); // exponential ease-out

  // ---- the core pattern: square cells with discs, half-discs and small motifs, rows shifted ----
  function pattern(g, t, hue, contrast, sc) {
    const P = HUE[hue], r = L.rng(17);
    g.fillStyle = contrast ? P[2] : P[3]; g.fillRect(0, 0, W, H);
    const rows = Math.ceil(H / CELL) + 1;
    for (let row = 0; row < rows; row++) {
      const dir = row % 2 ? 1 : -1, jump = Math.floor((t - sc) / BEAT) * (contrast ? CELL / 4 : 0);
      const off = ((t * 14 * dir + dir * jump + row * 47) % CELL + CELL) % CELL - CELL;
      for (let c = 0; c < 10; c++) {
        const x = off + c * CELL, y = row * CELL, k = r(), tone = contrast ? [0, 1, 3, 4][Math.floor(r() * 4)] : (r() < .5 ? 2 : 4), m = r();
        g.fillStyle = P[tone]; if (!contrast) g.globalAlpha = .55;
        if (k < .3) { g.beginPath(); g.arc(x + CELL / 2, y + CELL / 2, CELL / 2, 0, TAU); g.fill(); }
        else if (k < .6) { const a = Math.floor(r() * 4) * Math.PI / 2; g.beginPath(); g.arc(x + CELL / 2 + Math.cos(a) * CELL / 2, y + CELL / 2 + Math.sin(a) * CELL / 2, CELL / 2, a + Math.PI / 2, a + 3 * Math.PI / 2); g.fill(); }
        else if (k < .75) { g.fillRect(x, y + CELL / 2, CELL, CELL / 2); }
        if (m < .5) { g.fillStyle = P[contrast ? 4 : 1]; for (let i = 0; i < 3; i++) for (let j = 0; j < 3; j++) { g.beginPath(); g.arc(x + 34 + i * 33, y + 34 + j * 33, 5, 0, TAU); g.fill(); } }
        g.globalAlpha = 1;
      }
    }
  }
  // ---- pictogram primitives on the stage canvas (unit: px, flat colour) ----
  const bar = (x, a, b, c, d, w, col) => { x.strokeStyle = col; x.lineWidth = w; x.lineCap = 'round'; x.beginPath(); x.moveTo(a, b); x.lineTo(c, d); x.stroke(); };
  const disc = (x, a, b, r, col) => { x.fillStyle = col; x.beginPath(); x.arc(a, b, r, 0, TAU); x.fill(); };
  const half = (x, a, b, r, col, rot = 0) => { x.fillStyle = col; x.beginPath(); x.arc(a, b, r, Math.PI + rot, rot); x.closePath(); x.fill(); };
  const caps = (x, a, b, w, h, col) => { x.fillStyle = col; x.beginPath(); x.roundRect(a - w / 2, b - h / 2, w, h, Math.min(w, h) / 2); x.fill(); };
  const box = (x, a, b, w, h, col, r = 18) => { x.fillStyle = col; x.beginPath(); x.roundRect(a - w / 2, b - h / 2, w, h, r); x.fill(); };
  function text(x, s, a, b, size, col, font = 'Inter', weight = '900', align = 'center') { L.font(x, size, font, weight); x.fillStyle = col; x.textAlign = align; x.textBaseline = 'middle'; x.letterSpacing = font === 'Inter' ? '-4px' : '3px'; x.fillText(s, a, b); x.letterSpacing = '0px'; }
  function loaf(x, a, b, s, col, gapCol, slices = 0) {
    half(x, a - 95 * s, b - 40 * s, 95 * s, col); half(x, a + 95 * s, b - 40 * s, 95 * s, col); box(x, a, b + 40 * s, 380 * s, 160 * s, col, 26 * s);
    x.fillStyle = col; x.fillRect(a - 190 * s, b - 42 * s, 380 * s, 60 * s);
    for (let i = 1; i < 6 && slices > 0; i++) { const q = clamp(slices * 6 - i + 1); if (q > 0) bar(x, a - 190 * s + i * 63 * s, b - 120 * s, a - 190 * s + i * 63 * s, b - 120 * s + 240 * s * q, 10 * s, gapCol); }
  }
  function nope(x, a, b, r, col) { x.strokeStyle = col; x.lineWidth = r * .16; x.beginPath(); x.arc(a, b, r, 0, TAU); x.stroke(); bar(x, a - r * .7, b + r * .7, a + r * .7, b - r * .7, r * .16, col); }
  function calendar(x, a, b, top, big, col, fg, sheet) {
    box(x, a, b, 420, 440, sheet, 30); x.fillStyle = col; x.beginPath(); x.roundRect(a - 210, b - 220, 420, 120, [30, 30, 0, 0]); x.fill();
    caps(x, a - 110, b - 230, 34, 90, INK); caps(x, a + 110, b - 230, 34, 90, INK);
    text(x, top, a, b - 160, 64, fg, 'Mono', '700'); text(x, big, a, b + 60, 230, INK);
  }
  function figure(x, a, b, s, col, mood = 0, ph = 0) { // a geometric person: disc head, capsule limbs; mood 1 = fists up
    disc(x, a, b - 210 * s, 40 * s, col); bar(x, a, b - 150 * s, a, b - 20 * s, 58 * s, col);
    const up = mood * (1 + .15 * Math.sin(ph)), w = 26 * s;
    bar(x, a - 20 * s, b - 140 * s, a - 80 * s, b - 140 * s - 80 * s * up + 70 * s * (1 - up), w, col); bar(x, a + 20 * s, b - 140 * s, a + 80 * s, b - 140 * s - 80 * s * up + 70 * s * (1 - up), w, col);
    bar(x, a - 14 * s, b - 10 * s, a - 40 * s, b + 120 * s, w, col); bar(x, a + 14 * s, b - 10 * s, a + 40 * s, b + 120 * s, w, col);
  }

  // ---- cards: each draws its pictogram onto the stage; hue per chapter ----
  const cards = {
    hook: { hue: 'crust', draw(x, lt) { loaf(x, 540, 820, 1.2, INK, HUE.crust[3], seg(lt, .5, 1.5)); if (lt > 1.6) nope(x, 540, 820, 330, HUE.tomato[1]); } },
    date: { hue: 'tomato', draw(x, lt) { calendar(x, 540, 800, 'JANUARY', '18', HUE.tomato[0], CREAM, CREAM); text(x, '1943', 540, 1160, 150, INK); } },
    ban: { hue: 'tomato', draw(x, lt) {
      box(x, 540, 900, 600, 420, CREAM, 20); for (let i = 0; i < 6; i++) half(x, 290 + i * 100, 700, 50, i % 2 ? HUE.tomato[1] : CREAM, Math.PI); // awning
      x.fillStyle = HUE.tomato[1]; x.fillRect(240, 640, 600, 60); caps(x, 680, 1000, 110, 220, INK); loaf(x, 420, 960, .5, HUE.crust[1], CREAM, 1);
      if (lt > .6) nope(x, 420, 950, 120, HUE.tomato[0]);
    } },
    flour: { hue: 'saffron', draw(x, lt) {
      x.fillStyle = CREAM; x.beginPath(); x.moveTo(330, 560); x.lineTo(610, 560); x.lineTo(660, 1100); x.lineTo(280, 1100); x.closePath(); x.fill(); caps(x, 470, 560, 300, 60, HUE.saffron[1]);
      text(x, 'FLOUR', 470, 840, 62, INK, 'Mono', '700');
      const d = ee(seg(lt, .5, 1.2)); bar(x, 820, 620, 820, 620 + 380 * d, 44, INK); x.fillStyle = INK; x.beginPath(); x.moveTo(740, 600 + 380 * d); x.lineTo(900, 600 + 380 * d); x.lineTo(820, 700 + 380 * d); x.closePath(); x.fill();
      disc(x, 820, 520, 70, HUE.saffron[0]); text(x, '$', 820, 522, 90, CREAM);
    } },
    wax: { hue: 'basil', draw(x, lt) {
      const u = ee(seg(lt, .2, 1.4)); x.fillStyle = CREAM; x.fillRect(300, 700, 480, 40 + 420 * u); caps(x, 540, 700, 560, 110, HUE.basil[4]); disc(x, 260, 700, 55, HUE.basil[1]); disc(x, 820, 700, 55, HUE.basil[1]);
      if (lt > 1.6) { loaf(x, 540, 980, .55, HUE.crust[1], CREAM, 1); box(x, 540, 990, 260, 170, 'rgba(239,230,210,.6)', 14); }
    } },
    angry: { hue: 'tomato', draw(x, lt) {
      for (let i = 0; i < 4; i++) figure(x, 240 + i * 200, 1040, .95, INK, ee(seg(lt, i * .08, i * .08 + .3)), lt * 18 + i);
      x.fillStyle = CREAM; x.beginPath(); const zz = [[300, 560], [380, 480], [440, 560], [540, 470], [620, 560], [720, 480], [780, 560], [720, 640], [620, 610], [540, 680], [440, 620], [360, 650]]; zz.forEach(([a, b], i) => x[i ? 'lineTo' : 'moveTo'](a + Math.sin(lt * 30 + i) * 4, b)); x.closePath(); x.fill();
      text(x, '!!', 540, 570, 120, HUE.tomato[0]);
    } },
    small: { hue: 'aubergine', draw(x, lt) {
      bar(x, 540, 640, 540, 1080, 30, INK); bar(x, 400, 1080, 680, 1080, 30, INK); const tilt = .05 * Math.sin(lt * 3) * (1 - clamp(lt / 2));
      x.save(); x.translate(540, 640); x.rotate(tilt); bar(x, -300, 0, 300, 0, 26, INK); half(x, -260, 130, 110, CREAM, Math.PI); half(x, 260, 130, 110, CREAM, Math.PI);
      bar(x, -260, 0, -260, 130, 6, INK); bar(x, 260, 0, 260, 130, 6, INK); disc(x, -260, 110, 18, HUE.saffron[2]); x.restore();
    } },
    back: { hue: 'basil', draw(x, lt, t) {
      const flip = ee(seg(t, S.T.march - .2, S.T.march + .3));
      if (flip < .5) calendar(x, 540, 760, 'JANUARY', '18', HUE.tomato[0], CREAM, CREAM); else calendar(x, 540, 760, 'MARCH', '8', HUE.basil[0], CREAM, CREAM);
      if (t > S.T.sale) { loaf(x, 540, 1140, .6, HUE.crust[1], CREAM, seg(t, S.T.sale, S.T.sale + .8)); }
      x.globalAlpha = 1;
    } },
    end: { hue: 'saffron', contrast: true, draw(x, lt) { disc(x, 540, 820, 300, CREAM); loaf(x, 540, 830, .9, HUE.crust[1], CREAM, 1); } },
  };

  L.film({
    fonts: [['Inter', 'inter.ttf', { weight: '100 900' }], ['Mono', 'spacemono.ttf']],
    setup() {
      stage = L.canvas(W, H); sx = stage.getContext('2d');
      const sg = L.D.segments, T = p => L.T(p, sg.item[0] - .1), snap = v => Math.round(v / BEAT) * BEAT;
      S = {
        T: { march: T('March'), sale: T('went back') },
        scenes: [{ at: 0, c: 'hook' }, { at: T('On January'), c: 'date' }, { at: T('the United States'), c: 'ban' }, { at: T('Officials'), c: 'flour' }, { at: T('save wax'), c: 'wax' },
          { at: T('Americans'), c: 'angry' }, { at: T('And it'), c: 'small' }, { at: T('Less than'), c: 'back' }, { at: sg.cta[0], c: 'end' }].map(s => ({ ...s, at: s.at && snap(s.at) })),
      };
    },
    draw(g, t) {
      const { s, i, lt } = L.scene(t, S.scenes), card = cards[s.c];
      pattern(g, t, card.hue, !!card.contrast, s.at);
      if (!card.contrast) { g.fillStyle = HUE[card.hue][4]; g.globalAlpha = .9; g.beginPath(); g.roundRect(110, 400, 860, 900, 40); g.fill(); g.globalAlpha = 1; }
      sx.clearRect(0, 0, W, H); card.draw(sx, lt, t);
      // bands slide into register from alternating sides (8 bands, staggered), on the beat
      const n = 10, bh = H / n, dir = i % 2 ? 1 : -1;
      for (let k = 0; k < n; k++) {
        const e = ee(seg(lt, k * .03, k * .03 + .35)), off = (1 - e) * W * (k % 2 ? dir : -dir);
        g.drawImage(stage, 0, k * bh, W, bh + 1, off, k * bh, W, bh + 1);
      }
      // the light sweep, once per card
      const sw = seg(lt, .3, 1.1); if (sw > 0 && sw < 1) { const X = lerp(-300, W + 300, sw), gr = g.createLinearGradient(X - 200, 0, X + 200, 0); gr.addColorStop(0, 'rgba(255,255,255,0)'); gr.addColorStop(.5, 'rgba(255,255,255,.12)'); gr.addColorStop(1, 'rgba(255,255,255,0)'); g.fillStyle = gr; g.fillRect(0, 0, W, H); }
      // HUD: progress ticks under the card (N = number of cards)
      const N = S.scenes.length; for (let k = 0; k < N; k++) { g.fillStyle = INK; g.globalAlpha = k < i ? .35 : k === i ? 1 : .15; g.fillRect(180 + k * 80, k === i ? 1250 : 1262, 56, k === i ? 22 : 10); } g.globalAlpha = 1;
    },
  });
})();
