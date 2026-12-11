// ep008-r06 "Point Nemo, the loneliest spot in the ocean" — Lemo 92 Radar Sweep Documentary (clip
// mode: footage only; the Shorts pipeline adds headline, captions, watermark and end card).
// The world is black until the sweep passes: a rotating scan centred on Point Nemo lights range rings
// and returns that settle into echoes and slowly decay. The map is azimuthal-equidistant around the
// point, so the three nearest lands sit on one ring at their true bearings (computed: Ducie Island
// 357°, Motu Nui 31.5°, Maher Island, Antarctica 182°; each ~2,688 km). One warm accent: the target.
(() => {
  const { W, H, TAU, clamp, lerp, seg, eo, eio } = L;
  const ECHO = [179, 219, 255], WARM = '#F2C48D', T1 = '#EEF2F6', T2 = '#C4CED8', T3 = '#96A2B0';
  const CX = 520, CY = 870, KM = 330 / 2688; // px per km: the land ring at 330 px
  const LANDS = [{ name: 'DUCIE ISLAND', dir: 'NORTH', b: 356.9 }, { name: 'MOTU NUI', dir: 'NE · NEAR EASTER IS.', b: 31.5 }, { name: 'ANTARCTICA', dir: 'SOUTH · MAHER ISLAND', b: 182.1 }];
  let S;
  const rgba = (a) => `rgba(${ECHO[0]},${ECHO[1]},${ECHO[2]},${a})`;
  const P = (b, r) => [CX + Math.sin(b * Math.PI / 180) * r, CY - Math.cos(b * Math.PI / 180) * r];
  // the sweep angle (degrees, clockwise from north): a steady drift plus a surge on each beat
  const sweepAt = t => { const beat = t / .5, k = Math.floor(beat), f = beat - k; return (t * 40 + (k + (1 - Math.pow(1 - f, 3))) * 14) % 360; };
  const sinceSwept = (t, b) => { const a = sweepAt(t); let d = (a - b + 720) % 360; return d / (40 + 28); }; // seconds since the sweep passed bearing b (approx.)
  // written on by a scan bar: a clip growing left to right with a bright leading edge
  function scanText(g, s, x, y, size, p, col = T2, font = 'Mono', weight = '300', track = 2) {
    if (p <= 0) return; L.font(g, size, font, weight); g.letterSpacing = track + 'px'; g.textAlign = 'left'; g.textBaseline = 'middle';
    const w = g.measureText(s).width, e = w * clamp(p); g.save(); g.beginPath(); g.rect(x - 2, y - size, e + 2, size * 2); g.clip(); g.fillStyle = col; g.fillText(s, x, y); g.restore();
    if (p < 1) { g.fillStyle = T1; g.fillRect(x + e, y - size * .7, 1.5, size * 1.4); } g.letterSpacing = '0px';
  }

  L.film({
    fonts: [['Mono', 'jetbrains.ttf', { weight: '100 800' }], ['Sans', 'plexsans.ttf', { weight: '100 700' }]],
    setup() {
      const sg = L.D.segments, T = p => L.T(p, sg.item[0] - .1);
      S = { T: { want: T('Want to'), head: T('Head to'), far: T("It's the spot"), km: T("It's about"), ducie: T('Ducie'), motu: T('Motu'), ant: T('Antarctica'), name: T('Its name'), verne: T('Jules'), cta: sg.cta[0] } };
      const r = L.rng(3); S.waves = Array.from({ length: 260 }, () => [r() * 360, 40 + r() * 520, r()]); // sea clutter
    },
    draw(g, t) {
      const T = S.T, a = sweepAt(t);
      g.fillStyle = '#000'; g.fillRect(0, 0, W, H);
      // range rings (every 500 km) and the bearing spokes: echoes that persist faintly
      const ringP = seg(t, 0, 2.5);
      for (let km = 500; km <= 3500; km += 500) { const r = km * KM; if (r > 440) break; g.strokeStyle = rgba(km === 2500 ? .32 : .18); g.lineWidth = 1.2; g.beginPath(); g.arc(CX, CY, r, -Math.PI / 2, -Math.PI / 2 + TAU * ringP); g.stroke(); }
      for (let b = 0; b < 360; b += 30) { const [x, y] = P(b, 440); g.strokeStyle = rgba(.08); g.beginPath(); g.moveTo(CX, CY); g.lineTo(x, y); g.stroke(); }
      // sea clutter returns: bright when swept, decaying after
      for (const [b, r, k] of S.waves) { const s = sinceSwept(t, b), v = Math.exp(-s * 2.2) * (.25 + .5 * k); if (v < .02 || r > 430) continue; const [x, y] = P(b, r); g.fillStyle = rgba(v); g.fillRect(x - 2, y - 1, 5, 2); }
      // the sweep: a white front with a fading wedge behind it
      g.save(); g.translate(CX, CY); g.rotate(a * Math.PI / 180 - Math.PI / 2);
      for (let i = 0; i < 40; i++) { g.fillStyle = rgba(.09 * (1 - i / 40)); g.beginPath(); g.moveTo(0, 0); g.arc(0, 0, 440, -(i + 1) * .012, -i * .012); g.closePath(); g.fill(); }
      g.strokeStyle = '#fff'; g.lineWidth = 2; g.beginPath(); g.moveTo(0, 0); g.lineTo(440, 0); g.stroke(); g.restore();
      // bearing marks on the outer arc
      L.font(g, 18, 'Mono', '300'); g.fillStyle = T3; g.textAlign = 'center'; g.textBaseline = 'middle';
      for (const [b, s] of [[0, 'N'], [90, 'E'], [180, 'S'], [270, 'W']]) { const [x, y] = P(b, 462); g.fillText(s, x, y); }
      // the target: Point Nemo, warm, from "Head to"
      if (t > T.head) {
        const p = seg(t, T.head + .3, T.head + 1); g.fillStyle = WARM; g.beginPath(); g.arc(CX, CY, 9, 0, TAU); g.fill();
        g.strokeStyle = WARM; g.globalAlpha = .6 * (1 - (t * .8 % 1)); g.lineWidth = 2; g.beginPath(); g.arc(CX, CY, 9 + 60 * (t * .8 % 1), 0, TAU); g.stroke(); g.globalAlpha = 1;
        scanText(g, 'Point Nemo', 120, 330, 64, p, T1, 'Sans', '200', 0);
        scanText(g, '48°52.6′S  123°23.6′W', 122, 385, 20, seg(t, T.head + .8, T.head + 1.6));
      }
      if (t > T.far && t < T.km) scanText(g, 'OCEANIC POLE OF INACCESSIBILITY', 560, 385, 18, seg(t, T.far + .3, T.far + 1.3), T3);
      // the land ring at ~2,688 km and the three returns, each lit when the sweep passes its bearing
      if (t > T.km && t < T.name) {
        const p = seg(t, T.km, T.km + 1.2); g.strokeStyle = WARM; g.globalAlpha = .55; g.setLineDash([6, 8]); g.lineWidth = 1.5; g.beginPath(); g.arc(CX, CY, 330, -Math.PI / 2, -Math.PI / 2 + TAU * eo(p)); g.stroke(); g.setLineDash([]); g.globalAlpha = 1;
        scanText(g, '2,688 km', 120, 1370, 100, seg(t, T.km + .5, T.km + 1.2), T1, 'Sans', '200', 0);
        scanText(g, 'TO THE NEAREST LAND', 126, 1435, 18, seg(t, T.km + 1, T.km + 1.8));
      }
      const when = [T.ducie, T.motu, T.ant];
      LANDS.forEach((l, i) => {
        if (t < when[i] - .2) return;
        const [x, y] = P(l.b, 330), s = sinceSwept(t, l.b), v = .5 + .5 * Math.exp(-s * 1.5), q = seg(t, when[i] - .2, when[i] + .8);
        g.strokeStyle = rgba(.5 * eo(q)); g.lineWidth = 1.2; g.beginPath(); g.moveTo(CX, CY); g.lineTo(lerp(CX, x, eo(q)), lerp(CY, y, eo(q))); g.stroke();
        if (l.name === 'ANTARCTICA') { g.strokeStyle = rgba(v * .8); g.lineWidth = 3; g.beginPath(); g.arc(CX, CY + 330 + 260, 260, -Math.PI / 2 - .9 * eo(q), -Math.PI / 2 + .9 * eo(q)); g.stroke(); }
        g.fillStyle = rgba(v); g.beginPath(); g.arc(x, y, 7, 0, TAU); g.fill(); g.strokeStyle = rgba(v * .6); g.beginPath(); g.arc(x, y, 16, 0, TAU); g.stroke();
        const lx = i === 1 ? x - 340 : x + 30, ly = i === 2 ? y + 46 : i === 1 ? y + 50 : y - 40;
        scanText(g, l.name, lx, ly, 22, q, T1); scanText(g, `${l.dir} · ${l.b.toFixed(0)}°`, lx, ly + 28, 16, seg(t, when[i] + .3, when[i] + 1.1), T3);
      });
      // the name: a submarine's wireframe crossing the scope with after-images
      if (t > T.name) {
        const f = seg(t, T.name, T.cta + 3);
        for (let k = 4; k >= 0; k--) {
          const ff = Math.max(0, f - k * .025), x = lerp(-200, 1180, ff), y = CY - 220;
          g.strokeStyle = rgba(k ? .12 / k : .85); g.lineWidth = k ? 1 : 1.6;
          g.beginPath(); g.ellipse(x, y, 120, 26, 0, 0, TAU); g.moveTo(x - 20, y - 26); g.lineTo(x - 10, y - 52); g.lineTo(x + 30, y - 52); g.lineTo(x + 36, y - 26); g.moveTo(x - 120, y); g.lineTo(x - 150, y - 20); g.lineTo(x - 150, y + 20); g.closePath(); g.stroke();
        }
        scanText(g, 'NEMO · LATIN FOR "NO ONE"', 122, 1370, 20, seg(t, T.name + .6, T.name + 1.6), T2);
        scanText(g, 'JULES VERNE · 20,000 LEAGUES UNDER THE SEA', 122, 1405, 16, seg(t, T.verne, T.verne + 1.4), T3);
      }
      // reading in the corner
      scanText(g, `SWEEP ${String(Math.floor(a)).padStart(3, '0')}°   RANGE 3,500 KM`, 560, 330, 16, seg(t, .5, 1.5), T3);
    },
  });
})();
