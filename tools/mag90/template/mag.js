// 90s Magazine Quiz — one page template for every episode (reads spec.json + timeline.json).
// Look: pastel magazine page, halftone dots, paper grain, VHS scanlines + glitch cuts, stickers and stamps.
// Canvas 1080x1920. Text safe zone x 60..950 (Shorts UI on the right), y 170..1570.
// Renderer contract (lemo-opuscar core/render): window.READY, window.DUR, window.render(t).
// QC contract (qc_page.mjs): window.__pages, window.__cap, window.__end, window.__ctaStart.
const W = 1080, H = 1920, SAFE = { l: 60, r: 950, t: 170, b: 1570 }, CX = (SAFE.l + SAFE.r) / 2;
const clamp = (v, a = 0, b = 1) => Math.max(a, Math.min(b, v));
const lerp = (a, b, k) => a + (b - a) * k;
const ease = { out: k => 1 - Math.pow(1 - clamp(k), 3), inOut: k => (k = clamp(k), k < .5 ? 4 * k * k * k : 1 - Math.pow(-2 * k + 2, 3) / 2),
  back: k => { k = clamp(k); const c = 1.9; return 1 + (c + 1) * Math.pow(k - 1, 3) + c * Math.pow(k - 1, 2); } };
const rnd = seed => () => { seed = (seed * 16807 + 11) % 2147483647; return (seed % 100000) / 100000; };
const F = { mast: "'Bungee'", head: "'Titan One'", body: "'Baloo 2'", vhs: "'VT323'" };
const PALS = [   // one template, the colour rotates by issue
  { bg: '#ffc9df', bg2: '#ffb0d0', acc: '#29c9e0', acc2: '#ff4f9a', ink: '#2a1446', hi: '#ffe14d', paper: '#fffaf2' },
  { bg: '#c3f1f7', bg2: '#a6e7f2', acc: '#ff5fa2', acc2: '#2a9fd8', ink: '#1d1640', hi: '#ffe14d', paper: '#fffaf2' },
  { bg: '#dccbff', bg2: '#cbb5ff', acc: '#9be22d', acc2: '#ff5fa2', ink: '#24123f', hi: '#fff04d', paper: '#fffaf2' },
  { bg: '#ffe0b8', bg2: '#ffd09a', acc: '#2ac4b3', acc2: '#ff5f6d', ink: '#2b1838', hi: '#ffffff', paper: '#fffaf2' },
];
const norm = w => w.toLowerCase().replace(/[’]/g, "'").replace(/[^a-z0-9']/g, '');

// ——— text helpers ———
function font(ctx, size, f, weight = '') { ctx.font = `${weight} ${size}px ${f}`; }
function wrap(ctx, text, maxW) {
  const out = []; let line = '';
  for (const w of text.split(' ')) { const t = line ? line + ' ' + w : w; if (ctx.measureText(t).width > maxW && line) { out.push(line); line = w; } else line = t; }
  if (line) out.push(line); return out;
}
// fit text in a box: shrink until it wraps into <= maxLines lines of maxW
function fitLines(ctx, text, maxW, size, f, maxLines, weight = '') {
  let s = size, lines;
  for (; s > 30; s -= 4) { font(ctx, s, f, weight); lines = wrap(ctx, text, maxW); if (lines.length <= maxLines && lines.every(l => ctx.measureText(l).width <= maxW)) break; }
  return { size: s, lines };
}
function outlined(ctx, text, x, y, size, f, fill, stroke, lw, align = 'center', weight = '') {
  font(ctx, size, f, weight); ctx.textAlign = align; ctx.textBaseline = 'middle'; ctx.lineJoin = 'round';
  if (stroke) { ctx.lineWidth = lw ?? size * .16; ctx.strokeStyle = stroke; ctx.strokeText(text, x, y); }
  ctx.fillStyle = fill; ctx.fillText(text, x, y);
}
// count-up: every number in s animates from 0 at k=0 to its value at k=1, keeping format
function countUp(s, k) {
  if (k >= 1) return s;
  return s.replace(/\d[\d,]*(\.\d+)?/g, m => {
    const dec = (m.split('.')[1] || '').length, v = parseFloat(m.replace(/,/g, '')) * ease.out(k);
    let r = v.toFixed(dec); if (m.includes(',')) r = Number(r).toLocaleString('en-US', { minimumFractionDigits: dec, maximumFractionDigits: dec });
    return r;
  });
}

// ——— page furniture ———
let GRAIN, DOTS;
function makeTextures(P) {
  GRAIN = Object.assign(document.createElement('canvas'), { width: 540, height: 960 });
  const g = GRAIN.getContext('2d'), im = g.createImageData(540, 960), r = rnd(7);
  for (let i = 0; i < im.data.length; i += 4) { const v = r() * 255; im.data[i] = im.data[i + 1] = im.data[i + 2] = v; im.data[i + 3] = 22 + r() * 22; }
  g.putImageData(im, 0, 0);
  DOTS = Object.assign(document.createElement('canvas'), { width: W, height: H });
  const d = DOTS.getContext('2d'); d.fillStyle = P.acc2;
  const blob = (cx, cy, R) => { for (let y = cy - R; y < cy + R; y += 26) for (let x = cx - R; x < cx + R; x += 26) {
    const off = ((y / 26) | 0) % 2 ? 13 : 0, dist = Math.hypot(x + off - cx, y - cy) / R; if (dist < 1) { d.globalAlpha = .55; d.beginPath(); d.arc(x + off, y, 10 * (1 - dist), 0, 7); d.fill(); } } };
  blob(1010, 360, 380); blob(40, 1500, 420); blob(1060, 1860, 260);
}
function background(ctx, P, t) {
  ctx.fillStyle = P.bg; ctx.fillRect(0, 0, W, H);
  ctx.fillStyle = P.bg2; for (let i = -2; i < 14; i++) { ctx.beginPath(); ctx.moveTo(i * 160, 0); ctx.lineTo(i * 160 + 70, 0); ctx.lineTo(i * 160 - 330, H); ctx.lineTo(i * 160 - 400, H); ctx.fill(); }
  ctx.drawImage(DOTS, 0, 0);
  // squiggles + shapes (memphis style), slow drift
  const r = rnd(3); ctx.lineWidth = 9; ctx.lineCap = 'round';
  for (let i = 0; i < 9; i++) {
    const x = r() * W, y = 380 + r() * 1100, kind = i % 3, rot = r() * 6 + t * .2 * (i % 2 ? 1 : -1);
    ctx.save(); ctx.translate(x, y + Math.sin(t * 1.3 + i) * 8); ctx.rotate(rot); ctx.globalAlpha = .35;
    ctx.strokeStyle = i % 2 ? P.acc : P.ink; ctx.fillStyle = P.hi;
    if (kind === 0) { ctx.beginPath(); for (let s = 0; s < 5; s++) ctx.lineTo(s * 22 - 44, s % 2 ? -14 : 14); ctx.stroke(); }
    else if (kind === 1) { ctx.beginPath(); ctx.moveTo(0, -22); ctx.lineTo(22, 18); ctx.lineTo(-22, 18); ctx.closePath(); ctx.stroke(); }
    else { ctx.beginPath(); ctx.arc(0, 0, 14, 0, 7); ctx.fill(); }
    ctx.restore();
  }
  ctx.globalAlpha = 1;
}
function grain(ctx, t) {
  const f = Math.floor(t * 12), r = rnd(f + 1);
  ctx.save(); ctx.globalCompositeOperation = 'multiply'; ctx.globalAlpha = .55;
  ctx.drawImage(GRAIN, -r() * 40, -r() * 40, W + 80, H + 80); ctx.restore();
}
function scanlines(ctx, t) {
  ctx.save(); ctx.globalAlpha = .07; ctx.fillStyle = '#000';
  for (let y = 0; y < H; y += 6) ctx.fillRect(0, y, W, 2);
  ctx.globalAlpha = .06; const by = (t * 260) % (H + 200) - 100; ctx.fillStyle = '#fff'; ctx.fillRect(0, by, W, 70);   // rolling bar
  ctx.restore();
}
function sticker(ctx, P, x, y, r, lines, k, rot = .2, fill, color) {
  if (k <= 0) return; const s = ease.back(clamp(k * 1.8));
  ctx.save(); ctx.translate(x, y); ctx.rotate(rot); ctx.scale(s, s);
  ctx.fillStyle = P.ink; ctx.beginPath(); for (let i = 0; i < 24; i++) { const a = i / 24 * Math.PI * 2, rr = i % 2 ? r * .9 : r; ctx.lineTo(Math.cos(a) * rr + 6, Math.sin(a) * rr + 8); } ctx.fill();
  ctx.fillStyle = fill || P.hi; ctx.beginPath(); for (let i = 0; i < 24; i++) { const a = i / 24 * Math.PI * 2, rr = i % 2 ? r * .9 : r; ctx.lineTo(Math.cos(a) * rr, Math.sin(a) * rr); } ctx.fill();
  ctx.lineWidth = 5; ctx.strokeStyle = P.ink; ctx.stroke();
  if (lines.length === 1 && lines[0].length > 6 && lines[0].includes(' ')) lines = lines[0].split(' ');
  const n = lines.length, sz = r * (n > 1 ? .42 : .55);
  lines.forEach((l, i) => { font(ctx, sz, F.mast); const m = ctx.measureText(l).width, kk = Math.min(1, r * 1.55 / m);
    outlined(ctx, l, 0, (i - (n - 1) / 2) * sz * 1.05 + 4, sz * kk, F.mast, color || P.ink, null); });
  ctx.restore();
}
function tape(ctx, P, x, y, w, rot) { ctx.save(); ctx.translate(x, y); ctx.rotate(rot); ctx.globalAlpha = .75; ctx.fillStyle = P.hi; ctx.fillRect(-w / 2, -20, w, 40); ctx.restore(); }
function card(ctx, P, x, y, w, h, rot = 0, fill) {
  ctx.save(); ctx.translate(x, y); ctx.rotate(rot);
  ctx.fillStyle = P.ink; ctx.beginPath(); ctx.roundRect(-w / 2 + 12, -h / 2 + 14, w, h, 18); ctx.fill();
  ctx.fillStyle = fill || P.paper; ctx.beginPath(); ctx.roundRect(-w / 2, -h / 2, w, h, 18); ctx.fill();
  ctx.lineWidth = 6; ctx.strokeStyle = P.ink; ctx.stroke(); ctx.restore();
}
function stampMark(ctx, P, x, y, text, k, rot = -.18, col) {
  if (k <= 0) return; const sc = 2.1 - 1.1 * ease.out(k * 1.7);
  ctx.save(); ctx.translate(x, y); ctx.rotate(rot); ctx.scale(sc, sc); ctx.globalAlpha = clamp(k * 3);
  font(ctx, 74, F.mast); const w = ctx.measureText(text).width + 50;
  ctx.strokeStyle = col || P.acc2; ctx.lineWidth = 9; ctx.strokeRect(-w / 2, -55, w, 110);
  ctx.fillStyle = col || P.acc2; ctx.textAlign = 'center'; ctx.textBaseline = 'middle'; ctx.fillText(text, 0, 6); ctx.restore();
}
function masthead(ctx, P, S, t) {
  const y = 250;
  ctx.save(); ctx.translate(0, 0);
  outlined(ctx, 'REWIND', 92, y + 10, 150, F.mast, P.acc, null, 0, 'left');
  outlined(ctx, 'REWIND', 84, y, 150, F.mast, P.ink, null, 0, 'left');
  font(ctx, 150, F.mast); const mw = ctx.measureText('REWIND').width;
  ctx.fillStyle = P.ink; ctx.fillRect(84, y + 92, Math.min(mw, 640), 46);
  outlined(ctx, S.kind === 'quiz' ? `THE 90s FACT QUIZ · ${S.kicker}` : `THEN vs NOW · ${S.kicker}`, 96, y + 116, 32, F.vhs, P.hi, null, 0, 'left');
  ctx.restore();
  sticker(ctx, P, 848, 238, 92, ['ISSUE', `#${S.issue}`], 1, .18 + .03 * Math.sin(t * 2));
}

// ——— captions (as in the ep073 batch: up to 3 words a page, current word highlighted) ———
function buildPages(tl) {
  const pages = [];
  for (const seg of tl.segs) {
    if (seg.id === 'cta') continue;
    const ws = tl.words.filter(w => w.seg === seg.id); let cur = [];
    const flush = () => { if (cur.length) pages.push(cur), cur = []; };
    for (const w of ws) { cur.push(w); const chars = cur.map(x => x.w).join(' ').length; if (cur.length >= 3 || chars > 15 || /[.!?,:;]$/.test(w.w)) flush(); }
    flush();
  }
  pages.forEach((p, i) => { p.s = p[0].s - .05; p.e = Math.min(p[p.length - 1].e + .35, pages[i + 1] ? pages[i + 1][0].s - .05 : 1e9); });
  return pages;
}
function captions(ctx, P, pages, t, y) {
  window.__cap = null; const p = pages.find(p => t >= p.s && t < p.e); if (!p) return;
  const size = 88; ctx.save(); font(ctx, size, F.head); ctx.textBaseline = 'middle';
  const words = p.map(w => w.w.replace(/^["'“]+|["'”]+$/g, '')), space = size * .38, widths = words.map(w => ctx.measureText(w).width);
  const total = widths.reduce((a, b) => a + b, 0) + space * (words.length - 1), maxW = SAFE.r - SAFE.l - 60, k = total + 72 > maxW ? maxW / (total + 72) : 1;   // the ink box (+72) must fit too
  ctx.translate(CX, y); ctx.scale(k, k);
  window.__cap = { x0: CX - (total / 2 + 36) * k, x1: CX + (total / 2 + 36) * k, y0: y - size * .75 * k, y1: y + size * .75 * k, n: p.length };
  const pop = ease.back(clamp((t - p.s) / .14)); ctx.scale(.85 + .15 * pop, .85 + .15 * pop);
  ctx.fillStyle = P.ink; ctx.beginPath(); ctx.roundRect(-total / 2 - 36, -size * .72, total + 72, size * 1.44, 24); ctx.fill();
  let x = -total / 2;
  p.forEach((w, i) => {
    const on = t >= w.s - .03, cur = on && (i === p.length - 1 || t < p[i + 1].s - .03);
    ctx.save(); ctx.translate(x + widths[i] / 2, 4); if (cur) ctx.scale(1.08, 1.08); ctx.textAlign = 'center';
    ctx.fillStyle = cur ? P.hi : (on ? '#fff' : 'rgba(255,255,255,.55)'); ctx.fillText(words[i], 0, 0); ctx.restore();
    x += widths[i] + space;
  });
  ctx.restore();
}
function watermark(ctx, P) {
  ctx.save(); font(ctx, 44, F.head); ctx.textBaseline = 'middle'; ctx.textAlign = 'left';
  ctx.fillStyle = P.acc2; ctx.beginPath(); ctx.arc(70, 92, 15, 0, 7); ctx.fill();
  ctx.lineWidth = 9; ctx.strokeStyle = P.ink; ctx.lineJoin = 'round'; ctx.strokeText('OmniFacts', 96, 94); ctx.fillStyle = '#fff'; ctx.fillText('OmniFacts', 96, 94);
  ctx.restore();
}
function vhsOsd(ctx, P, t) {   // camcorder on-screen display, top right (inside the safe x range)
  ctx.save(); font(ctx, 46, F.vhs); ctx.textAlign = 'right'; ctx.textBaseline = 'middle';
  const blink = Math.floor(t * 2) % 2 === 0; ctx.fillStyle = '#fff'; ctx.strokeStyle = P.ink; ctx.lineWidth = 6;
  const s = `PLAY ▶  SP`; ctx.strokeText(s, 940, 92); ctx.fillText(s, 940, 92);
  if (blink) { ctx.fillStyle = '#ff3355'; ctx.beginPath(); ctx.arc(690, 92, 10, 0, 7); ctx.fill(); }
  ctx.restore();
}

// ——— beats ———
function hookBeat(ctx, P, S, T, lt, t) {
  const { size, lines } = fitLines(ctx, S.hook_screen, 840, 124, F.mast, 4);
  const lh = size * 1.12, y0 = 820 - (lines.length - 1) * lh / 2;
  lines.forEach((l, i) => {   // the hook must read in the first second
    const s = 1 + .025 * Math.sin(lt * 5 + i);   // every line is there on frame 0
    ctx.save(); ctx.translate(CX, y0 + i * lh); ctx.rotate(i % 2 ? .015 : -.02); ctx.scale(s, s);
    font(ctx, size, F.mast); const w = ctx.measureText(l).width;
    ctx.fillStyle = i % 2 ? P.acc : P.hi; ctx.fillRect(-w / 2 - 24, -lh * .46, w + 48, lh * .92);
    outlined(ctx, l, 4, 6, size, F.mast, P.ink, null); outlined(ctx, l, 0, 0, size, F.mast, i % 2 ? '#fff' : P.ink, null);
    ctx.restore();
  });
  sticker(ctx, P, 790, 1230, 110, S.kind === 'quiz' ? ['QUIZ', 'TIME!'] : ['THEN', 'vs NOW'], (lt - .5) / .4, -.2, P.acc2, '#fff');
  sticker(ctx, P, 250, 1250, 90, S.kind === 'quiz' ? ['SCORE', `/${S.qs.length}`] : ['GUESS', 'FIRST!'], (lt - .8) / .4, .15);
}
function introBeat(ctx, P, S, T, lt, t) {
  card(ctx, P, CX, 830, 820, 700, -.02);
  tape(ctx, P, CX - 250, 490, 200, -.3); tape(ctx, P, CX + 250, 490, 200, .3);
  outlined(ctx, `ISSUE #${S.issue}`, CX, 610, 70, F.vhs, P.acc2, null);
  const title = S.kind === 'quiz' ? `90s ${S.kicker} QUIZ` : `${S.kicker}: THEN vs NOW`;
  const f = fitLines(ctx, title, 720, 104, F.mast, 2);
  f.lines.forEach((l, i) => outlined(ctx, l, CX, 730 + i * f.size * 1.1, f.size, F.mast, P.ink, null));
  if (S.kind === 'quiz') {
    const n = S.qs.length, bw = 110, x0 = CX - (n * bw + (n - 1) * 20) / 2 + bw / 2;
    for (let i = 0; i < n; i++) { const k = clamp((lt - .3 - i * .1) / .3); if (k <= 0) continue; const s = ease.back(k);
      ctx.save(); ctx.translate(x0 + i * (bw + 20), 1010); ctx.scale(s, s); ctx.fillStyle = P.paper; ctx.strokeStyle = P.ink; ctx.lineWidth = 6;
      ctx.beginPath(); ctx.roundRect(-bw / 2, -bw / 2, bw, bw, 14); ctx.fill(); ctx.stroke(); outlined(ctx, `${i + 1}`, 0, 6, 64, F.mast, P.acc2, null); ctx.restore(); }
    outlined(ctx, 'PICK A, B OR C · KEEP SCORE', CX, 1120, 44, F.vhs, P.ink, null);
  } else {
    const k = ease.out(clamp((lt - .3) / .5));
    ctx.save(); ctx.globalAlpha = k; ctx.fillStyle = P.acc; ctx.fillRect(CX - 360, 960, 340, 120); ctx.fillStyle = P.acc2; ctx.fillRect(CX + 20, 960, 340, 120); ctx.restore();
    outlined(ctx, 'THEN', CX - 190, 1022, 74, F.mast, P.ink, null); outlined(ctx, 'NOW', CX + 190, 1022, 74, F.mast, '#fff', null);
    outlined(ctx, 'GUESS THE NUMBER BEFORE IT LANDS', CX, 1130, 40, F.vhs, P.ink, null);
  }
}
const LET = ['A', 'B', 'C', 'D'];
function quizBeat(i) {
  return (ctx, P, S, T, lt, t) => {
    const q = S.qs[i], qs = T.s(`q${i + 1}`), qe = T.e(`q${i + 1}`), as = T.s(`a${i + 1}`), n = S.qs.length;
    // question number tab + progress boxes
    sticker(ctx, P, 160, 470, 78, [`Q${i + 1}`, `/${n}`], (lt - .05) / .3, -.15, P.acc2, '#fff');
    for (let j = 0; j < n; j++) {
      const x = 330 + j * 120, y = 470, done = j < i || (j === i && t >= as);
      ctx.save(); ctx.translate(x, y); ctx.fillStyle = done ? P.acc : P.paper; ctx.strokeStyle = P.ink; ctx.lineWidth = 5;
      ctx.beginPath(); ctx.roundRect(-44, -44, 88, 88, 12); ctx.fill(); ctx.stroke();
      outlined(ctx, done ? LET[S.qs[j].ok] : `${j + 1}`, 0, 5, done ? 54 : 44, F.mast, done ? P.ink : P.bg2, null); ctx.restore();
    }
    // question card
    const ck = ease.out(clamp(lt / .3)); ctx.save(); ctx.translate(0, (1 - ck) * 60); ctx.globalAlpha = ck;
    card(ctx, P, CX, 690, 860, 300, -.015); tape(ctx, P, CX, 545, 220, .04);
    const f = fitLines(ctx, q.show, 780, 72, F.body, 3, 800); font(ctx, f.size, F.body, 800);
    f.lines.forEach((l, j) => { ctx.fillStyle = P.ink; ctx.textAlign = 'center'; ctx.textBaseline = 'middle'; ctx.fillText(l, CX, 690 + (j - (f.lines.length - 1) / 2) * f.size * 1.08); });
    ctx.restore();
    // options
    const revealed = t >= as - .02;
    q.opts.forEach((o, j) => {
      const k = clamp((lt - .25 - j * .12) / .3); if (k <= 0) return;
      const y = 930 + j * 135, ok = j === q.ok, dim = revealed && !ok;
      ctx.save(); ctx.translate(CX + (1 - ease.back(k)) * -500, y); ctx.globalAlpha = dim ? .38 : 1;
      if (revealed && ok) { const pk = ease.back(clamp((t - as) / .3)); ctx.scale(1 + .06 * pk, 1 + .06 * pk); }
      ctx.fillStyle = P.ink; ctx.beginPath(); ctx.roundRect(-380 + 10, -52 + 10, 760, 104, 52); ctx.fill();
      ctx.fillStyle = revealed && ok ? P.acc : P.paper; ctx.beginPath(); ctx.roundRect(-380, -52, 760, 104, 52); ctx.fill();
      ctx.lineWidth = 6; ctx.strokeStyle = P.ink; ctx.stroke();
      ctx.fillStyle = P.acc2; ctx.beginPath(); ctx.arc(-326, 0, 40, 0, 7); ctx.fill(); ctx.stroke();
      outlined(ctx, LET[j], -326, 4, 50, F.mast, '#fff', null);
      font(ctx, 60, F.body, 800); const m = ctx.measureText(o).width, sz = 60 * Math.min(1, 540 / m);
      font(ctx, sz, F.body, 800); ctx.fillStyle = P.ink; ctx.textAlign = 'left'; ctx.textBaseline = 'middle'; ctx.fillText(o, -262, 4);
      ctx.restore();
    });
    // countdown in the pause
    if (t >= qe && t < as) {
      const span = Math.max(.3, as - qe), p = (t - qe) / span, num = 3 - Math.min(2, Math.floor(p * 3));
      ctx.save(); ctx.translate(CX, 1322);
      ctx.fillStyle = P.ink; ctx.beginPath(); ctx.arc(5, 6, 64, 0, 7); ctx.fill();
      ctx.fillStyle = P.hi; ctx.beginPath(); ctx.arc(0, 0, 64, 0, 7); ctx.fill();
      ctx.strokeStyle = P.acc2; ctx.lineWidth = 12; ctx.beginPath(); ctx.arc(0, 0, 51, -Math.PI / 2, -Math.PI / 2 + Math.PI * 2 * (1 - (p * 3 % 1))); ctx.stroke();
      const pk = ease.back(clamp((p * 3 % 1) / .3)); ctx.scale(pk, pk); outlined(ctx, `${num}`, 0, 6, 76, F.mast, P.ink, null);
      ctx.restore();
    }
    if (revealed) {
      const ck2 = ease.back(clamp((t - as - .1) / .3));   // check badge on the right answer + stamp over the progress row
      if (ck2 > 0) { ctx.save(); ctx.translate(CX + 330, 930 + q.ok * 135); ctx.scale(ck2, ck2); ctx.fillStyle = P.ink; ctx.beginPath(); ctx.arc(0, 0, 38, 0, 7); ctx.fill();
        ctx.strokeStyle = P.hi; ctx.lineWidth = 11; ctx.lineCap = 'round'; ctx.beginPath(); ctx.moveTo(-16, 1); ctx.lineTo(-4, 14); ctx.lineTo(18, -13); ctx.stroke(); ctx.restore(); }
      if (t - as < 1.6) stampMark(ctx, P, 650, 470, 'CORRECT!', (t - as - .15) / .5, -.12);
      const nk = clamp((t - as - .3) / .4); ctx.save(); ctx.globalAlpha = nk;
      const nf = fitLines(ctx, q.note, 800, 38, F.vhs, 1); outlined(ctx, nf.lines[0], CX, 1325, nf.size, F.vhs, P.ink, null); ctx.restore();
    }
  };
}
function tvnBeat(i) {
  return (ctx, P, S, T, lt, t) => {
    const p = S.pairs[i], n = S.pairs.length, yrs = p.years || S.years, rv = p.reveal ?? (T.s(`p${i + 1}`) + T.e(`p${i + 1}`)) / 2;
    // label tape
    const lk = ease.back(clamp(lt / .3));
    ctx.save(); ctx.translate(CX, 455); ctx.rotate(-.02); ctx.scale(lk, lk);
    const lf = fitLines(ctx, p.label, 760, 66, F.mast, 1); font(ctx, lf.size, F.mast); const lw = ctx.measureText(lf.lines[0]).width;
    ctx.fillStyle = P.ink; ctx.fillRect(-lw / 2 - 30 + 8, -50 + 8, lw + 60, 100); ctx.fillStyle = P.hi; ctx.fillRect(-lw / 2 - 30, -50, lw + 60, 100);
    outlined(ctx, lf.lines[0], 0, 6, lf.size, F.mast, P.ink, null); ctx.restore();
    // THEN panel
    const pk = ease.out(clamp((lt - .1) / .35));
    const panel = (y, fill, yr, val, txtCol, k, hidden) => {
      ctx.save(); ctx.translate((1 - k) * (y < 900 ? -W : W), 0);
      ctx.fillStyle = P.ink; ctx.beginPath(); ctx.roundRect(SAFE.l + 22, y + 14, 860, 360, 26); ctx.fill();
      ctx.fillStyle = fill; ctx.beginPath(); ctx.roundRect(SAFE.l + 10, y, 860, 360, 26); ctx.fill(); ctx.lineWidth = 7; ctx.strokeStyle = P.ink; ctx.stroke();
      ctx.fillStyle = P.ink; ctx.beginPath(); ctx.roundRect(SAFE.l + 40, y + 26, 0, 0, 0); ctx.fill();
      font(ctx, 46, F.vhs); const yw = ctx.measureText(yr).width;
      ctx.fillStyle = P.ink; ctx.fillRect(SAFE.l + 40, y + 28, yw + 40, 62); outlined(ctx, yr, SAFE.l + 60, y + 61, 46, F.vhs, '#fff', null, 0, 'left');
      const f = fitLines(ctx, val, 760, 150, F.mast, 1);
      outlined(ctx, f.lines[0], CX + 6, y + 226, f.size, F.mast, P.ink, null); outlined(ctx, f.lines[0], CX, y + 218, f.size, F.mast, hidden ? P.paper : txtCol, null);
      ctx.restore();
    };
    panel(540, P.acc, yrs[0], countUp(p.then, (lt - .25) / .5), '#fff', pk, false);
    outlined(ctx, `${i + 1}/${n}`, 900, 601, 44, F.vhs, P.ink, null, 0, 'right');
    const nk = ease.out(clamp((lt - .3) / .35)), shown = t >= rv;
    panel(940, P.acc2, yrs[1], shown ? countUp(p.now, (t - rv) / .45) : '? ? ?', P.hi, nk, false);
    if (!shown && lt > .4) { const b = .5 + .5 * Math.sin(t * 10); ctx.save(); ctx.globalAlpha = b; outlined(ctx, 'GUESS!', 860, 1000, 40, F.vhs, P.ink, null, 0, 'right'); ctx.restore(); }
    if (shown) sticker(ctx, P, 820, 915, 86, [p.mult], (t - rv - .35) / .35, .22, P.hi, P.ink);
    outlined(ctx, fitLines(ctx, S.footnote, 860, 34, F.vhs, 1).lines[0], CX, 1345, fitLines(ctx, S.footnote, 860, 34, F.vhs, 1).size, F.vhs, P.ink, null);
  };
}
function endCard(ctx, P, S, T, t) {
  window.__end = 0; const t0 = T.s('cta') - .2; if (t < t0) return;
  const k = ease.out((t - t0) / .45); window.__end = k;
  ctx.save(); ctx.globalAlpha = k * .92; ctx.fillStyle = P.ink; ctx.fillRect(0, 0, W, H); ctx.globalAlpha = k * .35; ctx.drawImage(DOTS, 0, 0); ctx.restore();
  const b = clamp((t - t0) / .5);
  ctx.save(); ctx.globalAlpha = clamp(b * 3);
  outlined(ctx, 'COMMENT', CX, 560, 140, F.mast, P.hi, null, 0, 'center');
  outlined(ctx, 'YOUR SCORE', CX, 700, 116, F.mast, '#fff', null);
  const n = S.kind === 'quiz' ? S.qs.length : S.pairs.length;
  card(ctx, P, CX, 900, 420, 180, -.03, P.paper);
  const cur = Math.floor(t * 2.5) % 2 ? '_' : ' ';
  outlined(ctx, `${cur}/${n}`, CX, 908, 120, F.mast, P.ink, null);
  ctx.restore();
  const fk = ease.back(clamp((t - t0 - .3) / .5));
  if (fk > 0) { ctx.save(); ctx.translate(CX, 1110); ctx.scale(fk, fk); outlined(ctx, 'Follow OmniFacts for the next issue', 0, 0, 52, F.head, '#fff', null); ctx.restore(); }
  const bk = ease.back(clamp((t - t0 - .45) / .5)), pulse = 1 + .04 * Math.sin((t - t0) * 7);
  if (bk > 0) { ctx.save(); ctx.translate(CX, 1260); ctx.scale(bk * pulse, bk * pulse);
    ctx.fillStyle = P.acc2; ctx.beginPath(); ctx.roundRect(-250, -70, 500, 140, 70); ctx.fill(); ctx.lineWidth = 8; ctx.strokeStyle = '#fff'; ctx.stroke();
    outlined(ctx, '+ FOLLOW', 0, 6, 72, F.head, '#fff', null); ctx.restore(); }
}

// ——— beat runner with VHS glitch cuts ———
function beatList(S, T) {
  const L = [{ id: 'hook', from: -1, f: hookBeat }, { id: 'intro', from: T.s('intro') - .15, f: introBeat }];
  if (S.kind === 'quiz') S.qs.forEach((_, i) => L.push({ id: `q${i + 1}`, from: T.s(`q${i + 1}`) - .15, f: quizBeat(i) }));
  else S.pairs.forEach((_, i) => L.push({ id: `p${i + 1}`, from: T.s(`p${i + 1}`) - .15, f: tvnBeat(i) }));
  return L;
}
let OFF;
function frame(ctx, P, S, T, pages, beats, t) {
  OFF ??= Object.assign(document.createElement('canvas'), { width: W, height: H });
  const o = OFF.getContext('2d'); o.setTransform(1, 0, 0, 1, 0, 0); o.globalAlpha = 1;
  background(o, P, t);
  let i = beats.length - 1; while (i > 0 && t < beats[i].from) i--;
  const b = beats[i]; o.save(); b.f(o, P, S, T, t - Math.max(0, b.from), t); o.restore();
  masthead(o, P, S, t);
  captions(o, P, pages, t, 1452);
  grain(o, t);
  // glitch: 0.22 s after every cut (not the first frame)
  const g = i > 0 ? (t - b.from) / .22 : 9;
  ctx.setTransform(1, 0, 0, 1, 0, 0);
  if (g >= 0 && g < 1) {
    const r = rnd(Math.floor(t * 60) + 5), amp = (1 - g) * 70;
    for (let y = 0; y < H;) { const h = 20 + r() * 120, dx = (r() - .5) * amp * (r() > .5 ? 1 : .2); ctx.drawImage(OFF, 0, y, W, h, dx, y, W, h); y += h; }
    ctx.save(); ctx.globalCompositeOperation = 'screen'; ctx.globalAlpha = .35 * (1 - g);
    ctx.fillStyle = '#ff2a6d'; ctx.fillRect(0, 0, W, H); ctx.restore();
    ctx.save(); ctx.globalAlpha = .6 * (1 - g); ctx.fillStyle = '#fff'; const ny = r() * H; ctx.fillRect(0, ny, W, 18 + r() * 40); ctx.restore();
  } else ctx.drawImage(OFF, 0, 0);
  scanlines(ctx, t);
  watermark(ctx, P); vhsOsd(ctx, P, t);
  endCard(ctx, P, S, T, t);
}

async function boot() {
  const [tl, S] = await Promise.all([fetch('timeline.json').then(r => r.json()), fetch('spec.json').then(r => r.json())]);
  const by = Object.fromEntries(tl.segs.map(s => [s.id, s]));
  const T = { dur: tl.dur, s: id => by[id].start, e: id => by[id].end };
  const P = PALS[(S.issue - 1) % PALS.length], pages = buildPages(tl), beats = beatList(S, T);
  await document.fonts.ready; for (const f of Object.values(F)) await document.fonts.load(`40px ${f}`); await document.fonts.load(`800 40px ${F.body}`);
  makeTextures(P);
  const ctx = document.getElementById('c').getContext('2d');
  window.DUR = tl.dur;
  window.render = t => frame(ctx, P, S, T, pages, beats, t);
  window.__pages = pages.map(p => [p.s, p.e, p.map(w => w.w).join(' ')]); window.__ctaStart = T.s('cta');
  window.render(0); window.READY = true;
}
boot();
