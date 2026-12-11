// ep055 Advent Day 15 "Odds of a White Christmas" — Lemo 94 Data Storytelling.
// The chart is the film: cream paper, a red-blue pencil draws every mark, handwritten notes
// are pinned to the numbers, colour encodes only the value (one sequential blue ramp for
// the chance of snow). Only the numbers the narration states are drawn (NOAA normals
// 1991-2020, >= 1 inch on Dec 25, under 10 %, over 90 %, older map: more areas down).
(() => {
  const { W, H, TAU, clamp, lerp, seg, eo, eio } = L;
  const C = { paper: '#f4efe3', grid: '#d9d0bd', ink: '#2b2722', soft: '#8a8173', blue: '#2a5da8', red: '#c23b30' };
  const ramp = v => { // sequential blues, 0..1 (pale -> deep)
    const a = [239, 243, 255], b = [8, 48, 107]; return `rgb(${a.map((x, i) => Math.round(lerp(x, b[i], v)))})`;
  };
  let S, tip = null;

  // hand-drawn line: a slight wobble, drawn up to `p`
  function pencil(g, pts, p, color, w = 5) {
    if (p <= 0) return;
    const n = pts.length - 1, upto = p * n, k = Math.floor(upto);
    g.strokeStyle = color; g.lineWidth = w; g.lineCap = 'round'; g.lineJoin = 'round'; g.beginPath();
    for (let i = 0; i <= Math.min(k, n); i++) {
      const [x, y] = pts[i], j = L.noise(i * .7 + x * .01) - .5; i ? g.lineTo(x + j * 2, y + j * 2) : g.moveTo(x, y);
    }
    if (k < n) { const [x0, y0] = pts[k], [x1, y1] = pts[k + 1], f = upto - k; g.lineTo(lerp(x0, x1, f), lerp(y0, y1, f)); tip = [lerp(x0, x1, f), lerp(y0, y1, f), color]; }
    g.stroke();
  }
  const line = (x0, y0, x1, y1, n = 24) => Array.from({ length: n + 1 }, (_, i) => [lerp(x0, x1, i / n), lerp(y0, y1, i / n)]);
  function note(g, text, x, y, p, color = C.blue, size = 58, align = 'left') {
    if (p <= 0) return;
    L.font(g, size, 'Caveat', '700'); g.textAlign = align; g.textBaseline = 'alphabetic';
    const w = g.measureText(text).width, x0 = align === 'center' ? x - w / 2 : align === 'right' ? x - w : x;
    g.save(); g.beginPath(); g.rect(x0 - 10, y - size, (w + 20) * clamp(p), size * 1.6); g.clip();
    g.fillStyle = color; g.fillText(text, x, y); g.restore();
    if (p < 1) tip = [x0 + w * p, y - size * .3, color];
  }
  function drawPencil(g) {
    if (!tip) return;
    const [x, y, col] = tip; g.save(); g.translate(x, y); g.rotate(-.75);
    g.fillStyle = '#e9b949'; g.fillRect(14, -11, 220, 22); g.fillStyle = '#c99a2e'; g.fillRect(14, -11, 220, 7);
    g.fillStyle = col; g.fillRect(234, -11, 26, 22);
    g.fillStyle = '#e8d2ad'; g.beginPath(); g.moveTo(14, -11); g.lineTo(0, 0); g.lineTo(14, 11); g.closePath(); g.fill();
    g.fillStyle = col; g.beginPath(); g.moveTo(5, -4); g.lineTo(0, 0); g.lineTo(5, 4); g.closePath(); g.fill();
    g.restore();
  }
  function paper(g) {
    g.fillStyle = C.paper; g.fillRect(0, 0, W, H);
    g.strokeStyle = C.grid; g.lineWidth = 1;
    for (let x = 40; x < W; x += 60) { g.beginPath(); g.moveTo(x, 0); g.lineTo(x, H); g.stroke(); }
    for (let y = 40; y < H; y += 60) { g.beginPath(); g.moveTo(0, y); g.lineTo(W, y); g.stroke(); }
  }
  function headline(g, text, y, size = 74, sub = null) {
    L.font(g, size, 'News', '600'); g.fillStyle = C.ink; g.textAlign = 'left'; g.textBaseline = 'alphabetic';
    g.fillText(text, 80, y);
    if (sub) { L.font(g, 30, 'Mono'); g.fillStyle = C.soft; g.fillText(sub, 82, y + 54); }
  }

  // --- the chart operations ----------------------------------------------------------------
  const ops = {
    hook(g, lt) {
      headline(g, 'Odds of a', 330, 96); headline(g, 'White Christmas', 440, 96);
      // an empty probability axis waits for its data
      pencil(g, line(110, 1010, 870, 1010), seg(lt, .1, 1.2), C.ink, 5);
      L.font(g, 34, 'Mono'); g.fillStyle = C.soft; g.textAlign = 'center';
      [0, 50, 100].forEach((v, i) => { if (lt > .4 + i * .3) g.fillText(v + '%', 110 + v * 7.6, 1065); });
      note(g, '?', 490, 930, seg(lt, 1.0, 1.4), C.red, 160, 'center');
    },
    years(g, lt) {
      headline(g, 'NOAA climate normals', 300, 66, 'U.S. WEATHER RECORDS');
      // one tick per year, 1991..2020: 30 marks land one by one
      pencil(g, line(110, 900, 870, 900), seg(lt, 0, .8), C.ink, 5);
      for (let y = 0; y < 30; y++) {
        const p = seg(lt, .8 + y * .12, .9 + y * .12), x = 110 + y * (760 / 29), h = y % 10 === 9 || y === 0 ? 70 : 40;
        pencil(g, line(x, 900, x, 900 - h, 4), p, C.blue, 5);
      }
      L.font(g, 40, 'Mono'); g.fillStyle = C.ink; g.textAlign = 'center';
      if (lt > .9) g.fillText('1991', 110, 970);
      if (lt > 4.4) g.fillText('2020', 870, 970);
      note(g, '30 years of records', 160, 1140, seg(lt, 4.5, 5.6), C.blue, 64);
    },
    inch(g, lt) {
      headline(g, 'What counts as white?', 300, 66, 'DECEMBER 25');
      // a ruler standing in snow: the 1-inch mark
      const x = 330, y0 = 1180, inch = 240;
      g.fillStyle = '#f2e2b8'; g.fillRect(x, y0 - 3 * inch, 90, 3 * inch); g.strokeStyle = C.ink; g.lineWidth = 4; g.strokeRect(x, y0 - 3 * inch, 90, 3 * inch);
      for (let i = 0; i <= 12; i++) { const yy = y0 - i * inch / 4; g.beginPath(); g.moveTo(x, yy); g.lineTo(x + (i % 4 ? 26 : 50), yy); g.stroke(); }
      L.font(g, 36, 'Mono'); g.fillStyle = C.ink; g.textAlign = 'left'; [1, 2, 3].forEach(i => g.fillText(String(i), x + 56, y0 - i * inch + 14));
      const snow = inch * eio(seg(lt, .6, 1.8));
      g.fillStyle = ramp(.08); g.strokeStyle = C.blue; g.lineWidth = 4;
      g.beginPath(); g.moveTo(120, y0); for (let i = 0; i <= 20; i++) g.lineTo(120 + i * 38, y0 - snow + Math.sin(i * 1.7) * 8 * (snow / inch)); g.lineTo(880, y0); g.closePath(); g.fill(); g.stroke();
      pencil(g, line(110, y0 - inch, 880, y0 - inch), seg(lt, 1.8, 2.6), C.red, 4);
      note(g, 'at least 1 inch', 540, y0 - inch - 30, seg(lt, 2.3, 3.2), C.red, 62);
      note(g, 'on the ground', 540, y0 - inch + 60, seg(lt, 2.9, 3.6), C.red, 50);
    },
    low(g, lt) {
      headline(g, 'Chance of a white Christmas', 300, 58, 'NOAA, 1991-2020 NORMALS');
      axis(g, 1);
      bar(g, 0, .10, seg(lt, .2, 1.2), .07);
      const pins = [['West Coast', 0], ['Gulf Coast', 1.9], ['Deep South', 3.0]];
      pins.forEach(([t, at], i) => {
        const p = seg(lt, at, at + .7);
        if (p > 0) { pencil(g, line(150, 960, 230, 650 + i * 110, 6), clamp(p * 2), C.blue, 3); note(g, t, 250, 670 + i * 110, clamp(p * 1.4 - .3), C.blue, 60); }
      });
      note(g, 'under 10%', 150, 1180, seg(lt, 4.5, 5.4), C.blue, 80);
    },
    high(g, lt) {
      headline(g, 'Chance of a white Christmas', 300, 58, 'NOAA, 1991-2020 NORMALS');
      axis(g, 1); bar(g, 0, .10, 1, .07);
      bar(g, .90, 1, seg(lt, .2, 1.1), .95);
      pencil(g, line(830, 960, 760, 700, 6), seg(lt, .9, 1.3), C.red, 3);
      note(g, 'snowiest places', 830, 690, seg(lt, 1.1, 1.8), C.red, 60, 'right');
      note(g, 'over 90%', 870, 1180, seg(lt, 1.0, 1.8), C.red, 80, 'right');
    },
    down(g, lt) {
      headline(g, 'Compared with the older map', 300, 56, 'NEWER NORMALS VS OLDER NORMALS');
      axis(g, 1); bar(g, 0, .10, 1, .07); bar(g, .90, 1, 1, .95);
      // red lead: the warning, arrows pointing down
      for (let i = 0; i < 3; i++) {
        const x = 300 + i * 200, p = seg(lt, .4 + i * .35, 1.0 + i * .35);
        pencil(g, [[x, 600], [x, 760], [x - 26, 730], [x, 760], [x + 26, 730]], p, C.red, 7);
      }
      note(g, 'more areas: chances down', 500, 1180, seg(lt, 1.5, 2.8), C.red, 66, 'center');
    },
  };
  function axis(g, p) {
    pencil(g, line(80, 1010, 900, 1010), p, C.ink, 5);
    L.font(g, 30, 'Mono'); g.fillStyle = C.soft; g.textAlign = 'center';
    [0, 10, 50, 90, 100].forEach(v => { g.fillText(v + '%', 80 + v * 8.2, 1060); g.strokeStyle = C.ink; g.lineWidth = 3; g.beginPath(); g.moveTo(80 + v * 8.2, 1010); g.lineTo(80 + v * 8.2, 1024); g.stroke(); });
  }
  function bar(g, a, b, p, v) {
    if (p <= 0) return;
    const x0 = 80 + a * 820, x1 = lerp(x0, 80 + b * 820, p);
    g.fillStyle = ramp(v); g.fillRect(x0, 860, x1 - x0, 140); g.strokeStyle = C.ink; g.lineWidth = 3; g.strokeRect(x0, 860, x1 - x0, 140);
    if (p < 1) tip = [x1, 930, C.blue];
  }

  // --- frame ------------------------------------------------------------------------------
  function caption(g, t) {
    // the figure caption: serif, left-aligned with the chart, a hairline rule above it
    const c = L.caption(t, S.chunks); if (!c) return;
    g.strokeStyle = C.ink; g.lineWidth = 1.5; g.beginPath(); g.moveTo(80, 1330); g.lineTo(880, 1330); g.stroke();
    L.font(g, 26, 'Mono'); g.fillStyle = C.soft; g.textAlign = 'left'; g.fillText('FIG. ' + L.D.day + ' · WHITE CHRISTMAS ODDS', 82, 1366);
    L.font(g, 60, 'News', '500'); let x = 80;
    c.chunk.words.forEach((w, i) => {
      if (t < w.t0 - .05) return;
      g.fillStyle = i === c.active ? C.blue : C.ink; g.fillText(w.w, x, 1450); x += g.measureText(w.w + ' ').width;
    });
  }
  function corner(g) {
    L.font(g, 38, 'News', '700'); g.textAlign = 'left'; g.textBaseline = 'alphabetic'; g.fillStyle = C.ink;
    g.fillStyle = C.blue; g.beginPath(); g.arc(70, 92, 10, 0, TAU); g.fill(); g.fillStyle = C.ink; g.fillText('OmniFacts', 92, 105);
    L.font(g, 32, 'Mono'); const b = `DAY ${L.D.day}/24`, bw = g.measureText(b).width + 36;
    g.strokeStyle = C.red; g.lineWidth = 3.5; g.strokeRect(W - 56 - bw, 64, bw, 56); g.fillStyle = C.red; g.textAlign = 'center'; g.fillText(b, W - 56 - bw / 2, 103);
  }
  function endCard(g, lt) {
    paper(g); tip = null;
    headline(g, 'Follow', 640, 130); headline(g, 'OmniFacts', 790, 130);
    pencil(g, line(80, 830, 760, 830), seg(lt, .2, .9), C.blue, 7);
    note(g, 'for more!', 90, 960, seg(lt, .6, 1.3), C.blue, 84);
    const p = seg(lt, 1.0, 1.4);
    if (p > 0) {
      g.globalAlpha = p; g.fillStyle = ramp(.95); g.fillRect(90, 1060, 400, 120);
      L.font(g, 60, 'News', '700'); g.fillStyle = '#fff'; g.textAlign = 'center'; g.fillText('+ FOLLOW', 290, 1140); g.globalAlpha = 1;
    }
    drawPencil(g);
  }

  L.film({
    fonts: [['News', 'newsreader.ttf', { weight: '200 800' }], ['Caveat', 'caveat.ttf', { weight: '400 700' }], ['Mono', 'plexmono.ttf']],
    setup() {
      const T = L.T;
      S = {
        chunks: L.chunks(4, 24),
        scenes: [
          { at: 0, p: 'hook' },
          { at: T('NOAA') - .1, p: 'years' },
          { at: T('The map shows') - .1, p: 'inch' },
          { at: T('Across much') - .1, p: 'low' },
          { at: T('In the snowiest') - .05, p: 'high' },
          { at: T('And compared') - .05, p: 'down' },
        ],
      };
    },
    draw(g, t) {
      tip = null;
      if (t >= L.D.outro - .1) { endCard(g, t - L.D.outro + .1); corner(g); return; }
      const { s, lt } = L.scene(t, S.scenes);
      paper(g);
      ops[s.p](g, lt);
      caption(g, t); corner(g); drawPencil(g);
    },
  });
})();
