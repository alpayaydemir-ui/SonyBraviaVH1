// ep060 Advent Day 20 "Snow Is Clear Ice" — Lemo 44 Blueprint.
// One sheet of cyanotype paper: white technical line work on uneven Prussian blue, drawn
// on in drafting order with a glowing nib (centre lines, outlines, detail, dimensions,
// balloons, labels); notes lettered by hand; one red rubber stamp for the verdict.
(() => {
  const { W, H, TAU, clamp, lerp, seg, eo, eio } = L;
  const LINE = '#E7F0F9';
  let sheet, S, nib = null;

  function makeSheet() {
    sheet = L.canvas(W, H); const x = sheet.getContext('2d'), r = L.rng(3);
    const gr = x.createLinearGradient(0, 0, W, H); gr.addColorStop(0, '#1D3F80'); gr.addColorStop(.5, '#2A58A6'); gr.addColorStop(1, '#18336B');
    x.fillStyle = gr; x.fillRect(0, 0, W, H);
    for (let i = 0; i < 60; i++) { const cx = r() * W, cy = r() * H, rr = 80 + r() * 260, g2 = x.createRadialGradient(cx, cy, 0, cx, cy, rr); g2.addColorStop(0, `rgba(${r() < .5 ? '15,35,80' : '70,110,180'},.18)`); g2.addColorStop(1, 'rgba(0,0,0,0)'); x.fillStyle = g2; x.fillRect(0, 0, W, H); }
    for (let i = 0; i < 9000; i++) { x.fillStyle = `rgba(230,240,250,${r() * .05})`; x.fillRect(r() * W, r() * H, 2, 2); }
    x.strokeStyle = 'rgba(231,240,249,.10)'; x.lineWidth = 1; // faint grid
    for (let gx = 40; gx < W; gx += 40) { x.beginPath(); x.moveTo(gx, 0); x.lineTo(gx, H); x.stroke(); }
    for (let gy = 40; gy < H; gy += 40) { x.beginPath(); x.moveTo(0, gy); x.lineTo(W, gy); x.stroke(); }
    x.strokeStyle = LINE; x.lineWidth = 3; x.strokeRect(30, 30, W - 60, H - 60); x.lineWidth = 1.2; x.strokeRect(42, 42, W - 84, H - 84);
  }
  // draw-on truncated by arc length, a glowing nib at the head
  function ink(g, pts, p, w = 3.2, dash = null) {
    if (p <= 0 || pts.length < 2) return;
    const L2 = pts.slice(1).map((q, i) => Math.hypot(q[0] - pts[i][0], q[1] - pts[i][1])), tot = L2.reduce((a, b) => a + b, 0);
    let d = tot * clamp(p); g.beginPath(); g.moveTo(...pts[0]); let hx = pts[0][0], hy = pts[0][1];
    for (let i = 0; i < L2.length; i++) {
      if (d >= L2[i]) { g.lineTo(...pts[i + 1]); d -= L2[i]; hx = pts[i + 1][0]; hy = pts[i + 1][1]; }
      else { const f = d / L2[i]; hx = lerp(pts[i][0], pts[i + 1][0], f); hy = lerp(pts[i][1], pts[i + 1][1], f); g.lineTo(hx, hy); break; }
    }
    g.strokeStyle = LINE; g.lineWidth = w; g.lineCap = 'round'; g.lineJoin = 'round'; if (dash) g.setLineDash(dash); g.stroke(); g.setLineDash([]);
    if (p < 1) nib = [hx, hy];
  }
  function letter(g, s, x, y, p, size = 46, align = 'left', font = 'Hand') {
    if (p <= 0) return; L.font(g, size, font); g.textAlign = align; g.textBaseline = 'middle';
    const w = g.measureText(s).width, x0 = align === 'center' ? x - w / 2 : align === 'right' ? x - w : x;
    g.save(); g.beginPath(); g.rect(x0 - 4, y - size, (w + 8) * clamp(p), size * 2); g.clip(); g.fillStyle = LINE; g.fillText(s, x, y); g.restore();
    if (p < 1) nib = [x0 + w * p, y];
  }
  const poly = (cx, cy, r, n, a0 = 0) => Array.from({ length: n + 1 }, (_, i) => [cx + Math.cos(a0 + i * TAU / n) * r, cy + Math.sin(a0 + i * TAU / n) * r]);
  const ln = (x0, y0, x1, y1) => [[x0, y0], [x1, y1]];
  function balloon(g, n, x, y, tx, ty, p) {
    ink(g, ln(tx, ty, x, y), seg(p, 0, .5), 1.6);
    if (p > .4) { ink(g, poly(x, y, 30, 40), seg(p, .4, .9), 2); letter(g, String(n), x, y + 2, seg(p, .7, 1), 34, 'center', 'Tech'); }
  }
  // a six-fold crystal (plate with dendrite arms), drawn in drafting order
  function crystal(g, cx, cy, R, p) {
    for (let k = 0; k < 3; k++) { const a = k * Math.PI / 3; ink(g, ln(cx - Math.cos(a) * (R + 40), cy - Math.sin(a) * (R + 40), cx + Math.cos(a) * (R + 40), cy + Math.sin(a) * (R + 40)), seg(p, 0, .25), 1.2, [18, 8, 4, 8]); }
    ink(g, poly(cx, cy, R * .38, 6), seg(p, .2, .45), 3);
    for (let k = 0; k < 6; k++) {
      const a = k * Math.PI / 3, ux = Math.cos(a), uy = Math.sin(a), px = -uy, py = ux, q = seg(p, .35 + k * .05, .6 + k * .05);
      ink(g, ln(cx + ux * R * .38, cy + uy * R * .38, cx + ux * R, cy + uy * R), q, 3.2);
      for (const f of [.55, .72, .88]) { const bx = cx + ux * R * f, by = cy + uy * R * f, bl = R * (1.05 - f) * .7; for (const sgn of [-1, 1]) ink(g, ln(bx, by, bx + (ux * .5 + px * sgn * .86) * bl, by + (uy * .5 + py * sgn * .86) * bl), seg(q, .4, 1), 2.4); }
    }
  }
  function pile(g, cx, base, n, kind, p) { // a heap of small crystals or glass shards
    const r = L.rng(kind === 'snow' ? 4 : 7);
    for (let i = 0; i < n; i++) {
      const row = Math.floor(Math.sqrt(i * 2)), x = cx + (r() - .5) * (380 - row * 40), y = base - 20 - row * 30 - r() * 12, s = 16 + r() * 10;
      const pts = kind === 'snow' ? poly(x, y, s, 6, r()) : [[x - s, y + s * .4], [x - s * .2, y - s], [x + s, y - s * .2], [x + s * .5, y + s * .8], [x - s, y + s * .4]];
      ink(g, pts, seg(p, i / n * .7, i / n * .7 + .3), 2);
    }
    ink(g, ln(cx - 200, base, cx + 200, base), seg(p, 0, .3), 2.4);
  }
  function arrow(g, pts, p, w = 3) {
    ink(g, pts, p, w);
    if (p >= 1) { const [x1, y1] = pts[pts.length - 1], [x0, y0] = pts[pts.length - 2], a = Math.atan2(y1 - y0, x1 - x0); g.beginPath(); g.moveTo(x1, y1); g.lineTo(x1 - Math.cos(a - .4) * 26, y1 - Math.sin(a - .4) * 26); g.moveTo(x1, y1); g.lineTo(x1 - Math.cos(a + .4) * 26, y1 - Math.sin(a + .4) * 26); g.stroke(); }
  }

  const shots = {
    hook(g, lt) {
      letter(g, 'FIG. 1 — SNOW', 90, 330, seg(lt, 0, .6), 54);
      ink(g, Array.from({ length: 30 }, (_, i) => [120 + i * 26, 1060 - Math.sin(i / 29 * Math.PI) * 260 - Math.sin(i * 1.3) * 8]), seg(lt, .1, 1.2), 3.5);
      ink(g, ln(100, 1062, 900, 1062), seg(lt, .1, .8), 2);
      letter(g, 'WHITE?', 500, 620, seg(lt, 1.4, 2.1), 96, 'center');
    },
    close(g, lt) {
      letter(g, 'FIG. 2 — ONE CRYSTAL, UP CLOSE', 90, 330, seg(lt, 0, .8), 46);
      crystal(g, 500, 800, 300, seg(lt, .1, 2.6));
      balloon(g, 1, 830, 470, 660, 600, seg(lt, 2.4, 3.2));
      letter(g, '1  ICE — CLEAR, LIKE GLASS', 90, 1200, seg(lt, 2.8, 3.6), 44);
    },
    piles(g, lt) {
      letter(g, 'FIG. 3 — SAME REASON', 90, 330, seg(lt, 0, .7), 50);
      pile(g, 280, 980, 30, 'snow', seg(lt, .2, 2.6));
      pile(g, 740, 980, 30, 'glass', seg(lt, .8, 3.2));
      letter(g, 'SNOW', 280, 1050, seg(lt, 1.0, 1.4), 42, 'center'); letter(g, 'CRUSHED GLASS', 740, 1050, seg(lt, 2.4, 3.0), 42, 'center');
      letter(g, '=', 510, 860, seg(lt, 3.3, 3.6), 110, 'center');
    },
    reflect(g, lt) {
      letter(g, 'FIG. 4 — ONE SURFACE', 90, 330, seg(lt, 0, .7), 50);
      ink(g, [[160, 900], [840, 900], [840, 1000], [160, 1000], [160, 900]], seg(lt, 0, .8), 3);
      for (let x = 180; x < 840; x += 28) ink(g, ln(x, 1000, x + 24, 900), seg(lt, .5, 1.2), 1); // section hatching
      arrow(g, [[230, 520], [500, 900]], seg(lt, .9, 1.6));
      arrow(g, [[500, 900], [770, 520]], seg(lt, 1.6, 2.3));
      arrow(g, [[500, 900], [610, 1180]], seg(lt, 1.9, 2.6), 2);
      letter(g, 'REFLECTED (PART)', 640, 560, seg(lt, 2.2, 2.8), 36); letter(g, 'PASSES THROUGH', 640, 1180, seg(lt, 2.5, 3), 36);
    },
    scatter(g, lt, t) {
      letter(g, 'FIG. 5 — IN A SNOWBANK', 90, 330, seg(lt, 0, .7), 50);
      const r = L.rng(11), cr = [];
      for (let i = 0; i < 16; i++) cr.push([160 + r() * 680, 560 + r() * 560, 30 + r() * 26, r()]);
      cr.forEach(([x, y, s, a], i) => ink(g, poly(x, y, s, 6, a), seg(lt, i * .05, .5 + i * .05), 2));
      // one ray bouncing between crystals and back out; then all colours alike
      const path = [[120, 470], ...cr.slice(0, 7).map(c => [c[0], c[1]]), [960, 470]];
      arrow(g, path, seg(lt, .8, 3.6), 3);
      for (const [k, name] of [[0, 'RED'], [1, 'GREEN'], [2, 'BLUE']]) {
        const y = 1210 + k * 2; letter(g, name, 120 + k * 240, 1260, seg(lt, 4.2 + k * .4, 4.6 + k * .4), 38);
        ink(g, ln(120 + k * 240, y, 300 + k * 240, y - 60), seg(lt, 4.2 + k * .4, 4.6 + k * .4), 2);
      }
      letter(g, '= WHITE', 860, 1250, seg(lt, 5.6, 6.1), 50, 'center');
    },
    verdict(g, lt) {
      crystal(g, 500, 780, 280, 1);
      const k = L.back(seg(lt, .4, .7), 2.2);
      if (k > 0) {
        g.save(); g.translate(500, 1130); g.rotate(-.12); g.scale(1.6 - .6 * k, 1.6 - .6 * k); g.globalAlpha = clamp(k * 2) * .9;
        g.strokeStyle = '#d7312a'; g.lineWidth = 8; g.strokeRect(-260, -70, 520, 140); g.lineWidth = 3; g.strokeRect(-246, -56, 492, 112);
        L.font(g, 74, 'Tech'); g.fillStyle = '#d7312a'; g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillText('CLEAR ICE', 0, 4);
        g.restore();
      }
    },
  };

  function note(g, t) {
    // the subtitle as a drawing note: a translucent box with double white rules, "NOTE" cell
    const c = L.caption(t, S.chunks); if (!c) return;
    L.font(g, 50, 'Hand'); const s = c.chunk.words.map(w => w.w).join(' '), tw = g.measureText(s).width, bw = tw + 200, x0 = 500 - bw / 2;
    g.fillStyle = 'rgba(24,51,107,.72)'; g.fillRect(x0, 1370, bw, 100);
    g.strokeStyle = LINE; g.lineWidth = 2; g.strokeRect(x0, 1370, bw, 100); g.lineWidth = 1; g.strokeRect(x0 + 6, 1376, bw - 12, 88);
    g.beginPath(); g.moveTo(x0 + 120, 1376); g.lineTo(x0 + 120, 1464); g.stroke();
    L.font(g, 26, 'Tech'); g.fillStyle = LINE; g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillText('NOTE', x0 + 63, 1420);
    L.font(g, 50, 'Hand'); g.textAlign = 'left'; let xx = x0 + 150;
    const p = clamp(c.age / .2);
    g.save(); g.beginPath(); g.rect(x0 + 140, 1370, (tw + 20) * p, 100); g.clip();
    c.chunk.words.forEach((w, i) => { g.fillStyle = i === c.active ? '#ffffff' : 'rgba(231,240,249,.78)'; g.fillText(w.w, xx, 1422); xx += g.measureText(w.w + ' ').width; });
    g.restore();
  }
  function titleBlock(g) {
    g.strokeStyle = LINE; g.lineWidth = 2; g.fillStyle = 'rgba(24,51,107,.6)';
    g.fillRect(56, 60, 300, 76); g.strokeRect(56, 60, 300, 76);
    L.font(g, 40, 'Hand'); g.fillStyle = LINE; g.textAlign = 'left'; g.textBaseline = 'middle'; g.fillText('OmniFacts', 78, 100);
    g.fillStyle = 'rgba(24,51,107,.6)'; g.fillRect(W - 316, 60, 260, 76); g.strokeRect(W - 316, 60, 260, 76);
    L.font(g, 18, 'Tech'); g.fillStyle = LINE; g.fillText('SHEET', W - 300, 80);
    L.font(g, 36, 'Tech'); g.textAlign = 'center'; g.fillText(`DAY ${L.D.day}/24`, W - 186, 110);
  }
  function endCard(g, lt) {
    crystal(g, 500, 560, 150, 1);
    letter(g, 'FOLLOW', 500, 860, seg(lt, 0, .5), 130, 'center');
    letter(g, 'OMNIFACTS', 500, 1000, seg(lt, .3, .9), 120, 'center');
    letter(g, 'for more!', 500, 1110, seg(lt, .8, 1.2), 60, 'center');
    if (lt > 1.1) { g.strokeStyle = LINE; g.lineWidth = 3; g.strokeRect(330, 1190, 340, 100); g.lineWidth = 1; g.strokeRect(338, 1198, 324, 84); L.font(g, 54, 'Tech'); g.fillStyle = LINE; g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillText('+ FOLLOW', 500, 1242); }
  }

  L.film({
    fonts: [['Hand', 'architects.ttf'], ['Tech', 'b612.ttf']],
    setup() {
      makeSheet();
      const T = L.T;
      S = {
        chunks: L.chunks(3, 20),
        scenes: [{ at: 0, p: 'hook' }, { at: T('Up close') - .1, p: 'close' }, { at: T('A pile') - .1, p: 'piles' }, { at: T('Light partly') - .1, p: 'reflect' }, { at: T('In a snowbank') - .1, p: 'scatter' }, { at: T('So snow') - .1, p: 'verdict' }],
      };
    },
    draw(g, t) {
      nib = null;
      g.fillStyle = '#0D1116'; g.fillRect(0, 0, W, H);
      // the camera reads the sheet: a slow drift
      const z = 1.02 + .015 * Math.sin(t * .2);
      g.save(); g.translate(540, 900); g.scale(z, z); g.translate(-540 + 6 * Math.sin(t * .13), -900);
      g.drawImage(sheet, 0, 0);
      if (t >= L.D.outro - .1) endCard(g, t - L.D.outro + .1);
      else { const { s, lt } = L.scene(t, S.scenes); shots[s.p](g, lt, t); }
      if (nib) { const gr = g.createRadialGradient(nib[0], nib[1], 0, nib[0], nib[1], 26); gr.addColorStop(0, 'rgba(255,255,255,.95)'); gr.addColorStop(1, 'rgba(180,220,255,0)'); g.fillStyle = gr; g.fillRect(nib[0] - 26, nib[1] - 26, 52, 52); }
      g.restore();
      titleBlock(g);
      if (t < L.D.outro - .1) note(g, t);
    },
  });
})();
