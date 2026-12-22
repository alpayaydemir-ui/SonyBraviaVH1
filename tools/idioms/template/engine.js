// Funny American Idioms — one canvas engine, five code-drawn looks (our own code; Lemo-Opuscar
// style ideas: 39 Pictogram Motion, 60 Microgame, 44 Blueprint, 79 Paper Pop-up, 85 Crayon World).
// Every sprite is built from polygons; the look decides how a polygon is painted.
// Renderer contract (lemo-opuscar core/render): window.READY, window.DUR, window.render(t).
// QC contract (tools/mag90/qc_page.mjs): window.__pages, __cap, __end, __ctaStart.
'use strict';
const W = 1080, H = 1920, CX = 505, TAU = Math.PI * 2;
const clamp = (v, a = 0, b = 1) => Math.max(a, Math.min(b, v));
const back = k => { k = clamp(k) - 1; return k * k * (2.7 * k + 1.7) + 1; };
const hash = n => { const x = Math.sin(n * 127.1 + 311.7) * 43758.5453; return x - Math.floor(x); };
let g, T = 0, LOOK, SEED = 0;

const LOOKS = {
  pictogram: { bg: ['#ffcf2e', '#ffb81f'], ink: '#17161c', text: '#17161c', accent: '#e8412c', capBg: '#17161c', capFg: '#ffffff', capHi: '#ffcf2e', title: 'Fredoka', body: 'Fredoka', lw: 0 },
  microgame: { bg: ['#7b3ff2', '#5a23d1'], ink: '#140a2e', text: '#ffffff', accent: '#ffe14d', capBg: '#140a2e', capFg: '#ffffff', capHi: '#4dffb8', title: 'Titan One', body: 'Titan One', lw: 9 },
  blueprint: { bg: ['#12579e', '#0c4480'], ink: '#eaf6ff', text: '#ffffff', accent: '#ffe27a', capBg: '#082f5c', capFg: '#ffffff', capHi: '#ffe27a', title: 'Fredoka', body: 'Fredoka', lw: 5 },
  popup: { bg: ['#8fd8e8', '#c9f0f4'], ink: '#2b2350', text: '#2b2350', accent: '#e8456b', capBg: '#fffaf0', capFg: '#2b2350', capHi: '#e8456b', title: 'Titan One', body: 'Baloo 2', lw: 0 },
  crayon: { bg: ['#fbf3df', '#f6ead0'], ink: '#4a2f22', text: '#4a2f22', accent: '#e2502f', capBg: '#ffffff', capFg: '#4a2f22', capHi: '#2f7de2', title: 'Patrick Hand', body: 'Patrick Hand', lw: 7 },
};

// ——— polygons ———
function paint(pts, fill, o = {}) {
  const k = o.look || LOOK.name, seed = ++SEED;
  if (k === 'crayon') {                       // hand-wobbled outline, redrawn "on twos"
    const tw = Math.floor(T * 6);
    pts = dense(pts, 26).map((p, i) => [p[0] + (hash(seed * 31 + i + tw * 7) - .5) * 7, p[1] + (hash(seed * 57 + i + tw * 3) - .5) * 7]);
  }
  const path = () => { g.beginPath(); pts.forEach((p, i) => i ? g.lineTo(p[0], p[1]) : g.moveTo(p[0], p[1])); g.closePath(); };
  g.save(); g.lineJoin = 'round'; g.lineCap = 'round';
  path();
  if (k === 'popup') { g.shadowColor = 'rgba(30,20,60,.35)'; g.shadowBlur = 6; g.shadowOffsetX = 12; g.shadowOffsetY = 14; }
  if (fill) {
    if (k === 'blueprint') { g.globalAlpha *= .62; g.fillStyle = fill; g.fill(); g.globalAlpha /= .62; }
    else { g.fillStyle = fill; g.fill(); }
  }
  g.shadowColor = 'transparent';
  if (k === 'popup') { g.lineWidth = 7; g.strokeStyle = '#ffffff'; g.stroke(); }
  if (k === 'crayon' && fill) {               // waxy diagonal strokes inside the shape
    g.save(); g.clip(); g.strokeStyle = 'rgba(255,255,255,.3)'; g.lineWidth = 5;
    const xs = pts.map(p => p[0]), ys = pts.map(p => p[1]), x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys);
    for (let x = x0 - (y1 - y0); x < x1; x += 17) { g.beginPath(); g.moveTo(x, y1); g.lineTo(x + (y1 - y0), y0); g.stroke(); }
    g.restore(); path();
  }
  if (LOOK.lw && !o.noline) { g.lineWidth = o.lw || LOOK.lw; g.strokeStyle = LOOK.ink; g.stroke(); }
  g.restore();
}
function dense(pts, step) {
  const out = [];
  pts.forEach((p, i) => { const q = pts[(i + 1) % pts.length], n = Math.max(1, Math.round(Math.hypot(q[0] - p[0], q[1] - p[1]) / step));
    for (let j = 0; j < n; j++) out.push([p[0] + (q[0] - p[0]) * j / n, p[1] + (q[1] - p[1]) * j / n]); });
  return out;
}
const E = (x, y, rx, ry, fill, rot = 0, o) => { const c = Math.cos(rot), s = Math.sin(rot);
  paint(Array.from({ length: 36 }, (_, i) => { const a = i / 36 * TAU, px = Math.cos(a) * rx, py = Math.sin(a) * ry; return [x + px * c - py * s, y + px * s + py * c]; }), fill, o); };
const R = (x, y, w, h, r, fill, o) => { r = Math.min(r, w / 2, h / 2); const pts = [];
  [[x + w - r, y + r, -Math.PI / 2], [x + w - r, y + h - r, 0], [x + r, y + h - r, Math.PI / 2], [x + r, y + r, Math.PI]]
    .forEach(([cx, cy, a0]) => { for (let i = 0; i <= 4; i++) { const a = a0 + i / 4 * Math.PI / 2; pts.push([cx + Math.cos(a) * r, cy + Math.sin(a) * r]); } });
  paint(pts, fill, o); };
const P = (pts, fill, o) => paint(pts, fill, o);
function L(pts, w, color) {
  g.save(); g.lineCap = 'round'; g.lineJoin = 'round'; g.strokeStyle = color || LOOK.ink;
  if (LOOK.name === 'blueprint') g.strokeStyle = LOOK.ink;
  g.lineWidth = w; g.beginPath(); pts.forEach((p, i) => i ? g.lineTo(p[0], p[1]) : g.moveTo(p[0], p[1])); g.stroke(); g.restore();
}
// group transform: translate, scale, rotate
function at(x, y, s, fn, rot = 0, sy) { g.save(); g.translate(x, y); g.rotate(rot); g.scale(s, sy ?? s); fn(); g.restore(); }

// ——— text ———
function font(size, fam) { fam = fam || LOOK.title; g.font = `${fam === 'Fredoka' || fam === 'Baloo 2' ? 700 : 400} ${size}px "${fam}"`; }
function wrap(text, maxW) { const out = []; let line = '';
  for (const w of text.split(' ')) { const t = line ? line + ' ' + w : w; if (line && g.measureText(t).width > maxW) { out.push(line); line = w; } else line = t; }
  out.push(line); return out; }
function fit(text, maxW, size, maxLines, fam) { let s = size, lines;
  for (; s > 30; s -= 4) { font(s, fam); lines = text.split('\n').flatMap(t => wrap(t, maxW)); if (lines.length <= maxLines && lines.every(l => g.measureText(l).width <= maxW)) break; }
  return { s, lines }; }
function TX(text, x, y, size, color, stroke, fam, sw = .18) {
  font(size, fam); g.textAlign = 'center'; g.textBaseline = 'middle'; g.lineJoin = 'round';
  if (stroke) { g.lineWidth = size * sw; g.strokeStyle = stroke; g.strokeText(text, x, y); }
  g.fillStyle = color || LOOK.text; g.fillText(text, x, y);
}
function headline(text, y, k, size = 118, color) {
  if (!text || k <= 0) return; const f = fit(text, 850, size, 2), sc = .6 + .4 * back(k * 4);
  g.save(); g.translate(CX, y); g.scale(sc, sc);
  const stroke = LOOK.name === 'microgame' ? LOOK.ink : LOOK.name === 'popup' || LOOK.name === 'crayon' ? '#ffffff' : null;
  if (LOOK.name === 'crayon') f.lines.forEach((l, i) => TX(l, 0, (i - (f.lines.length - 1) / 2) * f.s * 1.08, f.s, LOOK.text, LOOK.text, null, .04));   // slightly bolder hand lettering
  f.lines.forEach((l, i) => TX(l, 0, (i - (f.lines.length - 1) / 2) * f.s * 1.08, f.s, color, LOOK.name === 'crayon' ? null : stroke));
  g.restore();
}
function note(text, y, k) {      // small label card under the headline
  if (!text || k <= 0) return; const f = fit(text, 760, 48, 2, LOOK.body);
  const w = Math.max(...f.lines.map(l => g.measureText(l).width)) + 60, h = f.lines.length * f.s * 1.15 + 30;
  g.save(); g.globalAlpha = clamp(k * 4);
  R(CX - w / 2, y - h / 2, w, h, 22, LOOK.name === 'blueprint' ? '#082f5c' : '#ffffff');
  f.lines.forEach((l, i) => TX(l, CX, y + (i - (f.lines.length - 1) / 2) * f.s * 1.15, f.s, LOOK.name === 'blueprint' ? '#ffffff' : '#201830', null, LOOK.body));
  g.restore();
}
function stamp(text, x, y, k, rot = -.16) {
  if (!text || k <= 0) return; const sc = 2 - back(k * 3);
  g.save(); g.translate(x, y); g.rotate(rot); g.scale(sc, sc); g.globalAlpha = clamp(k * 5); font(58);
  const w = g.measureText(text).width + 44;
  g.fillStyle = 'rgba(255,255,255,.93)'; g.fillRect(-w / 2, -48, w, 96); g.lineWidth = 9; g.strokeStyle = '#c8201c'; g.strokeRect(-w / 2, -48, w, 96);
  TX(text, 0, 4, 58, '#c8201c'); g.restore();
}
function bubble(text, x, y, k, tail = 0, maxW = 420) {
  if (k <= 0) return; const f = fit(text, maxW, 56, 3, LOOK.body), sc = back(k * 3);
  const w = Math.max(...f.lines.map(l => g.measureText(l).width)) + 66, h = f.lines.length * f.s * 1.15 + 44;
  g.save(); g.translate(x, y); g.scale(sc, sc);
  P([[tail * 30 - 26, h / 2 - 6], [tail * 30 + 26, h / 2 - 6], [tail * 110, h / 2 + 52]], '#ffffff', { look: 'pictogram' });
  R(-w / 2, -h / 2, w, h, 40, '#ffffff', { look: 'pictogram' });
  f.lines.forEach((l, i) => TX(l, 0, (i - (f.lines.length - 1) / 2) * f.s * 1.15 + 3, f.s, '#201830', null, LOOK.body));
  g.restore();
}

// ——— background per look ———
function background() {
  const k = LOOK.name, gr = g.createLinearGradient(0, 0, 0, H); gr.addColorStop(0, LOOK.bg[0]); gr.addColorStop(1, LOOK.bg[1]);
  g.fillStyle = gr; g.fillRect(0, 0, W, H);
  if (k === 'microgame') { g.save(); g.translate(CX, 880); g.rotate(T * .25); g.fillStyle = 'rgba(255,255,255,.09)';
    for (let i = 0; i < 14; i++) { g.rotate(TAU / 14); g.beginPath(); g.moveTo(0, 0); g.lineTo(1500, -150); g.lineTo(1500, 150); g.fill(); } g.restore(); }
  if (k === 'blueprint') { g.strokeStyle = 'rgba(255,255,255,.14)'; g.lineWidth = 2; const d = (T * 14) % 60;
    for (let x = d; x < W; x += 60) { g.beginPath(); g.moveTo(x, 0); g.lineTo(x, H); g.stroke(); }
    for (let y = d; y < H; y += 60) { g.beginPath(); g.moveTo(0, y); g.lineTo(W, y); g.stroke(); }
    g.lineWidth = 5; g.strokeStyle = 'rgba(255,255,255,.5)'; g.strokeRect(30, 30, W - 60, H - 60); }
  if (k === 'pictogram') { g.fillStyle = 'rgba(255,255,255,.28)'; for (let y = 0; y < 14; y++) for (let x = 0; x < 9; x++) { g.beginPath(); g.arc(x * 140 + (y % 2) * 70 - 20, y * 150 + (T * 22) % 150 - 60, 10, 0, TAU); g.fill(); }
    g.fillStyle = '#17161c'; g.fillRect(0, 1232, W, 14); }
  if (k === 'popup') { for (let i = 0; i < 4; i++) { const x = ((i * 340 + T * 18) % 1400) - 160, y = 620 + (i % 2) * 90; E(x, y, 90, 34, '#ffffff'); E(x + 50, y - 24, 54, 34, '#ffffff'); }
    P([[-20, 1190], [CX, 1250], [W + 20, 1190], [W + 20, H + 20], [-20, H + 20]], '#fff3d9'); L([[CX, 1250], [CX, H]], 6, '#e3d2ae'); }
  if (k === 'crayon') { E(900, 640, 70, 70, '#ffd23f'); for (let i = 0; i < 8; i++) L([[900 + Math.cos(i * .8 + T) * 90, 640 + Math.sin(i * .8 + T) * 90], [900 + Math.cos(i * .8 + T) * 125, 640 + Math.sin(i * .8 + T) * 125]], 9, '#f2a51c');
    P([[-20, 1200], [200, 1170], [430, 1210], [700, 1165], [W + 20, 1195], [W + 20, H + 20], [-20, H + 20]], '#8fce62'); }
}

// ——— captions (word by word, max 3 words) ———
let PAGES = [];
function pages(words) {
  const out = []; let cur = [];
  const flush = () => { if (cur.length) out.push(cur); cur = []; };
  for (const w of words) {
    if (cur.length && (cur.length >= 3 || cur.map(x => x.w).join(' ').length + w.w.length > 17 || cur[0].seg !== w.seg)) flush();
    cur.push(w); if (/[.,?!:;]$/.test(w.w)) flush();
  }
  flush();
  return out.map((c, i) => ({ words: c, s: c[0].s, e: Math.min(out[i + 1] ? out[i + 1][0].s : 1e9, c[c.length - 1].e + .45) }));
}
function captions(t) {
  window.__cap = null; const p = PAGES.find(p => t >= p.s - .03 && t < p.e); if (!p) return;
  let size = 82; const gap = 24;
  const width = () => { font(size, LOOK.body); return p.words.reduce((a, w) => a + g.measureText(w.w).width, 0) + gap * (p.words.length - 1); };
  while (width() > 780 && size > 44) size -= 4;
  const total = width(), y = 1420, bw = total + 70;
  g.save(); g.fillStyle = LOOK.capBg; g.beginPath(); g.roundRect(CX - bw / 2, y - 76, bw, 152, 34); g.fill();
  g.lineWidth = 6; g.strokeStyle = LOOK.name === 'blueprint' ? '#ffffff' : LOOK.ink; g.stroke();
  let x = CX - total / 2; g.textAlign = 'left'; g.textBaseline = 'middle';
  p.words.forEach((w, i) => { const on = t >= w.s - .03 && (i === p.words.length - 1 || t < p.words[i + 1].s - .03);
    font(size, LOOK.body); const ww = g.measureText(w.w).width;
    g.fillStyle = on ? LOOK.capHi : LOOK.capFg; g.fillText(w.w, x, y + (on ? -5 : 3)); x += ww + gap; });
  g.restore();
  window.__cap = { x0: CX - bw / 2, x1: CX + bw / 2, y0: y - 76, y1: y + 76 };
}
function watermark() {
  g.save(); g.globalAlpha = .92; g.fillStyle = '#ffc531'; g.beginPath(); g.arc(84, 196, 14, 0, TAU); g.fill();
  g.strokeStyle = LOOK.ink; g.lineWidth = 3; g.stroke();
  font(42, 'Fredoka'); g.textAlign = 'left'; g.textBaseline = 'middle'; g.fillStyle = LOOK.text; g.fillText('OmniFacts', 108, 198); g.restore();
}
function endCard(k) {
  window.__end = clamp(k); if (k <= 0) return;
  const sc = .7 + .3 * back(k);
  g.save(); g.globalAlpha = clamp(k * 1.5); g.translate(CX, 900); g.scale(sc, sc);
  g.fillStyle = '#1b1033'; g.beginPath(); g.roundRect(-390, -270, 780, 540, 50); g.fill(); g.lineWidth = 10; g.strokeStyle = '#ffffff'; g.stroke();
  TX('Follow', 0, -160, 96, '#ffd23f', null, 'Titan One'); TX('OmniFacts', 0, -50, 108, '#ffd23f', null, 'Titan One');
  TX(window.DATA.spec.endline || 'for more idioms!', 0, 60, 54, '#ffffff', null, 'Titan One');
  g.fillStyle = '#e0213f'; g.beginPath(); g.roundRect(-190, 130, 380, 100, 50); g.fill(); TX('+ FOLLOW', 0, 184, 54, '#ffffff', null, 'Titan One');
  g.restore();
}

async function boot() {
  const D = window.DATA, ep = EPISODES[D.spec.id];
  LOOK = { name: D.spec.style, ...LOOKS[D.spec.style] };
  const fonts = [['Fredoka', 'fredoka.ttf', { weight: '300 700' }], ['Titan One', 'titanone.ttf'], ['Baloo 2', 'baloo2.ttf', { weight: '400 800' }], ['Patrick Hand', 'patrickhand.ttf']];
  for (const [fam, file, d] of fonts) document.fonts.add(await new FontFace(fam, `url(fonts/${file})`, d || {}).load());
  g = document.getElementById('c').getContext('2d');
  const segs = Object.fromEntries(D.segs.map(s => [s.id, s])), order = D.segs.map(s => s.id);
  PAGES = pages(D.words);
  window.__pages = PAGES.map(p => [p.s, p.e, p.words.map(w => w.w).join(' ')]);
  window.__ctaStart = D.dur - 2.3; window.DUR = D.dur;
  // time of the n-th spoken word inside a segment, so gags land on the voice
  const wordsOf = id => D.words.filter(w => w.seg === id);
  window.render = t => {
    T = t; SEED = 0;
    g.setTransform(1, 0, 0, 1, 0, 0); g.globalAlpha = 1; g.shadowColor = 'transparent';
    let id = order[0]; for (const s of D.segs) if (t >= s.start - .12) id = s.id;
    const s = segs[id], lt = id === 'hook' ? t : t - s.start + .12, len = s.end - s.start, ws = wordsOf(id);
    const info = { t, lt, len, p: clamp(lt / len), at: f => clamp((lt - len * f) * 1.6), said: word => { const w = ws.find(w => w.w.toLowerCase().startsWith(word.toLowerCase())); return w ? clamp((t - w.s + .08) * 2.5) : 0; } };
    background();
    ep.draw[id](info);
    const title = ep.title[id];
    headline(title, 370, id === 'hook' ? 1 : lt, id === 'hook' ? 128 : 108);
    watermark();
    captions(t);
    endCard((t - window.__ctaStart) / .3);
    if (id !== 'hook' && lt < .18) { g.fillStyle = `rgba(255,255,255,${.5 * (1 - lt / .18)})`; g.fillRect(0, 0, W, H); }
  };
  window.READY = true;
}
window.addEventListener('load', () => boot().catch(e => { console.error(e); throw e; }));
