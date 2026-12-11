// ep005-r01 Short "Your Eyes Can Detect a Single Photon" — Lemo 74 Firefly Pointillism.
// Footage only (the Shorts pipeline adds captions and text). One pool of soft, warm points
// on black; points are never created or destroyed, they gather into each new form.
(() => {
  const { W, H, TAU, clamp, lerp, seg, eo, eio } = L;
  const N = 2200;
  const COL = { hero: [255, 214, 140], light: [240, 255, 170], land: [150, 200, 110], star: [215, 225, 255] };
  let P = [], sprites = {}, S;

  function sprite(rgb) {
    const k = rgb.join(); if (sprites[k]) return sprites[k];
    const c = L.canvas(64, 64), x = c.getContext('2d'), gr = x.createRadialGradient(32, 32, 0, 32, 32, 32);
    gr.addColorStop(0, `rgba(255,252,235,1)`); gr.addColorStop(.18, `rgba(${rgb},.9)`); gr.addColorStop(.5, `rgba(${rgb},.25)`); gr.addColorStop(1, `rgba(${rgb},0)`);
    x.fillStyle = gr; x.fillRect(0, 0, 64, 64); return (sprites[k] = c);
  }
  // --- forms: lists of [x, y] the points gather into ---------------------------------------
  const r = L.rng(21);
  const along = (pts, n) => { // n points along a polyline
    const seglen = pts.slice(1).map((p, i) => Math.hypot(p[0] - pts[i][0], p[1] - pts[i][1])), tot = seglen.reduce((a, b) => a + b, 0), out = [];
    for (let k = 0; k < n; k++) {
      let d = (k + r() * .5) / n * tot, i = 0; while (i < seglen.length - 1 && d > seglen[i]) d -= seglen[i++];
      const f = d / seglen[i]; out.push([lerp(pts[i][0], pts[i + 1][0], f), lerp(pts[i][1], pts[i + 1][1], f)]);
    }
    return out;
  };
  const ellipse = (cx, cy, rx, ry, n, a0 = 0, a1 = TAU) => along(Array.from({ length: 81 }, (_, i) => { const a = a0 + (a1 - a0) * i / 80; return [cx + Math.cos(a) * rx, cy + Math.sin(a) * ry]; }), n);
  const field = (n, y0 = 300, y1 = 1400) => Array.from({ length: n }, () => [r() * W, y0 + r() * (y1 - y0)]);
  const fill = (cx, cy, rad, n) => Array.from({ length: n }, () => { const a = r() * TAU, d = Math.sqrt(r()) * rad; return [cx + Math.cos(a) * d, cy + Math.sin(a) * d]; });
  function eye(cx, cy, s, n) {
    const up = Array.from({ length: 41 }, (_, i) => { const x = -1 + 2 * i / 40; return [cx + x * 330 * s, cy - (1 - x * x) * 170 * s]; });
    const lo = Array.from({ length: 41 }, (_, i) => { const x = -1 + 2 * i / 40; return [cx + x * 330 * s, cy + (1 - x * x) * 150 * s]; });
    return [...along(up, n * .3 | 0), ...along(lo, n * .3 | 0), ...ellipse(cx, cy, 120 * s, 120 * s, n * .25 | 0), ...fill(cx, cy, 55 * s, n * .15 | 0)];
  }
  function person(cx, cy, n) { // seated volunteer, profile, dotted outline
    const head = ellipse(cx, cy - 300, 70, 82, n * .22 | 0);
    const body = along([[cx - 20, cy - 215], [cx - 70, cy - 120], [cx - 90, cy + 40], [cx + 90, cy + 40], [cx + 120, cy + 60], [cx + 150, cy + 260]], n * .4 | 0);
    const back = along([[cx + 30, cy - 215], [cx + 40, cy - 60], [cx + 60, cy + 20]], n * .18 | 0);
    const chair = along([[cx - 140, cy + 70], [cx + 90, cy + 70], [cx - 140, cy + 70], [cx - 140, cy - 160], [cx - 140, cy + 70], [cx - 140, cy + 270]], n * .2 | 0);
    return [...head, ...body, ...back, ...chair];
  }
  function source(cx, cy, n) { return along([[cx - 90, cy - 70], [cx + 90, cy - 70], [cx + 90, cy + 70], [cx - 90, cy + 70], [cx - 90, cy - 70]], n); }

  // every scene: targets for all N points (extra points become dim fireflies in the field)
  function layout(forms) {
    const out = [];
    for (const [pts, col, b] of forms) for (const p of pts) out.push({ p, col, b });
    const rest = field(Math.max(0, N - out.length));
    for (const p of rest) out.push({ p, col: COL.light, b: .16, fly: true });
    return out.slice(0, N);
  }
  function scenes() {
    const sg = L.D.segments, T = p => L.T(p, sg.item[0] - .1);
    return [
      { at: 0, t: layout([[[[540, 820]], COL.hero, 3.2]]) },                                     // the guiding light alone
      { at: T('Light comes'), t: layout([[fill(540, 820, 150, 500), COL.light, .7], [ellipse(540, 820, 190, 190, 200), COL.light, .9]]) },
      { at: T('A single photon') - .2, t: layout([[[[540, 820]], COL.hero, 2.6]]), dim: true },
      { at: T('So can') - .2, t: layout([[eye(540, 830, 1, 900), COL.hero, .8]]) },
      { at: T('In 2016') - .2, t: layout([[source(250, 820, 260), COL.light, .8], [eye(760, 830, .55, 600), COL.hero, .8]]), beam: true },
      { at: T('Volunteers') - .2, t: layout([[person(600, 900, 800), COL.hero, .75]]), beam2: true },
      { at: T('They detected') - .2, t: layout([[eye(540, 830, 1, 900), COL.hero, .8]]), flash: T('more often') },
      { at: T('Your eyes are') - .2, t: layout([[eye(540, 830, 1.1, 1000), COL.hero, .9], [ellipse(540, 830, 420, 420, 300), COL.light, .5]]) },
      { at: sg.cta[0] - .2, t: layout([[field(1400, 300, 1700), COL.light, .35]]), gust: true },
    ];
  }

  L.film({
    setup() {
      const rr = L.rng(4);
      for (let i = 0; i < N; i++) P.push({ ph: rr() * TAU, sp: .3 + rr() * 1.1, sz: .6 + rr() * .9, spark: rr() < .04, fl: rr() });
      S = scenes();
    },
    draw(g, t) {
      const g0 = g.createLinearGradient(0, 0, 0, H); g0.addColorStop(0, '#050708'); g0.addColorStop(1, '#060907');
      g.fillStyle = g0; g.fillRect(0, 0, W, H);
      const { s, i, lt, prev } = L.scene(t, S);
      const from = prev ? prev.t : s.t, k = eio(seg(lt, 0, 1.6));
      g.globalCompositeOperation = 'lighter';
      for (let n = 0; n < N; n++) {
        const a = from[n], b = s.t[n], q = P[n];
        // swirl while flying: curve around the midpoint, focus (size) pulls as they land
        const sw = Math.sin(k * Math.PI) * (60 + 90 * q.fl), ang = q.ph + k * 2.5;
        let x = lerp(a.p[0], b.p[0], k) + Math.cos(ang) * sw, y = lerp(a.p[1], b.p[1], k) + Math.sin(ang) * sw;
        // drift: a sum of slow sines
        x += Math.sin(t * q.sp + q.ph) * 6 + Math.sin(t * .37 + q.ph * 2) * (b.fly ? 30 : 3);
        y += Math.cos(t * q.sp * .8 + q.ph) * 6 + Math.cos(t * .29 + q.ph) * (b.fly ? 26 : 3);
        let br = lerp(a.b, b.b, k) * (1 + .22 * Math.sin(t * 1.3 + q.ph));
        if (b.fly) br *= .25 + 1.4 * Math.pow(Math.max(0, Math.sin(t * .9 * q.sp + q.ph * 3)), 8); // mostly dark fireflies
        if (s.dim && !b.fly && b.b < 1) br *= .1;
        if (s.flash != null) { const d = Math.hypot(x - 540, y - 830) / 900; br *= 1 + 2.6 * Math.exp(-Math.pow((t - s.flash - d) / .12, 2)); }
        if (q.spark && !b.fly) br *= 1.8;
        const blur = Math.sin(k * Math.PI); // out of focus in flight: big, faint
        const size = (18 + 26 * blur) * q.sz * (b.b > 2 ? 3.2 : 1), alpha = clamp(br * (1 - .6 * blur), 0, 1);
        if (alpha < .01) continue;
        g.globalAlpha = alpha; g.drawImage(sprite(lerp(0, 1, k) > .5 ? b.col : a.col), x - size / 2, y - size / 2, size, size);
      }
      // single photons: one point at a time crossing from the source to the eye
      if (s.beam || s.beam2) {
        const per = .9, ph = (lt % per) / per, x0 = s.beam ? 340 : 120, y0 = s.beam ? 820 : 600, x1 = s.beam ? 700 : 560, y1 = s.beam ? 830 : 600;
        const x = lerp(x0, x1, ph), y = lerp(y0, y1, ph), sz = 46;
        g.globalAlpha = .95; g.drawImage(sprite(COL.light), x - sz / 2, y - sz / 2, sz, sz);
      }
      g.globalAlpha = 1; g.globalCompositeOperation = 'source-over';
    },
  });
})();
