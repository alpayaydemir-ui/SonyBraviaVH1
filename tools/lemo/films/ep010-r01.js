// ep010-r01 Short "A Living Chain 154 Feet Long" (siphonophores) — Lemo 77 Neon Tubes.
// Footage only. Bent glass tubes on a dark wet brick wall at night, each sign striking
// with a flicker, lighting the wall and doubling in the wet street below. Gas colours:
// argon-mercury blue, phosphor green, neon red-orange. Figures switch, they never tween.
(() => {
  const { W, H, TAU, clamp, lerp, seg, eio } = L;
  const HZ = 1380; // wall / wet street
  const HUE = { green: [60, 255, 140], blue: [70, 130, 255], red: [255, 70, 30], pink: [255, 70, 170], white: [230, 220, 255] };
  let S, wallTex, wallC, wx;

  function makeWall() {
    wallTex = L.canvas(W, HZ); const x = wallTex.getContext('2d'), r = L.rng(5);
    x.fillStyle = '#120f12'; x.fillRect(0, 0, W, HZ);
    for (let y = 0; y < HZ; y += 46) for (let i = -1; i < W / 110 + 1; i++) {
      const bx = i * 110 + ((y / 46) % 2) * 55, v = 18 + r() * 14;
      x.fillStyle = `rgb(${v + 6},${v - 2},${v})`; x.fillRect(bx + 3, y + 3, 104, 40);
    }
    // painted boards (deep, desaturated versions of their tube colours)
    wallC = L.canvas(W, HZ); wx = wallC.getContext('2d');
  }
  const strike = (dt, die = 1e9) => {
    if (dt < 0) return 0;
    let v = dt < .05 ? 1 : dt < .12 ? 0 : dt < .2 ? .7 : dt < .26 ? 0 : dt < .36 ? (dt - .26) / .1 : 1;
    if (dt > die) v *= Math.max(0, 1 - (dt - die) / .25) * (L.hash(Math.floor(dt * 20), 3) > .3 ? 1 : .2);
    return v;
  };
  // one glass tube: halo spilling on the wall, saturated gas column, glass wall, top highlight
  function tube(g, pts, rgb, on, w = 9) {
    L.path(g, pts, false); g.lineCap = 'round'; g.lineJoin = 'round';
    g.strokeStyle = 'rgba(200,200,215,.22)'; g.lineWidth = w + 4; g.stroke(); // unlit clear glass
    if (on <= .01) return;
    const sh = 1 + .03 * Math.sin(S.t * 377);
    g.globalCompositeOperation = 'lighter';
    for (const [lw, a] of [[w * 9, .05], [w * 4.5, .1], [w * 2.2, .22]]) { g.strokeStyle = `rgba(${rgb},${a * on * sh})`; g.lineWidth = lw; g.stroke(); }
    g.globalCompositeOperation = 'source-over';
    g.strokeStyle = `rgba(${rgb},${on})`; g.lineWidth = w; g.stroke();
    g.strokeStyle = `rgba(255,255,255,${.75 * on})`; g.lineWidth = w * .3; g.stroke();
  }
  const electrode = (g, x, y) => { g.fillStyle = '#050505'; g.fillRect(x - 6, y - 14, 12, 28); };
  function board(g, x, y, w, h, col) { g.fillStyle = col; g.fillRect(x, y, w, h); g.strokeStyle = 'rgba(0,0,0,.6)'; g.lineWidth = 4; g.strokeRect(x, y, w, h); }

  // the chain: a wavy colony of small bells along a curve
  function chainPts(n, x0, y0, x1, y1, amp, ph) {
    return Array.from({ length: n }, (_, i) => { const f = i / (n - 1); return [lerp(x0, x1, f) + Math.sin(f * TAU * 1.5 + ph) * amp, lerp(y0, y1, f)]; });
  }
  function bell(x, y, s, a) { // one zooid: a small U tube
    return Array.from({ length: 13 }, (_, i) => { const u = Math.PI * i / 12; return [x + Math.cos(u + a) * 18 * s, y + Math.sin(u + a) * 14 * s]; });
  }
  function chain(g, centres, t0, hue, opts = {}) {
    const { step = .09, gap = 0, scale = 1 } = opts;
    for (let i = 0; i < centres.length - 1; i++) { // the stem
      const on = strike(S.t - t0 - i * step);
      tube(g, [centres[i], centres[i + 1]], HUE.white, on * .35, 3);
    }
    centres.forEach(([x, y], i) => {
      const h = typeof hue === 'function' ? hue(i) : hue, on = strike(S.t - t0 - i * step - .05, gap && i === gap ? opts.dieAt - t0 : 1e9);
      tube(g, bell(x, y, scale, 0), h, on, 6);
    });
  }
  function manowar(g, cx, cy, on, tick) {
    const fl = Array.from({ length: 40 }, (_, i) => { const a = TAU * i / 39; return [cx + Math.cos(a) * 170 + Math.sin(a) * 18, cy + Math.sin(a) * 62 - Math.cos(a) * 20]; });
    tube(g, fl, HUE.blue, on, 10); // the gas-filled float
    tube(g, Array.from({ length: 25 }, (_, i) => { const x = -130 + i * 260 / 24; return [cx + x, cy - 70 - Math.abs(Math.sin(i * .55)) * 46 - (1 - Math.abs(x) / 130) * 30]; }), HUE.pink, on, 7); // the crest
    // tentacles: two switched frames on the beat
    for (let k = 0; k < 5; k++) {
      const x = cx - 120 + k * 60, wv = tick % 2 ? 1 : -1;
      tube(g, Array.from({ length: 12 }, (_, i) => [x + Math.sin(i * .9) * 22 * wv, cy + 60 + i * 34]), HUE.blue, on * .9, 5);
    }
  }
  function whale(g, x, y, s, on) {
    const body = [[0, 10], [40, -50], [200, -80], [380, -50], [480, -10], [540, -30], [600, -40], [580, 0], [600, 30], [540, 20], [480, 15], [360, 60], [160, 75], [30, 50], [0, 10]].map(([a, b]) => [x + a * s, y + b * s]);
    tube(g, body, HUE.blue, on, 9);
    tube(g, [[x + 90 * s, y - 10 * s], [x + 92 * s, y - 8 * s]], HUE.white, on, 8);
    tube(g, [[x + 120 * s, y - 80 * s], [x + 110 * s, y - 150 * s], [x + 80 * s, y - 180 * s]], HUE.white, on, 6); // spout
    tube(g, [[x + 120 * s, y - 80 * s], [x + 140 * s, y - 150 * s], [x + 170 * s, y - 180 * s]], HUE.white, on, 6);
  }
  function numberSign(g, text, x, y, on, hue) {
    L.font(g, 150, 'Mono'); g.textAlign = 'center'; g.textBaseline = 'middle';
    g.save(); g.globalCompositeOperation = 'lighter'; g.shadowColor = `rgba(${hue},${on})`; g.shadowBlur = 40;
    g.strokeStyle = `rgba(${hue},${on})`; g.lineWidth = 9; g.lineJoin = 'round'; g.strokeText(text, x, y);
    g.shadowBlur = 0; g.strokeStyle = `rgba(255,255,255,${on * .7})`; g.lineWidth = 3; g.strokeText(text, x, y);
    g.restore();
    if (on < .01) { g.strokeStyle = 'rgba(200,200,215,.2)'; g.lineWidth = 9; g.strokeText(text, x, y); }
  }

  function scene(g, t) {
    const T = S.T, sg = L.D.segments;
    const beat = Math.floor(t / .5);
    const out = t > sg.cta[0] + .5; // closing time: one sign left
    // 1) hook: one bell strikes, then thousands
    if (t < T.colony) {
      const c = chainPts(24, 540, 360, 540, 1250, 170, 0);
      chain(g, c.slice(0, 1), .3, HUE.green, { scale: 2.2 });
      if (t > 1.4) chain(g, c.slice(1), 1.4, HUE.green, { step: .05 });
    } else if (t < T.mow) { // 2) colony of zooids, one tried alone fails
      board(g, 250, 300, 580, 1020, '#0b1f16');
      const c = chainPts(22, 540, 360, 540, 1250, 150, t * .0);
      chain(g, c, T.colony, HUE.green, { step: .06, gap: 11, dieAt: T.alone + .6 });
    } else if (t < T.jobs) { // 3) Portuguese man o' war
      board(g, 250, 460, 580, 700, '#0d1430');
      manowar(g, 540, 720, strike(t - T.mow), beat); electrode(g, 270, 720); electrode(g, 810, 720);
    } else if (t < T.whale) { // 4) different jobs: alternate circuits in four gases
      const c = chainPts(22, 540, 360, 540, 1250, 150, 0), hues = [HUE.green, HUE.blue, HUE.pink, HUE.red];
      chain(g, c, T.jobs - .2, i => hues[(i + beat) % 4], { step: .02 });
    } else if (t < T.size) { // 5) longer than a whale
      whale(g, 170, 1120, 1.3, strike(t - T.whale - .8));
      const c = chainPts(30, 120, 360, 960, 820, 60, 0);
      chain(g, c, T.whale, HUE.green, { step: .05, scale: .9 });
    } else if (t < T.glow) { // 6) 47 m = 154 ft, chaser along the full chain
      const c = chainPts(34, 100, 300, 980, 300, 30, 0);
      chain(g, c, T.size, HUE.green, { step: .03, scale: .8 });
      numberSign(g, '47 m', 540, 640, strike(t - T.m47), HUE.green.join());
      numberSign(g, '154 ft', 540, 900, strike(t - T.ft), HUE.blue.join());
    } else { // 7) green, blue, sometimes red; then one sign left
      const c = chainPts(24, 540, 360, 540, 1250, 170, 0);
      const h = t < T.blue ? HUE.green : t < T.red ? HUE.blue : HUE.red;
      if (!out) chain(g, c, T.glow - .3, h, { step: .03 });
      else chain(g, c.slice(0, 1), sg.cta[0] + .5, HUE.green, { scale: 2.2 });
    }
  }

  L.film({
    fonts: [['Mono', 'spacemono.ttf']],
    setup() {
      makeWall();
      const sg = L.D.segments, T = p => L.T(p, sg.item[0] - .1);
      S = { t: 0, T: { colony: T('A siphonophore'), alone: T('None of them'), mow: T('The only'), jobs: T('Some zooids'), whale: T('Together'), size: T('The largest'), m47: T('47'), ft: T('154'), glow: T('And many'), blue: T('blue'), red: T('sometimes red') } };
    },
    draw(g, t) {
      S.t = t;
      // the facade with its signs, drawn once, then doubled in the wet street
      wx.setTransform(1, 0, 0, 1, 0, 0); wx.globalCompositeOperation = 'source-over'; wx.globalAlpha = 1;
      wx.drawImage(wallTex, 0, 0);
      scene(wx, t);
      // rain
      const r = L.rng(Math.floor(t * 30)); wx.strokeStyle = 'rgba(180,200,230,.18)'; wx.lineWidth = 1.5;
      for (let i = 0; i < 90; i++) { const x = r() * W, y = r() * HZ; wx.beginPath(); wx.moveTo(x, y); wx.lineTo(x - 6, y + 40); wx.stroke(); }
      g.fillStyle = '#060507'; g.fillRect(0, 0, W, H);
      g.drawImage(wallC, 0, 0);
      // wet asphalt: the facade upside down, dimmer, broken by ripples
      g.save(); g.globalAlpha = .38;
      for (let y = 0; y < H - HZ; y += 6) {
        const src = HZ - 1 - y * 1.6, off = Math.sin(y * .09 + t * 3) * (2 + y * .02);
        if (src < 0) break;
        g.drawImage(wallC, 0, src, W, 6, off, HZ + y, W, 6);
      }
      g.restore();
      g.fillStyle = 'rgba(10,9,12,.35)'; g.fillRect(0, HZ, W, H - HZ);
      g.fillStyle = '#1b1a1f'; g.fillRect(0, HZ - 6, W, 10);
    },
  });
})();
