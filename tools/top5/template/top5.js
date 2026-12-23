// Top 5 countdown: one page template, eight skins. Reads spec.json + timeline.json.
// Canvas 1080x1920. Text safe zone x 60..950 (Shorts UI on the right), y 170..1570.
// Renderer contract (lemo-opuscar core/render): window.READY, window.DUR, window.render(t).
// QC contract (tools/mag90/qc_page.mjs): window.__pages, window.__cap, window.__end, window.__ctaStart.
const W = 1080, H = 1920, CX = 505, L = 60, R = 950;
const clamp = (v, a = 0, b = 1) => Math.max(a, Math.min(b, v));
const lerp = (a, b, k) => a + (b - a) * k;
const out = k => 1 - Math.pow(1 - clamp(k), 3);
const back = k => { k = clamp(k); const c = 1.8; return 1 + (c + 1) * Math.pow(k - 1, 3) + c * Math.pow(k - 1, 2); };
const rnd = seed => () => { seed = (seed * 16807 + 11) % 2147483647; return (seed % 100000) / 100000; };

// bg/bg2 background, ink text on background, panel card fill, pink/acc accents, head/body fonts
const SKINS = {
  dataviz:   { bg: '#f3efe6', bg2: '#e4ddcc', ink: '#17202b', panel: '#ffffff', acc: '#e4572e', acc2: '#17736f', onAcc: '#ffffff', head: 'ArchivoBlack', body: 'SpaceGrotesk' },
  artdeco:   { bg: '#0e1426', bg2: '#1c2644', ink: '#f6ead0', panel: '#161f3a', acc: '#d9ac50', acc2: '#f6ead0', onAcc: '#121728', head: 'LexendMega', body: 'SpaceGrotesk' },
  neon:      { bg: '#140822', bg2: '#2b0f4a', ink: '#ffffff', panel: '#1d0c33', acc: '#ff3fa4', acc2: '#3ff2ff', onAcc: '#14081f', head: 'RussoOne', body: 'SpaceGrotesk' },
  lighttable:{ bg: '#dfe6e4', bg2: '#f7fbf8', ink: '#1b1b1b', panel: '#111315', acc: '#e3342f', acc2: '#f2b705', onAcc: '#ffffff', head: 'ArchivoBlack', body: 'SpaceGrotesk' },
  blueprint: { bg: '#10468a', bg2: '#0c3a75', ink: '#eef6ff', panel: '#0b3268', acc: '#ffd34d', acc2: '#8fd0ff', onAcc: '#0b2a55', head: 'ChakraPetch', body: 'ChakraPetch' },
  swiss:     { bg: '#e8e4dc', bg2: '#d8d2c6', ink: '#101010', panel: '#ffffff', acc: '#e2231a', acc2: '#101010', onAcc: '#ffffff', head: 'ArchivoBlack', body: 'SpaceGrotesk' },
  gameshow:  { bg: '#1f1a8c', bg2: '#3a2fc4', ink: '#ffffff', panel: '#15106a', acc: '#ffcc00', acc2: '#29e3c2', onAcc: '#1a1466', head: 'RussoOne', body: 'SpaceGrotesk' },
  hud:       { bg: '#061417', bg2: '#0b2529', ink: '#e8fdff', panel: '#082024', acc: '#37e6d4', acc2: '#ffb000', onAcc: '#04181b', head: 'Orbitron', body: 'ChakraPetch' },
};
let P, S, T, IMG = {}, pages = [];

const font = (c, size, fam, wt = 800) => { c.font = `${wt} ${size}px '${fam}'`; };
function wrap(c, text, maxW) {
  const o = []; let line = '';
  for (const w of text.split(' ')) { const t = line ? line + ' ' + w : w; if (c.measureText(t).width > maxW && line) { o.push(line); line = w; } else line = t; }
  if (line) o.push(line); return o;
}
function fit(c, text, maxW, size, fam, maxLines, wt = 800) {
  let s = size, lines;
  for (; s > 22; s -= 3) { font(c, s, fam, wt); lines = wrap(c, text, maxW); if (lines.length <= maxLines && lines.every(l => c.measureText(l).width <= maxW)) break; }
  return { size: s, lines };
}
function text(c, str, x, y, size, fam, fill, { align = 'center', wt = 800, stroke, lw } = {}) {
  font(c, size, fam, wt); c.textAlign = align; c.textBaseline = 'middle'; c.lineJoin = 'round';
  if (stroke) { c.strokeStyle = stroke; c.lineWidth = lw ?? size * .14; c.strokeText(str, x, y); }
  c.fillStyle = fill; c.fillText(str, x, y);
}
function block(c, str, x, y, maxW, size, fam, maxLines, fill, opt = {}) {
  const f = fit(c, str, maxW, size, fam, maxLines, opt.wt ?? 800), lh = f.size * 1.12;
  f.lines.forEach((l, i) => text(c, l, x, y + (i - (f.lines.length - 1) / 2) * lh, f.size, fam, fill, opt));
  return f;
}
const box = (c, x, y, w, h, r, fill, stroke, lw = 4) => { c.beginPath(); c.roundRect(x, y, w, h, r); if (fill) { c.fillStyle = fill; c.fill(); } if (stroke) { c.strokeStyle = stroke; c.lineWidth = lw; c.stroke(); } };

// ——— backgrounds, one per skin ———
const BG = {
  dataviz(c, t) { c.strokeStyle = P.bg2; c.lineWidth = 2; for (let x = 60; x < W; x += 110) { c.beginPath(); c.moveTo(x, 0); c.lineTo(x, H); c.stroke(); }
    for (let i = 0; i < 9; i++) { c.fillStyle = i % 2 ? P.acc : P.acc2; c.globalAlpha = .13; const h = 80 + 220 * Math.abs(Math.sin(i * 1.7 + t * .35)); c.fillRect(30 + i * 118, H - h, 84, h); } c.globalAlpha = 1; },
  artdeco(c, t) { c.save(); c.translate(CX, -80); c.strokeStyle = P.acc; c.globalAlpha = .16; c.lineWidth = 6;
    for (let i = 0; i <= 24; i++) { const a = i / 24 * Math.PI + Math.sin(t * .15) * .03; c.beginPath(); c.moveTo(0, 0); c.lineTo(Math.cos(a) * 2400, Math.sin(a) * 2400); c.stroke(); } c.restore();
    c.strokeStyle = P.acc; c.lineWidth = 3; c.strokeRect(28, 28, W - 56, H - 56); c.strokeRect(42, 42, W - 84, H - 84); },
  neon(c, t) { c.strokeStyle = P.acc2; c.globalAlpha = .22; c.lineWidth = 3;
    for (let i = 0; i < 12; i++) { const k = ((i + t * .6) % 12) / 12, y = 1250 + k * k * 700; c.beginPath(); c.moveTo(0, y); c.lineTo(W, y); c.stroke(); }
    for (let x = -8; x <= 8; x++) { c.beginPath(); c.moveTo(CX + x * 40, 1250); c.lineTo(CX + x * 300, H); c.stroke(); } c.globalAlpha = 1; },
  lighttable(c, t) { const g = c.createRadialGradient(CX, 800, 100, CX, 900, 1200); g.addColorStop(0, P.bg2); g.addColorStop(1, P.bg); c.fillStyle = g; c.fillRect(0, 0, W, H);
    for (const x of [8, W - 44]) { c.fillStyle = '#1a1c1e'; c.fillRect(x, 0, 36, H); c.fillStyle = '#f4f4f0'; for (let y = -((t * 40) % 64); y < H; y += 64) c.fillRect(x + 8, y, 20, 34); } },
  blueprint(c, t) { c.strokeStyle = '#ffffff'; for (let x = 0; x < W; x += 40) { c.globalAlpha = x % 200 ? .07 : .18; c.lineWidth = 2; c.beginPath(); c.moveTo(x, 0); c.lineTo(x, H); c.stroke(); }
    for (let y = 0; y < H; y += 40) { c.globalAlpha = y % 200 ? .07 : .18; c.beginPath(); c.moveTo(0, y); c.lineTo(W, y); c.stroke(); }
    c.globalAlpha = .35; c.beginPath(); c.arc(960, 1700, 180 + 8 * Math.sin(t), 0, 7); c.stroke(); c.beginPath(); c.arc(960, 1700, 260, -2.8 + t * .1, -.3 + t * .1); c.stroke(); c.globalAlpha = 1; },
  swiss(c, t) { c.fillStyle = P.acc; c.fillRect(0, 0, W, 130); c.fillStyle = P.ink; c.fillRect(L, 1590, W - 2 * L, 10);
    c.globalAlpha = .08; c.fillStyle = P.ink; for (let i = 0; i < 6; i++) c.fillRect(L + i * 170, 1620 + 12 * Math.sin(t + i), 90, 300); c.globalAlpha = 1; },
  gameshow(c, t) { for (let i = 0; i < 7; i++) { const x = 90 + i * 150, sw = Math.sin(t * .9 + i * 1.3) * 240; const g = c.createLinearGradient(x, 0, x + sw, 1500); g.addColorStop(0, 'rgba(255,255,255,.17)'); g.addColorStop(1, 'rgba(255,255,255,0)');
      c.fillStyle = g; c.beginPath(); c.moveTo(x - 14, 0); c.lineTo(x + 14, 0); c.lineTo(x + sw + 150, 1600); c.lineTo(x + sw - 150, 1600); c.fill(); }
    for (let i = 0; i < 28; i++) { c.fillStyle = (i + Math.floor(t * 4)) % 2 ? P.acc : '#fff'; c.beginPath(); c.arc(20 + i * 39, 1890, 9, 0, 7); c.fill(); c.beginPath(); c.arc(20 + i * 39, 30, 9, 0, 7); c.fill(); } },
  hud(c, t) { c.strokeStyle = P.acc; c.globalAlpha = .12; c.lineWidth = 2; for (let r = 150; r < 1300; r += 150) { c.beginPath(); c.arc(CX, 800, r, 0, 7); c.stroke(); }
    c.globalAlpha = .25; const a = t * 1.2; c.beginPath(); c.moveTo(CX, 800); c.arc(CX, 800, 1200, a, a + .25); c.closePath(); c.fillStyle = 'rgba(55,230,212,.18)'; c.fill();
    c.globalAlpha = .07; c.fillStyle = '#fff'; for (let y = (t * 90) % 8; y < H; y += 8) c.fillRect(0, y, W, 2); c.globalAlpha = 1; },
};

// ——— simple line icons for items without a licensed photo (generic objects, no logos or characters) ———
function icon(c, name, x, y, s, t) {
  c.save(); c.translate(x, y + Math.sin(t * 2) * 8); c.scale(s / 100, s / 100); c.lineWidth = 7; c.lineCap = c.lineJoin = 'round';
  c.strokeStyle = P.acc; c.fillStyle = P.acc;
  const path = (pts, close, fill) => { c.beginPath(); pts.forEach(([a, b], i) => i ? c.lineTo(a, b) : c.moveTo(a, b)); if (close) c.closePath(); fill ? c.fill() : c.stroke(); };
  const circ = (a, b, r, fill) => { c.beginPath(); c.arc(a, b, r, 0, 7); fill ? c.fill() : c.stroke(); };
  const star = (a, b, r, fill = true) => path(Array.from({ length: 10 }, (_, i) => { const g = i / 10 * Math.PI * 2 - Math.PI / 2, rr = i % 2 ? r * .45 : r; return [a + Math.cos(g) * rr, b + Math.sin(g) * rr]; }), true, fill);
  const oval = (a, b, rx, ry, rot = 0, fill = false) => { c.beginPath(); c.ellipse(a, b, rx, ry, rot, 0, 7); fill ? c.fill() : c.stroke(); };
  if (name === 'ufo') { oval(0, 5, 85, 26); c.beginPath(); c.arc(0, -10, 36, Math.PI, 0); c.stroke(); for (const i of [-55, -20, 20, 55]) circ(i, 8, 6, true); path([[-30, 38], [-55, 90]]); path([[30, 38], [55, 90]]); }
  if (name === 'crown') { path([[-70, 45], [-80, -40], [-35, -5], [0, -65], [35, -5], [80, -40], [70, 45]], true); path([[-70, 65], [70, 65]]); circ(0, -65, 8, true); circ(-80, -40, 8, true); circ(80, -40, 8, true); }
  if (name === 'stars') { star(-30, 10, 52); star(48, -40, 30); star(45, 50, 20); }
  if (name === 'star') star(0, 0, 80);
  if (name === 'dino') { path([[-85, 30], [-55, -35], [-5, -60], [55, -48], [88, -15], [85, 5], [20, 8], [82, 28], [70, 52], [10, 52], [-35, 70], [-60, 68]], true); circ(2, -28, 13); for (let i = 0; i < 5; i++) path([[30 + i * 11, 10], [34 + i * 11, 22], [38 + i * 11, 10]], true, true); }
  if (name === 'ship') { path([[-90, 20], [90, 20], [62, 60], [-70, 60]], true); path([[-55, 20], [-55, -5], [50, -5], [50, 20]]); for (const i of [-35, -10, 15, 38]) path([[i, -5], [i + 6, -42]]); for (let i = -80; i < 80; i += 40) { c.beginPath(); c.arc(i + 20, 74, 20, .2, Math.PI - .2); c.stroke(); } }
  if (name === 'rocket') { c.beginPath(); c.moveTo(0, -85); c.bezierCurveTo(42, -50, 40, 0, 25, 45); c.lineTo(-25, 45); c.bezierCurveTo(-40, 0, -42, -50, 0, -85); c.stroke(); circ(0, -22, 15); path([[-28, 15], [-55, 58], [-22, 48]]); path([[28, 15], [55, 58], [22, 48]]); path([[-12, 58], [0, 92], [12, 58]], false); }
  if (name === 'medal') { path([[-45, -85], [-12, -15]]); path([[45, -85], [12, -15]]); circ(0, 30, 52); star(0, 30, 26); }
  if (name === 'feather') { c.save(); c.rotate(.6); oval(0, -12, 28, 75); path([[0, -70], [0, 90]]); for (let i = -45; i < 50; i += 22) { path([[0, i + 14], [-24, i]]); path([[0, i + 14], [24, i]]); } c.restore(); }
  if (name === 'city') { [[-80, 20], [-45, -30], [-8, -75], [32, -15], [66, -48]].forEach(([a, b]) => { c.strokeRect(a, b, 30, 70 - b); for (let y = b + 14; y < 60; y += 24) c.fillRect(a + 11, y, 8, 8); }); path([[-95, 70], [105, 70]]); }
  if (name === 'wand') { path([[-60, 60], [30, -30]]); star(50, -52, 30); star(-40, -40, 14); star(62, 30, 14); }
  if (name === 'anchor') { circ(0, -60, 18); path([[0, -42], [0, 70]]); path([[-35, -18], [35, -18]]); c.beginPath(); c.arc(0, 10, 62, .25, Math.PI - .25); c.stroke(); path([[-78, 18], [-60, 26], [-52, 8]]); path([[78, 18], [60, 26], [52, 8]]); }
  if (name === 'ring') { c.lineWidth = 16; oval(0, 10, 72, 56); c.lineWidth = 4; oval(0, 10, 58, 42); star(52, -52, 18); }
  if (name === 'planet') { circ(0, 0, 50); oval(0, 0, 92, 24, -.3); star(-66, -55, 14); star(70, 50, 10); }
  if (name === 'leaf') { c.beginPath(); c.moveTo(-70, 60); c.bezierCurveTo(-70, -30, 0, -80, 75, -65); c.bezierCurveTo(80, 20, 20, 70, -70, 60); c.stroke(); path([[-80, 72], [30, -30]]); }
  if (name === 'rose') { circ(0, -30, 14, true); for (let i = 0; i < 5; i++) { const a = i / 5 * 6.283 + .3; c.beginPath(); c.arc(Math.cos(a) * 24, -30 + Math.sin(a) * 24, 24, a - 1.5, a + 1.5); c.stroke(); } path([[0, 18], [0, 90]]); oval(22, 55, 22, 10, -.5); }
  if (name === 'lamp') { c.beginPath(); c.moveTo(-45, 0); c.bezierCurveTo(-30, 50, 40, 50, 50, 5); c.lineTo(92, -22); c.lineTo(45, -8); c.closePath(); c.stroke(); oval(2, -6, 38, 12); path([[0, -18], [0, -34]]); path([[-20, 40], [-32, 66], [36, 66], [24, 40]]); c.beginPath(); c.arc(-55, -2, 20, .8, 4.8); c.stroke(); }
  if (name === 'trophy') { path([[-45, -70], [45, -70], [36, -5], [0, 20], [-36, -5]], true); c.beginPath(); c.arc(-48, -42, 22, 1.3, 4.6); c.stroke(); c.beginPath(); c.arc(48, -42, 22, -1.5, 1.8); c.stroke(); path([[0, 20], [0, 55]]); path([[-35, 75], [35, 75], [22, 55], [-22, 55]], true); }
  if (name === 'chariot') { circ(10, 30, 45); for (let i = 0; i < 6; i++) { const a = i * 1.047 + t; path([[10, 30], [10 + Math.cos(a) * 45, 30 + Math.sin(a) * 45]]); } path([[-30, -5], [-20, -55], [60, -60], [68, -5]]); path([[68, 30], [96, -30]]); }
  c.restore();
}

// ——— photo card ———
function photo(c, ph, x, y, w, h, zoom, panX = 0, panY = 0) {
  const im = IMG[ph.file]; c.save(); c.beginPath(); c.roundRect(x, y, w, h, 14); c.clip(); c.fillStyle = '#000'; c.fillRect(x, y, w, h);
  const cover = Math.max(w / im.width, h / im.height);
  if (ph.fit === 'contain') {   // wide or tall subject shown whole over its own blurred copy
    const bw = im.width * cover * 1.15, bh = im.height * cover * 1.15; c.filter = 'blur(28px) brightness(.55)'; c.drawImage(im, x + (w - bw) / 2, y + (h - bh) / 2, bw, bh); c.filter = 'none';
    const s = Math.min(w / im.width, h / im.height) * (1 + (zoom - 1) * .5), dw = im.width * s, dh = im.height * s; c.drawImage(im, x + (w - dw) / 2 + panX * 20, y + (h - dh) / 2 + panY * 20, dw, dh);
  } else {
    const s = cover * zoom, dw = im.width * s, dh = im.height * s, [fx, fy] = ph.focus;
    const dx = clamp(w / 2 - (fx + panX * .04) * dw, w - dw, 0), dy = clamp(h / 2 - (fy + panY * .04) * dh, h - dh, 0); c.drawImage(im, x + dx, y + dy, dw, dh);
  }
  c.restore();
}
function frameCard(c, x, y, w, h) {
  if (S.skin === 'lighttable') { box(c, x - 18, y - 18, w + 36, h + 36, 6, '#111315'); c.fillStyle = 'rgba(242,183,5,.85)'; c.save(); c.translate(x + 60, y - 14); c.rotate(-.12); c.fillRect(-80, -20, 160, 40); c.restore(); return; }
  if (S.skin === 'blueprint') { box(c, x - 8, y - 8, w + 16, h + 16, 4, P.panel, P.ink, 4); c.strokeStyle = P.acc; c.lineWidth = 3; c.beginPath(); c.moveTo(x, y - 34); c.lineTo(x + w, y - 34); c.moveTo(x, y - 46); c.lineTo(x, y - 22); c.moveTo(x + w, y - 46); c.lineTo(x + w, y - 22); c.stroke(); return; }
  if (S.skin === 'neon') { c.save(); c.shadowColor = P.acc; c.shadowBlur = 40; box(c, x - 10, y - 10, w + 20, h + 20, 22, P.panel, P.acc, 8); c.restore(); return; }
  if (S.skin === 'hud') { box(c, x - 4, y - 4, w + 8, h + 8, 6, P.panel, P.acc, 2); c.strokeStyle = P.acc; c.lineWidth = 10;
    for (const [a, b, dx, dy] of [[x - 18, y - 18, 1, 1], [x + w + 18, y - 18, -1, 1], [x - 18, y + h + 18, 1, -1], [x + w + 18, y + h + 18, -1, -1]]) { c.beginPath(); c.moveTo(a + dx * 70, b); c.lineTo(a, b); c.lineTo(a, b + dy * 70); c.stroke(); } return; }
  if (S.skin === 'artdeco') { box(c, x - 16, y - 16, w + 32, h + 32, 4, P.panel, P.acc, 5); box(c, x - 7, y - 7, w + 14, h + 14, 4, null, P.acc, 2); return; }
  if (S.skin === 'swiss') { c.fillStyle = P.ink; c.fillRect(x + 20, y + 20, w, h); c.fillStyle = P.panel; c.fillRect(x - 6, y - 6, w + 12, h + 12); return; }
  c.fillStyle = 'rgba(0,0,0,.3)'; c.beginPath(); c.roundRect(x + 8, y + 16, w + 16, h + 16, 24); c.fill(); box(c, x - 10, y - 10, w + 20, h + 20, 24, P.panel, P.acc, 5);
}

// ——— furniture ———
function header(c, t) {
  text(c, 'OmniFacts', 66, 92, 44, P.head, '#fff', { align: 'left', stroke: '#111', lw: 8 });
  font(c, 32, P.head); const tag = 'TOP 5'; const w = c.measureText(tag).width + 44;
  box(c, R - w, 64, w, 58, 29, P.acc); text(c, tag, R - w / 2, 95, 32, P.head, P.onAcc);
  const title = S.topic.replace('Top 5: ', '').toUpperCase();
  block(c, title, CX, 232, 870, 52, P.head, 2, P.ink);
}
function ladder(c, cur, revealed1) {
  for (let i = 0; i < 5; i++) {
    const rank = 5 - i, x = L + 40 + i * 202.5, y = 350, on = rank === cur, done = rank > cur;
    const w = on ? 118 : 96;
    box(c, x - w / 2, y - 36, w, 72, 18, on ? P.acc : (done ? P.acc2 : P.panel), P.acc, 4);
    text(c, rank === 1 && !revealed1 && cur !== 1 ? '?' : `#${rank}`, x, y + 4, on ? 46 : 38, P.head, on ? P.onAcc : (done ? (S.skin === 'swiss' ? '#fff' : P.bg) : (S.skin === 'lighttable' ? '#fff' : P.ink)));
  }
}
const PHOTO = { x: 90, y: 440, w: 830, h: 660 };
// cuts: a new shot every ~2.4 s inside a beat: wide -> punch-in -> other side
function shot(lt) { const n = Math.floor(lt / 2.4), k = (lt % 2.4) / 2.4; return { n, k, zoom: [1.0, 1.32, 1.14, 1.42][n % 4] + k * .06, panX: [0, .9, -.9, .4][n % 4] + k * .3, panY: [0, -.3, .5, .2][n % 4], flash: n > 0 ? clamp(1 - (lt % 2.4) / .12) : 0 }; }

function itemBeat(c, it, lt, t) {
  const seg = T[`r${it.rank}`], one = it.rank === 1;
  const hidden = one && t < S.reveal1;
  const statAt = one ? S.reveal1 : seg.start + (seg.end - seg.start) * .45;
  const sh = shot(one && !hidden ? t - S.reveal1 : lt);
  const key = `${S.id}-r${it.rank}`, ph = S.photos[key], { x, y, w, h } = PHOTO;
  ladder(c, it.rank, !hidden && one);
  const k = out(lt / .28); c.save(); c.translate((1 - k) * (it.rank % 2 ? W : -W), 0);
  frameCard(c, x, y, w, h);
  if (ph) {
    if (hidden) { c.save(); c.beginPath(); c.roundRect(x, y, w, h, 14); c.clip(); c.filter = 'blur(46px) brightness(.6)'; photo(c, ph, x, y, w, h, 1.5); c.restore(); }
    else photo(c, ph, x, y, w, h, sh.zoom, sh.panX, sh.panY);
    if (!hidden) { font(c, 22, P.body, 600); const cw = c.measureText(ph.credit).width + 20; c.fillStyle = 'rgba(0,0,0,.6)'; c.fillRect(x + w - cw - 6, y + h - 38, cw, 32); text(c, ph.credit, x + w - 16, y + h - 21, 22, P.body, '#fff', { align: 'right', wt: 600 }); }
  } else {
    box(c, x, y, w, h, 14, S.skin === 'swiss' || S.skin === 'dataviz' ? '#fff' : P.panel);
    if (!hidden) {
      if (sh.n % 2 === 0) { icon(c, it.icon, x + w / 2, y + h * .40, 230 * (1 + sh.k * .06), t); block(c, it.name.toUpperCase(), x + w / 2, y + h * .80, w - 80, 66, P.head, 2, S.skin === 'lighttable' ? '#fff' : P.ink); }
      else { c.save(); c.globalAlpha = .25; icon(c, it.icon, x + w / 2, y + h / 2, 330, t); c.restore(); block(c, it.sub, x + w / 2, y + h * .30, w - 100, 60, P.body, 2, P.acc); block(c, it.stat, x + w / 2, y + h * .60, w - 80, 190, P.head, 1, S.skin === 'lighttable' ? '#fff' : P.ink); }
    }
  }
  if (hidden) { const pulse = 1 + .07 * Math.sin(t * 14); text(c, '?', x + w / 2, y + h / 2, 360 * pulse, P.head, P.acc, { stroke: '#000', lw: 26 }); }
  if (sh.flash > 0 && !hidden) { c.fillStyle = `rgba(255,255,255,${sh.flash * .55})`; c.fillRect(x, y, w, h); }
  c.restore();
  // rank badge
  const bs = back((lt - .1) / .3); c.save(); c.translate(x + 62, y + 14); c.scale(bs, bs); c.rotate(-.08);
  box(c, -82, -58, 164, 116, 22, P.acc, '#000', 5); text(c, `#${it.rank}`, 0, 6, 80, P.head, P.onAcc); c.restore();
  // name + stat
  if (hidden) { block(c, 'WHO IS NUMBER ONE?', CX, 1225, 860, 72, P.head, 2, P.ink); return; }
  block(c, it.name.toUpperCase(), CX, 1160, 870, 64, P.head, 1, P.ink);
  const sk = clamp((t - statAt) / .35);
  if (sk > 0) {
    c.save(); c.translate(CX, 1272); c.scale(back(sk), back(sk));
    const f = fit(c, it.stat, 600, 112, P.head, 1); const sw = c.measureText(it.stat).width + 70;
    box(c, -sw / 2, -72, sw, 144, 26, P.acc); text(c, it.stat, 0, 6, f.size, P.head, P.onAcc); c.restore();
    c.save(); c.globalAlpha = sk; block(c, it.sub, CX, 1372, 840, 38, P.body, 1, P.ink, { wt: 700 }); c.restore();
  }
}
function hookBeat(c, lt, t) {
  const top = S.items[S.items.length - 1], ph = S.photos[`${S.id}-hook`] || S.photos[`${S.id}-r1`];
  const { x, y, w, h } = { x: 90, y: 420, w: 830, h: 960 };
  frameCard(c, x, y, w, h);
  if (ph) { c.save(); c.beginPath(); c.roundRect(x, y, w, h, 14); c.clip(); if (!S.photos[`${S.id}-hook`]) c.filter = 'blur(34px) brightness(.55)'; else c.filter = 'brightness(.6)'; photo(c, { ...ph, fit: 'cover' }, x, y, w, h, 1.12 + lt * .05); c.restore(); }
  else { box(c, x, y, w, h, 14, P.panel); c.save(); c.globalAlpha = .45; icon(c, top.icon, x + w / 2, y + h * .5, 300 + lt * 12, t); c.restore(); }
  const f = fit(c, S.hook_screen, 760, 118, P.head, 4), lh = f.size * 1.18, y0 = y + h * (S.photos[`${S.id}-hook`] ? .74 : .5) - (f.lines.length - 1) * lh / 2;
  f.lines.forEach((l, i) => { const s = 1 + .03 * Math.sin(lt * 5 + i); c.save(); c.translate(x + w / 2, y0 + i * lh); c.rotate(i % 2 ? .014 : -.018); c.scale(s, s);
    font(c, f.size, P.head); const lw = c.measureText(l).width; box(c, -lw / 2 - 22, -lh * .46, lw + 44, lh * .92, 12, i % 2 ? '#fff' : P.acc);
    text(c, l, 0, 5, f.size, P.head, i % 2 ? '#111' : P.onAcc); c.restore(); });
}
function introBeat(c, lt, t) {
  const k = out(lt / .3); c.save(); c.translate(0, (1 - k) * 90); c.globalAlpha = k;
  box(c, 90, 440, 830, 900, 26, P.panel, P.acc, 6);
  const ink = S.skin === 'lighttable' ? '#fff' : P.ink;
  text(c, 'RANKED BY', CX, 530, 46, P.head, P.acc);
  block(c, S.criterion, CX, 650, 750, 54, P.body, 3, ink);
  text(c, `DATA: ${S.asof.toUpperCase()}`, CX, 780, 32, P.body, ink, { wt: 700 });
  for (let i = 0; i < 5; i++) { const rk = 5 - i, kk = back((lt - .25 - i * .14) / .3); if (kk <= 0) continue; const yy = 880 + i * 90;
    c.save(); c.translate(CX, yy); c.scale(kk, kk); box(c, -340, -36, 680, 72, 16, rk === 1 ? P.acc : null, P.acc, 4);
    text(c, `#${rk}`, -285, 4, 44, P.head, rk === 1 ? P.onAcc : ink); text(c, rk === 1 ? '?  ?  ?' : '· · · · ·', 30, 4, 40, P.head, rk === 1 ? P.onAcc : ink); c.restore(); }
  c.restore();
}
function endCard(c, t) {
  window.__end = 0; const t0 = T.cta.start - .2; if (t < t0) return false;
  const k = out((t - t0) / .4); window.__end = k;
  c.save(); c.globalAlpha = k; c.fillStyle = P.bg; c.fillRect(0, 0, W, H); BG[S.skin](c, t);
  const ink = P.ink;
  block(c, S.question.toUpperCase(), CX, 330, 850, 76, P.head, 3, ink);
  S.items.forEach((it, i) => { const kk = out((t - t0 - .1 - i * .08) / .3), y = 560 + i * 108; c.save(); c.translate((1 - kk) * -W, 0);
    box(c, 90, y - 46, 830, 92, 18, it.rank === 1 ? P.acc : P.panel, P.acc, 4);
    const col = it.rank === 1 ? P.onAcc : (S.skin === 'lighttable' ? '#fff' : ink);
    text(c, `#${it.rank}`, 120, y + 3, 40, P.head, col, { align: 'left' });
    const f = fit(c, it.name, 470, 42, P.body, 1); text(c, it.name, 220, y + 3, f.size, P.body, col, { align: 'left' });
    const g = fit(c, it.stat, 190, 40, P.head, 1); text(c, it.stat, 895, y + 3, g.size, P.head, col, { align: 'right' }); c.restore(); });
  block(c, 'Follow OmniFacts for more Top 5s', CX, 1180, 840, 50, P.body, 2, ink);
  const bk = back((t - t0 - .35) / .45), pulse = 1 + .045 * Math.sin((t - t0) * 7);
  if (bk > 0) { c.save(); c.translate(CX, 1320); c.scale(bk * pulse, bk * pulse); box(c, -250, -72, 500, 144, 72, P.acc, '#fff', 8); text(c, '+ FOLLOW', 0, 6, 72, P.head, P.onAcc); c.restore(); }
  text(c, 'Comment your pick', CX, 1460, 40, P.body, ink, { wt: 700 });
  c.restore(); return true;
}

// ——— word-by-word captions ———
function buildPages(tl) {
  const res = [];
  for (const seg of tl.segs) {
    if (seg.id === 'cta') continue;
    const ws = tl.words.filter(w => w.seg === seg.id); let cur = [];
    const flush = () => { if (cur.length) res.push(cur), cur = []; };
    for (const w of ws) { cur.push(w); const chars = cur.map(x => x.w).join(' ').length; if (cur.length >= 3 || chars > 15 || /[.!?,:;]$/.test(w.w)) flush(); }
    flush();
  }
  res.forEach((p, i) => { p.s = p[0].s - .05; p.e = Math.min(p[p.length - 1].e + .35, res[i + 1] ? res[i + 1][0].s - .05 : 1e9); });
  return res;
}
function captions(c, t) {
  window.__cap = null; const p = pages.find(p => t >= p.s && t < p.e); if (!p) return;
  const size = 70, y = 1490; c.save(); font(c, size, P.head);
  const words = p.map(w => w.w), space = size * .36, widths = words.map(w => c.measureText(w).width);
  const total = widths.reduce((a, b) => a + b, 0) + space * (words.length - 1), maxW = R - L - 60, k = total + 64 > maxW ? maxW / (total + 64) : 1;
  c.translate(CX, y); c.scale(k, k);
  window.__cap = { x0: CX - (total / 2 + 32) * k, x1: CX + (total / 2 + 32) * k, y0: y - size * .72 * k, y1: y + size * .72 * k, n: p.length };
  const pop = back((t - p.s) / .14); c.scale(.86 + .14 * pop, .86 + .14 * pop);
  box(c, -total / 2 - 32, -size * .7, total + 64, size * 1.4, 22, '#0b0b0f');
  let x = -total / 2;
  p.forEach((w, i) => { const on = t >= w.s - .03, cur = on && (i === p.length - 1 || t < p[i + 1].s - .03);
    text(c, words[i], x + widths[i] / 2, 5, cur ? size * 1.04 : size, P.head, cur ? '#ffe14d' : (on ? '#fff' : 'rgba(255,255,255,.5)')); x += widths[i] + space; });
  c.restore();
}

let BEATS;
function render(c, t) {
  c.setTransform(1, 0, 0, 1, 0, 0); c.globalAlpha = 1; c.filter = 'none';
  c.fillStyle = P.bg; c.fillRect(0, 0, W, H); BG[S.skin](c, t);
  let i = BEATS.length - 1; while (i > 0 && t < BEATS[i].from) i--;
  const b = BEATS[i], lt = t - Math.max(0, b.from);
  header(c, t);
  c.save(); b.f(c, lt, t); c.restore();
  captions(c, t);
  if (i > 0 && lt < .1) { c.fillStyle = `rgba(255,255,255,${(1 - lt / .1) * .35})`; c.fillRect(0, 0, W, H); }
  if (endCard(c, t)) window.__cap = null;
}
const load = src => new Promise((res, rej) => { const i = new Image(); i.onload = () => res(i); i.onerror = () => rej(new Error(src)); i.src = src; });
async function boot() {
  const [tl, spec] = await Promise.all([fetch('timeline.json').then(r => r.json()), fetch('spec.json').then(r => r.json())]);
  S = spec; P = SKINS[S.skin]; T = Object.fromEntries(tl.segs.map(s => [s.id, s]));
  for (const ph of Object.values(S.photos)) IMG[ph.file] = await load(ph.file);
  for (const f of new Set([P.head, P.body])) for (const w of [600, 700, 800]) await document.fonts.load(`${w} 40px '${f}'`);
  await document.fonts.ready;
  pages = buildPages(tl);
  for (const p of pages) if (p.s < T.cta.start - .2) p.e = Math.min(p.e, T.cta.start - .2);   // never runs into the end card
  BEATS = [{ from: -1, f: hookBeat }, { from: T.intro.start - .15, f: introBeat },
    ...S.items.map(it => ({ from: T[`r${it.rank}`].start - .15, f: (c, lt, t) => itemBeat(c, it, lt, t) }))];
  const ctx = document.getElementById('c').getContext('2d');
  window.DUR = tl.dur; window.render = t => render(ctx, t);
  window.__pages = pages.map(p => [p.s, p.e, p.map(w => w.w).join(' ')]); window.__ctaStart = T.cta.start;
  window.render(0); window.READY = true;
}
boot();
