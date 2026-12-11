// OmniFacts Lemo-style shorts: shared page engine (our own code; the Lemo-Opuscar style
// rules are read from its STYLE.md files, never copied here). One film = films/<id>.js,
// which calls L.film({...}). The page follows the Lemo-Opuscar render contract
// (window.READY, window.render(t), window.DUR), so its core/render/video.mjs can render it.
// Data: data.json next to index.html (prep.py): {id, dur, day, words:[{w,t0,t1}], mode}
//   mode "advent": the film draws captions, corner mark, DAY badge and end card itself;
//   mode "clip": footage only, for shorts/plan.json "local:" clips (the pipeline adds text).
'use strict';
const W = 1080, H = 1920, TAU = Math.PI * 2;
const L = window.L = { W, H, TAU };

// --- math ---------------------------------------------------------------------------------
L.clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
L.lerp = (a, b, t) => a + (b - a) * t;
L.seg = (t, a, b) => L.clamp((t - a) / (b - a));
L.eo = t => 1 - Math.pow(1 - L.clamp(t), 3);
L.ei = t => Math.pow(L.clamp(t), 3);
L.eio = t => { t = L.clamp(t); return t < .5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2; };
L.back = (t, s = 1.7) => { t = L.clamp(t) - 1; return t * t * ((s + 1) * t + s) + 1; };
L.spring = (t, k = 9, z = .35) => { t = Math.max(0, t); return 1 - Math.exp(-z * k * t) * Math.cos(k * t * Math.sqrt(1 - z * z)); };
L.twos = (t, fps = 12) => Math.floor(t * fps) / fps;   // stepped "on twos" time
L.rng = seed => () => { seed |= 0; seed = seed + 0x6D2B79F5 | 0; let x = Math.imul(seed ^ seed >>> 15, 1 | seed); x = x + Math.imul(x ^ x >>> 7, 61 | x) ^ x; return ((x ^ x >>> 14) >>> 0) / 4294967296; };
L.hash = (a, b = 0) => { let h = Math.imul(a | 0, 374761393) + Math.imul(b | 0, 668265263); h = Math.imul(h ^ h >>> 13, 1274126177); return ((h ^ h >>> 16) >>> 0) / 4294967296; };
L.noise = x => { const i = Math.floor(x), f = x - i, u = f * f * (3 - 2 * f); return L.lerp(L.hash(i), L.hash(i + 1), u); };

// --- canvas helpers -----------------------------------------------------------------------
L.canvas = (w, h) => { const c = document.createElement('canvas'); c.width = w; c.height = h; return c; };
L.path = (g, pts, close = true) => { g.beginPath(); pts.forEach(([x, y], i) => i ? g.lineTo(x, y) : g.moveTo(x, y)); if (close) g.closePath(); };
L.font = (g, size, family, weight = '') => { g.font = `${weight} ${size}px "${family}"`.trim(); };
// largest size <= max so that text fits width w
L.fitSize = (g, text, w, max, family, weight = '') => {
  let s = max; for (; s > 12; s -= 2) { L.font(g, s, family, weight); if (g.measureText(text).width <= w) break; } return s;
};
L.wrap = (g, text, w) => {
  const out = []; let line = '';
  for (const word of text.split(/\s+/)) {
    const tryLine = line ? line + ' ' + word : word;
    if (line && g.measureText(tryLine).width > w) { out.push(line); line = word; } else line = tryLine;
  }
  if (line) out.push(line); return out;
};
// letter-spaced text (canvas letterSpacing where available)
L.spaced = (g, text, x, y, px) => { g.letterSpacing = px + 'px'; g.fillText(text, x, y); g.letterSpacing = '0px'; };

// --- data / timeline -----------------------------------------------------------------------
const norm = s => s.toLowerCase().replace(/[^a-z0-9]/g, '');
// time of the first word of `phrase` at or after second `from` (first word start)
L.T = (phrase, from = 0, end = false) => {
  const ws = L.D.words, p = phrase.split(/\s+/).map(norm);
  for (let i = 0; i + p.length <= ws.length; i++) {
    if (ws[i].t0 < from - 1e-6) continue;
    if (p.every((x, k) => norm(ws[i + k].w) === x)) return end ? ws[i + p.length - 1].t1 : ws[i].t0;
  }
  console.warn('phrase not found: ' + phrase); return from;
};
// caption chunks: <= maxWords words / maxChars characters, broken after punctuation
L.chunks = (maxWords = 3, maxChars = 18) => {
  const ws = L.D.words.filter(w => !L.D.outro || w.t0 < L.D.outro - .05), out = [];
  let cur = [];
  const flush = () => { if (cur.length) out.push({ words: cur, t0: cur[0].t0, t1: cur[cur.length - 1].t1 }); cur = []; };
  for (const w of ws) {
    const len = cur.map(x => x.w).join(' ').length + w.w.length + 1;
    if (cur.length && (cur.length >= maxWords || len > maxChars)) flush();
    cur.push(w);
    if (/[.,?!:;]$/.test(w.w)) flush();
  }
  flush();
  out.forEach((c, i) => { const n = out[i + 1]; c.end = n && n.t0 - c.t1 < .7 ? n.t0 : c.t1 + .35; });
  return out;
};
// the chunk on screen at t, and the index of the word being spoken (-1 between words)
L.caption = (t, chunks) => {
  const c = chunks.find(c => t >= c.t0 - .05 && t < c.end);
  if (!c) return null;
  let k = -1; c.words.forEach((w, i) => { if (t >= w.t0 - .05) k = i; });
  return { chunk: c, active: k, age: t - c.t0 };
};
// scenes [{at: seconds, ...}] → the current one, its local time and the previous one
L.scene = (t, list) => {
  let i = 0; for (let k = 0; k < list.length; k++) if (t >= list[k].at) i = k;
  return { s: list[i], i, lt: t - list[i].at, prev: list[i - 1], next: list[i + 1] };
};

// --- page -----------------------------------------------------------------------------------
L.film = spec => { L.F = spec; };
async function boot() {
  const q = new URLSearchParams(location.search);
  L.D = await (await fetch(q.get('data') || 'data.json')).json();
  const F = L.F;
  window.DUR = L.D.dur;
  L.D.outro = L.D.mode === 'advent' ? L.T(F.outroWord || 'Follow', Math.max(0, L.D.dur - 8)) : null;
  for (const [fam, file, desc] of F.fonts || []) {
    const ff = new FontFace(fam, `url(fonts/${file})`, desc || {});
    document.fonts.add(await ff.load());
  }
  const cv = document.getElementById('c'); cv.width = W; cv.height = H;
  const g = cv.getContext('2d');
  if (F.setup) await F.setup(g);
  window.render = t => {
    g.setTransform(1, 0, 0, 1, 0, 0); g.globalAlpha = 1; g.globalCompositeOperation = 'source-over';
    g.filter = 'none'; g.shadowColor = 'transparent'; g.shadowBlur = 0; g.setLineDash([]);
    F.draw(g, t);
  };
  window.READY = true;
}
window.addEventListener('load', () => boot().catch(e => { console.error(e); throw e; }));
