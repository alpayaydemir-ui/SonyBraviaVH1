// ep053 Advent Day 13 "The Real Candy Cane Story" — Lemo 34 Pop Art.
// Four plates (red, yellow, blue, key) on paper; Ben-Day dots fixed in page space at 45°;
// plates slightly out of register; every shot one whole poster; labels on paper slips.
(() => {
  const { W, H, TAU, clamp, lerp, seg, eo, eio, back } = L;
  const C = { red: '#E4232B', yel: '#FFD21F', blue: '#1E62B0', key: '#141414', paper: '#F8F2E2' };
  const pats = {};
  // dot screen: colour dots of radius r (cell 26 px) at 45°, transparent between
  const dots = (g, color, r, cell = 26) => {
    const k = `${color}${r}${cell}`;
    if (!pats[k]) {
      const c = L.canvas(cell, cell), x = c.getContext('2d');
      x.fillStyle = color; x.beginPath(); x.arc(cell / 2, cell / 2, r, 0, TAU); x.fill();
      const p = g.createPattern(c, 'repeat'); p.setTransform(new DOMMatrix().rotate(45)); pats[k] = p;
    }
    return pats[k];
  };
  const fillDots = (g, color, r, cell) => { g.fillStyle = dots(g, color, r, cell); g.fill(); };

  // --- type -------------------------------------------------------------------------------
  // headline: offset shadow in another plate, black outline, plate fill
  function headline(g, text, x, y, size, fill, shadow, k = 1, font = 'Anton') {
    g.save(); g.translate(x, y); g.scale(k, k);
    L.font(g, size, font); g.textAlign = 'center'; g.textBaseline = 'middle'; g.lineJoin = 'round';
    g.fillStyle = shadow; g.fillText(text, size * .07, size * .07);
    g.strokeStyle = C.key; g.lineWidth = size * .09; g.strokeText(text, 0, 0);
    g.fillStyle = fill; g.fillText(text, -3, -2);
    g.restore();
  }
  // a paper slip with a black frame and a plate-coloured block behind; printed in fast
  function slip(g, lines, x, y, t, o = {}) {
    const { plate = C.red, tilt = -.03, w = null, size = 76, sub = 40, out = 1e9 } = o;
    const pin = seg(t, 0, .35), gone = seg(t, out, out + .3);
    if (pin <= 0 || gone >= 1) return;
    L.font(g, size, 'Archivo');
    const tw = w || Math.max(...lines.map((l, i) => { L.font(g, i ? sub : size, 'Archivo'); return g.measureText(l).width; })) + 70;
    const th = size * 1.15 + (lines.length - 1) * sub * 1.35 + 44;
    g.save(); g.translate(x - eio(gone) * 1400, y); g.rotate(tilt);
    const s = 1 + .12 * (1 - eo(pin)); g.scale(s, s);
    const off = 16 + 26 * (1 - eo(pin));
    g.fillStyle = plate; g.fillRect(-tw / 2 + off, -th / 2 + off, tw, th);
    g.fillStyle = C.paper; g.fillRect(-tw / 2, -th / 2, tw, th);
    g.strokeStyle = C.key; g.lineWidth = 6; g.strokeRect(-tw / 2, -th / 2, tw, th);
    g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillStyle = C.key;
    let yy = -th / 2 + 22 + size * .6;
    lines.forEach((l, i) => {
      L.font(g, i ? sub : size, 'Archivo'); g.fillStyle = i ? C.blue : C.key;
      g.fillText(l, 0, yy); yy += i ? sub * 1.35 : size * .62 + sub * .95;
    });
    g.restore();
  }

  // --- props ------------------------------------------------------------------------------
  // centre line of a cane of length len: straight stem, then a hook bent by `bend` (0..1)
  function canePts(len, bend) {
    const R = len * .16, hook = Math.PI * R, stem = len - hook, pts = [];
    for (let i = 0; i <= 20; i++) pts.push([0, stem - stem * i / 20]);
    const a1 = Math.PI * bend, n = 28;
    for (let i = 1; i <= n; i++) { const a = a1 * i / n; pts.push([-R + R * Math.cos(a), -R * Math.sin(a)]); }
    const rest = hook * (1 - bend); // the unbent rest goes on along the tangent
    if (rest > 1) {
      const [ex, ey] = pts[pts.length - 1], tx = -Math.sin(a1), ty = -Math.cos(a1);
      pts.push([ex + tx * rest, ey + ty * rest]);
    }
    return pts;
  }
  function cane(g, x, y, len, o = {}) {
    const { rot = 0, bend = 1, wid = len * .085, striped = true, white = C.paper, stripe = C.red, reg = [5, 3] } = o;
    const pts = canePts(len, bend);
    g.save(); g.translate(x, y); g.rotate(rot); g.lineCap = 'round'; g.lineJoin = 'round';
    L.path(g, pts, false);
    g.strokeStyle = C.key; g.lineWidth = wid + 14; g.stroke();
    g.strokeStyle = white; g.lineWidth = wid; g.stroke();
    if (striped) {
      g.save(); g.translate(reg[0], reg[1]); L.path(g, pts, false);
      g.lineCap = 'butt'; g.setLineDash([wid * .75, wid * .75]); g.strokeStyle = stripe; g.lineWidth = wid * .92; g.stroke();
      g.restore();
    }
    g.restore();
  }
  function cathedral(g, x, y, s) {
    g.save(); g.translate(x, y); g.scale(s, s);
    const shape = q => {
      q.beginPath();
      for (const cx of [-150, 150]) { // two towers with spires
        q.moveTo(cx - 70, 0); q.lineTo(cx - 70, -420); q.lineTo(cx - 52, -440); q.lineTo(cx, -760);
        q.lineTo(cx + 52, -440); q.lineTo(cx + 70, -420); q.lineTo(cx + 70, 0); q.closePath();
      }
      q.moveTo(-80, 0); q.lineTo(-80, -300); q.lineTo(0, -380); q.lineTo(80, -300); q.lineTo(80, 0); q.closePath();
    };
    g.save(); g.translate(8, 6); shape(g); g.fillStyle = C.red; g.fill(); g.restore();
    shape(g); fillDots(g, C.blue, 7, 22);
    shape(g); g.strokeStyle = C.key; g.lineWidth = 9; g.lineJoin = 'round'; g.stroke();
    // rose window and lancet windows
    g.fillStyle = C.yel; g.strokeStyle = C.key; g.lineWidth = 7;
    g.beginPath(); g.arc(0, -220, 46, 0, TAU); g.fill(); g.stroke();
    for (const cx of [-150, 150]) for (const yy of [-330, -170]) {
      g.beginPath(); g.moveTo(cx - 22, yy + 70); g.lineTo(cx - 22, yy); g.quadraticCurveTo(cx, yy - 40, cx + 22, yy); g.lineTo(cx + 22, yy + 70); g.closePath(); g.fill(); g.stroke();
    }
    g.restore();
  }
  function book(g, x, y, s) {
    g.save(); g.translate(x, y); g.scale(s, s); g.lineJoin = 'round';
    const page = d => { g.beginPath(); g.moveTo(0, 20); g.quadraticCurveTo(d * 170, -30, d * 360, 0); g.lineTo(d * 360, 300); g.quadraticCurveTo(d * 170, 270, 0, 320); g.closePath(); };
    g.fillStyle = C.red; g.fillRect(-380 + 12, 10 + 12, 760, 330);
    for (const d of [-1, 1]) { page(d); g.fillStyle = C.paper; g.fill(); g.strokeStyle = C.key; g.lineWidth = 8; g.stroke(); }
    g.fillStyle = C.key;
    for (const d of [-1, 1]) for (let i = 0; i < 7; i++) { const yy = 60 + i * 32; g.fillRect(d > 0 ? 40 : -320, yy, 280 - (i % 3) * 40, 9); }
    g.restore();
  }
  function gear(g, x, y, r, teeth, a, fill) {
    g.save(); g.translate(x, y); g.rotate(a); g.beginPath();
    for (let i = 0; i < teeth * 2; i++) {
      const a0 = i * Math.PI / teeth, rr = i % 2 ? r * .82 : r;
      g.lineTo(Math.cos(a0 - .12) * rr, Math.sin(a0 - .12) * rr); g.lineTo(Math.cos(a0 + .12) * rr, Math.sin(a0 + .12) * rr);
    }
    g.closePath(); g.fillStyle = fill; g.fill(); g.strokeStyle = C.key; g.lineWidth = 9; g.lineJoin = 'round'; g.stroke();
    g.beginPath(); g.arc(0, 0, r * .3, 0, TAU); g.fillStyle = C.paper; g.fill(); g.stroke();
    g.restore();
  }

  // --- posters ----------------------------------------------------------------------------
  function ground(g, color, dotColor, r) {
    g.fillStyle = color; g.fillRect(-200, -200, W + 400, H + 400);
    if (dotColor) { g.beginPath(); g.rect(-200, -200, W + 400, H + 400); fillDots(g, dotColor, r); }
  }
  let S;
  const posters = {
    hook(g, lt, t) {
      ground(g, C.yel, C.red, 5);
      g.fillStyle = C.paper; g.beginPath(); g.arc(470, 820, 380, 0, TAU); g.fill();
      g.strokeStyle = C.key; g.lineWidth = 8; g.stroke();
      // first stamp, then copies stamped around it
      const k = L.back(seg(lt, 0, .35));
      cane(g, 520, 620 + 40 * (1 - k), 520, { rot: .18 });
      [[150, 560, -.5], [800, 1000, .6], [170, 1030, .3], [820, 520, -.2]].forEach(([x, y, r], i) => {
        if (lt > .6 + i * .25) cane(g, x, y, 230, { rot: r, stripe: i % 2 ? C.blue : C.red });
      });
      headline(g, 'CANDY CANES:', 470, 300, 130, C.paper, C.blue, 1);
      headline(g, 'WHERE FROM?', 470, 1240, 140, C.red, C.blue, L.back(seg(lt, .9, 1.3)));
    },
    cologne(g, lt, t) {
      ground(g, C.blue, null);
      g.fillStyle = C.yel; g.beginPath(); g.arc(470, 640, 330, 0, TAU); g.fill();
      g.beginPath(); g.arc(470, 640, 330, 0, TAU); fillDots(g, C.red, 6);
      g.strokeStyle = C.key; g.lineWidth = 8; g.beginPath(); g.arc(470, 640, 330, 0, TAU); g.stroke();
      cathedral(g, 470, 1150, 1.0 + .03 * lt);
      g.fillStyle = C.paper; g.fillRect(-50, 1150, W + 100, 300); g.strokeStyle = C.key; g.lineWidth = 8; g.beginPath(); g.moveTo(-50, 1150); g.lineTo(W + 50, 1150); g.stroke();
      slip(g, ['COLOGNE CATHEDRAL', 'a popular story'], 470, 260, lt - .3, { plate: C.red, tilt: -.035, size: 64 });
    },
    bend(g, lt, t) {
      ground(g, C.paper, C.blue, 4);
      g.fillStyle = C.red; g.fillRect(90, 300, 760, 1000); g.strokeStyle = C.key; g.lineWidth = 8; g.strokeRect(90, 300, 760, 1000);
      g.beginPath(); g.rect(90, 300, 760, 1000); fillDots(g, C.yel, 6);
      const b = eio(seg(lt, .4, 1.6));
      [[300, -.08], [470, 0], [640, .08]].forEach(([x, r], i) => cane(g, x, 820, 520, { rot: r, bend: b, striped: false }));
      slip(g, ['SUGAR STICKS', 'bent into crooks'], 470, 1180, lt - .9, { plate: C.blue, tilt: .03, size: 64 });
    },
    unproven(g, lt, t) {
      posters.cologne(g, lt + 3, t);
      const k = L.back(seg(lt, .1, .4), 2.4);
      g.save(); g.translate(470, 760); g.rotate(-.18); g.scale(1.6 - .6 * k, 1.6 - .6 * k); g.globalAlpha = clamp(k * 3);
      g.fillStyle = C.yel; g.fillRect(-370 + 18, -110 + 18, 740, 220);
      g.fillStyle = C.paper; g.fillRect(-370, -110, 740, 220); g.strokeStyle = C.key; g.lineWidth = 10; g.strokeRect(-370, -110, 740, 220);
      headline(g, 'UNPROVEN', 0, 6, 170, C.red, C.yel, 1);
      g.restore();
    },
    white(g, lt, t) {
      ground(g, C.red, C.yel, 4);
      g.fillStyle = C.paper; g.beginPath(); g.arc(470, 820, 360, 0, TAU); g.fill(); g.strokeStyle = C.key; g.lineWidth = 8; g.stroke();
      const k = L.back(seg(lt, .1, .5));
      g.save(); g.translate(470, 820); g.rotate(-.6 + .1 * k); g.scale(k, k);
      g.lineCap = 'round'; g.strokeStyle = C.key; g.lineWidth = 70; g.beginPath(); g.moveTo(0, -300); g.lineTo(0, 300); g.stroke();
      g.strokeStyle = '#fffdf6'; g.lineWidth = 54; g.stroke(); g.restore();
      slip(g, ['FIRST: A PLAIN', 'white sugar stick'], 470, 300, lt - .4, { plate: C.blue, tilt: -.03, size: 72 });
    },
    y1844(g, lt, t) {
      ground(g, C.blue, C.yel, 3.5);
      headline(g, '1844', 470, 520, 330, C.yel, C.red, L.back(seg(lt, 0, .35)));
      book(g, 470, 760, 1.05);
      cane(g, 520, 940, 330, { rot: Math.PI / 2 - .12, bend: 0, stripe: C.red });
      slip(g, ['STRIPED PEPPERMINT', 'in a cookbook'], 470, 1210, lt - 1.2, { plate: C.red, tilt: .03, size: 62 });
    },
    y1919(g, lt, t) {
      ground(g, C.yel, C.blue, 4);
      headline(g, '1919', 470, 660, 360, C.red, C.blue, L.back(seg(lt, 0, .35)));
      // a small candy shop facade
      g.save(); g.translate(470, 1080); g.lineJoin = 'round';
      g.fillStyle = C.blue; g.fillRect(-300 + 12, -150 + 12, 600, 300);
      g.fillStyle = C.paper; g.fillRect(-300, -150, 600, 300); g.strokeStyle = C.key; g.lineWidth = 8; g.strokeRect(-300, -150, 600, 300);
      for (let i = 0; i < 8; i++) { g.fillStyle = i % 2 ? C.paper : C.red; g.beginPath(); g.moveTo(-300 + i * 75, -150); g.lineTo(-300 + (i + 1) * 75, -150); g.lineTo(-300 + (i + 1) * 75 - 10, -80); g.lineTo(-300 + i * 75 - 10, -80); g.closePath(); g.fill(); g.stroke(); }
      g.fillStyle = C.yel; g.fillRect(-60, -20, 120, 170); g.strokeRect(-60, -20, 120, 170);
      g.fillRect(-250, -40, 140, 110); g.strokeRect(-250, -40, 140, 110); g.fillRect(110, -40, 140, 110); g.strokeRect(110, -40, 140, 110);
      g.restore();
      slip(g, ['ALBANY, GEORGIA', 'Bob McCormack'], 470, 260, lt - 1.4, { plate: C.red, tilt: -.03, size: 70 });
    },
    machine(g, lt, t) {
      ground(g, C.paper, C.red, 4);
      g.fillStyle = C.blue; g.fillRect(60, 380, 820, 820); g.strokeStyle = C.key; g.lineWidth = 8; g.strokeRect(60, 380, 820, 820);
      gear(g, 330, 700, 190, 12, lt * 1.1, C.yel);
      gear(g, 610, 640, 120, 9, -lt * 1.1 * 190 / 120 + .2, C.red);
      // belt: straight sticks go in, crooks come out
      g.fillStyle = C.key; g.fillRect(60, 1040, 820, 26);
      for (let i = 0; i < 6; i++) {
        const x = 60 + ((lt * 150 + i * 150) % 900);
        cane(g, x, 1020, 210, { rot: 0, bend: clamp((x - 350) / 200), stripe: C.red, wid: 20 });
      }
      slip(g, ['FATHER GREGORY KELLER', 'invented a crook-bending machine'], 470, 300, lt - 1.0, { plate: C.yel, tilt: .025, size: 52, sub: 38 });
    },
    billion(g, lt, t) {
      ground(g, C.key, null);
      // stamped copies in rings from the centre, faster and faster, into a wall
      const cols = 6, rows = 10, cw = W / cols, ch = (H - 120) / rows, plates = [C.yel, C.red, C.blue, C.paper];
      const cells = [];
      for (let r = 0; r < rows; r++) for (let c = 0; c < cols; c++) cells.push([c, r, Math.hypot(c - 2.5, (r - 4.5) * .8)]);
      cells.sort((a, b) => a[2] - b[2]);
      cells.forEach(([c, r], i) => {
        const at = Math.pow(i / cells.length, .6) * 2.6;
        if (lt < at) return;
        const x = c * cw, y = 60 + r * ch, ground = plates[(c + r * 2) % 4];
        g.fillStyle = ground; g.fillRect(x + 4, y + 4, cw - 8, ch - 8);
        cane(g, x + cw * .58, y + ch * .2, ch * .7, { wid: 15, rot: .15, stripe: ground === C.red ? C.blue : C.red });
      });
      const k = L.back(seg(lt, 2.2, 2.6));
      if (k > 0) {
        g.save(); g.translate(470, 800); g.rotate(-.04); g.scale(k, k);
        g.fillStyle = C.red; g.fillRect(-380 + 18, -200 + 18, 760, 400);
        g.fillStyle = C.paper; g.fillRect(-380, -200, 760, 400); g.strokeStyle = C.key; g.lineWidth = 10; g.strokeRect(-380, -200, 760, 400);
        headline(g, '2 BILLION', 0, -50, 170, C.red, C.yel, 1);
        L.font(g, 58, 'Archivo'); g.fillStyle = C.blue; g.textAlign = 'center'; g.fillText('EVERY YEAR', 0, 120);
        g.restore();
      }
    },
  };

  // --- frame ------------------------------------------------------------------------------
  function captions(g, t) {
    const c = L.caption(t, S.chunks); if (!c) return;
    L.font(g, 56, 'Archivo');
    const words = c.chunk.words.map(w => w.w), sp = g.measureText(' ').width;
    const widths = words.map(w => g.measureText(w).width), tw = widths.reduce((a, b) => a + b, 0) + sp * (words.length - 1);
    const bw = tw + 70, bh = 104, x = 500, y = 1420;
    g.save(); g.translate(x, y); g.rotate(-.012);
    g.fillStyle = C.blue; g.fillRect(-bw / 2 + 12, -bh / 2 + 12, bw, bh);
    g.fillStyle = C.paper; g.fillRect(-bw / 2, -bh / 2, bw, bh); g.strokeStyle = C.key; g.lineWidth = 6; g.strokeRect(-bw / 2, -bh / 2, bw, bh);
    g.textBaseline = 'middle'; g.textAlign = 'left'; let xx = -tw / 2;
    words.forEach((w, i) => { g.fillStyle = i === c.active ? C.red : C.key; g.fillText(w, xx, 4); xx += widths[i] + sp; });
    g.restore();
  }
  function corner(g) {
    L.font(g, 34, 'Archivo'); g.textBaseline = 'middle';
    const a = 'OmniFacts', aw = g.measureText(a).width + 76;
    g.fillStyle = C.red; g.fillRect(44 + 8, 64 + 8, aw, 62); g.fillStyle = C.paper; g.fillRect(44, 64, aw, 62);
    g.strokeStyle = C.key; g.lineWidth = 5; g.strokeRect(44, 64, aw, 62);
    g.fillStyle = C.red; g.beginPath(); g.arc(74, 95, 11, 0, TAU); g.fill(); g.fillStyle = C.key; g.textAlign = 'left'; g.fillText(a, 96, 97);
    const b = `DAY ${L.D.day}/24`, bw = g.measureText(b).width + 44;
    g.fillStyle = C.blue; g.fillRect(W - 44 - bw + 8, 64 + 8, bw, 62); g.fillStyle = C.yel; g.fillRect(W - 44 - bw, 64, bw, 62);
    g.strokeRect(W - 44 - bw, 64, bw, 62); g.fillStyle = C.key; g.textAlign = 'center'; g.fillText(b, W - 44 - bw / 2, 97);
  }
  function endCard(g, lt) {
    ground(g, C.yel, C.red, 5 + 2 * seg(lt, 0, 3));
    const k = L.back(seg(lt, 0, .35));
    g.save(); g.translate(470, 820); g.rotate(-.03); g.scale(k, k);
    g.fillStyle = C.blue; g.fillRect(-400 + 20, -300 + 20, 800, 600);
    g.fillStyle = C.paper; g.fillRect(-400, -300, 800, 600); g.strokeStyle = C.key; g.lineWidth = 10; g.strokeRect(-400, -300, 800, 600);
    headline(g, 'FOLLOW', 0, -170, 150, C.red, C.yel, 1);
    headline(g, 'OMNIFACTS', 0, 0, 150, C.blue, C.yel, 1);
    L.font(g, 60, 'Archivo'); g.fillStyle = C.key; g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillText('for more!', 0, 150);
    g.restore();
    const p = L.back(seg(lt, .4, .75));
    if (p > 0) {
      g.save(); g.translate(470, 1260); g.rotate(.03); g.scale(p, p);
      g.fillStyle = C.key; g.fillRect(-200 + 12, -60 + 12, 400, 120); g.fillStyle = C.red; g.fillRect(-200, -60, 400, 120);
      g.strokeStyle = C.key; g.lineWidth = 8; g.strokeRect(-200, -60, 400, 120);
      L.font(g, 64, 'Archivo'); g.fillStyle = C.paper; g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillText('+ FOLLOW', 0, 4);
      g.restore();
    }
  }

  L.film({
    fonts: [['Anton', 'anton.ttf'], ['Archivo', 'archivo-black.ttf']],
    setup() {
      const T = L.T;
      S = {
        chunks: L.chunks(3, 20),
        scenes: [
          { at: 0, p: 'hook' },
          { at: T('A popular') - .1, p: 'cologne' },
          { at: T('sugar sticks') - .2, p: 'bend' },
          { at: T('But that story') - .1, p: 'unproven' },
          { at: T('The earliest') - .1, p: 'white' },
          { at: T('And an 1844') - .05, p: 'y1844' },
          { at: T('In 1919') - .1, p: 'y1919' },
          { at: T('His brother-in-law') - .1, p: 'machine' },
          { at: T('Today') - .1, p: 'billion' },
        ],
      };
    },
    draw(g, t) {
      if (t >= L.D.outro - .15) { endCard(g, t - L.D.outro + .15); corner(g); return; }
      const { s, lt } = L.scene(t, S.scenes);
      // a slow push into the print: the dots grow with the camera (page space)
      const z = 1 + .045 * eio(Math.min(lt / 5, 1));
      g.save(); g.translate(470, 820); g.scale(z, z); g.translate(-470, -820);
      posters[s.p](g, lt, t);
      g.restore();
      corner(g);
      captions(g, t);
    },
  });
})();
