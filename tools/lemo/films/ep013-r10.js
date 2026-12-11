// ep013-r10 Short "Volcanoes Can Grow Golden Hair" (Pele's hair) — Lemo 75 Flow-field Wind
// Lines. Footage only. Thin engraved streamlines of a real (potential-flow) field on warm
// paper, darker strokes running along them at the local speed, one warm magnitude ramp.
// Field model: uniform wind + a cylinder (the summit) + a source (a bursting gas bubble)
// + a vortex (the nest), weights blended smoothly per story beat; nothing placed by hand.
(() => {
  const { W, H, TAU, clamp, lerp, seg, eio } = L;
  const PAPER = '#ECE0C4', INK = '#262C38';
  const RAMP = ['#262C38', '#2C3A4A', '#3E525C', '#705C3A', '#9E6828', '#C46C26', '#C83A24'];
  const rampAt = v => RAMP[Math.min(RAMP.length - 1, Math.max(0, Math.floor(v * RAMP.length)))];
  let S, paper;
  const CYL = { x: 540, y: 760, a: 150 }, SRC = { x: 540, y: 1180 }, VOR = { x: 540, y: 860 };

  function makePaper() {
    paper = L.canvas(W, H); const x = paper.getContext('2d'), r = L.rng(2);
    x.fillStyle = PAPER; x.fillRect(0, 0, W, H);
    for (let i = 0; i < 14000; i++) { x.strokeStyle = r() < .5 ? 'rgba(120,95,60,.07)' : 'rgba(255,250,235,.12)'; x.lineWidth = 1; const px = r() * W, py = r() * H, a = r() * TAU, l = 4 + r() * 14; x.beginPath(); x.moveTo(px, py); x.lineTo(px + Math.cos(a) * l, py + Math.sin(a) * l); x.stroke(); }
  }
  // weights of the field parts at time t (each beat eases in over ~1.5 s)
  function weights(t) {
    const T = S.T, w = { cyl: 1, src: 0, vor: 0, up: 0 };
    const k = (a, d = 1.5) => eio(seg(t, a, a + d));
    const toSrc = k(T.burst - .4), toLong = k(T.pele - .3, 2), toVor = k(T.nest - .5), calm = k(S.cta, 2);
    w.cyl = (1 - toSrc) * (1 - toVor) + toLong * .0;
    w.src = toSrc * (1 - toVor) * (1 - .6 * toLong);
    w.up = toSrc * (1 - toVor) * .35;
    w.vor = toVor * (1 - calm);
    w.U = 1 - .5 * toVor * (1 - calm);
    return w;
  }
  function vel(x, y, w) {
    let u = 90 * w.U, v = -90 * w.up;
    if (w.cyl > 0) { // flow around a cylinder: U(1 - a^2/z^2)
      const zx = x - CYL.x, zy = y - CYL.y, r2 = zx * zx + zy * zy, a2 = CYL.a * CYL.a;
      if (r2 < a2) return [0, 0];
      const re = (zx * zx - zy * zy) / (r2 * r2), im = (2 * zx * zy) / (r2 * r2);
      u += -90 * w.cyl * a2 * re; v += -90 * w.cyl * a2 * im;
    }
    if (w.src > 0) { const dx = x - SRC.x, dy = y - SRC.y, r2 = dx * dx + dy * dy + 400; u += 26000 * w.src * dx / r2; v += 26000 * w.src * dy / r2; }
    if (w.vor > 0) { const dx = x - VOR.x, dy = y - VOR.y, r2 = dx * dx + dy * dy + 900; u += -30000 * w.vor * dy / r2 - 2200 * w.vor * dx / r2; v += 30000 * w.vor * dx / r2 - 2200 * w.vor * dy / r2; }
    return [u, v];
  }
  // fixed seeds in world space, fixed step count: no flicker
  const seeds = [];
  for (let y = 240; y < 1560; y += 13) seeds.push({ x: -20, y, grp: 'wind' });
  for (let i = 0; i < 70; i++) { const a = -Math.PI + i / 69 * Math.PI; seeds.push({ x: SRC.x + Math.cos(a) * 30, y: SRC.y + Math.sin(a) * 30, grp: 'src' }); }
  for (let i = 0; i < 60; i++) { const a = i * 2.39996, d = 40 + Math.sqrt(i / 60) * 380; seeds.push({ x: VOR.x + Math.cos(a) * d, y: VOR.y + Math.sin(a) * d * .8, grp: 'vor' }); }
  function stream(sd, w, steps = 200, h = 7) {
    const pts = [[sd.x, sd.y]]; let x = sd.x, y = sd.y, sp = 0;
    for (let i = 0; i < steps; i++) {
      const [u0, v0] = vel(x, y, w), m0 = Math.hypot(u0, v0) || 1;
      const xm = x + u0 / m0 * h / 2, ym = y + v0 / m0 * h / 2, [u1, v1] = vel(xm, ym, w), m1 = Math.hypot(u1, v1) || 1;
      if (m1 < 2) break;
      x += u1 / m1 * h; y += v1 / m1 * h; sp += m1; pts.push([x, y]);
      if (x < -60 || x > W + 60 || y < 150 || y > H - 120) break;
    }
    return { pts, speed: sp / pts.length };
  }
  function printedWorld(g, t, w) {
    // umber wash for the ground and the lava flow, hatched; the summit as a printed disc
    g.fillStyle = 'rgba(112,92,58,.22)'; g.fillRect(0, 1300, W, H - 1300);
    g.strokeStyle = 'rgba(38,44,56,.35)'; g.lineWidth = 1;
    for (let x = -400; x < W; x += 14) { g.beginPath(); g.moveTo(x, 1300); g.lineTo(x + 300, H); g.stroke(); }
    g.strokeStyle = INK; g.lineWidth = 2.5; g.beginPath(); g.moveTo(0, 1300); g.lineTo(W, 1300); g.stroke(); g.beginPath(); g.moveTo(0, 1306); g.lineTo(W, 1306); g.stroke();
    if (w.cyl > .02) {
      g.globalAlpha = w.cyl; g.fillStyle = 'rgba(112,92,58,.35)'; g.beginPath(); g.arc(CYL.x, CYL.y, CYL.a - 4, 0, TAU); g.fill();
      g.strokeStyle = INK; g.lineWidth = 2.5; g.stroke(); g.beginPath(); g.arc(CYL.x, CYL.y, CYL.a - 12, 0, TAU); g.lineWidth = 1; g.stroke();
      g.fillStyle = 'rgba(200,58,36,.55)'; g.beginPath(); g.arc(CYL.x, CYL.y, 46, 0, TAU); g.fill(); g.strokeStyle = INK; g.lineWidth = 1.5; g.stroke(); // the crater
      g.globalAlpha = 1;
    }
    const gm = seg(t, S.T.golden, S.T.golden + 2.5) * (1 - seg(t, S.T.burst, S.T.burst + 1.5));
    if (gm > 0) { // golden mats of glass threads lying on the ground
      const r = L.rng(8); g.lineWidth = 1.6;
      for (let i = 0; i < 70; i++) {
        const x0 = 60 + r() * 900, y0 = 1330 + r() * 170, len = 120 + r() * 260, a = (r() - .5) * .5, f = 2 + r() * 4, amp = 4 + r() * 10;
        g.globalAlpha = gm * (.5 + .5 * r()); g.strokeStyle = r() < .5 ? '#9E6828' : '#C46C26'; g.beginPath();
        for (let k = 0; k <= 30; k++) { const s2 = k / 30 * len * clamp(gm * 1.4 - r() * .3); g.lineTo(x0 + Math.cos(a) * s2, y0 + Math.sin(a) * s2 + Math.sin(k / 30 * f * TAU / 2) * amp); }
        g.stroke();
      }
      g.globalAlpha = 1;
    }
    if (w.src > .02) { // the bubble bursting at the surface of the flow
      const ph = (t * .8) % 1;
      g.globalAlpha = w.src * (1 - ph); g.strokeStyle = '#C83A24'; g.lineWidth = 3; g.beginPath(); g.arc(SRC.x, SRC.y, 30 + ph * 90, Math.PI, TAU); g.stroke(); g.globalAlpha = 1;
      g.fillStyle = 'rgba(200,58,36,.6)'; g.beginPath(); g.ellipse(SRC.x, SRC.y + 8, 70 * w.src, 16, 0, 0, TAU); g.fill();
    }
  }

  L.film({
    setup() {
      makePaper();
      const sg = L.D.segments, T = p => L.T(p, sg.item[0] - .1);
      S = { cta: sg.cta[0], T: { golden: T('golden mats'), burst: T('When gas'), pele: T("They're called"), nest: T('And birds') } };
    },
    draw(g, t) {
      g.drawImage(paper, 0, 0);
      // slow creep of the camera, never frozen
      const z = 1.03 + .02 * Math.sin(t * .11);
      g.save(); g.translate(540, 860); g.scale(z, z); g.translate(-540 + 8 * Math.sin(t * .07), -860);
      const w = weights(t);
      printedWorld(g, t, w);
      const grpA = { wind: Math.max(.15, 1 - w.vor * .8), src: w.src, vor: w.vor };
      for (const sd of seeds) {
        const a = grpA[sd.grp]; if (a < .02) continue;
        const { pts, speed } = stream(sd, w);
        if (pts.length < 4) continue;
        const v = clamp((speed - 70) / 260);
        L.path(g, pts, false);
        g.globalAlpha = a * .55; g.strokeStyle = INK; g.lineWidth = 1; g.lineCap = 'round'; g.stroke();
        // running strokes along the line at the local speed (the golden threads)
        g.globalAlpha = a; g.strokeStyle = rampAt(.35 + v * .65); g.lineWidth = 2.6;
        const dash = 34 + 40 * v; g.setLineDash([dash, 90 + 60 * L.hash(sd.y | 0, sd.x | 0)]);
        g.lineDashOffset = -(t * (60 + 220 * v)) - L.hash(sd.y | 0, 7) * 200; g.stroke(); g.setLineDash([]);
      }
      g.globalAlpha = 1;
      g.restore();
    },
  });
})();
