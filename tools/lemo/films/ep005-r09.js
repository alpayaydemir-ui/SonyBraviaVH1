// ep005-r09 "Identical twins don't share fingerprints" — Lemo 50 Pen Plotter (clip mode: footage only;
// the Shorts pipeline adds headline, captions, watermark and end card).
// A flatbed plotter seen from above draws each sheet in plotting order: every mark is a stroke laid
// under the nib (the gantry and carriage follow the pen), tone is line, few inks with one job each
// (black frame/text, sepia ridges, grey grid), and a red accent only for the finding: the ridge
// details (minutiae) where twin prints differ.
(() => {
  const { W, H, TAU, clamp, lerp, seg, eo, eio } = L;
  const PAPER = '#F1ECDF', BLACK = '#16161C', SEPIA = '#763C1A', GREY = 'rgba(104,102,98,.7)', RED = '#CC221A', DESK = '#17140F';
  const SX0 = 70, SY0 = 330, SX1 = 1010, SY1 = 1300;
  let S, cache = {};

  // ---- stroke sets ----
  const circle = (cx, cy, r, n = 64, a0 = -Math.PI / 2) => Array.from({ length: n + 1 }, (_, i) => [cx + Math.cos(a0 + i / n * TAU) * r, cy + Math.sin(a0 + i / n * TAU) * r]);
  const arc = (cx, cy, r, a, b, n = 24) => Array.from({ length: n + 1 }, (_, i) => [cx + Math.cos(lerp(a, b, i / n)) * r, cy + Math.sin(lerp(a, b, i / n)) * r]);
  // a fingerprint: ridges of a whorl/loop flowing around a core, clipped to the finger pad; minutiae
  // are breaks and forks seeded per finger, so twin prints share the pattern but not the details
  function print(cx, cy, s, seed, col = SEPIA) {
    const out = [], r = L.rng(seed), breaks = [];
    for (let i = 0; i < 9; i++) breaks.push([r() * TAU, 3 + Math.floor(r() * 13), .18 + r() * .2]);
    for (let k = 1; k <= 16; k++) {
      let cur = []; const R = k * 9.5 * s;
      for (let i = 0; i <= 90; i++) {
        const th = -Math.PI / 2 + i / 90 * TAU, rr = R * (1 + .32 * Math.sin(th + .6) * (k / 16)) * (1 + .03 * Math.sin(th * 3 + k));
        let x = cx + Math.cos(th) * rr * .8, y = cy + Math.sin(th) * rr * (1.05 + .25 * (k / 16)) + (k > 10 ? (k - 10) * 4 * s : 0);
        const inPad = ((x - cx) / (120 * s)) ** 2 + ((y - cy - 10 * s) / (165 * s)) ** 2 < 1;
        const br = breaks.some(([a, kk, w]) => kk === k && Math.abs(((th - a + 3 * Math.PI) % TAU) - Math.PI) < w * .5);
        if (inPad && !br) cur.push([x, y]); else { if (cur.length > 1) out.push({ pts: cur, col }); cur = []; }
      }
      if (cur.length > 1) out.push({ pts: cur, col });
    }
    out.unshift({ pts: Array.from({ length: 73 }, (_, i) => [cx + Math.cos(i / 72 * TAU) * 120 * s, cy + 10 * s + Math.sin(i / 72 * TAU) * 165 * s]), col: GREY });
    // the minutiae for the red circles (ridge endings at the breaks)
    const min = breaks.slice(0, 3).map(([a, k]) => { const R = k * 9.5 * s; return [cx + Math.cos(a) * R * .8, cy + Math.sin(a) * R * 1.1]; });
    return { strokes: out, min };
  }
  // single-line lettering: letters revealed under the pen, traced twice for weight
  function lettering(g, s, x, y, size, p, col = BLACK, align = 'left') {
    if (p <= 0) return null; L.font(g, size, 'Jost', '300'); g.textAlign = align; g.textBaseline = 'alphabetic';
    const w = g.measureText(s).width, x0 = align === 'center' ? x - w / 2 : x;
    g.save(); g.beginPath(); g.rect(x0 - 4, y - size, (w + 8) * clamp(p), size * 1.3); g.clip();
    g.fillStyle = col; g.fillText(s, x, y); g.fillText(s, x + .8, y + .5); g.restore();
    return p < 1 ? [x0 + w * p, y - size * .35 * (1 + Math.sin(p * 60)) * .5] : null;
  }
  function plot(g, strokes, p, key) { // draw strokes in order up to fraction p of the total path; returns the pen head
    if (!cache[key]) { let tot = 0; const lens = strokes.map(s => { let l = 0; for (let i = 1; i < s.pts.length; i++) l += Math.hypot(s.pts[i][0] - s.pts[i - 1][0], s.pts[i][1] - s.pts[i - 1][1]); tot += l; return l; }); cache[key] = { lens, tot }; }
    const { lens, tot } = cache[key]; let d = tot * clamp(p), head = null;
    for (let k = 0; k < strokes.length && d > 0; k++) {
      const s = strokes[k], P = s.pts; g.strokeStyle = s.col; g.lineWidth = s.w || 2.2; g.lineCap = 'round'; g.lineJoin = 'round'; g.beginPath(); g.moveTo(...P[0]);
      for (let i = 1; i < P.length; i++) {
        const l = Math.hypot(P[i][0] - P[i - 1][0], P[i][1] - P[i - 1][1]);
        if (d >= l) { g.lineTo(...P[i]); d -= l; head = [P[i][0], P[i][1], s.col]; }
        else { const f = d / l, hx = lerp(P[i - 1][0], P[i][0], f), hy = lerp(P[i - 1][1], P[i][1], f); g.lineTo(hx, hy); d = 0; head = [hx, hy, s.col]; break; }
      }
      g.stroke();
    }
    return p < 1 ? head : null;
  }
  // ---- the machine: gantry across the sheet at the pen's y, carriage at its x, pen rack at the left ----
  function machine(g, head) {
    const [px, py, col] = head;
    g.fillStyle = 'rgba(0,0,0,.25)'; g.fillRect(30, py - 22 + 14, W - 60, 44);              // shadow
    g.fillStyle = '#2B2B30'; g.fillRect(30, py - 22, W - 60, 44); g.fillStyle = '#3A3A41'; g.fillRect(30, py - 22, W - 60, 10);
    g.fillStyle = '#4A4A52'; g.fillRect(px - 46, py - 40, 92, 80); g.fillStyle = '#5A5A63'; g.fillRect(px - 46, py - 40, 92, 14);
    g.fillStyle = col; g.beginPath(); g.arc(px, py, 15, 0, TAU); g.fill(); g.fillStyle = '#ddd'; g.beginPath(); g.arc(px, py, 4, 0, TAU); g.fill();
    // rails and rack (fixed)
    g.fillStyle = '#26262B'; g.fillRect(14, 300, 16, 1030); g.fillRect(W - 30, 300, 16, 1030);
  }
  function sheet(g) {
    g.fillStyle = DESK; g.fillRect(0, 0, W, H);
    const lamp = g.createRadialGradient(540, 700, 100, 540, 800, 900); lamp.addColorStop(0, 'rgba(255,210,150,.10)'); lamp.addColorStop(1, 'rgba(0,0,0,0)');
    g.fillStyle = PAPER; g.fillRect(SX0, SY0, SX1 - SX0, SY1 - SY0); g.fillStyle = lamp; g.fillRect(0, 0, W, H);
    g.fillStyle = 'rgba(230,220,190,.8)'; for (const [x, y] of [[SX0 - 10, SY0 - 10], [SX1 - 50, SY0 - 10], [SX0 - 10, SY1 - 20], [SX1 - 50, SY1 - 20]]) g.fillRect(x, y, 60, 28); // tape
    g.strokeStyle = BLACK; g.lineWidth = 2; g.strokeRect(SX0 + 30, SY0 + 30, SX1 - SX0 - 60, SY1 - SY0 - 60);
  }

  L.film({
    fonts: [['Jost', 'jost.ttf', { weight: '100 900' }]],
    setup() {
      const sg = L.D.segments, T = p => L.T(p, sg.item[0] - .1);
      S = { T: { id: T('Identical twins come'), dna: T('so they'), face: T('Same face'), but: T('But not'), res: T('Researchers'), img: T('collecting'), sim: T("The twins'"), sys: T('But a modern'), apart: T('tell the twins'), yours: T('Your fingerprints'), cta: sg.cta[0] } };
      S.A = print(310, 820, 1.25, 11); S.B = print(770, 820, 1.25, 29); S.big = print(540, 840, 1.6, 11);
      const helix = []; for (const ph of [0, Math.PI]) helix.push({ pts: Array.from({ length: 80 }, (_, i) => [540 + Math.sin(i / 79 * 4 * Math.PI + ph) * 60, 560 + i * 7]), col: SEPIA });
      for (let i = 0; i < 16; i++) { const y = 570 + i * 34, a = (y - 560) / 7 / 79 * 4 * Math.PI; helix.push({ pts: [[540 + Math.sin(a) * 60, y], [540 - Math.sin(a) * 60, y]], col: GREY, w: 1.4 }); }
      S.egg = [{ pts: circle(540, 820, 150), col: BLACK }]; S.split = [{ pts: circle(400, 820, 110), col: BLACK }, { pts: circle(680, 820, 110), col: BLACK }];
      S.helix = helix;
      const face = cx => [{ pts: circle(cx, 800, 150), col: BLACK }, { pts: circle(cx - 50, 770, 12, 20), col: BLACK }, { pts: circle(cx + 50, 770, 12, 20), col: BLACK }, { pts: arc(cx, 820, 70, .35, Math.PI - .35), col: BLACK }];
      S.faces = [...face(320), ...face(760)];
      const ticks = []; for (let i = 0; i < 83; i++) { const x = 150 + (i % 14) * 56, y = 860 + Math.floor(i / 14) * 50; ticks.push({ pts: [[x, y], [x, y + 30]], col: SEPIA }, { pts: [[x + 12, y], [x + 12, y + 30]], col: SEPIA }); }
      S.ticks = ticks;
    },
    draw(g, t) {
      const T = S.T; sheet(g); let head = null;
      const ph = (a, b) => seg(t, a, b);
      if (t < T.id) { head = plot(g, S.A.strokes, ph(.2, 2.8), 'A0'); }
      else if (t < T.face) {
        if (t < T.dna) head = plot(g, S.egg, ph(T.id, T.id + 1.5), 'egg');
        else { head = plot(g, S.split, ph(T.dna - .2, T.dna + 1), 'split'); const h2 = plot(g, S.helix, ph(T.dna + 1, T.face), 'helix'); head = h2 || head; const l = lettering(g, 'SAME DNA', 540, 1170, 64, ph(T.dna + 1.8, T.face), BLACK, 'center'); head = l ? [...l, BLACK] : head; }
        if (t >= T.dna) { g.globalAlpha = 1; }
      } else if (t < T.but) { head = plot(g, S.faces, ph(T.face, T.face + 2.4), 'faces'); }
      else if (t < T.res) {
        const h1 = plot(g, S.A.strokes, ph(T.but - .2, T.but + 1.1), 'A1'), h2 = plot(g, S.B.strokes, ph(T.but + .6, T.but + 1.9), 'B1'); head = h2 || h1;
        const l = lettering(g, '≠', 540, 860, 120, ph(T.but + 1.6, T.but + 2), RED, 'center'); head = l ? [...l, RED] : head;
      } else if (t < T.sim) {
        let l = lettering(g, '83', 150, 700, 230, ph(T.res + .4, T.res + 1.2)); head = l ? [...l, BLACK] : null;
        const l2 = lettering(g, 'PAIRS OF IDENTICAL TWINS', 160, 780, 40, ph(T.res + 1, T.res + 1.8)); head = l2 ? [...l2, BLACK] : head;
        const h3 = plot(g, S.ticks, ph(T.res + 1.6, T.img + .4), 'ticks'); head = h3 || head;
        const l3 = lettering(g, '≈ 4,000 FINGERPRINT IMAGES', 160, 1225, 44, ph(T.img + .2, T.img + 1.4), SEPIA); head = l3 ? [...l3, SEPIA] : head;
      } else if (t < T.yours) {
        plot(g, S.A.strokes, 1, 'A2'); plot(g, S.B.strokes, 1, 'B2');
        if (t > T.sys) { // the finding: red circles round the minutiae where they differ
          const all = [...S.A.min, ...S.B.min]; let h = null;
          all.forEach(([x, y], i) => { const q = ph(T.sys + .3 + i * .35, T.sys + .6 + i * .35); if (q > 0) { const r = plot(g, [{ pts: circle(x, y, 26, 30), col: RED, w: 3 }], q, 'm' + i); h = r || h; } });
          head = h;
          const l = lettering(g, 'TOLD APART', 540, 1200, 64, ph(T.apart, T.apart + 1), RED, 'center'); head = l ? [...l, RED] : head;
        } else { const l = lettering(g, 'VERY SIMILAR', 540, 1200, 56, ph(T.sim + .3, T.sim + 1.3), BLACK, 'center'); head = l ? [...l, BLACK] : null; }
      } else {
        head = plot(g, S.big.strokes, ph(T.yours - .2, T.yours + 2.6), 'big');
        const l = lettering(g, 'YOURS ALONE', 540, 1210, 72, ph(T.yours + 2.4, T.yours + 3.4), RED, 'center'); head = l ? [...l, RED] : head;
      }
      if (!head) head = [940, 1288, BLACK]; // parked between plots
      machine(g, head);
    },
  });
})();
