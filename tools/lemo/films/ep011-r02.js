// ep011-r02 "Saturn could float in a bathtub" — Lemo 40 Bauhaus Shapes (clip mode: footage only;
// the Shorts pipeline adds headline, captions, watermark and end card).
// Told only with circles, squares, triangles, arcs and lines in opaque colour on matte paper; every
// shape is an amount drawn to scale (Saturn 9.1x Earth's width; density 0.687 vs water 1.0 as square
// areas; a sphere of that density floats 1.255 radii deep; rings out to ~4.7 Saturn radii; a 10.7 h
// day as a share of a 24 h disc). Roles: Earth = protagonist dot, water = the one field, Saturn = pivot.
(() => {
  const { W, H, TAU, clamp, lerp, seg, eo, eio } = L;
  const PAPER = '#F6F1E6', PROT = '#D4472A', FIELD = '#2138C8', PIVOT = '#F2BE2E', SEC = '#D5DCEE', INK = '#161C3A';
  let S;
  const disc = (g, x, y, r, c) => { if (r <= 0) return; g.fillStyle = c; g.beginPath(); g.arc(x, y, r, 0, TAU); g.fill(); };
  const line = (g, x0, y0, x1, y1, p = 1, w = 3, c = INK) => { if (p <= 0) return; g.strokeStyle = c; g.lineWidth = w; g.beginPath(); g.moveTo(x0, y0); g.lineTo(lerp(x0, x1, p), lerp(y0, y1, p)); g.stroke(); };
  // letters rise out of a slot on their baseline
  function rise(g, s, x, y, size, p, weight = 800, c = INK, track = -4, align = 'center') {
    if (p <= 0) return; L.font(g, size, 'Jost', String(weight)); g.letterSpacing = track + 'px'; g.textAlign = align; g.textBaseline = 'alphabetic';
    g.save(); g.beginPath(); g.rect(0, y - size * 1.1, W, size * 1.35); g.clip(); g.fillStyle = c; g.fillText(s, x, y + size * (1 - eo(clamp(p)))); g.restore(); g.letterSpacing = '0px';
  }
  function grid(g, p) { // construction lines draw first, then retract
    if (p <= 0 || p >= 1) return; const a = Math.sin(p * Math.PI);
    g.strokeStyle = 'rgba(22,28,58,.18)'; g.lineWidth = 1.5;
    for (const x of [140, 540, 940]) { g.beginPath(); g.moveTo(x, 300); g.lineTo(x, 300 + 1000 * a); g.stroke(); }
    for (const y of [420, 820, 1220]) { g.beginPath(); g.moveTo(100, y); g.lineTo(100 + 880 * a, y); g.stroke(); }
  }
  function water(g, top, p) { g.fillStyle = FIELD; g.fillRect(100, lerp(1300, top, eo(p)), 880, 1300 - lerp(1300, top, eo(p))); }
  function saturn(g, x, y, r, ring = 1, tilt = .16) {
    if (ring > 0) { g.strokeStyle = SEC; g.lineWidth = r * .22; g.beginPath(); g.ellipse(x, y, r * 2.1 * ring, r * 2.1 * ring * tilt * 2.2, -.12, Math.PI, TAU); g.stroke(); }
    disc(g, x, y, r, PIVOT);
    if (ring > 0) { g.beginPath(); g.ellipse(x, y, r * 2.1 * ring, r * 2.1 * ring * tilt * 2.2, -.12, 0, Math.PI); g.stroke(); g.strokeStyle = INK; g.lineWidth = 2; g.beginPath(); g.ellipse(x, y, r * 2.1 * ring, r * 2.1 * ring * tilt * 2.2, -.12, 0, TAU); g.stroke(); }
  }

  L.film({
    fonts: [['Jost', 'jost.ttf', { weight: '100 900' }]],
    setup() {
      const sg = L.D.segments, T = p => L.T(p, sg.item[0] - .1);
      S = { T: { sat: T('Saturn is'), nine: T('nine times'), yet: T('Yet'), dens: T('density'), so: T('So,'), float: T('float in'), rings: T('Its rings'), stretch: T('stretch'), main: T('But in'), feet: T('30 feet'), day: T('And one'), cta: sg.cta[0] } };
    },
    draw(g, t) {
      const T = S.T; g.fillStyle = PAPER; g.fillRect(0, 0, W, H);
      if (t < T.sat) {
        // point -> line -> plane: a dot draws the water line, the line becomes the tub's water
        grid(g, seg(t, 0, 2.4)); const p = eio(seg(t, .3, 1.8));
        line(g, 140, 1000, lerp(140, 940, p), 1000, 1, 4); disc(g, lerp(140, 940, p), 1000, 26, PROT);
        if (t > 1.9) { water(g, 1000, seg(t, 1.9, 2.8)); disc(g, 540, 1000 - 80 + 10 * Math.sin(t * 2), 120 * eo(seg(t, 2.2, 3)), PIVOT); }
      } else if (t < T.yet) {
        // widths to scale: Earth d = 58 px, Saturn d = 9.1 x 58 = 528 px
        const p = eio(seg(t, T.sat, T.sat + 1.2)), d = 58;
        grid(g, seg(t, T.sat, T.sat + 2));
        disc(g, 540, 820, 9.1 * d / 2 * p, PIVOT); disc(g, 540 + 9.1 * d / 2 + 70, 1110, d / 2, PROT);
        line(g, 540 - 9.1 * d / 2, 1130, 540 + 9.1 * d / 2, 1130, seg(t, T.nine, T.nine + .8), 3);
        rise(g, '9×', 540, 520, 200, seg(t, T.nine, T.nine + .5)); rise(g, 'WIDER THAN EARTH', 540, 1210, 40, seg(t, T.nine + .3, T.nine + .9), 300, INK, 14);
      } else if (t < T.so) {
        // density as square areas: water 1.00, Saturn 0.687 (side x sqrt(0.687))
        const s = 380, p = eo(seg(t, T.yet, T.yet + .8)), q = eo(seg(t, T.dens - .2, T.dens + .6));
        g.fillStyle = FIELD; g.fillRect(140, 1100 - s * p, s, s * p);
        const s2 = s * Math.sqrt(.687); g.fillStyle = PIVOT; g.fillRect(560, 1100 - s2 * q, s2, s2 * q);
        line(g, 120, 1100, 960, 1100, seg(t, T.yet, T.yet + .6), 4);
        rise(g, '1.00', 140 + s / 2, 1060, 90, seg(t, T.yet + .4, T.yet + 1), 800, PAPER);
        rise(g, '0.69', 560 + s2 / 2, 1060, 90, seg(t, T.dens + .3, T.dens + .9), 800, INK);
        rise(g, 'WATER', 140 + s / 2, 1170, 36, seg(t, T.yet + .6, T.yet + 1.2), 300, INK, 12); rise(g, 'SATURN', 560 + s2 / 2, 1170, 36, seg(t, T.dens + .5, T.dens + 1.1), 300, INK, 12);
        rise(g, 'g/cm³  ·  average density', 540, 520, 34, seg(t, T.dens + .8, T.dens + 1.4), 500, INK, 2);
      } else if (t < T.rings) {
        // the bathtub: a sphere of 0.687 floats 1.255 radii deep
        const R = 190, wl = 900, bob = 8 * Math.sin(t * 1.8), cy = wl + 1.255 * R - R + bob;
        const fall = eio(seg(t, T.so, T.so + 1.2)), y = lerp(380, cy, fall);
        water(g, wl, seg(t, T.so, T.so + .6));
        g.save(); g.beginPath(); g.rect(0, 0, W, wl); g.clip(); saturn(g, 540, y, R, 0); g.restore();
        g.save(); g.beginPath(); g.rect(0, wl, W, H); g.clip(); g.globalAlpha = .55; disc(g, 540, y, R, PIVOT); g.globalAlpha = 1; g.restore();
        line(g, 100, wl, 980, wl, 1, 4);
        // the tub: a pivot-coloured base and walls as thick ink bars
        g.fillStyle = INK; g.fillRect(90, 760, 10, 560); g.fillRect(980, 760, 10, 560); g.fillRect(90, 1300, 900, 12);
        rise(g, 'FLOATS', 540, 520, 130, seg(t, T.float, T.float + .5)); rise(g, 'IN A BATHTUB BIG ENOUGH', 540, 600, 34, seg(t, T.float + .4, T.float + 1), 300, INK, 12);
      } else if (t < T.main) {
        // rings to scale: outer edge ~175,000 mi = 4.67 Saturn radii
        const r = 84, k = eo(seg(t, T.stretch - .3, T.stretch + 1.4)), ro = r * 4.67 * k;
        grid(g, seg(t, T.rings, T.rings + 2.2));
        g.strokeStyle = SEC; g.lineWidth = 2; for (let f = 1.25; f <= 4.67; f += .17) { if (r * f > ro) break; g.beginPath(); g.ellipse(540, 860, r * f, r * f * .28, 0, 0, TAU); g.stroke(); }
        g.fillStyle = 'rgba(213,220,238,.45)'; g.beginPath(); g.ellipse(540, 860, Math.max(r * 1.25, ro), Math.max(r * 1.25, ro) * .28, 0, 0, TAU); g.ellipse(540, 860, r * 1.25, r * 1.25 * .28, 0, 0, TAU, true); g.fill();
        disc(g, 540, 860, r, PIVOT);
        line(g, 540, 1000, 540 + ro, 1000, 1, 3); disc(g, 540 + ro, 1000, 10, PROT);
        rise(g, '175,000', 540, 560, 150, seg(t, T.stretch + .8, T.stretch + 1.3)); rise(g, 'MILES OF RING', 540, 640, 36, seg(t, T.stretch + 1.1, T.stretch + 1.6), 300, INK, 14);
      } else if (t < T.day) {
        // edge-on: the same rings as one line; about 30 ft tall
        const p = eio(seg(t, T.main, T.main + 1));
        disc(g, 540, 860, 84, PIVOT); g.fillStyle = INK; g.fillRect(lerp(540, 160, p), 858, lerp(0, 760, p), 3);
        rise(g, '30 ft', 540, 560, 170, seg(t, T.feet, T.feet + .5)); rise(g, 'TALL · MAIN RINGS, TYPICALLY', 540, 640, 34, seg(t, T.feet + .3, T.feet + .9), 300, INK, 10);
        // a magnifier ring and its tiny bar
        if (t > T.feet + .6) { g.strokeStyle = INK; g.lineWidth = 3; g.beginPath(); g.arc(800, 1080, 110 * eo(seg(t, T.feet + .6, T.feet + 1.1)), 0, TAU); g.stroke(); line(g, 720, 880, 760, 1000, 1, 2); g.fillStyle = SEC; g.fillRect(700, 1076, 200, 8); }
      } else {
        // a day as a share: Earth's 24 h disc vs Saturn's 10.7 h sector of the same disc
        const R = 210, p = eio(seg(t, T.day, T.day + 1.2)), a0 = -Math.PI / 2;
        g.strokeStyle = INK; g.lineWidth = 3; g.beginPath(); g.arc(540, 860, R, 0, TAU); g.stroke();
        g.fillStyle = PIVOT; g.beginPath(); g.moveTo(540, 860); g.arc(540, 860, R, a0, a0 + TAU * 10.7 / 24 * p); g.closePath(); g.fill();
        disc(g, 540, 860 - R - 40, 18, PROT);
        rise(g, '10.7 h', 540, 520, 160, seg(t, T.day + .9, T.day + 1.4)); rise(g, 'ONE SATURN DAY  ·  24 h EARTH', 540, 1180, 34, seg(t, T.day + 1.2, T.day + 1.8), 300, INK, 8);
        if (t > T.cta) { const f = eio(seg(t, T.cta, T.cta + 1.5)); g.fillStyle = PAPER; g.globalAlpha = f; g.fillRect(0, 0, W, H); g.globalAlpha = 1; saturn(g, 540, 860, 150 * f, f); }
      }
    },
  });
})();
