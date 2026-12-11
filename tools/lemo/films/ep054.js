// ep054 Advent Day 14 "The Longest Night of 2026" (solstice + Yalda) — Lemo 27 Gilded
// Illumination. One painted world: flat mineral pigments in firm ink outlines, white-lead
// strokes and dots, gold leaf laid in squares that only shines where a light in the
// picture crosses it; deep ultramarine night; text on vellum scrolls and plaques.
(() => {
  const { W, H, TAU, clamp, lerp, seg, eo, eio } = L;
  const P = {
    ultra: '#22379a', ultraD: '#141f5e', ultraL: '#3149b4', verm: '#c8321f', vermD: '#8e2012',
    verd: '#3f8f7a', verdD: '#285e50', rose: '#d97a8a', roseD: '#a5505f', lilac: '#8c86a3', lilacD: '#5d5876',
    ink: '#2a1a10', white: '#f4ecd8', vellum: '#efe2c4', vellumD: '#d9c69c', ochre: '#b98a3a', brown: '#5a3a1e',
  };
  const SQ = 40; // gold leaf square
  let tex = {}, S;

  // --- textures ---------------------------------------------------------------------------
  function makeTextures() {
    const r = L.rng(7);
    // granular ultramarine ground: coarse grains between a dark and a light tone
    const gr = L.canvas(W, H), x = gr.getContext('2d');
    x.fillStyle = P.ultra; x.fillRect(0, 0, W, H);
    for (let i = 0; i < 26000; i++) {
      const v = r(); x.fillStyle = v < .5 ? 'rgba(14,22,80,.55)' : v < .85 ? 'rgba(52,74,190,.45)' : 'rgba(90,110,210,.35)';
      const s = 1.5 + r() * 3.5; x.fillRect(r() * W, r() * H, s, s * (.6 + r() * .8));
    }
    tex.ground = gr;
    // gold leaf, dark and lit states (same squares)
    for (const [name, lo, hi] of [['dark', [92, 66, 26], [150, 112, 48]], ['lit', [214, 166, 70], [240, 204, 112]]]) {
      const c = L.canvas(W, H), y = c.getContext('2d'), rr = L.rng(3);
      for (let gy = 0; gy < H; gy += SQ) for (let gx = 0; gx < W; gx += SQ) {
        const v = rr(), col = lo.map((a, k) => Math.round(lerp(a, hi[k], v)));
        y.fillStyle = `rgb(${col})`; y.fillRect(gx, gy, SQ, SQ);
        y.fillStyle = `rgba(${hi.map(a => Math.min(255, a + 20))},.35)`; y.fillRect(gx, gy, SQ, 2); // overlap ridge
        y.fillStyle = 'rgba(60,35,10,.55)'; y.fillRect(gx, gy, 1.5, SQ); y.fillRect(gx, gy, SQ, 1.2); // seam
        if (rr() < .12) { y.fillStyle = 'rgba(140,50,30,.7)'; y.fillRect(gx + rr() * SQ, gy + rr() * SQ, 3, 2); } // red bole
        if (rr() < .2) { y.strokeStyle = 'rgba(60,35,10,.4)'; y.lineWidth = 1; y.beginPath(); y.moveTo(gx + rr() * SQ, gy + rr() * SQ); y.lineTo(gx + rr() * SQ, gy + rr() * SQ); y.stroke(); }
      }
      tex[name] = c;
    }
    const v = L.canvas(W, H), z = v.getContext('2d'), rv = L.rng(11);
    z.fillStyle = P.vellum; z.fillRect(0, 0, W, H);
    for (let i = 0; i < 9000; i++) { z.fillStyle = rv() < .5 ? 'rgba(170,140,90,.12)' : 'rgba(255,250,235,.18)'; z.fillRect(rv() * W, rv() * H, 2 + rv() * 4, 1 + rv() * 2); }
    tex.vellum = v;
    // patterns are created once on the main context
  }
  let pat = {};
  const pattern = (g, name) => pat[name] || (pat[name] = g.createPattern(tex[name], 'no-repeat'));

  // --- pigment & gold ---------------------------------------------------------------------
  // flat fill + darker band inside the outline + firm ink outline (+ white-lead edge)
  function shape(g, build, fill, rim, o = {}) {
    const { lw = 4, rimW = 9, hi = null } = o;
    build(g); g.fillStyle = fill; g.fill();
    g.save(); build(g); g.clip(); build(g); g.strokeStyle = rim; g.lineWidth = rimW * 2; g.stroke(); g.restore();
    if (hi) { g.save(); build(g); g.clip(); g.translate(hi[0], hi[1]); build(g); g.strokeStyle = 'rgba(244,236,216,.75)'; g.lineWidth = 3; g.stroke(); g.restore(); }
    build(g); g.strokeStyle = P.ink; g.lineWidth = lw; g.lineJoin = 'round'; g.stroke();
  }
  // light at a point (squares lit one by one, each with its own tilt)
  let lights = [];
  function lightAt(x, y) {
    let v = 0;
    for (const l of lights) {
      if (l.band != null) { const d = (y - l.band) / l.w; v += l.amt * Math.exp(-d * d); }
      else { const d = Math.hypot(x - l.x, y - l.y) / l.r; v += l.amt * Math.exp(-d * d); }
    }
    return v;
  }
  function gold(g, build, o = {}) {
    const { lw = 4, punch = false } = o;
    build(g); g.fillStyle = pattern(g, 'dark'); g.fill();
    g.save(); build(g); g.clip();
    // lit squares inside the path's box
    const m = g.getTransform(), bb = o.box;
    if (bb && lights.length) {
      const inv = m.inverse();
      for (let sy = Math.floor(bb[1] / SQ) * SQ; sy < bb[3]; sy += SQ) for (let sx = Math.floor(bb[0] / SQ) * SQ; sx < bb[2]; sx += SQ) {
        const p = m.transformPoint(new DOMPoint(sx + SQ / 2, sy + SQ / 2));
        const tilt = .45 + .55 * L.hash(sx * 7 + 3, sy * 13 + 1);
        const a = clamp(lightAt(p.x, p.y) * tilt);
        if (a < .02) continue;
        g.globalAlpha = a; g.fillStyle = pattern(g, 'lit'); g.fillRect(sx, sy, SQ, SQ);
        if (a > .85 && L.hash(sx, sy + 99) > .8) { // small star-shaped flash on the brightest squares
          g.globalAlpha = (a - .85) * 4; g.strokeStyle = '#fff3c4'; g.lineWidth = 2;
          const cx = sx + SQ / 2, cy = sy + SQ / 2; g.beginPath(); g.moveTo(cx - 10, cy); g.lineTo(cx + 10, cy); g.moveTo(cx, cy - 10); g.lineTo(cx, cy + 10); g.stroke();
        }
      }
      g.globalAlpha = 1;
    }
    g.restore();
    build(g); g.strokeStyle = P.ink; g.lineWidth = lw; g.lineJoin = 'round'; g.stroke();
    if (punch) { g.save(); build(g); g.clip(); g.restore(); }
  }
  const circle = (x, y, r) => q => { q.beginPath(); q.arc(x, y, r, 0, TAU); };
  function pearls(g, x, y, r, n, d = 3.2, a0 = 0) {
    g.fillStyle = P.white; for (let i = 0; i < n; i++) { const a = a0 + i * TAU / n; g.beginPath(); g.arc(x + Math.cos(a) * r, y + Math.sin(a) * r, d, 0, TAU); g.fill(); }
  }
  function triads(g, pts, d = 3) { g.fillStyle = P.white; for (const [x, y] of pts) for (const [dx, dy] of [[0, -4], [-4, 3], [4, 3]]) { g.beginPath(); g.arc(x + dx, y + dy, d, 0, TAU); g.fill(); } }

  // --- the painted world ------------------------------------------------------------------
  function sky(g) { g.fillStyle = pattern(g, 'ground'); g.fillRect(0, 0, W, H); }
  function stars(g, t, n = 46, y1 = 1150) {
    const r = L.rng(5);
    for (let i = 0; i < n; i++) {
      const x = 60 + r() * (W - 120), y = 140 + r() * (y1 - 140), s = 9 + r() * 9;
      const star = q => { q.beginPath(); for (let k = 0; k < 8; k++) { const a = k * Math.PI / 4, rr = k % 2 ? s * .38 : s; q.lineTo(x + Math.cos(a) * rr, y + Math.sin(a) * rr); } q.closePath(); };
      gold(g, star, { lw: 1.6, box: [x - s, y - s, x + s, y + s] });
    }
  }
  // clusters of stepped, leaning rock spires (one tall, smaller ones leaning off it)
  function spire(x, base, h, w, lean) {
    const pts = [[x - w / 2, base]], steps = 4;
    for (let i = 1; i <= steps; i++) { const f = i / steps, yy = base - h * f, xx = x - w / 2 * (1 - f) + lean * f; pts.push([xx - 8, yy + h * .05], [xx, yy]); }
    pts.push([x + lean, base - h - 10]);
    for (let i = steps; i >= 1; i--) { const f = i / steps, yy = base - h * f, xx = x + w / 2 * (1 - f) + lean * f; pts.push([xx, yy], [xx + 8, yy + h * .05]); }
    pts.push([x + w / 2, base]); return pts;
  }
  function range(g, base, seed, fill, rim, scale = 1) {
    const r = L.rng(seed);
    for (let c = 0; c < 4; c++) {
      const cx = 60 + c * 300 + r() * 80, hh = (260 + r() * 200) * scale;
      const parts = [[cx, hh, 150, (r() - .5) * 60], [cx - 110, hh * .6, 110, -40 - r() * 20], [cx + 105, hh * .5, 100, 30 + r() * 20]];
      for (const [x, h, w, lean] of parts.sort((a, b) => a[1] - b[1])) {
        const pts = spire(x, base, h, w * scale, lean);
        shape(g, q => L.path(q, pts), fill, rim, { lw: 4, rimW: 8, hi: [-4, 2] });
        triads(g, [[x + lean * .4 - 10, base - h * .55], [x + lean * .7 + 8, base - h * .8]]);
      }
    }
    g.fillStyle = fill; g.fillRect(0, base - 2, W, H - base + 2);
    g.strokeStyle = P.ink; g.lineWidth = 4; g.beginPath(); g.moveTo(0, base); g.lineTo(W, base); g.stroke();
  }
  function moon(g, x, y, r) {
    const b = q => { q.beginPath(); q.arc(x, y, r, -1.25, 1.25 + Math.PI * .0, true); q.arc(x + r * .45, y - r * .1, r * .85, 1.05, -1.05, false); q.closePath(); };
    gold(g, b, { box: [x - r, y - r, x + r, y + r], lw: 4 });
  }
  function border(g) {
    // vermilion band with a running gold fillet and white-lead pearls, ink rules
    const m = 22;
    g.fillStyle = P.verm; g.fillRect(0, 0, W, m); g.fillRect(0, H - m, W, m); g.fillRect(0, 0, m, H); g.fillRect(W - m, 0, m, H);
    g.strokeStyle = P.ink; g.lineWidth = 3; g.strokeRect(m, m, W - 2 * m, H - 2 * m); g.strokeRect(2, 2, W - 4, H - 4);
    g.fillStyle = P.white;
    for (let x = 30; x < W; x += 34) { g.beginPath(); g.arc(x, m / 2, 3, 0, TAU); g.arc(x, H - m / 2, 3, 0, TAU); g.fill(); }
    for (let y = 30; y < H; y += 34) { g.beginPath(); g.arc(m / 2, y, 3, 0, TAU); g.arc(W - m / 2, y, 3, 0, TAU); g.fill(); }
  }
  // vellum banderole (scroll) with rolled ends
  function scroll(g, x, y, w, h, open = 1) {
    const ww = w * eo(open);
    if (ww < 20) return;
    const b = q => { q.beginPath(); q.moveTo(x - ww / 2, y - h / 2); q.lineTo(x + ww / 2, y - h / 2); q.lineTo(x + ww / 2, y + h / 2); q.lineTo(x - ww / 2, y + h / 2); q.closePath(); };
    b(g); g.fillStyle = pattern(g, 'vellum'); g.fill();
    g.save(); b(g); g.clip(); b(g); g.strokeStyle = P.vellumD; g.lineWidth = 14; g.stroke(); g.restore();
    b(g); g.strokeStyle = P.ink; g.lineWidth = 3.5; g.stroke();
    for (const d of [-1, 1]) { // rolls
      const rx = x + d * ww / 2, roll = q => { q.beginPath(); q.ellipse(rx, y, 16, h / 2 + 10, 0, 0, TAU); };
      shape(g, roll, P.vellum, P.vellumD, { lw: 3.5, rimW: 6 });
      g.strokeStyle = P.ink; g.lineWidth = 2; g.beginPath(); g.ellipse(rx, y, 6, h / 2 + 2, 0, 0, TAU); g.stroke();
    }
  }
  function title(g, text, x, y, size, lt, sub = null) {
    L.font(g, size, 'FellSC');
    const w = Math.max(g.measureText(text).width + 120, 520);
    scroll(g, x, y, w, size * 1.5 + (sub ? 50 : 0), seg(lt, 0, .45));
    const wipe = seg(lt, .3, .9); if (wipe <= 0) return;
    g.save(); g.beginPath(); g.rect(x - w / 2, y - 200, w * wipe, 400); g.clip(); // pen wipe
    g.fillStyle = P.vermD; g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillText(text, x, y - (sub ? 22 : 0));
    if (sub) { L.font(g, 40, 'FellI'); g.fillStyle = P.ink; g.fillText(sub, x, y + 40); }
    g.restore();
  }

  // --- scenes -----------------------------------------------------------------------------
  const scenes = {
    night(g, lt) {
      sky(g); lights = [{ x: 820, y: 480, r: 380, amt: .35 + .25 * Math.sin(lt * 1.3) }];
      stars(g, lt); moon(g, 790, 470, 150);
      range(g, 1330, 3, P.lilac, P.lilacD, 1);
      range(g, 1520, 9, P.verd, P.verdD, .7);
      title(g, 'The Longest Night', 500, 300, 70, lt - .2);
    },
    solstice(g, lt) {
      sky(g); stars(g, lt, 30, 600);
      // holy card: a gold roundel (the year's wheel) laid, then lit by a raking light
      const cx = 500, cy = 760, R = 300;
      lights = [{ x: lerp(120, 900, eio(seg(lt, .3, 3.5))), y: lerp(500, 1000, eio(seg(lt, .3, 3.5))), r: 260, amt: 1.1 }];
      shape(g, circle(cx, cy, R + 34), P.verm, P.vermD, { lw: 5, rimW: 10 });
      pearls(g, cx, cy, R + 17, 64, 3.6);
      gold(g, circle(cx, cy, R), { box: [cx - R, cy - R, cx + R, cy + R], lw: 5 });
      // punched diaper and the dark half of the year
      g.fillStyle = 'rgba(80,45,10,.55)';
      for (let a = 0; a < TAU; a += TAU / 48) { g.beginPath(); g.arc(cx + Math.cos(a) * (R - 22), cy + Math.sin(a) * (R - 22), 3, 0, TAU); g.fill(); }
      shape(g, q => { q.beginPath(); q.arc(cx, cy, R * .62, 0, TAU); }, P.ultraD, P.ultra, { lw: 4, rimW: 8 });
      L.font(g, 120, 'FellSC'); g.fillStyle = P.white; g.textAlign = 'center'; g.textBaseline = 'middle';
      const k = seg(lt, .9, 1.5); g.globalAlpha = k; g.fillText('20:50', cx, cy - 10);
      L.font(g, 44, 'Fell'); g.fillText('Universal Time', cx, cy + 90); g.globalAlpha = 1;
      range(g, 1330, 4, P.lilac, P.lilacD, .8);
      title(g, 'Winter Solstice', 500, 300, 66, lt - .1, '21 December 2026');
    },
    earth(g, lt) {
      sky(g); stars(g, lt, 26, 1300);
      const cx = 430, cy = 800, R = 260, tilt = -23.4 * Math.PI / 180;
      // the Sun on the right, its rays lighting in turn
      const sx = 900, sy = 1180;
      lights = [{ x: sx, y: sy, r: 260, amt: .9 }];
      for (let i = 0; i < 16; i++) {
        const a = i * TAU / 16, on = seg(lt, .2 + i * .08, .5 + i * .08);
        const ray = q => { q.beginPath(); q.moveTo(sx + Math.cos(a - .09) * 105, sy + Math.sin(a - .09) * 105); q.lineTo(sx + Math.cos(a) * (150 + 30 * on), sy + Math.sin(a) * (150 + 30 * on)); q.lineTo(sx + Math.cos(a + .09) * 105, sy + Math.sin(a + .09) * 105); q.closePath(); };
        gold(g, ray, { box: [sx - 190, sy - 190, sx + 190, sy + 190], lw: 2.5 });
      }
      gold(g, circle(sx, sy, 100), { box: [sx - 100, sy - 100, sx + 100, sy + 100], lw: 4 });
      // Earth: a painted disc, tilted; the north mostly in night
      g.save(); g.translate(cx, cy); g.rotate(tilt);
      shape(g, circle(0, 0, R), P.verd, P.verdD, { lw: 5, rimW: 12, hi: [3, -3] });
      g.save(); g.beginPath(); g.arc(0, 0, R, 0, TAU); g.clip();
      shape(g, q => { q.beginPath(); q.ellipse(-60, -90, 90, 60, .4, 0, TAU); }, P.ochre, '#8a6526', { lw: 3, rimW: 6 });
      shape(g, q => { q.beginPath(); q.ellipse(90, 70, 70, 110, -.3, 0, TAU); }, P.ochre, '#8a6526', { lw: 3, rimW: 6 });
      g.restore();
      g.restore();
      // night side (away from the Sun) as the ground blue sinking over the disc
      g.save(); g.beginPath(); g.arc(cx, cy, R, 0, TAU); g.clip();
      const a = Math.atan2(sy - cy, sx - cx);
      g.translate(cx, cy); g.rotate(a); g.fillStyle = 'rgba(20,31,94,.72)'; g.fillRect(-R - 5, -R - 5, R, 2 * R + 10);
      g.restore();
      // axis and the Tropic of Capricorn, lit
      g.save(); g.translate(cx, cy); g.rotate(tilt);
      g.strokeStyle = P.ink; g.lineWidth = 4; g.beginPath(); g.moveTo(0, -R - 60); g.lineTo(0, R + 60); g.stroke();
      const tc = R * Math.sin(23.4 * Math.PI / 180), show = seg(lt, 4.4, 5.2);
      if (show > 0) { g.strokeStyle = P.verm; g.lineWidth = 9; g.beginPath(); g.ellipse(0, tc, Math.sqrt(R * R - tc * tc) * show, 16, 0, 0, TAU); g.stroke(); }
      g.restore();
      if (show > 0) {
        g.save(); g.globalAlpha = show; g.strokeStyle = P.vellum; g.lineWidth = 3; g.setLineDash([10, 10]);
        g.beginPath(); g.moveTo(sx - 110, sy - 20); g.lineTo(cx + 60, cy + tc + 30); g.stroke(); g.restore();
      }
      title(g, 'Shortest Day', 500, 300, 64, lt - .1, 'longest night in the north');
      if (lt > 4.6) title(g, 'Tropic of Capricorn', 500, 1240, 50, lt - 4.6);
    },
    yalda(g, lt) {
      sky(g); stars(g, lt, 40, 900);
      lights = [{ x: 500, y: 1000, r: 220 + 40 * Math.sin(lt * 5), amt: .85 }];
      // a house with a gold-ground arch and a lamp in it
      const hx = 500, base = 1330;
      shape(g, q => L.path(q, [[hx - 300, base], [hx - 300, 820], [hx, 640], [hx + 300, 820], [hx + 300, base]]), P.rose, P.roseD, { lw: 5, rimW: 12, hi: [-4, 3] });
      const arch = q => { q.beginPath(); q.moveTo(hx - 150, base); q.lineTo(hx - 150, 950); q.quadraticCurveTo(hx - 150, 820, hx, 780); q.quadraticCurveTo(hx + 150, 820, hx + 150, 950); q.lineTo(hx + 150, base); q.closePath(); };
      gold(g, arch, { box: [hx - 150, 780, hx + 150, base], lw: 5 });
      // the lamp
      shape(g, q => { q.beginPath(); q.ellipse(hx, 1080, 60, 26, 0, 0, TAU); }, P.verm, P.vermD, { lw: 4, rimW: 6 });
      const fl = 1 + .08 * Math.sin(lt * 9);
      shape(g, q => { q.beginPath(); q.moveTo(hx + 40, 1072); q.quadraticCurveTo(hx + 70, 1030 - 20 * fl, hx + 52, 1000 - 30 * fl); q.quadraticCurveTo(hx + 30, 1040, hx + 40, 1072); }, '#f2b23c', '#c97a1c', { lw: 3, rimW: 4 });
      range(g, base, 12, P.verd, P.verdD, .55);
      title(g, 'Yalda Night', 500, 300, 76, lt - .2, 'in Persian tradition');
    },
    table(g, lt) {
      sky(g); stars(g, lt, 24, 520);
      lights = [{ x: lerp(160, 860, eio(seg(lt, .2, 5.5))), y: 900, r: 230, amt: 1 }];
      // gold-ground cloth with a punched diaper
      const cloth = q => { q.beginPath(); q.rect(70, 620, 860, 700); };
      gold(g, cloth, { box: [70, 620, 930, 1320], lw: 5 });
      g.fillStyle = 'rgba(80,45,10,.5)';
      for (let y = 650; y < 1300; y += 44) for (let x = 100 + ((y / 44) % 2) * 22; x < 920; x += 44) { g.beginPath(); g.arc(x, y, 2.6, 0, TAU); g.fill(); }
      const T = S.T, show = w => L.spring(lt - (T[w] - S.tableAt), 10, .45);
      // pomegranates
      const p = show('pom');
      if (p > 0) for (const [x, y, r] of [[240, 860, 95], [350, 960, 70]]) {
        g.save(); g.translate(x, y); g.scale(p, p);
        shape(g, circle(0, 0, r), P.verm, P.vermD, { lw: 5, rimW: 10, hi: [-4, 4] });
        shape(g, q => L.path(q, [[-18, -r + 4], [-24, -r - 26], [-6, -r - 12], [0, -r - 30], [6, -r - 12], [24, -r - 26], [18, -r + 4]]), P.verm, P.vermD, { lw: 4, rimW: 4 });
        triads(g, [[-r * .35, -r * .3]], 3.4); g.restore();
      }
      // a slice of watermelon
      const m = show('melon');
      if (m > 0) {
        g.save(); g.translate(690, 870); g.scale(m, m);
        shape(g, q => { q.beginPath(); q.arc(0, -40, 190, .15 * Math.PI, .85 * Math.PI); q.closePath(); }, P.verd, P.verdD, { lw: 5, rimW: 8 });
        shape(g, q => { q.beginPath(); q.arc(0, -40, 160, .17 * Math.PI, .83 * Math.PI); q.closePath(); }, P.rose, P.roseD, { lw: 3, rimW: 8 });
        g.fillStyle = P.ink; for (const [x, y] of [[-60, 40], [0, 70], [60, 40], [-25, 95], [30, 100]]) { g.beginPath(); g.ellipse(x, y, 6, 10, 0, 0, TAU); g.fill(); }
        g.restore();
      }
      // a bowl of nuts
      const n = show('nuts');
      if (n > 0) {
        g.save(); g.translate(330, 1170); g.scale(n, n);
        const r = L.rng(4); for (let i = 0; i < 9; i++) shape(g, circle(-70 + r() * 140, -40 - r() * 40, 24), P.ochre, '#7c5a22', { lw: 3, rimW: 5 });
        shape(g, q => { q.beginPath(); q.moveTo(-130, -40); q.quadraticCurveTo(0, 110, 130, -40); q.closePath(); }, P.ultraL, P.ultra, { lw: 5, rimW: 8 });
        pearls(g, 0, -40, 1, 1); g.restore();
      }
      // a book of poems
      const b = show('poems');
      if (b > 0) {
        g.save(); g.translate(700, 1150); g.scale(b, b); g.rotate(-.06);
        for (const d of [-1, 1]) shape(g, q => L.path(q, [[0, -90], [d * 180, -110], [d * 180, 90], [0, 110]]), P.vellum, P.vellumD, { lw: 4, rimW: 6 });
        g.strokeStyle = P.brown; g.lineWidth = 3;
        for (const d of [-1, 1]) for (let i = 0; i < 6; i++) { g.beginPath(); g.moveTo(d * 25, -60 + i * 26); g.lineTo(d * (150 - (i % 2) * 30), -66 + i * 26); g.stroke(); }
        g.restore();
      }
      title(g, 'Stay Awake Past Midnight', 500, 300, 54, lt - .1, 'families and friends');
      if (b > 0) title(g, 'Poems by Hafez', 500, 1415 - 130, 44, lt - (T.poems - S.tableAt));
    },
    dawn(g, lt) {
      sky(g);
      // a band of light sweeps up the picture; the sun rises over the spires
      lights = [{ band: lerp(1700, 500, eio(seg(lt, 0, 2.4))), w: 260, amt: 1 }, { x: 500, y: 1100, r: 340, amt: .7 * eo(seg(lt, .6, 2)) }];
      stars(g, lt, 34, 900);
      const sy = lerp(1380, 1060, eio(seg(lt, .2, 2.2)));
      for (let i = 0; i < 20; i++) {
        const a = i * TAU / 20, on = seg(lt, .4 + i * .04, .7 + i * .04);
        const ray = q => { q.beginPath(); q.moveTo(500 + Math.cos(a - .07) * 170, sy + Math.sin(a - .07) * 170); q.lineTo(500 + Math.cos(a) * (210 + 70 * on), sy + Math.sin(a) * (210 + 70 * on)); q.lineTo(500 + Math.cos(a + .07) * 170, sy + Math.sin(a + .07) * 170); q.closePath(); };
        gold(g, ray, { box: [500 - 290, sy - 290, 500 + 290, sy + 290], lw: 2.5 });
      }
      gold(g, circle(500, sy, 165), { box: [335, sy - 165, 665, sy + 165], lw: 5 });
      range(g, 1330, 3, P.lilac, P.lilacD, 1);
      range(g, 1520, 9, P.verd, P.verdD, .7);
      title(g, 'Longer Days Ahead', 500, 300, 66, lt - .2);
    },
  };

  // --- frame ------------------------------------------------------------------------------
  function captions(g, t) {
    // the speech scroll: fixed place, fixed width, words wiped on; stays open between cues
    const c = L.caption(t, S.chunks), first = S.chunks[0].t0, last = S.chunks[S.chunks.length - 1].end;
    if (t < first - .2 || t > last + .2) return;
    scroll(g, 500, 1415, 760, 96, seg(t, first - .25, first + .15));
    if (!c) return;
    L.font(g, 54, 'Fell');
    const words = c.chunk.words.map(w => w.w), sp = g.measureText(' ').width;
    const widths = words.map(w => g.measureText(w).width), tw = widths.reduce((a, b) => a + b, 0) + sp * (words.length - 1);
    g.save(); g.beginPath(); g.rect(500 - tw / 2 - 10, 1300, (tw + 20) * clamp(c.age / .18), 230); g.clip();
    g.textBaseline = 'middle'; g.textAlign = 'left'; let xx = 500 - tw / 2;
    words.forEach((w, i) => { g.fillStyle = i === c.active ? P.verm : P.ink; g.fillText(w, xx, 1418); xx += widths[i] + sp; });
    g.restore();
  }
  function plaques(g) {
    // the corner mark and the day number as small vellum plaques in the border
    L.font(g, 36, 'Uncial'); g.textBaseline = 'middle';
    const a = 'OmniFacts', aw = g.measureText(a).width + 74;
    const pa = q => { q.beginPath(); q.rect(40, 62, aw, 64); };
    pa(g); g.fillStyle = pattern(g, 'vellum'); g.fill(); g.strokeStyle = P.ink; g.lineWidth = 3.5; g.stroke();
    gold(g, circle(68, 94, 12), { box: [56, 82, 80, 106], lw: 2.5 });
    g.fillStyle = P.vermD; g.textAlign = 'left'; g.fillText(a, 90, 96);
    const b = `Day ${L.D.day} of 24`; L.font(g, 40, 'FellSC'); const bw = g.measureText(b).width + 44;
    shape(g, q => { q.beginPath(); q.rect(W - 40 - bw, 62, bw, 64); }, P.verm, P.vermD, { lw: 3.5, rimW: 6 });
    g.fillStyle = P.white; g.textAlign = 'center'; g.fillText(b, W - 40 - bw / 2, 96);
  }
  function endCard(g, lt) {
    sky(g);
    lights = [{ x: lerp(100, 900, eio(seg(lt, 0, 2.5))), y: 820, r: 300, amt: 1 }];
    stars(g, lt, 40, 1500);
    // the end plaque: gold ground frame, vellum inside
    const fx = 120, fy = 560, fw = 760, fh = 560;
    gold(g, q => { q.beginPath(); q.rect(fx, fy, fw, fh); }, { box: [fx, fy, fx + fw, fy + fh], lw: 5 });
    const inner = q => { q.beginPath(); q.rect(fx + 40, fy + 40, fw - 80, fh - 80); };
    inner(g); g.fillStyle = pattern(g, 'vellum'); g.fill(); g.strokeStyle = P.ink; g.lineWidth = 4; g.stroke();
    const wipe = seg(lt, .1, .7);
    g.save(); g.beginPath(); g.rect(fx, fy, fw * wipe, fh); g.clip();
    g.textAlign = 'center'; g.textBaseline = 'middle';
    L.font(g, 92, 'Uncial'); g.fillStyle = P.vermD; g.fillText('Follow', 500, 720);
    L.font(g, 92, 'Uncial'); g.fillStyle = P.ultra; g.fillText('OmniFacts', 500, 840);
    L.font(g, 52, 'FellI'); g.fillStyle = P.ink; g.fillText('for more!', 500, 950);
    g.restore();
    const k = L.spring(lt - .6, 10, .45);
    if (k > 0) {
      g.save(); g.translate(500, 1260); g.scale(k, k);
      shape(g, q => { q.beginPath(); q.rect(-190, -56, 380, 112); }, P.verm, P.vermD, { lw: 4, rimW: 8 });
      pearls(g, 0, 0, 0.1, 1);
      L.font(g, 56, 'Uncial'); g.fillStyle = P.white; g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillText('+ Follow', 0, 4);
      g.restore();
    }
    border(g);
  }

  L.film({
    fonts: [['Uncial', 'uncial.ttf'], ['Fell', 'fell.ttf'], ['FellI', 'fell-italic.ttf'], ['FellSC', 'fell-sc.ttf']],
    setup(g) {
      makeTextures();
      const ws = L.D.words, i = ws.findIndex(w => w.w === 'twenty');
      if (i >= 0 && ws[i + 1]) { ws[i].w = '20:50,'; ws[i].t1 = ws[i + 1].t1; ws.splice(i + 1, 1); }
      const T = L.T;
      S = { chunks: L.chunks(3, 22), tableAt: T('Families') - .1 };
      S.T = { pom: T('pomegranates'), melon: T('watermelon'), nuts: T('nuts'), poems: T('poems') };
      S.scenes = [
        { at: 0, p: 'night' },
        { at: T('The winter') - .1, p: 'solstice' },
        { at: T('In the Northern') - .1, p: 'earth' },
        { at: T('In Persian') - .1, p: 'yalda' },
        { at: S.tableAt, p: 'table' },
        { at: T('And from here') - .1, p: 'dawn' },
      ];
    },
    draw(g, t) {
      if (t >= L.D.outro - .1) { endCard(g, t - L.D.outro + .1); plaques(g); return; }
      const { s, lt } = L.scene(t, S.scenes);
      const z = 1 + .03 * eio(Math.min(lt / 6, 1)); // a slow, calm push
      g.save(); g.translate(500, 900); g.scale(z, z); g.translate(-500, -900);
      scenes[s.p](g, lt);
      g.restore();
      border(g); plaques(g); captions(g, t);
    },
  });
})();
