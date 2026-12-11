// ep061 Advent Day 21 "Santa's Reindeer Were Probably All Female" — Lemo 13 Colored-Pencil
// Science Illustration. The whole frame is one pencil plate on toothed cream paper: a loose
// sky-blue pencil sky, snow left as paper, reindeer built from hatched layers with a boiling
// sepia graphite contour (3 drawings on twos), labels on paper tags, a cream subtitle slip.
// Accents, each with one meaning: amber = antlers kept (female), red = Christmas sled.
(() => {
  const { W, H, TAU, clamp, lerp, seg, eo, eio } = L;
  const PAPER = '#F8F4EA', SEPIA = '#33241C', SKY = '#B3D4E6', FUR = '#7A5634', FUR2 = '#BD763B', BELLY = '#DCB990',
    ANT = '#CDB38A', AMBER = '#D9952F', RED = '#C8443A', SNOWSH = '#A9BCCB', GREEN = '#5E8A3A';
  let paper, S, boil = 0;

  function makePaper() {
    paper = L.canvas(W, H); const x = paper.getContext('2d'), r = L.rng(21);
    x.fillStyle = PAPER; x.fillRect(0, 0, W, H);
    for (let i = 0; i < 26000; i++) { const v = r(); x.fillStyle = v < .5 ? `rgba(120,100,70,${.03 + r() * .05})` : `rgba(255,255,255,${.3 + r() * .4})`; x.fillRect(r() * W, r() * H, 1 + r() * 2, 1 + r() * 1.5); }
  }
  // pencil hatching inside a closed path; n strokes revealed by p (built stroke by stroke)
  function hatch(g, pts, col, p = 1, ang = .9, gap = 7, a = .55, seed = 1, w = 2) {
    if (p <= 0) return;
    let x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9; for (const [x, y] of pts) { x0 = Math.min(x0, x); y0 = Math.min(y0, y); x1 = Math.max(x1, x); y1 = Math.max(y1, y); }
    g.save(); g.beginPath(); pts.forEach(([x, y], i) => i ? g.lineTo(x, y) : g.moveTo(x, y)); g.closePath(); g.clip();
    const r = L.rng(seed), cx = (x0 + x1) / 2, cy = (y0 + y1) / 2, R = Math.hypot(x1 - x0, y1 - y0) / 2 + 10, ca = Math.cos(ang), sa = Math.sin(ang);
    const n = Math.ceil(2 * R / gap), m = Math.ceil(n * clamp(p));
    g.strokeStyle = col; g.lineWidth = w; g.lineCap = 'round';
    for (let i = 0; i < m; i++) {
      const o = -R + i * gap + (r() - .5) * gap * .6, j = (r() - .5) * 8;
      g.globalAlpha = a * (.6 + r() * .4);
      g.beginPath(); g.moveTo(cx + ca * -R - sa * o + j, cy + sa * -R + ca * o); g.lineTo(cx + ca * R - sa * o - j, cy + sa * R + ca * o); g.stroke();
    }
    g.restore(); g.globalAlpha = 1;
  }
  // the graphite contour: drawn on by arc length, boiling ~1px (3 drawings, on twos)
  function contour(g, pts, p = 1, w = 2.6, closed = true, col = SEPIA) {
    if (p <= 0) return;
    const q = closed ? [...pts, pts[0]] : pts, r = L.rng(7 + boil * 13), lens = q.slice(1).map((b, i) => Math.hypot(b[0] - q[i][0], b[1] - q[i][1]));
    let d = lens.reduce((a, b) => a + b, 0) * clamp(p);
    g.beginPath(); g.moveTo(q[0][0] + r() - .5, q[0][1] + r() - .5);
    for (let i = 0; i < lens.length && d > 0; i++) {
      const f = Math.min(1, d / lens[i]); d -= lens[i];
      g.lineTo(lerp(q[i][0], q[i + 1][0], f) + (r() - .5) * 1.6, lerp(q[i][1], q[i + 1][1], f) + (r() - .5) * 1.6);
    }
    g.strokeStyle = col; g.lineWidth = w; g.lineJoin = 'round'; g.lineCap = 'round'; g.globalAlpha = .9; g.stroke(); g.globalAlpha = 1;
  }
  const ell = (cx, cy, rx, ry, n = 28) => Array.from({ length: n }, (_, i) => [cx + Math.cos(i / n * TAU) * rx, cy + Math.sin(i / n * TAU) * ry]);
  const tf = (pts, x, y, s, d) => pts.map(([u, v]) => [x + u * s * d, y + v * s]);

  // one reindeer standing on (x, y), shoulder height s px, facing d (1 right, -1 left)
  // o: {p: drawn 0..1, ant: antler size 0..1 (0 = none), drop: shed antler falling 0..1, preg, ac: antler colour}
  function deer(g, x, y, s, d, o) {
    const p = o.p ?? 1, seed = o.seed || 1;
    const body = tf(ell(0, -.78, .55, o.preg ? .27 : .22), x, y, s, d);
    const belly = tf(ell(.02, o.preg ? -.66 : -.68, .42, o.preg ? .15 : .1), x, y, s, d);
    const neck = tf([[.32, -.9], [.52, -1.2], [.7, -1.16], [.6, -.8]], x, y, s, d);
    const head = tf([[.5, -1.22], [.62, -1.32], [.78, -1.24], [.92, -1.1], [.88, -1.04], [.66, -1.06]], x, y, s, d);
    const ear = tf([[.6, -1.28], [.5, -1.38], [.58, -1.3]], x, y, s, d);
    const legs = [-.42, -.3, .32, .44].map(u => tf([[u - .03, -.66], [u + .03, -.66], [u + .025, 0], [u - .02, 0]], x, y, s, d));
    const P = k => seg(p, k, k + .45);
    // shadow on snow
    hatch(g, tf(ell(0, 0, .7, .06), x, y, s, d), SNOWSH, P(0), .1, 6, .5, seed + 5);
    for (const l of legs) { hatch(g, l, FUR, P(.1), 1.4, 5, .8, seed); contour(g, l, P(0), 2.2); }
    hatch(g, body, FUR2, P(.1), .7, 8, .5, seed + 1); hatch(g, body, FUR, P(.25), 2.2, 8, .7, seed + 2);
    hatch(g, belly, BELLY, P(.3), .9, 6, .7, seed + 3);
    hatch(g, neck, BELLY, P(.2), 1.2, 6, .75, seed + 4); hatch(g, neck, FUR2, P(.3), .4, 10, .3, seed + 6);
    hatch(g, head, FUR, P(.2), .5, 6, .65, seed + 7);
    contour(g, body, P(0)); contour(g, neck, P(.05)); contour(g, head, P(.1)); contour(g, ear, P(.1), 2.2);
    const [ex, ey] = tf([[.74, -1.2]], x, y, s, d)[0]; g.fillStyle = SEPIA; g.beginPath(); g.arc(ex, ey, s * .018, 0, TAU); g.fill();
    // antlers: a main beam sweeping back and up with three tines, from the crown
    const A = (o.ant ?? 0) * clamp(seg(p, .5, 1)); if (A <= 0) return;
    const fall = o.drop ? eio(o.drop) : 0;
    for (const side of [0, 1]) {
      const bx = .58 + side * .06, beam = [[bx, -1.3], [bx - .08, -1.5], [bx - .22, -1.7], [bx - .2, -1.9], [bx - .08, -2.02]];
      const L1 = beam.map(([u, v]) => [u, -1.3 + (v + 1.3) * A]);
      const tines = [[1, [.14, -.12]], [2, [.1, -.16]], [3, [-.12, -.1]]].map(([i, [du, dv]]) => [L1[i], [L1[i][0] + du * A, L1[i][1] + dv * A]]);
      let segs = [L1, ...tines];
      if (fall > 0 && side === 0) { // the shed antler drops to the snow, tumbling
        const [cx, cy] = L1[0], gy = -.02, k = fall;
        segs = segs.map(sg => sg.map(([u, v]) => { const ru = u - cx, rv = v - cy, a = k * 1.9; return [cx + .25 * k + ru * Math.cos(a) - rv * Math.sin(a), lerp(cy, gy - .05, k) + ru * Math.sin(a) + rv * Math.cos(a)]; }));
      }
      if (fall > 0 && side === 1) continue; // both shed together; draw one fallen pair
      for (const sg of segs) {
        const pts = tf(sg, x, y, s, d);
        g.strokeStyle = o.ac || ANT; g.lineWidth = s * .035; g.lineCap = 'round'; g.lineJoin = 'round'; g.beginPath(); pts.forEach(([a, b], i) => i ? g.lineTo(a, b) : g.moveTo(a, b)); g.stroke();
        contour(g, pts, 1, 1.6, false);
      }
    }
  }
  function tag(g, s, x, y, p, col = SEPIA, size = 44) {
    if (p <= 0) return; L.font(g, size, 'Klee', '600'); const w = g.measureText(s).width + 40;
    g.save(); g.translate(x, y); g.rotate(-.03);
    g.fillStyle = '#FBF8EF'; g.globalAlpha = clamp(p * 3); g.fillRect(-w / 2, -size * .75, w, size * 1.5);
    g.globalAlpha = 1; contour(g, [[-w / 2, -size * .75], [w / 2, -size * .75], [w / 2, size * .75], [-w / 2, size * .75]], clamp(p * 2), 1.6);
    g.beginPath(); g.rect(-w / 2, -size, w * clamp(p * 1.4 - .2), size * 2); g.clip();
    g.fillStyle = col; g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillText(s, 0, 2); g.restore();
  }
  function title(g, s, y, p, size = 76) {
    if (p <= 0) return; L.font(g, size, 'Klee', '600'); g.textAlign = 'center'; g.textBaseline = 'middle';
    const w = g.measureText(s).width; g.save(); g.beginPath(); g.rect(540 - w / 2 - 10, y - size, (w + 20) * clamp(p * 1.25), size * 2); g.clip();
    g.fillStyle = SEPIA; g.fillText(s, 540, y); g.restore();
    contour(g, [[540 - w / 2, y + size * .62], [540 + w / 2, y + size * .58]], seg(p, .6, 1), 3);
  }
  function landscape(g, p = 1) {
    // sky: loose blue pencil, clouds left as paper; snow field below the horizon
    hatch(g, [[40, 300], [W - 40, 300], [W - 40, 760], [40, 760]], SKY, p, -.5, 9, .45, 2, 2.4);
    for (const [cx, cy, rx] of [[300, 420, 150], [800, 520, 120]]) { g.fillStyle = PAPER; g.globalAlpha = .9; for (const k of [0, 1, 2]) { g.beginPath(); g.ellipse(cx + (k - 1) * rx * .6, cy + (k === 1 ? -20 : 8), rx * .55, 38, 0, 0, TAU); g.fill(); } g.globalAlpha = 1; }
    const hills = [[40, 760], [260, 700], [470, 740], [700, 680], [900, 730], [W - 40, 700], [W - 40, 790], [40, 790]];
    hatch(g, hills, '#8FA6B8', p, .3, 7, .5, 3);
    contour(g, [[40, 760], [260, 700], [470, 740], [700, 680], [900, 730], [W - 40, 700]], p, 2, false);
    hatch(g, [[40, 1150], [W - 40, 1150], [W - 40, 1240], [40, 1240]], SNOWSH, p, .15, 10, .35, 4);
    contour(g, [[40, 1150], [W - 40, 1146]], p, 2, false);
  }
  function months(g, y, p) { // a pencilled strip of months, Oct to May
    const ms = ['OCT', 'NOV', 'DEC', 'JAN', 'FEB', 'MAR', 'APR', 'MAY'];
    contour(g, [[90, y], [990, y]], p, 2, false);
    L.font(g, 30, 'Klee', '600'); g.fillStyle = SEPIA; g.textAlign = 'center'; g.textBaseline = 'middle';
    ms.forEach((m, i) => { if (p > i / 8) { const mx = 146 + i * 112; g.fillText(m, mx, y + 34); contour(g, [[mx, y - 8], [mx, y + 8]], 1, 2, false); } });
  }
  const mx = i => 146 + i * 112; // month index -> x
  function bar(g, y, i0, i1, col, p) { const x1 = lerp(mx(i0), mx(i1), eo(clamp(p))); if (p > 0) hatch(g, [[mx(i0), y - 16], [x1, y - 16], [x1, y + 16], [mx(i0), y + 16]], col, 1, .9, 5, .85, 9, 2.4), contour(g, [[mx(i0), y - 16], [x1, y - 16], [x1, y + 16], [mx(i0), y + 16]], 1, 1.8); }

  const shots = {
    hook(g, lt) {
      landscape(g, seg(lt, 0, .8));
      deer(g, 540, 1130, 300, 1, { p: seg(lt, .2, 1.6), ant: 1, seed: 3 });
      title(g, "SANTA'S REINDEER", 380, seg(lt, .1, .9), 84);
    },
    both(g, lt, t) {
      landscape(g, 1);
      const shed = seg(t, S.T.shed, S.T.shed + 1.2), femP = seg(t, S.T.preg - .2, S.T.preg + .8);
      deer(g, 300, 1130, 260, 1, { p: seg(lt, 0, 1.2), ant: 1.1, drop: shed, seed: 5 });
      deer(g, 790, 1130, 220, -1, { p: seg(lt, .3, 1.5), ant: .85, preg: femP > 0, ac: femP > 0 ? AMBER : ANT, seed: 8 });
      if (t < S.T.shed) { tag(g, 'MALE', 300, 1300, seg(lt, 1.6, 2.2)); tag(g, 'FEMALE', 790, 1300, seg(lt, 2.4, 3)); title(g, 'BOTH GROW ANTLERS', 380, seg(lt, .4, 1.4), 66); }
      else {
        months(g, 400, seg(t, S.T.shed - .2, S.T.shed + .8));
        g.fillStyle = SEPIA; L.font(g, 32, 'Klee', '600'); g.textAlign = 'left';
        if (t > S.T.shed + .2) { bar(g, 480, 0, 2, FUR, seg(t, S.T.shed + .2, S.T.shed + 1.2)); if (t > S.T.shed + 1.2) g.fillText('MALE', mx(2) + 24, 482); }
        if (t > S.T.preg) { bar(g, 550, 0, 7, AMBER, seg(t, S.T.preg + .2, S.T.preg + 2.4)); g.fillStyle = SEPIA; g.fillText('FEMALE', mx(0) + 12, 552); }
        tag(g, 'SHED IN EARLY WINTER', 300, 1300, seg(t, S.T.shed + 1, S.T.shed + 1.6), SEPIA, 34);
        tag(g, 'PREGNANT: KEEPS THEM', 790, 1300, seg(t, S.T.preg + .6, S.T.preg + 1.2), AMBER, 34);
      }
    },
    sled(g, lt, t) {
      landscape(g, 1);
      title(g, 'CHRISTMAS EVE', 380, seg(lt, 0, .8), 72);
      // a team of four pulling a red sled, harness lines pencilled in
      const P = seg(lt, .1, 2.2);
      contour(g, [[140, 1040], [880, 1040]], seg(lt, .6, 1.6), 2, false, RED);
      hatch(g, [[60, 1000], [200, 1000], [210, 1100], [70, 1110]], RED, seg(lt, 1, 2), .6, 6, .8, 30);
      contour(g, [[60, 1000], [200, 1000], [210, 1100], [70, 1110]], seg(lt, 1, 2));
      contour(g, [[40, 1130], [230, 1130], [250, 1110]], seg(lt, 1.2, 2), 3, false);
      [[390, 1130], [560, 1130], [730, 1130], [900, 1130]].forEach(([x, y], i) => deer(g, x, y, 150, 1, { p: seg(P, i * .15, i * .15 + .6), ant: .9, ac: t > S.T.prob ? AMBER : ANT, seed: 11 + i }));
      tag(g, 'PROBABLY FEMALE', 600, 1300, seg(t, S.T.prob, S.T.prob + .6), AMBER, 44);
    },
    names(g, lt, t) {
      // four portraits on a pencilled plate, each named as it is spoken
      const spots = [[290, 620], [790, 620], [290, 1060], [790, 1060]], nm = ['DASHER', 'DANCER', 'PRANCER', 'VIXEN'];
      spots.forEach(([x, y], i) => {
        const tt = S.T.names[i], p = seg(t, tt - .15, tt + .6);
        if (p <= 0) return;
        hatch(g, [[x - 210, y - 300], [x + 210, y - 300], [x + 210, y + 40], [x - 210, y + 40]], SKY, p, -.5, 10, .3, 40 + i);
        contour(g, [[x - 210, y - 300], [x + 210, y - 300], [x + 210, y + 40], [x - 210, y + 40]], p, 2);
        deer(g, x, y, 150, i % 2 ? -1 : 1, { p, ant: .9, ac: AMBER, seed: 21 + i });
        tag(g, nm[i], x, y + 90, seg(t, tt, tt + .5), SEPIA, 40);
      });
      title(g, 'ALL GIRLS?', 1300, seg(t, S.T.all, S.T.all + .7), 76);
    },
  };

  function slip(g, t) { // the subtitle: a cream paper slip, bottom left, wiped on quickly
    const c = L.caption(t, S.chunks); if (!c) return;
    L.font(g, 54, 'Klee', '600'); const ws = c.chunk.words.map(w => w.w), tw = g.measureText(ws.join(' ')).width, x0 = 70, y = 1430;
    g.fillStyle = '#FBF8EF'; g.fillRect(x0, y - 52, tw + 60, 104); contour(g, [[x0, y - 52], [x0 + tw + 60, y - 52], [x0 + tw + 60, y + 52], [x0, y + 52]], 1, 1.6);
    g.save(); g.beginPath(); g.rect(x0, y - 60, (tw + 60) * clamp(c.age / .18), 120); g.clip();
    g.textAlign = 'left'; g.textBaseline = 'middle'; let xx = x0 + 30;
    ws.forEach((w, i) => { g.fillStyle = i === c.active ? RED : SEPIA; g.fillText(w, xx, y + 2); xx += g.measureText(w + ' ').width; });
    g.restore();
  }
  function corner(g) {
    g.fillStyle = RED; g.beginPath(); g.arc(70, 98, 12, 0, TAU); g.fill();
    L.font(g, 40, 'Klee', '600'); g.fillStyle = SEPIA; g.textAlign = 'left'; g.textBaseline = 'middle'; g.fillText('OmniFacts', 94, 100);
    tag(g, `DAY ${L.D.day}/24`, W - 170, 100, 1, SEPIA, 38);
  }
  function endCard(g, lt) {
    landscape(g, 1);
    deer(g, 540, 1130, 240, 1, { ant: 1, ac: AMBER, seed: 3 });
    title(g, 'FOLLOW', 330, seg(lt, 0, .6), 130);
    title(g, 'OMNIFACTS', 480, seg(lt, .3, .9), 110);
    L.font(g, 56, 'Klee', '600'); g.fillStyle = SEPIA; g.textAlign = 'center'; g.globalAlpha = clamp((lt - .8) * 3); g.fillText('for more!', 540, 600); g.globalAlpha = 1;
    if (lt > 1) tag(g, '+ FOLLOW', 540, 1330, seg(lt, 1, 1.4), RED, 56);
  }

  L.film({
    fonts: [['Klee', 'klee.ttf', { weight: '600' }]],
    setup() {
      makePaper();
      const T = L.T;
      S = {
        chunks: L.chunks(3, 18),
        T: { shed: T('But males'), preg: T('Pregnant'), prob: T('Probably'), names: [T('Dasher'), T('Dancer'), T('Prancer'), T('vixen')], all: T('Probably', T('vixen')) },
        scenes: [{ at: 0, p: 'hook' }, { at: T('reindeer are') - .1, p: 'both' }, { at: T('So a reindeer') - .1, p: 'sled' }, { at: T('Dasher') - .1, p: 'names' }],
      };
    },
    draw(g, t) {
      boil = Math.floor(t * 15) % 3; // contour: 3 drawings, a new one every 2 frames
      g.drawImage(paper, 0, 0);
      if (t >= L.D.outro - .1) endCard(g, t - L.D.outro + .1);
      else { const { s, lt } = L.scene(t, S.scenes); shots[s.p](g, lt, t); slip(g, t); }
      corner(g);
    },
  });
})();
