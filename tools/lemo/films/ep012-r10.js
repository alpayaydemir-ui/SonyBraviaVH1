// ep012-r10 "Did Stegosaurus have two brains?" — Lemo 16 Chalkboard (clip mode: footage only; the
// Shorts pipeline adds headline, captions, watermark and end card).
// A freshly wiped deep-green slate in a wooden frame with a chalk tray; chalk writes itself stroke
// by stroke (no hand, no stick, no eraser seen). White chalk for every structure, one orange chalk
// only for the part the lesson tracks (the hip swelling of the spinal canal), and a pale yellow
// chalk for a second hand: the early scientists' "second brain" theory, which white then crosses out.
(() => {
  const { W, H, TAU, clamp, lerp, seg, eo, eio } = L;
  const SLATE = '#1F3A2E', WHITE = 'rgba(240,240,232,.9)', ORANGE = 'rgba(240,150,70,.95)', YELLOW = 'rgba(240,228,140,.9)';
  const BX0 = 40, BY0 = 300, BX1 = 1040, BY1 = 1330;
  let board, grain, layer, lx, S;

  function makeBoard() {
    board = L.canvas(W, H); const x = board.getContext('2d'), r = L.rng(5);
    x.fillStyle = '#E9E2D2'; x.fillRect(0, 0, W, H);                                       // wall
    x.fillStyle = '#6B4A2E'; x.fillRect(BX0 - 26, BY0 - 26, BX1 - BX0 + 52, BY1 - BY0 + 52); // frame
    x.fillStyle = '#7C583A'; x.fillRect(BX0 - 26, BY0 - 26, BX1 - BX0 + 52, 10);
    x.fillStyle = SLATE; x.fillRect(BX0, BY0, BX1 - BX0, BY1 - BY0);
    for (let i = 0; i < 40; i++) { const gx = r() * W, gy = BY0 + r() * (BY1 - BY0), gr = x.createRadialGradient(gx, gy, 0, gx, gy, 120 + r() * 200); gr.addColorStop(0, `rgba(${r() < .5 ? '40,70,56' : '22,44,34'},.35)`); gr.addColorStop(1, 'rgba(0,0,0,0)'); x.fillStyle = gr; x.fillRect(BX0, BY0, BX1 - BX0, BY1 - BY0); }
    for (let i = 0; i < 30000; i++) { x.fillStyle = `rgba(200,220,210,${r() * .035})`; x.fillRect(BX0 + r() * (BX1 - BX0), BY0 + r() * (BY1 - BY0), 1.5, 1.5); }
    x.fillStyle = '#5A3D25'; x.fillRect(BX0 - 40, BY1 + 26, BX1 - BX0 + 80, 26);                  // tray
    for (const [cx, c] of [[200, '#F3F1E8'], [250, '#F2A35A'], [310, '#EFE48F']]) { x.fillStyle = c; x.fillRect(cx, BY1 + 14, 44, 13); }
    grain = L.canvas(64, 64); const gx2 = grain.getContext('2d'); for (let i = 0; i < 900; i++) { gx2.fillStyle = 'rgba(0,0,0,1)'; gx2.fillRect(r() * 64, r() * 64, 1 + r() * 1.5, 1 + r()); }
  }
  // chalk: a slightly wobbly line of overlapping strokes, revealed by arc length, then grain knocked out
  function chalk(g, pts, p, col = WHITE, w = 6, seed = 1) {
    if (p <= 0 || pts.length < 2) return; const r = L.rng(seed), lens = pts.slice(1).map((b, i) => Math.hypot(b[0] - pts[i][0], b[1] - pts[i][1]));
    let d = lens.reduce((a, b) => a + b, 0) * clamp(p);
    for (const pass of [0, 1]) {
      g.strokeStyle = col; g.globalAlpha = pass ? .45 : .85; g.lineWidth = pass ? w * .55 : w; g.lineCap = 'round'; g.lineJoin = 'round'; g.beginPath(); g.moveTo(pts[0][0] + (pass ? 1.5 : 0), pts[0][1]);
      let dd = d; for (let i = 0; i < lens.length && dd > 0; i++) { const f = Math.min(1, dd / lens[i]); dd -= lens[i]; g.lineTo(lerp(pts[i][0], pts[i + 1][0], f) + (r() - .5) * 1.2 + (pass ? 1.5 : 0), lerp(pts[i][1], pts[i + 1][1], f) + (r() - .5) * 1.2); }
      g.stroke();
    }
    g.globalAlpha = 1;
  }
  function knock(g) { g.save(); g.globalCompositeOperation = 'destination-out'; g.globalAlpha = .35; g.fillStyle = g.createPattern(grain, 'repeat'); g.fillRect(BX0, BY0, BX1 - BX0, BY1 - BY0); g.restore(); }
  function write(g, s, x, y, size, p, col = WHITE, align = 'left') { // handwriting, revealed left to right
    if (p <= 0) return; L.font(g, size, 'Hand'); g.textAlign = align; g.textBaseline = 'alphabetic'; const w = g.measureText(s).width, x0 = align === 'center' ? x - w / 2 : x;
    g.save(); g.beginPath(); g.rect(x0 - 6, y - size, (w + 12) * clamp(p), size * 1.4); g.clip(); g.fillStyle = col; g.fillText(s, x, y); g.globalAlpha = .4; g.fillText(s, x + 1.5, y + .5); g.restore(); g.globalAlpha = 1;
  }
  const smooth = (pts, n = 6) => { const o = []; for (let i = 0; i < pts.length - 1; i++) for (let k = 0; k < n; k++) { const f = k / n, p0 = pts[Math.max(0, i - 1)], p1 = pts[i], p2 = pts[i + 1], p3 = pts[Math.min(pts.length - 1, i + 2)]; const f2 = f * f, f3 = f2 * f; o.push([0, 1].map(j => .5 * (2 * p1[j] + (-p0[j] + p2[j]) * f + (2 * p0[j] - 5 * p1[j] + 4 * p2[j] - p3[j]) * f2 + (-p0[j] + 3 * p1[j] - 3 * p2[j] + p3[j]) * f3))); } o.push(pts[pts.length - 1]); return o; };
  // the Stegosaurus, side view facing right, around (cx, cy)
  function steg(cx, cy, s) {
    const P = pts => pts.map(([u, v]) => [cx + u * s, cy + v * s]);
    const back = [[-420, -20], [-300, -70], [-160, -170], [-60, -205], [60, -170], [160, -110], [240, -55], [300, -42], [350, -12]];
    const body = smooth([...back, [330, 8], [250, 12], [140, 40], [-80, 62], [-220, 22], [-310, 2], [-420, -20]]);
    const legs = [smooth([[-170, 40], [-185, 120], [-175, 200], [-120, 200], [-115, 120], [-100, 50]], 4), smooth([[90, 40], [95, 120], [92, 200], [140, 200], [140, 120], [150, 40]], 4)];
    const plates = []; for (let i = 0; i < 9; i++) { const f = i / 8, x = lerp(-300, 180, f), k = Math.sin(f * Math.PI), yb = interp(back, x), h = 40 + 70 * k, w2 = 20 + 18 * k; plates.push(P([[x - w2, yb + 6], [x - 4, yb - h], [x + w2, yb + 6]])); }
    const spikes = [[-390, -34, -440, -100], [-360, -44, -390, -120], [-395, -10, -460, -40], [-365, -20, -420, -70]].map(([a, b, c, d]) => P([[a, b], [c, d]]));
    return { body: P(body), legs: legs.map(P), plates, spikes, eye: P([[318, -28]])[0], brain: P([[300, -30]])[0], hip: P([[-150, -120]])[0], cord: P(smooth([[300, -30], [200, -70], [60, -140], [-60, -160], [-150, -120], [-280, -60], [-400, -20]], 5)), s };
  }
  function interp(pts, x) { for (let i = 0; i < pts.length - 1; i++) if (x >= pts[i][0] && x <= pts[i + 1][0]) return lerp(pts[i][1], pts[i + 1][1], (x - pts[i][0]) / (pts[i + 1][0] - pts[i][0])); return pts[0][1]; }
  function drawSteg(g, d, p) {
    chalk(g, d.body, seg(p, 0, .4), WHITE, 6, 1); d.legs.forEach((l, i) => chalk(g, l, seg(p, .35 + i * .08, .5 + i * .08), WHITE, 6, 2 + i));
    d.plates.forEach((pl, i) => chalk(g, pl, seg(p, .5 + i * .04, .62 + i * .04), WHITE, 5, 10 + i)); d.spikes.forEach((sp, i) => chalk(g, sp, seg(p, .85 + i * .03, .92 + i * .03), WHITE, 5, 30 + i));
    if (p > .95) { g.fillStyle = WHITE; g.beginPath(); g.arc(d.eye[0], d.eye[1], 4, 0, TAU); g.fill(); }
  }
  const circ = (x, y, r, n = 40) => Array.from({ length: n + 1 }, (_, i) => [x + Math.cos(i / n * TAU - 1) * r * (1 + .04 * Math.sin(i)), y + Math.sin(i / n * TAU - 1) * r]);

  L.film({
    fonts: [['Hand', 'patrick.ttf']],
    setup() {
      makeBoard(); layer = L.canvas(W, H); lx = layer.getContext('2d');
      const sg = L.D.segments, T = p => L.T(p, sg.item[0] - .1);
      S = { T: { st: T('Stegosaurus weighed'), tons: T("That's two"), but: T('But the'), tiny: T('tiny'), so: T('So when'), swell: T('swelling'), hips: T('near the'), maybe: T('Maybe'), nhm: T('According'), didnt: T("didn't"), bundle: T('There may'), not: T('But not'), cta: sg.cta[0] } };
      S.d = steg(560, 900, 1);
    },
    draw(g, t) {
      const T = S.T, d = S.d, out = g; out.drawImage(board, 0, 0);
      g = lx; g.setTransform(1, 0, 0, 1, 0, 0); g.globalAlpha = 1; g.globalCompositeOperation = 'source-over'; g.clearRect(0, 0, W, H);
      g.save(); g.beginPath(); g.rect(BX0, BY0, BX1 - BX0, BY1 - BY0); g.clip();
      if (t < T.st) { write(g, 'Two brains?', 540, 820, 150, seg(t, .2, 2), WHITE, 'center'); }
      else {
        drawSteg(g, d, seg(t, T.st, T.st + 3));
        write(g, '≈ 2,000 kg', 110, 430, 80, seg(t, T.st + 1.2, T.st + 2.4));
        write(g, '= 2 tonnes', 120, 510, 56, seg(t, T.tons + .3, T.tons + 1.3));
        if (t > T.but) { chalk(g, circ(d.brain[0], d.brain[1], 22), seg(t, T.but + .5, T.but + 1.3), WHITE, 4, 50); g.fillStyle = WHITE; g.beginPath(); g.arc(d.brain[0], d.brain[1], 6, 0, TAU); g.fill();
          chalk(g, [[d.brain[0] + 20, d.brain[1] - 24], [d.brain[0] + 60, d.brain[1] - 140]], seg(t, T.tiny - .2, T.tiny + .3), WHITE, 4, 51); write(g, 'tiny brain', d.brain[0] - 90, d.brain[1] - 160, 56, seg(t, T.tiny, T.tiny + .8)); }
        if (t > T.so) {
          // the spinal canal (white), and the swelling at the hips in the accent chalk
          chalk(g, d.cord, seg(t, T.so + .2, T.swell + .4), 'rgba(240,240,232,.55)', 3, 60);
          if (t > T.swell) { const k = eo(seg(t, T.swell, T.swell + .8)); g.fillStyle = ORANGE; g.globalAlpha = .8; g.beginPath(); g.ellipse(d.hip[0], d.hip[1], 34 * k, 22 * k, -.3, 0, TAU); g.fill(); g.globalAlpha = 1; chalk(g, circ(d.hip[0], d.hip[1], 46), seg(t, T.hips, T.hips + .8), ORANGE, 4, 61); }
          if (t > T.hips) write(g, 'swelling at the hips', 110, 1220, 56, seg(t, T.hips + .3, T.hips + 1.4), ORANGE);
        }
        if (t > T.maybe) { // the second hand: the old theory, in pale yellow chalk
          write(g, '2nd brain?', 110, 640, 80, seg(t, T.maybe + .4, T.maybe + 1.6), YELLOW);
          chalk(g, smooth([[260, 660], [330, 720], [d.hip[0] - 50, d.hip[1] - 20]], 6), seg(t, T.maybe + 1.4, T.maybe + 2.2), YELLOW, 5, 70);
        }
        if (t > T.didnt) { chalk(g, [[100, 600], [430, 660]], seg(t, T.didnt, T.didnt + .4), WHITE, 8, 80); chalk(g, [[100, 660], [430, 590]], seg(t, T.didnt + .3, T.didnt + .7), WHITE, 8, 81); write(g, 'NHM: no', 600, 430, 64, seg(t, T.nhm + .8, T.nhm + 1.8)); }
        if (t > T.bundle) write(g, 'maybe a bundle of nerves', 110, 1290, 46, seg(t, T.bundle + .4, T.bundle + 1.8));
        if (t > T.not) { chalk(g, [[640, 560], [670, 600], [740, 500]], seg(t, T.not + .4, T.not + 1), WHITE, 7, 90); write(g, 'not a 2nd brain', 600, 530, 56, seg(t, T.not + .6, T.not + 1.8)); }
      }
      g.restore(); knock(g); out.drawImage(layer, 0, 0);
    },
  });
})();
