// ep006-r02 "The wood frog freezes solid" — Lemo 10 Watercolor Field Journal (clip mode: footage
// only; the Shorts pipeline adds the headline, captions, watermark and end card).
// One warm cotton sheet; everything is translucent brush strokes with dry-brush bristle tracks that
// break into flying white; things paint themselves in, structure before detail; paper-coloured mist
// erases; a few hand notes with pen leaders. Accent: vermilion for the heart, the one key organ.
(() => {
  const { W, H, TAU, clamp, lerp, seg, eo, eio } = L;
  const PAPER = '#F5EEDF', INK = '#3B2A20', INK2 = '#7A5A42', ICE = '#9FB4C4', ICE2 = '#6F8BA0', VERM = '#C8442A', AMBER = '#D49A3A',
    FROG = '#A77B4F', FROG2 = '#8E6640', BELLY = '#E2C99A', LEAF = ['#B5824A', '#8C5A33', '#C9A15F', '#9C6B3E'], GREEN = ['#8EA860', '#6E8E48', '#A9BE78'];
  let paper, S;

  function makePaper() {
    paper = L.canvas(W, H); const x = paper.getContext('2d'), r = L.rng(6);
    x.fillStyle = PAPER; x.fillRect(0, 0, W, H);
    for (let i = 0; i < 3000; i++) { x.strokeStyle = `rgba(150,120,80,${.03 + r() * .04})`; x.lineWidth = .8; x.beginPath(); const a = r() * W, b = r() * H, l = 4 + r() * 14, an = r() * TAU; x.moveTo(a, b); x.lineTo(a + Math.cos(an) * l, b + Math.sin(an) * l); x.stroke(); }
    for (let i = 0; i < 20000; i++) { x.fillStyle = `rgba(${r() < .5 ? '120,95,60' : '255,255,250'},${r() * .06})`; x.fillRect(r() * W, r() * H, 2, 2); }
  }
  // one brush stroke: a tapered ribbon at partial opacity plus bristle tracks that break up (flying white)
  function brush(g, pts, w, col, a = .5, p = 1, seed = 1) {
    if (p <= 0 || pts.length < 2) return;
    const r = L.rng(seed), n = 18, P = [];
    // resample along a Catmull-Rom-ish polyline
    for (let i = 0; i <= n; i++) { const f = i / n * (pts.length - 1), k = Math.min(pts.length - 2, Math.floor(f)), u = f - k; P.push([lerp(pts[k][0], pts[k + 1][0], u), lerp(pts[k][1], pts[k + 1][1], u)]); }
    const m = Math.max(2, Math.ceil((n + 1) * clamp(p))), Q = P.slice(0, m), L1 = [], L2 = [];
    Q.forEach((q, i) => {
      const b = Q[Math.min(Q.length - 1, i + 1)], c = Q[Math.max(0, i - 1)], dx = b[0] - c[0], dy = b[1] - c[1], d = Math.hypot(dx, dy) || 1;
      const ww = w * (.1 + .9 * Math.sin(Math.min(1, i / n) * Math.PI) ** .55) * (.85 + .3 * L.noise(i * .4, seed));
      L1.push([q[0] - dy / d * ww / 2, q[1] + dx / d * ww / 2]); L2.push([q[0] + dy / d * ww / 2, q[1] - dx / d * ww / 2]);
    });
    g.globalAlpha = a; g.fillStyle = col; g.beginPath(); [...L1, ...L2.reverse()].forEach(([x, y], i) => i ? g.lineTo(x, y) : g.moveTo(x, y)); g.closePath(); g.fill();
    // bristle tracks
    g.strokeStyle = col; g.lineWidth = Math.max(1, w * .05); g.globalAlpha = a * .8; g.setLineDash([6 + r() * 20, 3 + r() * 9]);
    for (let k = 0; k < 3; k++) { const o = (r() - .5) * w * .8; g.beginPath(); Q.forEach((q, i) => { const b = Q[Math.min(Q.length - 1, i + 1)], c = Q[Math.max(0, i - 1)], dx = b[0] - c[0], dy = b[1] - c[1], d = Math.hypot(dx, dy) || 1; const x = q[0] - dy / d * o, y = q[1] + dx / d * o; i ? g.lineTo(x, y) : g.moveTo(x, y); }); g.stroke(); }
    g.setLineDash([]); g.globalAlpha = 1;
  }
  // a wash: parallel overlapping strokes filling an ellipse, laid one after another
  function wash(g, cx, cy, rx, ry, col, a, p, seed, rows = 5, tilt = 0) {
    if (p <= 0) return; const r = L.rng(seed);
    for (let i = 0; i < rows; i++) {
      const v = -1 + (i + .5) / rows * 2, hw = rx * Math.sqrt(Math.max(0, 1 - v * v)) * (.9 + r() * .2), y = cy + v * ry * .95;
      const x0 = cx - hw, x1 = cx + hw, sl = tilt * (y - cy);
      brush(g, [[x0 + sl, y + (r() - .5) * 6], [cx + sl, y + (r() - .5) * 8], [x1 + sl, y + (r() - .5) * 6]], ry * 2 / rows * 1.6, col, a, seg(p, i / rows * .8, i / rows * .8 + .35), seed * 31 + i);
    }
  }
  function note(g, s, x, y, tx, ty, p, size = 54) {
    if (p <= 0) return;
    L.font(g, size, 'Caveat', '600'); g.textAlign = 'left'; g.textBaseline = 'alphabetic';
    const w = g.measureText(s).width, x0 = x, lx = tx < x + w / 2 ? x + 20 : x + w - 20, ly = ty > y ? y + 16 : y - size * .9;
    brush(g, [[lx, ly], [lerp(lx, tx, .5), lerp(ly, ty, .5) + 10], [tx, ty]], 3, INK, .8, seg(p, 0, .5), 77);
    L.font(g, size, 'Caveat', '600');
    g.save(); g.beginPath(); g.rect(x0 - 6, y - size, (w + 12) * clamp(seg(p, .3, 1)), size * 1.6); g.clip();
    g.lineWidth = 9; g.strokeStyle = PAPER; g.lineJoin = 'round'; g.strokeText(s, x0, y);
    g.fillStyle = INK; g.globalAlpha = .9; g.fillText(s, x0, y); g.globalAlpha = .4; g.fillText(s, x0 + .8, y + .6); g.globalAlpha = 1; g.restore();
  }

  // the frog, facing right; local units ~ s px; o: {p, frozen 0..1, see 0..1 (translucent organs), heart, glucose}
  function frog(g, cx, cy, s, o) {
    const p = o.p ?? 1, X = (u, v) => [cx + u * s, cy + v * s];
    // silhouette (crouched, side view): strokes are laid inside it, so the form reads without a line
    const sil = [[1.75, -.12], [1.55, -.42], [1.3, -.6], [1.12, -.66], [.95, -.6], [.4, -.62], [-.3, -.56], [-.9, -.45], [-1.3, -.12], [-1.2, .3], [-.6, .5], [.3, .52], [1, .38], [1.4, .2], [1.72, .04]];
    const thigh = [[-1.25, -.05], [-.5, .05], [-.2, .45], [-.55, .66], [-1.2, .55]];
    const clip = (pts, f) => { g.save(); g.beginPath(); pts.forEach(([u, v], i) => { const j = (L.noise(i * 1.7, 3) - .5) * .05; g[i ? 'lineTo' : 'moveTo'](...X(u + j, v + j)); }); g.closePath(); g.clip(); f(); g.restore(); };
    const r = L.rng(9);
    clip(sil, () => {
      for (let i = 0; i < 7; i++) { const v = -.6 + i * .19; brush(g, [X(-1.4, v + .05), X(.2, v - .03), X(1.8, v + .04)], .3 * s, i > 4 ? BELLY : FROG, .42, seg(p, i * .06, i * .06 + .3), 3 + i); }
      for (let i = 0; i < 3; i++) brush(g, [X(-1.2, -.5 + i * .12), X(1.4, -.55 + i * .1)], .16 * s, FROG2, .3, seg(p, .35 + i * .05, .6 + i * .05), 13 + i);
      brush(g, [X(.85, -.34), X(1.25, -.3), X(1.8, -.16)], .17 * s, INK, .65, seg(p, .6, .8), 8); // the dark mask
      for (let i = 0; i < 8; i++) { const u = -1 + r() * 1.8, v = -.5 + r() * .45; brush(g, [X(u, v), X(u + .16, v + .02)], .1 * s, '#6E4C30', .5, seg(p, .7 + i * .03, .8 + i * .03), 20 + i); }
    });
    clip(thigh, () => { for (let i = 0; i < 4; i++) brush(g, [X(-1.3, -.05 + i * .2), X(-.2, .1 + i * .18)], .26 * s, FROG2, .45, seg(p, .35 + i * .05, .6 + i * .05), 30 + i); });
    brush(g, [X(-.4, .6), X(.3, .74), X(.85, .76)], .14 * s, FROG2, .6, seg(p, .5, .7), 6);   // shin and foot
    brush(g, [X(1.02, .3), X(1.06, .72), X(1.36, .78)], .13 * s, FROG2, .6, seg(p, .55, .75), 7); // foreleg
    brush(g, [X(1.2, .1), X(1.7, .02)], .025 * s, INK, .7, seg(p, .75, .85), 9);                      // mouth
    if (p > .85) { const [ex, ey] = X(1.17, -.47); g.globalAlpha = .85; g.fillStyle = '#C9A04A'; g.beginPath(); g.arc(ex, ey, .1 * s, 0, TAU); g.fill(); g.fillStyle = INK; g.beginPath(); g.arc(ex + .01 * s, ey, .06 * s, 0, TAU); g.fill(); g.globalAlpha = 1; }
    // inside: the organs show through when "see" is up
    const see = o.see || 0;
    if (see > 0) {
      wash(g, ...X(1.15, -.32), .2 * s, .14 * s, '#D9A0A0', .45 * see, 1, 41, 2);
      const beat = o.heart ?? 1, hb = 1 + .12 * beat * Math.max(0, Math.sin(S.t * 7)) ** 8;
      wash(g, ...X(.55, .1), .16 * s * hb, .15 * s * hb, VERM, .7 * see, 1, 42, 3);
      wash(g, ...X(.15, .22), .32 * s, .16 * s, AMBER, .55 * see * (o.liver || 0), 1, 43, 3);
      const gl = o.glucose || 0; if (gl > 0) { const r2 = L.rng(50); for (let i = 0; i < 46; i++) { const a = r2() * TAU, d = Math.sqrt(r2()) * gl, u = .15 + Math.cos(a) * 1.15 * d, v = .2 + Math.sin(a) * .55 * d; if ((u / 1.3) ** 2 + (v / .72) ** 2 > 1 && !(((u - 1.2) / .6) ** 2 + ((v + .25) / .42) ** 2 < 1)) continue; brush(g, [X(u, v), X(u + .05, v + .02)], .08 * s, AMBER, .75, 1, 60 + i); } }
    }
    // ice: blue-grey washes creeping over, then frost crystals as unpainted paper with blue edges
    const fz = o.frozen || 0;
    if (fz > 0) {
      wash(g, ...X(.15, -.05), 1.75 * s, .95 * s, ICE, .42, fz, 11, 7, .1);
      if (fz > .5) { const r3 = L.rng(12); for (let i = 0; i < 14; i++) { const u = -1.2 + r3() * 2.8, v = -.7 + r3() * 1.4, q = seg(fz, .5 + i * .03, .7 + i * .03); for (let k = 0; k < 3; k++) { const a = k * Math.PI / 3; brush(g, [X(u - Math.cos(a) * .09, v - Math.sin(a) * .09), X(u + Math.cos(a) * .09, v + Math.sin(a) * .09)], .025 * s, ICE2, .8, q, 90 + i * 3 + k); } } }
    }
  }
  function litter(g, y0, p, seed = 1, cols = LEAF) { // the leaf layer, a band of dabs
    const r = L.rng(seed);
    for (let i = 0; i < 70; i++) { const x = 40 + r() * (W - 80), y = y0 + r() * 160, a = r() * TAU, l = 40 + r() * 40; brush(g, [[x - Math.cos(a) * l / 2, y - Math.sin(a) * l / 2], [x + Math.cos(a) * l / 2, y + Math.sin(a) * l / 2]], 18 + r() * 14, cols[i % cols.length], .5, seg(p, i / 70 * .7, i / 70 * .7 + .3), seed * 100 + i); }
  }
  function sky(g, col, p) { wash(g, 540, 640, 620, 520, col, .35, p, 70, 6); }
  function snow(g, t, amt) {
    if (amt <= 0) return; const r = L.rng(81);
    for (let i = 0; i < 60; i++) { const x = (r() * W + Math.sin(t * .6 + i) * 30), y = ((r() * H + t * (60 + r() * 50)) % 960) + 280; brush(g, [[x, y], [x + 5, y + 3]], 9, ICE2, .45 * amt, 1, 200 + i); }
  }
  function mist(g, p) { // paper-coloured mist with a wavy rising edge: the eraser
    if (p <= 0) return; const top = lerp(H + 60, 200, eo(p));
    g.fillStyle = PAPER; g.globalAlpha = .96; g.beginPath(); g.moveTo(0, H);
    for (let x = 0; x <= W; x += 30) g.lineTo(x, top + 26 * Math.sin(x * .02 + p * 6));
    g.lineTo(W, H); g.closePath(); g.fill(); g.globalAlpha = 1;
  }

  L.film({
    fonts: [['Caveat', 'caveat.ttf', { weight: '400 700' }]],
    setup() {
      makePaper();
      const sg = L.D.segments, T = p => L.T(p, sg.item[0] - .1);
      S = { t: 0, T: { winter: T('When winter'), nest: T('It nestles'), ice: T('ice creep'), solid: T('freezes solid'), heart: T('Heart'), surv: T('To survive'), gluc: T('glucose'), anti: T('antifreeze'), spring: T('Then in spring'), hops: T('hops away'), most: T("It's one"), cta: sg.cta[0] } };
    },
    draw(g, t) {
      S.t = t; const T = S.T, F = 1;
      g.drawImage(paper, 0, 0);
      const spring = seg(t, T.spring - .2, T.spring + 1.6);
      if (t < T.spring + .8) {
        // winter page
        sky(g, '#DCE2E4', seg(t, 0, 1.2));
        litter(g, 1060, seg(t, .2, 1.8), 1);
        const nest = seg(t, T.nest, T.nest + 1.6), frozen = seg(t, T.ice, T.solid + .6);
        const see = seg(t, T.heart - .3, T.heart + .5), heart = 1 - seg(t, T.heart, T.heart + 1.2);
        const liver = seg(t, T.surv, T.surv + .8), glucose = eo(seg(t, T.gluc, T.anti + .8)) * 1.05;
        frog(g, 480, 940 - nest * 30, 230, { p: seg(t, .1, 2.6), frozen: frozen * (1 - seg(t, T.surv - .4, T.surv + .4) * .55), see, heart, liver, glucose });
        if (nest > 0) litter(g, 1080, nest, 2); // leaves laid over it
        snow(g, t, seg(t, T.winter, T.winter + 1) * (1 - seg(t, T.nest + 2, T.nest + 3)));
        if (t > T.ice && t < T.heart) note(g, 'ice creeps in', 120, 640, 330, 900, seg(t, T.ice, T.ice + 1));
        if (t > T.heart - .2 && t < T.surv) note(g, 'heart — still', 640, 700, 600, 990, seg(t, T.heart, T.heart + .9));
        if (t > T.surv && t < T.anti + 1.5) note(g, 'liver makes glucose', 130, 700, 520, 1010, seg(t, T.gluc - .4, T.gluc + .6));
        if (t > T.anti) note(g, 'sugar = antifreeze', 380, 1330, 520, 1060, seg(t, T.anti, T.anti + 1), 50);
        mist(g, spring);
      } else {
        // spring page, painted in after the mist
        const q = seg(t, T.spring + .8, T.spring + 2.4);
        sky(g, '#E6EBCB', q);
        litter(g, 1080, q, 3, GREEN);
        // hop: an arc to the right, landing on a broad green leaf
        const h = eio(seg(t, T.hops, T.hops + 1)), hx = lerp(380, 660, h), hy = 980 - Math.sin(h * Math.PI) * 260;
        brush(g, [[480, 1120], [660, 1080], [860, 1110]], 90, GREEN[1], .5, seg(t, T.spring + 1.5, T.spring + 2.5), 301);
        frog(g, hx, hy, 200, { p: seg(t, T.spring + 1, T.spring + 2.6) });
        if (t > T.most) note(g, 'one of the most studied freezers', 90, 640, hx + 120, hy - 110, seg(t, T.most, T.most + 1.2), 50);
        if (t > T.cta) mist(g, seg(t, T.cta + 3, T.cta + 6) * .6);
      }
    },
  });
})();
