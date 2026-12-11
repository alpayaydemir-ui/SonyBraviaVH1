// ep062 Advent Day 22 "Do You Really Lose Most Heat Through Your Head?" — Lemo 93 Thermal Camera.
// Seen through a radiometric camera: a coarse, noisy temperature grid (180x320) mapped through one
// iron palette and one fixed scale, blown up with optical softness, column stripes and lens shading.
// Physics decides what glows: bare skin ~33 °C, an insulated suit near the -15 °C air. The camera's
// own instruments are the graphics (scale, spot meter, box, isotherm in green, time stamp); one
// scan line switches the visible picture to the thermal one; a pale-green border is the verdict.
(() => {
  const { W, H, TAU, clamp, lerp, seg, eo, eio } = L;
  const GW = 180, GH = 320, LO = -20, HI = 36;
  const STOPS = ['#000008', '#120554', '#4D0894', '#991294', '#DB3352', '#FA7812', '#FFBF21', '#FFFADB'];
  const ISO = [43, 209, 74], VERDICT = '#7DFFA0';
  let grid, gx, img, lut, masks = {}, stripes, S;

  const hex = h => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16));
  function makeLut() {
    lut = new Uint8ClampedArray(256 * 3); const st = STOPS.map(hex);
    for (let i = 0; i < 256; i++) { const f = i / 255 * (st.length - 1), k = Math.min(st.length - 2, Math.floor(f)), u = f - k; for (let c = 0; c < 3; c++) lut[i * 3 + c] = lerp(st[k][c], st[k + 1][c], u); }
  }
  // soft masks of the figure's parts on the sensor grid
  function mask(draw) {
    const c = L.canvas(GW, GH), x = c.getContext('2d'); x.fillStyle = '#fff'; x.filter = 'blur(1.2px)'; draw(x);
    const d = x.getImageData(0, 0, GW, GH).data, m = new Float32Array(GW * GH); for (let i = 0; i < m.length; i++) m[i] = d[i * 4 + 3] / 255; return m;
  }
  const rr = (x, a, b, w, h, r) => { x.beginPath(); x.roundRect(a, b, w, h, r); x.fill(); };
  const circ = (x, a, b, r) => { x.beginPath(); x.arc(a, b, r, 0, TAU); x.fill(); };
  function makeMasks() {
    masks.ground = mask(x => x.fillRect(0, 252, GW, GH));
    masks.legs = mask(x => { rr(x, 66, 176, 22, 78, 6); rr(x, 92, 176, 22, 78, 6); });
    masks.torso = mask(x => rr(x, 58, 104, 64, 84, 16));
    masks.armU = mask(x => { rr(x, 44, 108, 16, 46, 7); rr(x, 120, 108, 16, 46, 7); });
    masks.armF = mask(x => { rr(x, 42, 150, 15, 40, 6); rr(x, 123, 150, 15, 40, 6); });
    masks.hands = mask(x => { circ(x, 49, 196, 7.5); circ(x, 131, 196, 7.5); });
    masks.neck = mask(x => rr(x, 81, 92, 18, 16, 4));
    masks.head = mask(x => { x.beginPath(); x.ellipse(90, 76, 17, 20, 0, 0, TAU); x.fill(); });
    masks.face = mask(x => { x.beginPath(); x.ellipse(90, 80, 12, 14, 0, 0, TAU); x.fill(); });
    masks.hat = mask(x => { x.beginPath(); x.ellipse(90, 70, 19, 17, 0, Math.PI, 0); x.lineTo(109, 74); x.lineTo(71, 74); x.fill(); rr(x, 70, 68, 40, 8, 3); });
    masks.scarf = mask(x => rr(x, 76, 92, 28, 15, 5));
    stripes = new Float32Array(GW); const r = L.rng(5); for (let i = 0; i < GW; i++) stripes[i] = (r() - .5) * .9;
  }
  // the scene's physical state, tweened (cooling and warming take about a second)
  const ease = (t, a, d = 1) => eio(seg(t, a, a + d));
  function state(t) {
    const T = S.T, st = { hat: 0, sleeves: 1, bareArms: 0 };
    st.hat = ease(t, T.hatOn) * (1 - 0) ; // hat on for "any other 7%"
    st.bareArms = ease(t, T.hatOn) * (1 - ease(t, T.verdict));
    st.hat = Math.max(st.hat, ease(t, T.verdict));
    if (t >= L.D.outro - .1) { st.hat = 1; st.bareArms = 0; }
    return st;
  }
  // temperature of each grid pixel (°C), plus a rising plume above a bare head
  function field(t, st, out) {
    const ph = 1 - st.hat, n = t * 1.3;
    for (let y = 0; y < GH; y++) for (let x = 0; x < GW; x++) {
      const i = y * GW + x;
      let T = -15 + (y / GH) * 2 - Math.abs(x - 90) * .004;
      T = lerp(T, -19 + 0.6 * L.noise(x * .08, y * .08), masks.ground[i]);
      T = lerp(T, -6, masks.legs[i]);
      T = lerp(T, -4 + (y > 150 ? -1 : 0), masks.torso[i]);
      T = lerp(T, -5, masks.armU[i]);
      T = lerp(T, lerp(-5, 31.5, st.bareArms), masks.armF[i]);
      T = lerp(T, -7, masks.hands[i]);
      T = lerp(T, lerp(32.5, -3, st.hat * .9), masks.neck[i]);
      T = lerp(T, lerp(33.4, -7, st.hat), masks.head[i]);
      T = lerp(T, lerp(34.2, -4, st.hat), masks.face[i]);
      T = lerp(T, lerp(T, -8, st.hat), masks.hat[i]);
      // plume: warm air wavering up from bare skin (head, and the arms when bare)
      if (y < 70 && ph > 0) { const w = Math.exp(-((x - 90 - 6 * Math.sin(y * .09 + n * 2)) ** 2) / (120 + (70 - y) * 6)) * (y / 70); T += ph * 9 * (1 - masks.head[i]) * w * (.7 + .3 * L.noise(x * .1, y * .05 - n)); }
      out[i] = T;
    }
  }
  function visible(i) { // natural colours of the same scene (the baseline picture)
    let c = [168, 178, 190];
    const mix = (col, m) => { c = c.map((v, k) => lerp(v, col[k], m)); };
    mix([226, 232, 238], masks.ground[i]); mix([36, 44, 62], masks.legs[i]); mix([196, 92, 40], masks.torso[i]); mix([190, 88, 38], masks.armU[i]);
    mix([190, 88, 38], masks.armF[i]); mix([40, 40, 46], masks.hands[i]); mix([214, 168, 136], masks.neck[i]); mix([88, 60, 42], masks.head[i]); mix([222, 176, 144], masks.face[i]);
    return c;
  }
  const temps = new Float32Array(GW * GH);
  function paint(t, st, scan, iso) {
    field(t, st, temps);
    const d = img.data, r = L.rng(Math.floor(t * 30) + 1);
    for (let i = 0; i < GW * GH; i++) {
      const x = i % GW, T = temps[i] + (r() - .5) * .8 + stripes[x];
      if (x / GW > scan) { const c = visible(i); d[i * 4] = c[0]; d[i * 4 + 1] = c[1]; d[i * 4 + 2] = c[2]; d[i * 4 + 3] = 255; continue; }
      if (iso && temps[i] > iso) { d[i * 4] = ISO[0]; d[i * 4 + 1] = ISO[1]; d[i * 4 + 2] = ISO[2]; d[i * 4 + 3] = 255; continue; }
      const k = Math.round(clamp((T - LO) / (HI - LO)) * 255) * 3; d[i * 4] = lut[k]; d[i * 4 + 1] = lut[k + 1]; d[i * 4 + 2] = lut[k + 2]; d[i * 4 + 3] = 255;
    }
    gx.putImageData(img, 0, 0);
  }
  const SX = W / GW, SY = H / GH, at = (x, y) => [x * SX, y * SY];
  const temp = (x, y) => temps[Math.round(y) * GW + Math.round(x)];
  function halo(g, s, x, y, size, font = 'Mono', align = 'left', col = '#fff', weight = '500') {
    L.font(g, size, font, weight); g.textAlign = align; g.textBaseline = 'middle';
    g.lineWidth = 7; g.strokeStyle = 'rgba(0,0,0,.75)'; g.lineJoin = 'round'; g.strokeText(s, x, y); g.fillStyle = col; g.fillText(s, x, y);
  }
  const fmt = v => (v >= 0 ? ' ' : '') + v.toFixed(1) + ' °C';
  const meterVal = (t, x, y) => { const q = Math.floor(t * 6) / 6, j = L.hash(Math.floor(t * 6) + x) - .5; return temp(x, y) + j * .2 + 0 * q; };
  function spot(g, t, x, y, name, p) {
    if (p <= 0) return; const [X, Y] = at(x, y), k = 1 + 2.5 * (1 - eo(clamp(p * 3)));
    g.strokeStyle = 'rgba(0,0,0,.7)'; g.lineWidth = 7; const cr = () => { g.beginPath(); g.moveTo(X - 30 * k, Y); g.lineTo(X - 8, Y); g.moveTo(X + 8, Y); g.lineTo(X + 30 * k, Y); g.moveTo(X, Y - 30 * k); g.lineTo(X, Y - 8); g.moveTo(X, Y + 8); g.lineTo(X, Y + 30 * k); g.stroke(); };
    cr(); g.strokeStyle = '#fff'; g.lineWidth = 3; cr();
    if (p > .3) { const v = lerp(-15, meterVal(t, x, y), eo(clamp((p - .3) * 3))); halo(g, `${name} ${fmt(v)}`, X + 44, Y - 30, 36); }
  }
  function box(g, t, x0, y0, x1, y1, name, p, label = true) {
    if (p <= 0) return; const [X0, Y0] = at(x0, y0), [X1, Y1] = at(x1, y1), e = eo(clamp(p * 2.5));
    const cx = (X0 + X1) / 2, cy = (Y0 + Y1) / 2, w = (X1 - X0) * e, h = (Y1 - Y0) * e;
    g.lineWidth = 7; g.strokeStyle = 'rgba(0,0,0,.7)'; g.strokeRect(cx - w / 2, cy - h / 2, w, h); g.lineWidth = 3; g.strokeStyle = '#fff'; g.strokeRect(cx - w / 2, cy - h / 2, w, h);
    if (!label || p < .4) return;
    let mx = -99, sum = 0, n = 0; for (let y = Math.ceil(y0); y < y1; y++) for (let x = Math.ceil(x0); x < x1; x++) { const v = temp(x, y); mx = Math.max(mx, v); sum += v; n++; }
    const j = (L.hash(Math.floor(t * 6)) - .5) * .2;
    halo(g, `${name}  MAX ${fmt(mx + j)}`, X0, Y0 - 56, 32); halo(g, `      AVG ${fmt(sum / n + j)}`, X0, Y0 - 20, 32);
  }
  function label(g, s, x, y, tx, ty, p, col = '#fff') { // a label hanging on a leader line to the thing
    if (p <= 0) return; const [X, Y] = at(tx, ty), a = clamp(p * 3);
    g.globalAlpha = a; g.strokeStyle = 'rgba(0,0,0,.7)'; g.lineWidth = 6; g.beginPath(); g.moveTo(x, y); g.lineTo(X, Y); g.stroke(); g.strokeStyle = '#fff'; g.lineWidth = 2.5; g.stroke();
    g.fillStyle = '#fff'; g.beginPath(); g.arc(X, Y, 6, 0, TAU); g.fill();
    halo(g, s, x, y - 26, 40, 'Sans', 'left', col, '600'); g.globalAlpha = 1;
  }
  function scale(g) { // fixed colour scale on the left edge (the right edge belongs to the Shorts buttons)
    const x = 44, y0 = 420, y1 = 1180;
    for (let y = y0; y < y1; y++) { const k = Math.round((1 - (y - y0) / (y1 - y0)) * 255) * 3; g.fillStyle = `rgb(${lut[k]},${lut[k + 1]},${lut[k + 2]})`; g.fillRect(x, y, 26, 1); }
    g.strokeStyle = '#fff'; g.lineWidth = 2; g.strokeRect(x, y0, 26, y1 - y0);
    halo(g, `${HI}.0`, x - 4, y0 - 28, 28); halo(g, `${LO}.0`, x - 4, y1 + 28, 28); halo(g, '°C', x - 4, y1 + 62, 28);
  }
  function caption(g, t) {
    const c = L.caption(t, S.chunks); if (!c) return;
    L.font(g, 54, 'Sans', '700'); let xx = 120; const y = 1420;
    c.chunk.words.forEach((w, i) => { halo(g, w.w, xx, y, 54, 'Sans', 'left', i === c.active ? '#FFBF21' : '#fff', '700'); L.font(g, 54, 'Sans', '700'); xx += g.measureText(w.w + ' ').width; });
  }

  L.film({
    fonts: [['Mono', 'plexmono.ttf'], ['Sans', 'inter.ttf', { weight: '100 900' }]],
    setup() {
      grid = L.canvas(GW, GH); gx = grid.getContext('2d'); img = gx.createImageData(GW, GH);
      makeLut(); makeMasks();
      const T = L.T;
      S = {
        chunks: L.chunks(3, 18),
        T: { real: T('Real or'), study: T('The idea'), subj: T('Subjects'), suits: T('suits'), hats: T('no hats'), heads: T('Their heads'), bare: T('only bare'),
          noaa: T('NOAA'), pct: T('7 percent'), hatOn: T('and it loses') - .2, other: T('any other'), verdict: T('The verdict') - .1, myth: T('myth', T('verdict')), skin: T('Any bare') },
      };
    },
    draw(g, t) {
      const T = S.T, st = state(t), out = t >= L.D.outro - .1;
      // visible picture from "The idea…", the scan line hands over to thermal on "Subjects…"
      const scan = t < T.study ? 1 : t < T.subj ? 0 : eio(seg(t, T.subj, T.subj + 1.8));
      const iso = t > T.noaa && t < T.verdict ? 24 : 0;
      paint(t, st, scan, iso);
      g.imageSmoothingEnabled = true; g.imageSmoothingQuality = 'high';
      g.filter = 'blur(2px)'; g.drawImage(grid, 0, 0, W, H); g.filter = 'none';
      const v = g.createRadialGradient(540, 900, 500, 540, 900, 1250); v.addColorStop(0, 'rgba(0,0,0,0)'); v.addColorStop(1, 'rgba(0,0,0,.45)'); g.fillStyle = v; g.fillRect(0, 0, W, H);
      if (scan > 0 && scan < 1) { const X = scan * W; g.fillStyle = 'rgba(255,190,90,.18)'; g.fillRect(X - 60, 0, 60, H); g.fillStyle = '#fff'; g.fillRect(X - 2, 0, 4, H); }

      if (out) {
        halo(g, 'FOLLOW', 540, 640, 150, 'Sans', 'center', '#fff', '800'); halo(g, 'OMNIFACTS', 540, 800, 120, 'Sans', 'center', '#FFBF21', '800');
        halo(g, 'for more!', 540, 920, 64, 'Sans', 'center', '#fff', '600');
        const lt = t - L.D.outro; if (lt > .4) { g.strokeStyle = VERDICT; g.lineWidth = 5; g.strokeRect(330, 1010, 420, 110); halo(g, '+ FOLLOW', 540, 1066, 60, 'Sans', 'center', '#fff', '700'); }
      } else {
        if (scan === 0) { halo(g, 'VISIBLE', 120, 1260, 32); label(g, 'OLD MILITARY STUDY', 500, 330, 90, 120, seg(t, T.study + .9, T.study + 1.4)); }
        else {
          if (t < T.study) { spot(g, t, 90, 78, 'Sp1', seg(t, 1.2, 2.2)); if (t > T.real) halo(g, 'REAL OR MYTH?', 540, 330, 64, 'Sans', 'center', '#fff', '800'); }
          if (t > T.subj) {
            spot(g, t, 90, 140, 'SUIT', seg(t, T.suits, T.suits + 1));
            if (t < T.noaa) box(g, t, 70, 52, 110, 98, 'HEAD', seg(t, T.hats, T.hats + .8));
            if (t < T.noaa) label(g, 'ONLY BARE PART', 620, 600, 106, 70, seg(t, T.bare, T.bare + .6));
          }
          if (iso) {
            halo(g, 'ISOTHERM > 24.0 °C', 120, 1260, 32, 'Mono', 'left', `rgb(${ISO})`);
            if (t < T.hatOn + .3) label(g, 'HEAD ≈ 7% OF SURFACE', 420, 300, 104, 72, seg(t, T.pct - .3, T.pct + .3));
            else label(g, 'ANY OTHER 7%: SAME RATE', 300, 760, 134, 170, seg(t, T.other - .4, T.other + .2));
          }
          if (t > T.myth) {
            const p = eo(seg(t, T.myth, T.myth + .4)); g.strokeStyle = VERDICT; g.lineWidth = 12; g.globalAlpha = p; g.strokeRect(24, 24, W - 48, H - 48); g.globalAlpha = 1;
            halo(g, 'MYTH', 540, 350, 160 * lerp(1.3, 1, p), 'Sans', 'center', VERDICT, '800');
            if (t > T.skin) halo(g, 'COVER ALL BARE SKIN', 540, 480, 50, 'Sans', 'center', '#fff', '700');
          }
        }
        caption(g, t);
      }
      if (scan > 0) scale(g);
      // camera chrome: our mark and the day as the time stamp, top left
      g.fillStyle = '#DB3352'; g.beginPath(); g.arc(66, 98, 12, 0, TAU); g.fill();
      halo(g, 'OmniFacts', 90, 100, 40, 'Sans', 'left', '#fff', '700');
      halo(g, `DAY ${L.D.day}/24  2026-12-${L.D.day}  ${(9 + t / 3600).toFixed(0).padStart(2, '0')}:41:${String(Math.floor(7 + t) % 60).padStart(2, '0')}`, 56, 170, 30);
    },
  });
})();
