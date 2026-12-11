// ep004-r01 "Europa hides more water than Earth" — Lemo 47 Line-Art Cutaway (clip mode: footage only;
// the Shorts pipeline adds headline, captions, watermark and end card).
// A sized model (Europa, 3,122 km across) traced as a black-line technical drawing on warm white
// gridded paper: a turning sphere with surface lineae, a quarter cut away to show the layers, a
// dimension line on the ocean, a volume comparison, and Europa Clipper flying in. Line hierarchy
// (silhouette thick, inner edges medium, details thin and grey); one accent, blue, means "liquid water".
(() => {
  const { W, H, TAU, clamp, lerp, seg, eo, eio } = L;
  const PAPER = '#F6F5F0', INKC = '#141414', GRAPH = '#5A5955', G1 = '#EDEDEA', G2 = '#DCDCD8', G3 = '#BCBCB8', ACC = '#1F6BFF';
  const CX = 520, CY = 800, R = 340;
  let grid, S;

  function makeGrid() {
    grid = L.canvas(W, H); const x = grid.getContext('2d'); x.fillStyle = PAPER; x.fillRect(0, 0, W, H);
    x.strokeStyle = 'rgba(20,20,20,.045)'; x.lineWidth = 1;
    for (let i = 0; i <= W; i += 40) { x.beginPath(); x.moveTo(i, 0); x.lineTo(i, H); x.stroke(); }
    for (let j = 0; j <= H; j += 40) { x.beginPath(); x.moveTo(0, j); x.lineTo(W, j); x.stroke(); }
    x.strokeStyle = 'rgba(20,20,20,.18)'; for (let i = 0; i <= W; i += 200) for (let j = 0; j <= H; j += 200) { x.beginPath(); x.moveTo(i - 6, j); x.lineTo(i + 6, j); x.moveTo(i, j - 6); x.lineTo(i, j + 6); x.stroke(); }
  }
  const ln = (g, pts, w, col, p = 1) => {
    if (p <= 0) return; const n = Math.max(2, Math.ceil(pts.length * clamp(p)));
    g.strokeStyle = col; g.lineWidth = w; g.lineCap = 'round'; g.lineJoin = 'round'; g.beginPath(); pts.slice(0, n).forEach(([a, b], i) => i ? g.lineTo(a, b) : g.moveTo(a, b)); g.stroke();
  };
  // orthographic sphere projection; rotation about the tilted axis
  function proj(lat, lon, rot, cx = CX, cy = CY, r = R) {
    const la = lat, lo = lon + rot, x = Math.cos(la) * Math.sin(lo), y = -Math.sin(la), z = Math.cos(la) * Math.cos(lo);
    const tilt = -.32, y2 = y * Math.cos(tilt) - z * Math.sin(tilt), z2 = y * Math.sin(tilt) + z * Math.cos(tilt);
    return [cx + x * r, cy + y2 * r, z2];
  }
  // a front-only polyline on the sphere (hidden parts dropped, like a drawing)
  function sphLine(g, pts, rot, w, col, p = 1, cx, cy, r, cut = false) {
    const P = pts.map(([la, lo]) => proj(la, lo, rot, cx, cy, r)); const n = Math.ceil(P.length * clamp(p));
    g.strokeStyle = col; g.lineWidth = w; g.lineCap = 'round'; g.beginPath(); let on = false;
    for (let i = 0; i < n; i++) { const [x, y, z] = P[i], hide = z < 0 || (cut && x > (cx ?? CX) && y < (cy ?? CY)); if (hide) { on = false; continue; } on ? g.lineTo(x, y) : g.moveTo(x, y); on = true; }
    g.stroke();
  }
  let lineae;
  function makeLineae() { // long arcing cracks: great-circle-ish arcs with a slight wander
    const r = L.rng(4); lineae = [];
    for (let k = 0; k < 16; k++) { const la0 = (r() - .5) * 2.4, lo0 = r() * TAU, dla = (r() - .5) * .9, dlo = (r() - .3) * 1.6, pts = []; for (let i = 0; i <= 40; i++) { const f = i / 40; pts.push([la0 + dla * f + .05 * Math.sin(f * 9 + k), lo0 + dlo * f]); } lineae.push({ pts, red: r() < .5 }); }
  }
  function europa(g, t, rot, o = {}) {
    const p = o.p ?? 1, cut = o.cut || 0, cx = o.cx ?? CX, cy = o.cy ?? CY, r = o.r ?? R;
    // volume: light grey fill, then lineae, then latitude/longitude lines thin and grey, silhouette thick
    g.fillStyle = '#FBFBF9'; g.beginPath(); g.arc(cx, cy, r * clamp(p * 3), 0, TAU); g.fill();
    for (const l of lineae) sphLine(g, l.pts, rot, l.red ? 2.4 : 1.4, l.red ? GRAPH : G3, seg(p, .3, 1), cx, cy, r);
    for (let la = -60; la <= 60; la += 30) sphLine(g, Array.from({ length: 73 }, (_, i) => [la * Math.PI / 180, i / 72 * TAU]), 0, 1, G2, seg(p, .2, .8), cx, cy, r);
    for (let lo = 0; lo < 180; lo += 30) sphLine(g, Array.from({ length: 61 }, (_, i) => [-Math.PI / 2 + i / 60 * Math.PI, lo * Math.PI / 180]), rot, 1, G2, seg(p, .2, .8), cx, cy, r);
    if (cut > 0) cutaway(g, cut, cx, cy, r, o);
    g.strokeStyle = INKC; g.lineWidth = 4.5; g.beginPath();
    if (cut > 0) g.arc(cx, cy, r, -Math.PI / 2 + Math.PI / 2 * eio(clamp(cut)), Math.PI * 1.5);
    else g.arc(cx, cy, r, -Math.PI / 2, -Math.PI / 2 + TAU * clamp(p * 1.4));
    g.stroke();
  }
  // the quarter facing up-right removed: concentric layers, drawn as a section (arcs + hatching)
  const LAY = [{ f: 1, name: 'ice' }, { f: .93, name: 'ocean' }, { f: .82, name: 'rock' }, { f: .38, name: 'core' }];
  function cutaway(g, p, cx, cy, r, o) {
    const e = eio(clamp(p)), q = (f) => { g.beginPath(); g.moveTo(cx, cy); g.arc(cx, cy, r * f, -Math.PI / 2, -Math.PI / 2 + Math.PI / 2 * e); g.closePath(); };
    g.fillStyle = PAPER; q(1.003); g.fill();
    q(1); g.fillStyle = G1; g.fill();                                                    // ice shell
    q(.93); g.fillStyle = o.flood ? ACC : '#FBFBF9'; g.globalAlpha = o.flood ? .25 + .55 * o.flood : 1; g.fill(); g.globalAlpha = 1; // ocean
    q(.82); g.fillStyle = G2; g.fill(); g.save(); q(.82); g.clip(); g.strokeStyle = G3; g.lineWidth = 1.4; for (let k = -r; k < r; k += 14) { g.beginPath(); g.moveTo(cx + k, cy); g.lineTo(cx + k + r, cy - r); g.stroke(); } g.restore();
    q(.38); g.fillStyle = '#4A4A49'; g.globalAlpha = .55; g.fill(); g.globalAlpha = 1;
    for (const l of LAY) { g.strokeStyle = l.f === 1 ? INKC : GRAPH; g.lineWidth = l.f === 1 ? 4.5 : 2; g.beginPath(); g.arc(cx, cy, r * l.f, -Math.PI / 2, -Math.PI / 2 + Math.PI / 2 * e); g.stroke(); }
    g.strokeStyle = INKC; g.lineWidth = 3; g.beginPath(); g.moveTo(cx, cy - r); g.lineTo(cx, cy); g.lineTo(cx + Math.cos(-Math.PI / 2 + Math.PI / 2 * e) * r, cy + Math.sin(-Math.PI / 2 + Math.PI / 2 * e) * r); g.stroke();
  }
  // plotter type: writes on left to right
  function write(g, s, x, y, size, p, font = 'Sans', col = INKC, weight = '600', track = 1.4) {
    if (p <= 0) return; L.font(g, size, font, weight); g.letterSpacing = track + 'px'; g.textAlign = 'left'; g.textBaseline = 'middle';
    const w = g.measureText(s).width; g.save(); g.beginPath(); g.rect(x - 2, y - size, (w + 4) * clamp(p), size * 2); g.clip(); g.fillStyle = col; g.fillText(s, x, y); g.restore(); g.letterSpacing = '0px';
  }
  function label(g, name, spec, ax, ay, lx, ly, p, col = INKC) { // anchor dot -> leader -> name -> one spec line
    if (p <= 0) return; g.fillStyle = col; g.beginPath(); g.arc(ax, ay, 6, 0, TAU); g.fill();
    const e = eo(seg(p, 0, .4)); ln(g, [[ax, ay], [lerp(ax, lx, e), lerp(ay, ly, e)]], 2, col);
    const right = true; ln(g, [[lx, ly], [lx + (right ? 1 : -1) * 30 * e, ly]], 2, col);
    L.font(g, 34, 'Sans', '600'); g.letterSpacing = '1.4px'; const w = Math.max(g.measureText(name).width, spec ? (L.font(g, 26, 'Mono', '500'), g.measureText(spec).width) : 0); g.letterSpacing = '0px';
    const tx = right ? lx + 40 : lx - 40 - w;
    write(g, name, tx, ly - 4, 34, seg(p, .35, .75), 'Sans', col); if (spec) write(g, spec, tx, ly + 34, 26, seg(p, .6, 1), 'Mono', GRAPH, '500', .5);
  }
  function dim(g, x0, y0, x1, y1, text, p, col = INKC) { // dimension line: grows from the middle, then arrowheads, then the number
    if (p <= 0) return; const mx = (x0 + x1) / 2, my = (y0 + y1) / 2, e = eo(seg(p, 0, .5));
    ln(g, [[lerp(mx, x0, e), lerp(my, y0, e)], [lerp(mx, x1, e), lerp(my, y1, e)]], 2, col);
    if (p > .5) { const a = Math.atan2(y1 - y0, x1 - x0); for (const [x, y, s] of [[x0, y0, 1], [x1, y1, -1]]) { g.fillStyle = col; g.beginPath(); g.moveTo(x, y); g.lineTo(x + s * Math.cos(a - .3) * 18, y + s * Math.sin(a - .3) * 18); g.lineTo(x + s * Math.cos(a + .3) * 18, y + s * Math.sin(a + .3) * 18); g.closePath(); g.fill(); } }
    return seg(p, .6, 1);
  }
  function clipper(g, x, y, s, p) { // Europa Clipper: a long solar-array cross, a body, a high-gain dish
    const L1 = [[-1, -.06], [-.14, -.06], [-.14, .06], [-1, .06]], ar = (pts, d) => pts.map(([u, v]) => [x + u * s * d, y + v * s]);
    for (const d of [1, -1]) { const A = ar(L1, d); g.fillStyle = '#FBFBF9'; g.beginPath(); A.forEach(([a, b], i) => i ? g.lineTo(a, b) : g.moveTo(a, b)); g.closePath(); g.fill(); ln(g, [...A, A[0]], 2.6, INKC, p); for (let k = 1; k < 6; k++) { const u = -.14 - k * .143; ln(g, ar([[u, -.06], [u, .06]], d), 1, G3, p); } }
    g.fillStyle = G1; g.fillRect(x - .12 * s, y - .1 * s, .24 * s, .2 * s); g.strokeStyle = INKC; g.lineWidth = 2.6; g.strokeRect(x - .12 * s, y - .1 * s, .24 * s, .2 * s);
    g.beginPath(); g.ellipse(x, y - .16 * s, .11 * s, .04 * s, 0, 0, TAU); g.fillStyle = '#FBFBF9'; g.fill(); g.stroke();
  }

  L.film({
    fonts: [['Sans', 'plexsans.ttf', { weight: '100 700' }], ['Mono', 'plexmono.ttf']],
    setup() {
      makeGrid(); makeLineae();
      const sg = L.D.segments, T = p => L.T(p, sg.item[0] - .1);
      S = { T: { eur: T("Jupiter's"), beneath: T('But beneath'), ocean: T('global ocean'), deep: T("It's thought"), means: T('That means'), twice: T('twice'), life: T('It might'), clip: T("That's why"), cta: sg.cta[0] } };
    },
    draw(g, t) {
      const T = S.T; g.drawImage(grid, 0, 0);
      const rot = t * .12;
      const cut = seg(t, T.beneath, T.beneath + 1.2), flood = seg(t, T.ocean - .3, T.ocean + 1.3);
      if (t < T.means || t > T.life) {
        const shrink = t > T.clip ? eio(seg(t, T.clip, T.clip + 1.2)) : 0, cx = lerp(CX, 470, shrink), cy = lerp(CY, 900, shrink), r = lerp(R, 250, shrink);
        europa(g, t, rot, { p: seg(t, 0, 2.2), cut: t > T.life ? 1 : cut, flood: t > T.life ? 1 : flood, cx, cy, r });
        if (t > T.eur && t < T.beneath) { const q = dim(g, CX - R, CY + R + 60, CX + R, CY + R + 60, '', seg(t, T.eur + .4, T.eur + 1.4)); write(g, '3,122 km', CX - 90, CY + R + 110, 40, q, 'Mono', INKC, '500', .5); label(g, 'EUROPA', 'moon of Jupiter', CX - R * .5, CY - R * .55, 100, 360, seg(t, T.eur, T.eur + 1.2)); }
        if (t > T.beneath && t < T.means) {
          label(g, 'ICE SHELL', 'frozen crust', CX + R * .67, CY - R * .72, 600, 330, seg(t, T.beneath + .8, T.beneath + 1.8));
          label(g, 'GLOBAL OCEAN', 'salty liquid water', CX + R * .62, CY - R * .62, 100, 400, seg(t, T.ocean, T.ocean + 1.2), ACC);
          if (t > T.deep) { const a = -Math.PI / 4, x0 = CX + Math.cos(a) * R * .82, y0 = CY + Math.sin(a) * R * .82, x1 = CX + Math.cos(a) * R * .93, y1 = CY + Math.sin(a) * R * .93; const q = dim(g, x0, y0, x1 + 4, y1 - 4, '', seg(t, T.deep, T.deep + 1)); label(g, '60–150 km', 'deep (est.)', x1, y1, 600, 430, q, ACC); }
          write(g, 'LAYERS NOT TO SCALE', 110, 1250, 22, seg(t, T.beneath + 1, T.beneath + 2), 'Mono', GRAPH, '500', 4);
        }
        if (t > T.life && t < T.clip) {
          label(g, 'WATER', null, CX + R * .7, CY - R * .5, 640, 380, seg(t, T.life + .3, T.life + 1), ACC);
          label(g, 'CHEMISTRY', null, CX + R * .3, CY - R * .78, 100, 380, seg(t, T.life + 1, T.life + 1.7));
          label(g, 'ENERGY', null, CX + R * .2, CY - R * .2, 100, 1230, seg(t, T.life + 1.7, T.life + 2.4));
        }
        if (t > T.clip) {
          const f = eio(seg(t, T.clip + .6, T.cta + 2)), x = lerp(-300, 640, f), y = lerp(380, 520, f);
          clipper(g, x, y, 260, 1); ln(g, Array.from({ length: 30 }, (_, i) => [lerp(-300, x - 40, i / 29), lerp(380, y, i / 29) + Math.sin(i / 29 * Math.PI) * -20]), 1.4, G3);
          label(g, 'EUROPA CLIPPER', 'NASA, launched 2024', x - 30, y + 30, 100, 1250, seg(t, T.clip + 1.6, T.clip + 2.6));
        }
      } else {
        // the comparison: all of Earth's ocean water as one drop vs Europa's (about 2x the volume)
        const p = seg(t, T.means, T.means + 1.4), rE = 150, rU = rE * Math.cbrt(2.2);
        g.globalAlpha = .45; g.fillStyle = ACC; g.beginPath(); g.arc(320, 820, rE * eo(p), 0, TAU); g.fill(); g.beginPath(); g.arc(700, 820, rU * eo(seg(t, T.twice - .3, T.twice + .9)), 0, TAU); g.fill(); g.globalAlpha = 1;
        g.strokeStyle = INKC; g.lineWidth = 4; g.beginPath(); g.arc(320, 820, rE * eo(p), 0, TAU); g.stroke(); if (t > T.twice - .3) { g.beginPath(); g.arc(700, 820, rU * eo(seg(t, T.twice - .3, T.twice + .9)), 0, TAU); g.stroke(); }
        label(g, "ALL EARTH'S OCEANS", 'as one sphere', 320, 820 - rE, 140, 480, seg(t, T.means + .6, T.means + 1.6));
        label(g, "EUROPA'S OCEAN", 'more than 2×', 700, 820 + rU, 560, 1180, seg(t, T.twice, T.twice + 1), ACC);
        write(g, 'VOLUMES, NOT TO SCALE WITH THE MOONS', 110, 1290, 22, seg(t, T.twice + .5, T.twice + 1.5), 'Mono', GRAPH, '500', 3);
      }
    },
  });
})();
